# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 프로젝트 개요

냉장고 사진에서 재료를 인식하고 레시피를 추천하는 웹 애플리케이션.
Google 로그인으로 레시피를 저장·관리할 수 있다.

### AI 모델

| 용도 | 모델 |
|------|------|
| 이미지 재료 인식 | `qwen/qwen2.5-vl-72b-instruct:free` (폴백 8개 모델) |
| 레시피 텍스트 생성 | `deepseek/deepseek-v3.2` (폴백 2개 모델) |

---

## 개발 단계 현황

| 단계 | 내용 | 상태 |
|------|------|------|
| Step 1 | 이미지 업로드 → AI 재료 인식 | ✅ 구현 완료 |
| Step 2 | 재료 → DeepSeek 레시피 생성 | ✅ 구현 완료 |
| Step 3 | 사용자 프로필 + 레시피 저장 | ✅ 구현 완료 |
| 인증 | Google OAuth 2.0 + JWT + SQLite | ✅ 구현 완료 |

---

## 실행 방법

### 의존성 설치
```bash
pip install fastapi uvicorn python-multipart python-dotenv httpx sqlalchemy python-jose
```

### 서버 실행
```bash
python -m uvicorn main:app --reload --port 8000
```
브라우저에서 `http://localhost:8000` 접속

### API 테스트
```bash
# 재료 인식 mock (로그인 불필요)
curl http://localhost:8000/api/analyze/mock

# 레시피 생성 mock (로그인 불필요)
curl http://localhost:8000/api/recipes/mock

# 현재 로그인 유저 확인
curl -H "Authorization: Bearer <JWT>" http://localhost:8000/auth/me
```

---

## 환경 변수 (.env)

프로젝트 루트의 `.env` 파일에 아래 항목을 설정한다. `.env.example` 참고.

```
# OpenRouter API 키
OPENROUTER_API_KEY=sk-or-v1-...

# Google OAuth
GOOGLE_CLIENT_ID=your-client-id.apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=GOCSPX-your-secret
GOOGLE_REDIRECT_URI=http://localhost:8000/auth/google/callback

# JWT 서명 키 (아무 랜덤 문자열)
JWT_SECRET=my-random-secret-key
```

**주의**: API 키는 절대 클라이언트(브라우저)에 노출하지 않는다. 모든 외부 API 호출은 `main.py`(서버)에서만 수행한다.

---

## Google OAuth 설정 방법

