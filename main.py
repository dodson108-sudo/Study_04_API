import os
import json
import uuid
import base64
from datetime import datetime
from typing import List, Optional

import httpx
from fastapi import FastAPI, File, UploadFile, HTTPException, Request, Depends
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
from dotenv import load_dotenv
from sqlalchemy.orm import Session

load_dotenv()

from database import engine, get_db
from models import Base, User, SavedRecipe, IngredientHistory
from auth import router as auth_router, require_auth

Base.metadata.create_all(bind=engine)

app = FastAPI()
app.include_router(auth_router)
app.mount("/static", StaticFiles(directory="static"), name="static")

OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"


# ── Pydantic 모델 ─────────────────────────────────────────

class RecipeOptions(BaseModel):
    cuisine: str = "상관없음"
    cook_time: str = "상관없음"
    servings: str = "2인"

class RecipeRequest(BaseModel):
    ingredients: List[str]
    options: RecipeOptions = RecipeOptions()

class ProfileUpdateRequest(BaseModel):
    nickname: Optional[str] = None
    avatar: Optional[str] = None
    preferences: Optional[dict] = None

class SaveRecipeEntry(BaseModel):
    id: Optional[str] = None
    saved_at: Optional[str] = None
    source_ingredients: List[str] = []
    options: dict = {}
    recipe: dict
    memo: str = ''
    is_favorite: bool = False

class RecipeUpdateRequest(BaseModel):
    memo: Optional[str] = None
    is_favorite: Optional[bool] = None

class HistoryAddRequest(BaseModel):
    ingredients: List[str]
    analyzed_at: Optional[str] = None

class MigrateRequest(BaseModel):
    profile: Optional[dict] = None
    saved_recipes: Optional[List[dict]] = None
    ingredient_history: Optional[List[dict]] = None


# ── 헬퍼 ─────────────────────────────────────────────────

async def call_openrouter(payload: dict) -> httpx.Response | None:
    """OpenRouter API를 비동기로 호출한다. 네트워크 오류 시 None 반환."""
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
    }
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            return await client.post(OPENROUTER_URL, headers=headers, json=payload)
    except httpx.RequestError:
        return None


def recipe_to_dict(r: SavedRecipe) -> dict:
    return {
        "id": r.id,
        "saved_at": r.saved_at.isoformat() + "Z",
        "source_ingredients": json.loads(r.source_ingredients or '[]'),
        "options": json.loads(r.options or '{}'),
        "recipe": json.loads(r.recipe or '{}'),
        "memo": r.memo or '',
        "is_favorite": r.is_favorite,
    }


def parse_dt(s: Optional[str]) -> datetime:
    if not s:
        return datetime.utcnow()
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except Exception:
        return datetime.utcnow()


# ── 페이지 라우트 ─────────────────────────────────────────

@app.get("/")
def index():
    return FileResponse("static/index.html")


@app.get("/step2")
def step2():
    return FileResponse("static/step2.html")


@app.get("/step3")
def step3():
    return FileResponse("static/step3.html")


# ── 이미지 재료 인식 ──────────────────────────────────────

VISION_MODELS = [
    "qwen/qwen2.5-vl-72b-instruct:free",
    "qwen/qwen2.5-vl-32b-instruct:free",
    "qwen/qwen-2.5-vl-7b-instruct:free",
    "meta-llama/llama-3.2-11b-vision-instruct:free",
    "moonshotai/kimi-vl-a3b-thinking:free",
    "mistralai/mistral-small-3.1-24b-instruct:free",
    "google/gemma-3-27b-it:free",
    "google/gemma-3-12b-it:free",
]

MOCK_INGREDIENTS = ["달걀", "우유", "당근", "버터", "양파", "김치", "두부"]

ANALYZE_PROMPT = (
    "이 냉장고 이미지에서 식별 가능한 식재료만 추출해줘. "
    "확실하지 않은 항목은 제외하고, "
    "반드시 JSON 배열 형태로만 응답해. 예: [\"달걀\", \"우유\", \"당근\"] "
    "다른 설명 없이 JSON 배열만 출력해."
)


