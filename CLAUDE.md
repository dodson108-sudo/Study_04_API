# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 프로젝트 개요

냉장고 사진에서 재료를 인식하고 레시피를 추천하는 웹 애플리케이션.
OpenRouter API를 통해 두 가지 AI 모델을 사용한다.

| 용도 | 모델 |
|------|------|
| 이미지 재료 인식 | `meta-llama/llama-3.2-11b-vision-instruct:free` |
| 레시피 텍스트 생성 | `deepseek/deepseek-v3.2` |

개발은 3단계로 나뉘며 각 단계의 요구사항은 `PRD_STEP1.md`, `PRD_STEP2.md`, `PRD_STEP3.md`에 정의되어 있다.

---

## 개발 단계 현황

| 단계 | 내용 | 상태 |
|------|------|------|
| Step 1 | 이미지 업로드 → Gemma로 재료 인식 | 구현 완료 |
| Step 2 | 재료 → DeepSeek으로 레시피 생성 | PRD 작성 완료, 미구현 |
| Step 3 | 사용자 프로필 + 레시피 저장 | PRD 작성 완료, 미구현 |

---

## 실행 방법

### 의존성 설치
```bash
pip install fastapi uvicorn python-multipart python-dotenv requests
```

### 서버 실행
```bash
python -m uvicorn main:app --reload --port 8000
```
브라우저에서 `http://localhost:8000` 접속

### API 테스트
```bash
# 재료 인식 API 직접 테스트
python -c "
import requests
with open('test_fridge.jpg', 'rb') as f:
    r = requests.post('http://localhost:8000/api/analyze',
                      files={'image': ('test_fridge.jpg', f, 'image/jpeg')})
print(r.json())
"

# mock 엔드포인트 (Gemma rate limit 시 UI 플로우 확인용)
curl http://localhost:8000/api/analyze/mock
```

---

## 아키텍처

```
static/index.html   ← 프론트엔드 (Vanilla JS)
    ↕ fetch /api/analyze (multipart/form-data)
main.py             ← FastAPI 백엔드
    ↕ POST https://openrouter.ai/api/v1/chat/completions
OpenRouter API      ← AI 모델 호출 (API 키는 서버에서만 처리)
```

### 파일 구조
```
Study_04/
├── main.py              # FastAPI 앱 — /api/analyze, /api/analyze/mock
├── config.py            # .env에서 API 키 로드 (키 누락 시 에러)
├── static/
│   └── index.html       # Step 1 UI (업로드, 미리보기, 재료 태그 편집)
├── .env                 # OPENROUTER_API_KEY (git 제외)
├── .env.example         # 키 없는 템플릿
├── .gitignore
├── PRD_STEP1.md
├── PRD_STEP2.md
└── PRD_STEP3.md
```

---

## 환경 변수

`.env` 파일에 아래 항목을 설정한다. `.env.example` 참고.

```
OPENROUTER_API_KEY=sk-or-v1-...
```

API 키는 절대 클라이언트(브라우저)에 노출하지 않는다. 모든 OpenRouter 호출은 `main.py`(서버)에서만 수행한다.

---

## 주요 API

### `POST /api/analyze`
냉장고 이미지를 받아 `google/gemma-3-27b-it:free`로 재료 목록을 반환한다.

- **Request**: `multipart/form-data` — `image` 필드 (JPG/PNG/WEBP, 최대 10MB)
- **Response 200**: `{ "ingredients": ["달걀", "당근", ...] }`
- **에러**: 파일 형식 불일치(400), 용량 초과(400), rate limit(429), 인식 실패(422)

### `GET /api/analyze/mock`
Gemma rate limit 상황에서 UI 플로우 확인용 mock 엔드포인트.

---

## 알려진 이슈

- `google/gemma-3-27b-it:free`는 Google AI Studio 무료 업스트림을 사용하며 rate limit이 자주 발생한다.
  - 해결: OpenRouter 설정(`https://openrouter.ai/settings/integrations`)에서 자체 Google AI Studio 키를 연결하면 rate limit을 개인 한도로 전환할 수 있다.
- `deepseek/deepseek-v3.2` 텍스트 모델은 정상 작동 확인됨.
