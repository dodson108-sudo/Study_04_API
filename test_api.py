import os
import requests
import base64
from dotenv import load_dotenv

load_dotenv()
API_KEY = os.getenv("OPENROUTER_API_KEY")
BASE_URL = "https://openrouter.ai/api/v1/chat/completions"
HEADERS = {
    "Authorization": f"Bearer {API_KEY}",
    "Content-Type": "application/json"
}

def test_text(prompt="간단히 한 문장으로 자기소개 해줘."):
    print("\n[텍스트 테스트] deepseek/deepseek-v3.2")
    res = requests.post(BASE_URL, headers=HEADERS, json={
        "model": "deepseek/deepseek-v3.2",
        "messages": [{"role": "user", "content": prompt}]
    })
    if res.status_code == 200:
        reply = res.json()["choices"][0]["message"]["content"]
        print(f"응답: {reply}")
    else:
        print(f"실패 ({res.status_code}): {res.text}")

def test_image(image_url="https://upload.wikimedia.org/wikipedia/commons/thumb/4/47/PNG_transparency_demonstration_1.png/280px-PNG_transparency_demonstration_1.png"):
    print("\n[이미지 테스트] google/gemma-3-27b-it:free")
    res = requests.post(BASE_URL, headers=HEADERS, json={
        "model": "google/gemma-3-27b-it:free",
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": "이 이미지에 무엇이 보이는지 한국어로 설명해줘."},
            {"type": "image_url", "image_url": {"url": image_url}}
        ]}]
    })
    if res.status_code == 200:
        reply = res.json()["choices"][0]["message"]["content"]
        print(f"응답: {reply}")
    else:
        print(f"실패 ({res.status_code}): {res.text}")

if __name__ == "__main__":
    test_text()
    test_image()