@app.get("/api/analyze/mock")
def analyze_mock():
    return {"ingredients": MOCK_INGREDIENTS, "source": "mock"}


@app.post("/api/analyze")
async def analyze(image: UploadFile = File(...)):
    contents = await image.read()
    if len(contents) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="파일 크기는 10MB 이하여야 합니다.")
    if image.content_type not in ("image/jpeg", "image/png", "image/webp"):
        raise HTTPException(status_code=400, detail="JPG, PNG, WEBP 형식만 지원합니다.")

    b64 = base64.b64encode(contents).decode("utf-8")
    data_url = f"data:{image.content_type};base64,{b64}"

    res = None
    succeeded_model = None
    for model in VISION_MODELS:
        payload = {
            "model": model,
            "messages": [{
                "role": "user",
                "content": [
                    {"type": "text", "text": ANALYZE_PROMPT},
                    {"type": "image_url", "image_url": {"url": data_url}},
                ],
            }],
        }
        res = await call_openrouter(payload)
        if res is None:
            print(f"[analyze] {model} 연결 오류")
            continue
        if res.is_success:
            succeeded_model = model
            print(f"[analyze] 성공: {model}")
            break
        print(f"[analyze] {model} 실패 ({res.status_code}): {res.text[:150]}")

    if succeeded_model is None:
        return {"ingredients": MOCK_INGREDIENTS, "source": "mock"}

    body = res.json()
    choices = body.get("choices") or []
    if not choices:
        return {"ingredients": MOCK_INGREDIENTS, "source": "mock"}
    raw = choices[0]["message"]["content"].strip()
    try:
        if "```" in raw:
            raw = raw.split("```")[1].replace("json", "").strip()
        ingredients = json.loads(raw)
        if not isinstance(ingredients, list) or len(ingredients) == 0:
            raise ValueError
    except (json.JSONDecodeError, ValueError):
        return {"ingredients": MOCK_INGREDIENTS, "source": "mock"}

    return {"ingredients": ingredients, "source": "ai"}


# ── 레시피 생성 ───────────────────────────────────────────

RECIPE_MODELS = [
    "deepseek/deepseek-v3.2",
    "qwen/qwen2.5-72b-instruct:free",
    "google/gemma-3-27b-it:free",
]

MOCK_RECIPES = [
    {
        "name": "달걀 볶음밥",
        "description": "간단하고 빠른 한 끼",
        "cook_time": "15분", "servings": "2인",
        "ingredients": ["달걀 2개", "밥 2공기", "당근 1/4개", "소금 약간", "참기름 1작은술"],
        "steps": ["1. 당근을 잘게 다진다.", "2. 팬에 기름 두르고 당근을 볶는다.", "3. 달걀 넣고 스크램블한다.", "4. 밥 넣고 센 불에 볶는다.", "5. 소금·참기름으로 간한다."],
        "tips": "찬밥을 쓰면 더 잘 볶입니다."
    },
    {
        "name": "두부 김치찌개",
        "description": "얼큰하고 든든한 찌개",
        "cook_time": "25분", "servings": "2인",
        "ingredients": ["두부 1/2모", "김치 150g", "물 500ml", "고춧가루 1큰술", "다진마늘 1작은술"],
        "steps": ["1. 냄비에 김치를 볶는다.", "2. 물을 붓고 끓인다.", "3. 두부 넣고 10분 끓인다.", "4. 고춧가루·다진마늘로 간한다."],
        "tips": "묵은지를 쓰면 더 깊은 맛이 납니다."
    },
    {
        "name": "달걀 두부 국",
        "description": "부드럽고 담백한 국",
        "cook_time": "15분", "servings": "2인",
        "ingredients": ["두부 1/2모", "달걀 1개", "멸치육수 400ml", "대파 약간", "소금 약간"],
        "steps": ["1. 육수를 끓인다.", "2. 두부를 깍둑 썰어 넣는다.", "3. 달걀 풀어 넣는다.", "4. 대파·소금으로 간한다."],
        "tips": ""
    },
]


@app.get("/api/recipes/mock")
def recipes_mock():
    return {"recipes": MOCK_RECIPES, "source": "mock"}


