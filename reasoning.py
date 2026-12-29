# reasoning.py — دمج الأخبار + الفني + الأساسي ثم شرح القرار
import json, requests
from config import OPENROUTER_API_KEY, OPENROUTER_MODEL

BASE = {"technical": 0.6, "news": 0.2, "fundamental": 0.2}

def fuse(scores, mtf_conflict=False, event=None, threshold=25):
    """scores: كل قيمة بين -100 و100، أو None إن غابت البيانات."""
    used = {k: v for k, v in scores.items() if v is not None}
    total_w = sum(BASE[k] for k in used)
    total = sum(BASE[k] * v for k, v in used.items()) / total_w if total_w else 0.0
    warnings = [f"لا توجد بيانات: {k}" for k in BASE if k not in used]
    if mtf_conflict:
        total *= 0.6
        warnings.append("تعارض بين الأطر الزمنية")
    if used and max(used.values()) >= 30 and min(used.values()) <= -30:
        total *= 0.6
        warnings.append("تعارض بين المصادر")
    decision = "buy" if total >= threshold else "sell" if total <= -threshold else "wait"
    if "technical" not in used:
        decision = "wait"
    if event:
        decision = "wait"
        warnings.append(f"حدث عالي التأثير قريب: {event['title']}")
    return {"decision": decision, "score": round(total, 1), "inputs": used, "warnings": warnings}

def explain(fusion):
    """شرح من LLM إن توفر المفتاح، وإلا شرح آلي. لا يغيّر القرار."""
    local = (f"القرار: {fusion['decision']} | النتيجة {fusion['score']:+.0f} | "
             + " | ".join(f"{k} {v:+.0f}" for k, v in fusion["inputs"].items())
             + "".join(f"\n- {w}" for w in fusion["warnings"]))
    if not OPENROUTER_API_KEY:
        return local
    try:
        prompt = ("اشرح بالعربية قرار تحليل الذهب التالي، ثم اذكر أقوى حجة ضده وما الذي يبطله. "
                  "لا تخترع أرقامًا ولا تغيّر القرار:\n" + json.dumps(fusion, ensure_ascii=False))
        r = requests.post("https://openrouter.ai/api/v1/chat/completions", timeout=30,
                          headers={"Authorization": f"Bearer {OPENROUTER_API_KEY}"},
                          json={"model": OPENROUTER_MODEL, "temperature": 0.2,
                                "messages": [{"role": "user", "content": prompt}]})
        return r.json()["choices"][0]["message"]["content"]
    except Exception:
        return local
