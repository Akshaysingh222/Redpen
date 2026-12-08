"""Optional AI extractor using the Gemini API.

The AI only *proposes* items. Every proposal must carry a quote, and
engine.py drops any proposal whose quote is not found word for word in the
request. Models are tried in order; if all fail (or no key is set), RedPen
falls back to rules only.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
DEFAULT_MODELS = ["gemini-flash-latest", "gemini-flash-lite-latest"]

PROMPT = """You review a client's project request for a freelancer.
Return ONLY JSON in this shape:
{
  "items": [
    {"status": "confirmed" | "unclear",
     "label": "short name of the requirement",
     "quote": "words copied EXACTLY from the request",
     "question": "question to ask the client (only for unclear)"}
  ],
  "missing": [
    {"label": "decision the request does not settle",
     "question": "question to ask the client"}
  ]
}
Rules:
- "confirmed" = the client clearly stated it. "unclear" = vague, a range, conditional ("if possible") or open to different readings.
- Every item MUST include a quote of 2 to 12 words copied character for character from the request. If you cannot quote it, leave it out.
- Never add requirements, numbers or dates the client did not write.
- The request may mix English and Hindi (Hinglish). Quote it exactly as written.
- "missing" lists important decisions the request does not mention at all (max 5).

Request:
<<<
{text}
>>>"""


def models() -> list[str]:
    raw = os.environ.get("GEMINI_MODELS") or os.environ.get("GEMINI_MODEL") or ""
    names = [m.strip() for m in raw.split(",") if m.strip()]
    return names or DEFAULT_MODELS


def is_configured() -> bool:
    return bool(os.environ.get("GEMINI_API_KEY"))


def _post(model: str, key: str, body: dict, timeout: float) -> dict:
    req = urllib.request.Request(
        API_URL.format(model=model),
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-goog-api-key": key},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _call(model: str, key: str, text: str, timeout: float) -> dict:
    """Ask for low thinking: RedPen's task is simple and speed matters.
    If a model rejects that setting (HTTP 400), retry once without it."""
    config = {"responseMimeType": "application/json", "temperature": 0.1,
              "thinkingConfig": {"thinkingLevel": "low"}}
    body = {"contents": [{"role": "user", "parts": [{"text": PROMPT.replace("{text}", text)}]}],
            "generationConfig": config}
    try:
        payload = _post(model, key, body, timeout)
    except urllib.error.HTTPError as e:
        if e.code != 400:
            raise
        config.pop("thinkingConfig")
        payload = _post(model, key, body, timeout)
    parts = payload["candidates"][0]["content"]["parts"]
    raw = next(p["text"] for p in parts if "text" in p and not p.get("thought"))
    return parse(raw)


def extract(text: str, timeout: float = 15.0) -> tuple[dict | None, str | None]:
    """Ask Gemini for proposals, trying each model in turn. Returns (data, error)."""
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        return None, "no key"
    errors = []
    for model in models():
        try:
            data = _call(model, key, text, timeout)
            data["model"] = model
            return data, None
        except urllib.error.HTTPError as e:
            errors.append(f"{model}: error {e.code}")
        except Exception as e:  # network, timeout, bad JSON
            errors.append(f"{model}: {type(e).__name__}")
    return None, "AI unavailable (" + "; ".join(errors) + ")"


def parse(raw: str) -> dict:
    """Parse the model's JSON, tolerating code fences and missing keys."""
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.strip("`")
        raw = raw[raw.find("{"):]
    data = json.loads(raw)
    items = [i for i in data.get("items", []) if isinstance(i, dict)]
    missing = [m for m in data.get("missing", []) if isinstance(m, dict)]
    return {"items": items, "missing": missing}

