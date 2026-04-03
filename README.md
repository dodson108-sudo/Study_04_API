# 🧊 냉장고 레시피 앱

냉장고 사진을 업로드하면 AI가 재료를 인식하고 맞춤 레시피를 추천해주는 웹 애플리케이션.
Google 로그인으로 레시피를 저장하고 관리할 수 있습니다.

---

## 주요 기능

| 단계 | 기능 |
|------|------|
| Step 1 | 냉장고 사진 업로드 → AI 재료 인식 |
| Step 2 | 재료 기반 레시피 3개 추천 + 저장 |
| Step 3 | 프로필 · 저장 레시피 관리 · 재료 히스토리 |
| 인증 | Google OAuth 2.0 소셜 로그인 · JWT · SQLite DB |

---

## 기술 스택

- **백엔드**: Python, FastAPI, SQLAlchemy (SQLite)
- **인증**: Google OAuth 2.0, JWT (`python-jose`)
- **AI**: OpenRouter API (Qwen Vision, DeepSeek)
- **프론트엔드**: HTML / CSS / Vanilla JS

---

## 빠른 시작

### 1. 의존성 설치

```bash
pip install fastapi uvicorn python-multipart python-dotenv requests sqlalchemy python-jose
```

### 2. 환경 변수 설정

`.env` 파일을 프로젝트 루트에 생성합니다 (아래 **환경 변수 설정** 섹션 참고).

### 3. 서버 실행

```bash
python -m uvicorn main:app --reload --port 8000
```

브라우저에서 `http://localhost:8000` 접속

---

## 환경 변수 설정 (.env)

프로젝트 루트에 `.env` 파일을 생성하고 아래 내용을 입력합니다.

```env
# OpenRouter API 키 (https://openrouter.ai)
OPENROUTER_API_KEY=sk-or-v1-...

# Google OAuth
GOOGLE_CLIENT_ID=your-client-id.apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=GOCSPX-your-secret
GOOGLE_REDIRECT_URI=http://localhost:8000/auth/google/callback

# JWT 서명 키 (아무 랜덤 문자열)
JWT_SECRET=my-random-secret-key
```

---

## Google OAuth 설정 방법

### 1단계 — Google Cloud Console 접속

1. [https://console.cloud.google.com](https://console.cloud.google.com) 접속
2. Google 계정으로 로그인

### 2단계 — 프로젝트 생성

1. 상단 **프로젝트 선택** → **새 프로젝트**
2. 프로젝트 이름 입력 (예: `fridge-recipe-app`) → **만들기**

### 3단계 — OAuth 동의 화면 설정

1. 왼쪽 메뉴 → **APIs & Services** → **OAuth consent screen**
2. User Type: **External** → **만들기**
3. 앱 이름, 지원 이메일, 개발자 연락처 이메일 입력
4. **저장 후 계속** 3번 클릭 → **대시보드로 돌아가기**

### 4단계 — OAuth 클라이언트 ID 생성

1. **APIs & Services** → **사용자 인증 정보** → **+ 사용자 인증 정보 만들기** → **OAuth 클라이언트 ID**
2. 애플리케이션 유형: **웹 애플리케이션**
3. **승인된 리디렉션 URI** → **+ URI 추가**:
   ```
   http://localhost:8000/auth/google/callback
   ```
4. **만들기** 클릭

### 5단계 — 키 복사

생성 후 표시되는 값을 `.env`에 붙여넣습니다.

```
클라이언트 ID     → GOOGLE_CLIENT_ID
클라이언트 보안 비밀번호 → GOOGLE_CLIENT_SECRET (GOCSPX-... 형식)
```

> **참고**: 테스트 시 "앱이 확인되지 않았습니다" 경고가 뜨면 **고급 → 안전하지 않은 페이지로 이동**을 클릭하세요.

---

## 파일 구조

```
Study_04_API/
├── main.py              # FastAPI 앱 — 모든 API 엔드포인트
├── auth.py              # Google OAuth 2.0 + JWT 인증
├── database.py          # SQLAlchemy SQLite 설정
├── models.py            # DB 모델 (User, SavedRecipe, IngredientHistory)
├── static/
│   ├── index.html       # Step 1 — 이미지 업로드 & 재료 인식
│   ├── step2.html       # Step 2 — 레시피 추천
│   ├── step3.html       # Step 3 — 프로필 & 저장 레시피 관리
│   └── auth.js          # 공통 인증 헬퍼 (JWT 저장/전송)
├── fridge_app.db        # SQLite DB (자동 생성)
├── .env                 # 환경 변수 (git 제외)
├── .env.example         # 환경 변수 템플릿
└── PRD_STEP1~3.md       # 기능 요구사항 문서
```

---

## API 엔드포인트

### 공개 API

| 메서드 | 경로 | 설명 |
|--------|------|------|
| `POST` | `/api/analyze` | 이미지 업로드 → 재료 인식 |
| `GET`  | `/api/analyze/mock` | 재료 인식 mock |
| `POST` | `/api/recipes` | 재료 → 레시피 3개 생성 |
| `GET`  | `/api/recipes/mock` | 레시피 mock |

### 인증 API

| 메서드 | 경로 | 설명 |
|--------|------|------|
| `GET`  | `/auth/google` | Google 로그인 시작 |
| `GET`  | `/auth/google/callback` | Google OAuth 콜백 |
| `GET`  | `/auth/me` | 현재 로그인 유저 정보 |

### 유저 API (로그인 필요)

| 메서드 | 경로 | 설명 |
|--------|------|------|
| `GET`  | `/api/user/profile` | 프로필 조회 |
| `PUT`  | `/api/user/profile` | 프로필 수정 (닉네임·선호도) |
| `GET`  | `/api/user/recipes` | 저장된 레시피 목록 |
| `POST` | `/api/user/recipes` | 레시피 저장 |
| `PATCH`| `/api/user/recipes/{id}` | 메모·즐겨찾기 수정 |
| `DELETE`| `/api/user/recipes/{id}` | 레시피 삭제 |
| `GET`  | `/api/user/history` | 재료 히스토리 |
| `POST` | `/api/user/history` | 재료 히스토리 추가 |
| `DELETE`| `/api/user/history` | 히스토리 전체 삭제 |
| `POST` | `/api/user/migrate` | localStorage → 서버 DB 데이터 이전 |

---

## 로그인 플로우

```
브라우저 → /auth/google
    → Google 로그인 페이지
    → /auth/google/callback?code=...
    → JWT 발급
    → /?token=JWT (메인 페이지)
    → localStorage에 토큰 저장
    → (기존 로컬 데이터 있으면) 이전 모달 표시
```

---

## 알려진 이슈

- `qwen/qwen2.5-vl-72b-instruct:free` 등 무료 비전 모델은 rate limit이 발생할 수 있음. 모든 모델 실패 시 mock 재료로 fallback.
- `deepseek/deepseek-v3.2` 레시피 모델은 정상 작동 확인됨.
- Google OAuth는 로컬 개발 환경(`http://localhost`)에서만 테스트됨. 배포 시 Redirect URI 변경 필요.
