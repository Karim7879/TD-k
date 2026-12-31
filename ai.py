# ai.py — يوجّه طلبات الذكاء الاصطناعي إلى Gemini المجاني، وعند فشله إلى OpenRouter
import requests
from config import _get

GEMINI_API_KEY = _get("GEMINI_API_KEY", "")
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
GEMINI_MODELS = ["gemini-flash-lite-latest", "gemini-3.5-flash-lite"]

class http:
    get = staticmethod(requests.get)

    @staticmethod
    def post(url, **kwargs):
        if GEMINI_API_KEY and "openrouter.ai" in url:
            for model in GEMINI_MODELS:
                try:
                    r = requests.post(GEMINI_URL, timeout=60,
                                      headers={"Authorization": f"Bearer {GEMINI_API_KEY}"},
                                      json={"model": model,
                                            "messages": kwargs["json"]["messages"]})
                    if r.status_code == 200:
                        print(f"Gemini [{model}]: OK")
                        return r
                    print(f"Gemini [{model}]: HTTP {r.status_code} {r.text[:200]}")
                except requests.RequestException as e:
                    print(f"Gemini [{model}]:", type(e).__name__)
        return requests.post(url, **kwargs)