@app.post("/api/recipes")
async def create_recipes(req: RecipeRequest):
    if len(req.ingredients) == 0:
        raise HTTPException(status_code=400, detail="재료가 없습니다.")

    ingredients_str = ", ".join(req.ingredients)
    o = req.options
    prompt = (
        f"다음 재료를 활용한 레시피 3가지를 만들어줘.\n\n"
        f"재료: {ingredients_str}\n"
        f"요리 유형: {o.cuisine}\n조리 시간: {o.cook_time}\n인원수: {o.servings}\n\n"
        "반드시 아래 JSON 형식으로만 응답해. 다른 설명 없이 JSON만 출력해:\n"
        '{"recipes":[{"name":"레시피명","description":"한 줄 설명","cook_time":"조리 시간",'
        '"servings":"인원","ingredients":["재료1 (양)"],"steps":["1. ..."],"tips":"팁 (없으면 빈 문자열)"}]}'
    )

    res = None
    succeeded_model = None
    for model in RECIPE_MODELS:
        payload = {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "response_format": {"type": "json_object"},
        }
        res = await call_openrouter(payload)
        if res is None:
            continue
        if res.is_success:
            succeeded_model = model
            print(f"[recipes] 성공: {model}")
            break
        print(f"[recipes] {model} 실패 ({res.status_code}): {res.text[:150]}")

    if succeeded_model is None:
        return {"recipes": MOCK_RECIPES, "source": "mock"}

    body = res.json()
    choices = body.get("choices") or []
    if not choices:
        return {"recipes": MOCK_RECIPES, "source": "mock"}
    raw = choices[0]["message"]["content"].strip()
    try:
        if "```" in raw:
            raw = raw.split("```")[1].replace("json", "").strip()
        data = json.loads(raw)
        if "recipes" not in data or not isinstance(data["recipes"], list):
            raise ValueError
    except (json.JSONDecodeError, ValueError):
        return {"recipes": MOCK_RECIPES, "source": "mock"}

    data["source"] = "ai"
    return data


# ── 사용자: 프로필 ────────────────────────────────────────

@app.get("/api/user/profile")
def get_profile(user: User = Depends(require_auth), db: Session = Depends(get_db)):
    return {
        "nickname": user.nickname,
        "avatar_url": user.avatar_url,
        "preferences": json.loads(user.preferences or '{}'),
    }


@app.put("/api/user/profile")
def update_profile(req: ProfileUpdateRequest, user: User = Depends(require_auth), db: Session = Depends(get_db)):
    if req.nickname is not None:
        user.nickname = req.nickname
    if req.avatar is not None:
        user.avatar_url = req.avatar
    if req.preferences is not None:
        user.preferences = json.dumps(req.preferences)
    db.commit()
    return {"ok": True}


# ── 사용자: 저장된 레시피 ─────────────────────────────────

@app.get("/api/user/recipes")
def get_user_recipes(user: User = Depends(require_auth), db: Session = Depends(get_db)):
    recipes = (db.query(SavedRecipe)
               .filter(SavedRecipe.user_id == user.id)
               .order_by(SavedRecipe.saved_at.desc())
               .all())
    return {"recipes": [recipe_to_dict(r) for r in recipes]}


@app.post("/api/user/recipes")
def save_user_recipe(req: SaveRecipeEntry, user: User = Depends(require_auth), db: Session = Depends(get_db)):
    recipe_id = req.id or str(uuid.uuid4())
    if db.query(SavedRecipe).filter(SavedRecipe.id == recipe_id).first():
        return {"ok": True, "id": recipe_id}
    db.add(SavedRecipe(
        id=recipe_id,
        user_id=user.id,
        saved_at=parse_dt(req.saved_at),
        source_ingredients=json.dumps(req.source_ingredients),
        options=json.dumps(req.options),
        recipe=json.dumps(req.recipe),
        memo=req.memo,
        is_favorite=req.is_favorite,
    ))
    db.commit()
    return {"ok": True, "id": recipe_id}


