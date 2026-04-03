import os
import secrets
from datetime import datetime, timedelta
from typing import Optional
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from database import get_db
from models import User

router = APIRouter(prefix="/auth", tags=["auth"])

GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "")
GOOGLE_REDIRECT_URI = os.getenv("GOOGLE_REDIRECT_URI", "http://localhost:8000/auth/google/callback")
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:8000")

# ── JWT 시크릿 — 미설정 시 서버 시작 거부 ─────────────────────
JWT_SECRET = os.getenv("JWT_SECRET", "")
if not JWT_SECRET:
    raise RuntimeError(
        "[auth] JWT_SECRET 환경변수가 설정되지 않았습니다. "
        ".env 파일에 JWT_SECRET=<임의의 긴 문자열>을 추가하고 서버를 재시작하세요."
    )

JWT_ALGORITHM = "HS256"
JWT_EXPIRE_DAYS = 30

# OAuth state 서명에 사용할 서버 전용 키 (JWT_SECRET 재활용)
_STATE_ALGORITHM = "HS256"
_STATE_EXPIRE_SECONDS = 600  # state 토큰 유효시간: 10분


# ── JWT 헬퍼 ─────────────────────────────────────────────────

def create_jwt(user_id: int) -> str:
    expire = datetime.utcnow() + timedelta(days=JWT_EXPIRE_DAYS)
    return jwt.encode({"sub": str(user_id), "exp": expire}, JWT_SECRET, algorithm=JWT_ALGORITHM)


def verify_jwt(token: str) -> Optional[int]:
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        return int(payload["sub"])
    except JWTError:
        return None


# ── OAuth state 헬퍼 ─────────────────────────────────────────
# state를 서명된 JWT로 만들어, 콜백에서 서명 검증으로 CSRF를 방지한다.

def _create_state_token() -> str:
    """무작위 nonce를 품은 서명 state 토큰 발급."""
    expire = datetime.utcnow() + timedelta(seconds=_STATE_EXPIRE_SECONDS)
    return jwt.encode(
        {"nonce": secrets.token_hex(16), "exp": expire},
        JWT_SECRET,
        algorithm=_STATE_ALGORITHM,
    )


def _verify_state_token(state: str) -> bool:
    """state 토큰 서명·만료 검증. 유효하면 True."""
    try:
        jwt.decode(state, JWT_SECRET, algorithms=[_STATE_ALGORITHM])
        return True
    except JWTError:
        return False


# ── 사용자 인증 의존성 ────────────────────────────────────────

def get_current_user(request: Request, db: Session = Depends(get_db)) -> Optional[User]:
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        return None
    user_id = verify_jwt(auth[7:])
    if user_id is None:
        return None
    return db.query(User).filter(User.id == user_id).first()


def require_auth(request: Request, db: Session = Depends(get_db)) -> User:
    user = get_current_user(request, db)
    if user is None:
        raise HTTPException(status_code=401, detail="로그인이 필요합니다.")
    return user


# ── Google OAuth 엔드포인트 ───────────────────────────────────

@router.get("/google")
def google_login():
    if not GOOGLE_CLIENT_ID:
        raise HTTPException(status_code=500, detail="GOOGLE_CLIENT_ID가 설정되지 않았습니다. .env를 확인하세요.")

    state = _create_state_token()
    params = {
        "client_id": GOOGLE_CLIENT_ID,
        "redirect_uri": GOOGLE_REDIRECT_URI,
        "response_type": "code",
        "scope": "openid email profile",
        "access_type": "online",
        "state": state,
    }
    response = RedirectResponse("https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(params))
    # state를 HttpOnly 쿠키에 저장해 콜백에서 비교한다.
    response.set_cookie(
        key="oauth_state",
        value=state,
        httponly=True,
        samesite="lax",
        max_age=_STATE_EXPIRE_SECONDS,
    )
    return response


@router.get("/google/callback")
async def google_callback(code: str, state: str, request: Request, db: Session = Depends(get_db)):
    # ── CSRF 검증 ─────────────────────────────────────────────
    cookie_state = request.cookies.get("oauth_state", "")
    if not cookie_state or cookie_state != state or not _verify_state_token(state):
        raise HTTPException(status_code=400, detail="OAuth state 검증 실패 — CSRF 시도가 의심됩니다.")

    # ── Google 토큰 교환 ──────────────────────────────────────
    async with httpx.AsyncClient(timeout=10) as client:
        token_res = await client.post(
            "https://oauth2.googleapis.com/token",
            data={
                "code": code,
                "client_id": GOOGLE_CLIENT_ID,
                "client_secret": GOOGLE_CLIENT_SECRET,
                "redirect_uri": GOOGLE_REDIRECT_URI,
                "grant_type": "authorization_code",
            },
        )

    if not token_res.is_success:
        # 디버그 파일은 개발 편의용 — 시크릿 값은 기록하지 않는다.
        with open("auth_debug.txt", "w", encoding="utf-8") as f:
            f.write(f"status: {token_res.status_code}\n")
            f.write(f"body: {token_res.text}\n")
            f.write(f"redirect_uri: {GOOGLE_REDIRECT_URI}\n")
        raise HTTPException(status_code=400, detail="Google 토큰 교환 실패 — auth_debug.txt 확인")

    token_json = token_res.json()
    access_token = token_json.get("access_token")
    if not access_token:
        raise HTTPException(status_code=401, detail="Google 응답에 access_token이 없습니다.")

    # ── 사용자 정보 조회 ──────────────────────────────────────
    async with httpx.AsyncClient(timeout=10) as client:
        userinfo_res = await client.get(
            "https://www.googleapis.com/oauth2/v2/userinfo",
            headers={"Authorization": f"Bearer {access_token}"},
        )

    if not userinfo_res.is_success:
        raise HTTPException(status_code=400, detail="사용자 정보 조회 실패")

    info = userinfo_res.json()
    google_id = info.get("id")
    if not google_id:
        raise HTTPException(status_code=400, detail="Google 사용자 ID를 가져올 수 없습니다.")

    # ── DB upsert ─────────────────────────────────────────────
    user = db.query(User).filter(User.google_id == google_id).first()
    if user is None:
        user = User(
            google_id=google_id,
            email=info.get("email", ""),
            nickname=info.get("name", ""),
            avatar_url=info.get("picture", ""),
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    else:
        user.avatar_url = info.get("picture", user.avatar_url)
        db.commit()

    jwt_token = create_jwt(user.id)
    response = RedirectResponse(f"{FRONTEND_URL}/?token={jwt_token}")
    # 사용이 끝난 state 쿠키 삭제
    response.delete_cookie("oauth_state")
    return response


@router.get("/me")
def get_me(request: Request, db: Session = Depends(get_db)):
    import json
    user = get_current_user(request, db)
    if user is None:
        raise HTTPException(status_code=401, detail="로그인이 필요합니다.")
    return {
        "id": user.id,
        "email": user.email,
        "nickname": user.nickname,
        "avatar_url": user.avatar_url,
        "preferences": json.loads(user.preferences or '{}'),
    }


@router.post("/logout")
def logout():
    return {"ok": True}
