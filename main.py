import os
import base64
import json
import requests
from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
from typing import List
from dotenv import load_dotenv

load_dotenv()

app = FastAPI()
app.mount("/static", StaticFiles(directory="static"), name="static")

OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"


class RecipeOptions(BaseModel):
    cuisine: str = "상관없음"
    cook_time: str = "상관없음"
    servings: str = "2인"

class RecipeRequest(BaseModel):
    ingredients: List[str]
    options: RecipeOptions = RecipeOptions()


def call_openrouter(payload: dict) -> requests.Response | None:
    """단일 OpenRouter 호출. 연결 오류면 None 반환."""
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
    }
    try:
        return requests.post(OPENROUTER_URL, headers=headers, json=payload, timeout=30)
    except requests.exceptions.RequestException:
        return None


@app.get("/")
def index():
    return FileResponse("static/index.html")


@app.get("/step2")
def step2():
    return FileResponse("static/step2.html")


# ── 이미지 재료 인식 ──────────────────────────────────────
# 웹 검색으로 확인된 무료 비전 모델 목록 (앞에서부터 순서대로 시도)
VISION_MODELS = [
    "qwen/qwen2.5-vl-72b-instruct:free",
    "qwen/qwen2.5-vl-32b-instruct:free",
    "qwen/qwen-2.5-vl-7b-instruct:free",       # 7B는 하이픈 주의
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
        res = call_openrouter(payload)
        if res is None:
            print(f"[analyze] {model} 연결 오류")
            continue
        if res.status_code == 200:
            succeeded_model = model
            print(f"[analyze] 성공: {model}")
            break
        print(f"[analyze] {model} 실패 ({res.status_code}): {res.text[:150]}")

    # 모든 모델 실패 → mock 반환
    if succeeded_model is None:
        print("[analyze] 모든 모델 실패 → mock 반환")
        return {"ingredients": MOCK_INGREDIENTS, "source": "mock"}

    raw = res.json()["choices"][0]["message"]["content"].strip()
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
        res = call_openrouter(payload)
        if res is None:
            continue
        if res.status_code == 200:
            succeeded_model = model
            print(f"[recipes] 성공: {model}")
            break
        print(f"[recipes] {model} 실패 ({res.status_code}): {res.text[:150]}")

    if succeeded_model is None:
        print("[recipes] 모든 모델 실패 → mock 반환")
        return {"recipes": MOCK_RECIPES, "source": "mock"}

    raw = res.json()["choices"][0]["message"]["content"].strip()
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