@app.patch("/api/user/recipes/{recipe_id}")
def update_user_recipe(recipe_id: str, req: RecipeUpdateRequest, user: User = Depends(require_auth), db: Session = Depends(get_db)):
    r = db.query(SavedRecipe).filter(SavedRecipe.id == recipe_id, SavedRecipe.user_id == user.id).first()
    if not r:
        raise HTTPException(status_code=404, detail="레시피를 찾을 수 없습니다.")
    if req.memo is not None:
        r.memo = req.memo
    if req.is_favorite is not None:
        r.is_favorite = req.is_favorite
    db.commit()
    return {"ok": True}


@app.delete("/api/user/recipes/{recipe_id}")
def delete_user_recipe(recipe_id: str, user: User = Depends(require_auth), db: Session = Depends(get_db)):
    r = db.query(SavedRecipe).filter(SavedRecipe.id == recipe_id, SavedRecipe.user_id == user.id).first()
    if not r:
        raise HTTPException(status_code=404, detail="레시피를 찾을 수 없습니다.")
    db.delete(r)
    db.commit()
    return {"ok": True}


# ── 사용자: 재료 히스토리 ─────────────────────────────────

@app.get("/api/user/history")
def get_user_history(user: User = Depends(require_auth), db: Session = Depends(get_db)):
    history = (db.query(IngredientHistory)
               .filter(IngredientHistory.user_id == user.id)
               .order_by(IngredientHistory.analyzed_at.desc())
               .limit(10).all())
    return {"history": [
        {"id": h.id, "analyzed_at": h.analyzed_at.isoformat() + "Z", "ingredients": json.loads(h.ingredients or '[]')}
        for h in history
    ]}


@app.post("/api/user/history")
def add_user_history(req: HistoryAddRequest, user: User = Depends(require_auth), db: Session = Depends(get_db)):
    db.add(IngredientHistory(
        user_id=user.id,
        analyzed_at=parse_dt(req.analyzed_at),
        ingredients=json.dumps(req.ingredients),
    ))
    db.commit()
    all_h = (db.query(IngredientHistory)
             .filter(IngredientHistory.user_id == user.id)
             .order_by(IngredientHistory.analyzed_at.desc()).all())
    for old in all_h[10:]:
        db.delete(old)
    db.commit()
    return {"ok": True}


@app.delete("/api/user/history")
def clear_user_history(user: User = Depends(require_auth), db: Session = Depends(get_db)):
    db.query(IngredientHistory).filter(IngredientHistory.user_id == user.id).delete()
    db.commit()
    return {"ok": True}


# ── 사용자: localStorage 데이터 이전 ──────────────────────

@app.post("/api/user/migrate")
def migrate_user_data(req: MigrateRequest, user: User = Depends(require_auth), db: Session = Depends(get_db)):
    if req.profile:
        p = req.profile
        if p.get("nickname") and not user.nickname:
            user.nickname = p["nickname"]
        if p.get("avatar"):
            user.avatar_url = p["avatar"]
        if p.get("preferences"):
            user.preferences = json.dumps(p["preferences"])

    for r in (req.saved_recipes or []):
        if not r.get("id"):
            continue
        if db.query(SavedRecipe).filter(SavedRecipe.id == r["id"]).first():
            continue
        db.add(SavedRecipe(
            id=r["id"],
            user_id=user.id,
            saved_at=parse_dt(r.get("saved_at")),
            source_ingredients=json.dumps(r.get("source_ingredients", [])),
            options=json.dumps(r.get("options", {})),
            recipe=json.dumps(r.get("recipe", {})),
            memo=r.get("memo", ""),
            is_favorite=r.get("is_favorite", False),
        ))

    for h in (req.ingredient_history or []):
        db.add(IngredientHistory(
            user_id=user.id,
            analyzed_at=parse_dt(h.get("analyzed_at")),
            ingredients=json.dumps(h.get("ingredients", [])),
        ))

    try:
        db.commit()
    except Exception:
        db.rollback()

    all_h = (db.query(IngredientHistory)
             .filter(IngredientHistory.user_id == user.id)
             .order_by(IngredientHistory.analyzed_at.desc()).all())
    for old in all_h[10:]:
        db.delete(old)
    db.commit()

    return {"ok": True}
