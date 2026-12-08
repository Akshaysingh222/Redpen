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


def _call(model: str, key: str, text: str, timeout: float) -> dict:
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
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    return parse(payload["candidates"][0]["content"]["parts"][0]["text"])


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


OCR_PROMPT = """This image is a screenshot of a chat or an email about a project.
Transcribe every message exactly as written, in order, without fixing spelling or translating.
Return ONLY JSON: {"messages": [{"sender": "name shown, or 'them' / 'me' if no name", "text": "exact text"}]}
Leave out timestamps, read receipts and app buttons. Do not add anything that is not in the image."""


def read_image(b64: str, mime: str, timeout: float = 25.0) -> tuple[dict | None, str | None]:
    """Transcribe a chat screenshot with Gemini vision. Returns ({"senders", "messages"}, error)."""
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        return None, "Reading screenshots needs the AI, which is off on this server."
    body = {
        "contents": [{"role": "user", "parts": [
            {"inline_data": {"mime_type": mime, "data": b64}},
            {"text": OCR_PROMPT},
        ]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0},
    }
    errors = []
    for model in models():
        req = urllib.request.Request(
            API_URL.format(model=model), data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json", "x-goog-api-key": key}, method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            raw = payload["candidates"][0]["content"]["parts"][0]["text"].strip()
            if raw.startswith("```"):
                raw = raw.strip("`")
                raw = raw[raw.find("{"):]
            return to_chat(json.loads(raw).get("messages", [])), None
        except urllib.error.HTTPError as e:
            errors.append(f"{model}: error {e.code}")
        except Exception as e:
            errors.append(f"{model}: {type(e).__name__}")
    return None, "Couldn't read the screenshot (" + "; ".join(errors) + ")"


def to_chat(messages: list) -> dict:
    """Same shape as whatsapp.parse: {"senders": [...], "messages": {name: [text]}}."""
    out: dict[str, list[str]] = {}
    for m in messages:
        if not isinstance(m, dict):
            continue
        name = str(m.get("sender") or "them").strip()[:60] or "them"
        text = str(m.get("text") or "").strip()
        if text:
            out.setdefault(name, []).append(text)
    senders = sorted(({"name": n, "count": len(v), "chars": sum(map(len, v))} for n, v in out.items()), key=lambda s: -s["chars"])
    return {"senders": senders, "messages": out}