### 1. Google Cloud Console 접속
- [https://console.cloud.google.com](https://console.cloud.google.com) 접속 후 프로젝트 생성

### 2. OAuth 동의 화면 설정
- **APIs & Services → OAuth consent screen**
- User Type: **External** 선택
- 앱 이름 · 이메일 입력 후 저장

### 3. OAuth 클라이언트 ID 생성
- **APIs & Services → 사용자 인증 정보 → + 사용자 인증 정보 만들기 → OAuth 클라이언트 ID**
- 애플리케이션 유형: **웹 애플리케이션**
- **승인된 리디렉션 URI** 추가:
  ```
  http://localhost:8000/auth/google/callback
  ```

### 4. 키 복사 → .env에 입력
- 클라이언트 ID → `GOOGLE_CLIENT_ID`
- 클라이언트 보안 비밀번호 (`GOCSPX-...`) → `GOOGLE_CLIENT_SECRET`

> 테스트 시 "앱이 확인되지 않았습니다" 경고 → **고급 → 안전하지 않은 페이지로 이동**

---

## 아키텍처

```
브라우저 (Vanilla JS)
    ↕ fetch /api/analyze, /api/recipes   → main.py (FastAPI)
    ↕ fetch /auth/google, /auth/me       → auth.py (Google OAuth + JWT)
    ↕ fetch /api/user/*                  → main.py → SQLite (fridge_app.db)
                                                  ↕
                                         OpenRouter API (AI 모델)
```

### 인증 플로우
```
/auth/google → Google 로그인 → /auth/google/callback
    → DB에 유저 upsert → JWT 발급 → /?token=JWT
    → 브라우저 localStorage 저장 → 이후 API 호출 시 Bearer 헤더 전송
```

---

## 파일 구조

```
Study_04_API/
├── main.py              # FastAPI 앱 — 모든 API 엔드포인트
├── auth.py              # Google OAuth 2.0 + JWT 발급/검증
├── database.py          # SQLAlchemy SQLite 엔진 & 세션
├── models.py            # DB 모델: User, SavedRecipe, IngredientHistory
├── static/
│   ├── index.html       # Step 1 — 이미지 업로드 & 재료 인식
│   ├── step2.html       # Step 2 — 레시피 추천 & 저장
│   ├── step3.html       # Step 3 — 프로필 & 저장 레시피 관리
│   └── auth.js          # 공통 인증 헬퍼 (getToken, authFetch, getMe)
├── fridge_app.db        # SQLite DB (서버 첫 실행 시 자동 생성)
├── .env                 # 환경 변수 (git 제외)
├── .env.example         # 환경 변수 템플릿
├── PRD_STEP1.md         # Step 1 요구사항
├── PRD_STEP2.md         # Step 2 요구사항
└── PRD_STEP3.md         # Step 3 요구사항
```

---

## 주요 API

### 공개 (인증 불필요)

| 메서드 | 경로 | 설명 |
|--------|------|------|
| `POST` | `/api/analyze` | 이미지 → 재료 목록 반환 |
| `GET`  | `/api/analyze/mock` | 재료 인식 mock |
| `POST` | `/api/recipes` | 재료 → 레시피 3개 생성 |
| `GET`  | `/api/recipes/mock` | 레시피 mock |
| `GET`  | `/auth/google` | Google 로그인 시작 |
| `GET`  | `/auth/google/callback` | OAuth 콜백 처리 |
| `GET`  | `/auth/me` | 현재 유저 정보 |

### 유저 (JWT 필요)

| 메서드 | 경로 | 설명 |
|--------|------|------|
| `GET/PUT` | `/api/user/profile` | 프로필 조회·수정 |
| `GET/POST` | `/api/user/recipes` | 레시피 목록·저장 |
| `PATCH/DELETE` | `/api/user/recipes/{id}` | 메모·즐겨찾기·삭제 |
| `GET/POST/DELETE` | `/api/user/history` | 재료 히스토리 |
| `POST` | `/api/user/migrate` | localStorage → DB 이전 |

---

## DB 스키마

```
users               saved_recipes           ingredient_history
─────────────────   ─────────────────────   ──────────────────
id (PK)             id (PK, UUID)           id (PK)
google_id           user_id (FK)            user_id (FK)
email               saved_at                analyzed_at
nickname            source_ingredients      ingredients (JSON)
avatar_url          options (JSON)
preferences (JSON)  recipe (JSON)
created_at          memo
                    is_favorite
```

---

## 멀티에이전트 워크플로우 (2026-04-04)

코드 품질·성능·UX를 세 개의 전문 에이전트가 순차적으로 개선하는 파이프라인을 적용했다.

```
code-quality-reviewer → performance-optimizer → ux-design-reviewer
       (리뷰)                  (수정)                 (UX 개선)
```

### 생성된 커스텀 에이전트

| 에이전트 | 역할 |
|----------|------|
| `code-quality-reviewer` | 버그·보안·코딩 표준 전반 리뷰 |
| `performance-optimizer` | 성능 병목 진단 및 코드 수정 |
| `ux-design-reviewer` | UI/UX 개선 및 반응형 디자인 |

### 이날 개선 내용 요약

| 영역 | 내용 |
|------|------|
| 보안 | `innerHTML` XSS 취약점 → DOM API로 전면 교체 |
| 보안 | OAuth state CSRF 방어 파라미터 추가 |
| 보안 | `JWT_SECRET` 미설정 시 서버 시작 거부 |
| 보안 | Google `access_token` null 체크 추가 |
| 성능 | `requests`(동기) → `httpx`(async)로 교체, 이벤트 루프 블로킹 해소 |
| 안정성 | DB 세션 예외 시 명시적 rollback 추가 |
| 안정성 | AI 응답 `choices` 인덱스 에러 방어 코드 추가 |
| UX | 버튼 로딩 상태 표시 ("분석 중...", "레시피를 만들고 있어요...") |
| UX | 사용자 친화적 한국어 에러 메시지 |
| UX | 모바일 반응형 개선 (`@media max-width: 400px`) |

---

## 알려진 이슈

- 무료 비전 모델은 rate limit이 발생할 수 있다. 모든 모델 실패 시 mock 재료로 자동 fallback.
- `deepseek/deepseek-v3.2` 레시피 모델은 정상 작동 확인됨.
- Google OAuth는 로컬(`http://localhost`) 환경 기준. 배포 시 `GOOGLE_REDIRECT_URI`와 Cloud Console의 리디렉션 URI를 함께 변경해야 한다.
