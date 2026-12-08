"""Optional AI extractor using the Gemini API.

The AI only *proposes* items. Every proposal must carry a quote, and
engine.py drops any proposal whose quote is not found word for word in the
request. If no key is set, or the call fails, RedPen falls back to rules only.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
DEFAULT_MODEL = "gemini-flash-latest"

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
- "missing" lists important decisions the request does not mention at all (max 5).

Request:
<<<
{text}
>>>"""


def is_configured() -> bool:
    return bool(os.environ.get("GEMINI_API_KEY"))


def extract(text: str, timeout: float = 20.0) -> tuple[dict | None, str | None]:
    """Ask Gemini for proposals. Returns (data, error)."""
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        return None, "no key"
    model = os.environ.get("GEMINI_MODEL", DEFAULT_MODEL)
    body = {
        "contents": [{"role": "user", "parts": [{"text": PROMPT.replace("{text}", text)}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1},
    }
    req = urllib.request.Request(
        API_URL.format(model=model),
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-goog-api-key": key},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        raw = payload["candidates"][0]["content"]["parts"][0]["text"]
        return parse(raw), None
    except urllib.error.HTTPError as e:
        return None, f"AI service error {e.code}"
    except Exception as e:  # network, timeout, unexpected shape
        return None, f"AI unavailable ({type(e).__name__})"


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
