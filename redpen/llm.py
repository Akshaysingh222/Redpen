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
  "project_type": {"key": "website | app | design | video | content | approval | general",
                   "quote": "2 to 8 words copied EXACTLY from the request that show the type"},
  "items": [
    {"status": "confirmed" | "unclear",
     "label": "short name of the requirement",
     "field": "one of: deadline, budget, pages, platform, audience, tone, length, format_size, video_count, video_length, content_owner, revisions, domain_hosting, admin_panel, seo, options_count, brand_assets, integrations, approved_scope, changes, next_step, style, conflict, or empty",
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
- Mark as "unclear" with field "style" EVERY word or phrase about the look, feel, mood or quality that two people could picture differently (adjectives such as stylish, classy, vibrant, bold), and every comparison to another brand, product, person or work ("like X", "similar to X", "X but better"). One item per word or comparison; quote only those words.
- If two parts of the request pull against each other (a big scope with a tight deadline or a small budget, high expectations with a low budget, starting before the material arrives, extra work within the same agreed budget), add ONE item with status "unclear", field "conflict", a quote of the part that causes the clash, and a question that asks which matters more.
- Every item MUST include a quote of 2 to 12 words copied character for character from the request. If you cannot quote it, leave it out.
- Never add requirements, numbers or dates the client did not write.
- The request may mix English and Hindi (Hinglish). Quote it exactly as written.
- "missing" lists important decisions the request does not mention at all (max 5).
- project_type: website (incl. online stores, fixes to a site), app (mobile or web software), design (logos, posters, menus, cards, banners), video (editing, reels, films), content (writing, captions, posts), approval (feedback or sign-off on work already delivered), general (anything else).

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


def request_body(text: str) -> dict:
    """Exactly what is sent to Gemini for a review (used by the privacy leak test too)."""
    config = {"responseMimeType": "application/json", "temperature": 0.1,
              "thinkingConfig": {"thinkingLevel": "low"}}
    return {"contents": [{"role": "user", "parts": [{"text": PROMPT.replace("{text}", text)}]}],
            "generationConfig": config}


def _call(model: str, key: str, text: str, timeout: float) -> dict:
    """Ask for low thinking: RedPen's task is simple and speed matters.
    If a model rejects that setting (HTTP 400), retry once without it."""
    body = request_body(text)
    config = body["generationConfig"]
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
    pt = data.get("project_type")
    return {"items": items, "missing": missing, "project_type": pt if isinstance(pt, dict) else None}



IMAGE_PROMPT = """This image is a screenshot of a chat or an email about a project.
Transcribe every message exactly as written, in order, without fixing spelling or translating.
Return ONLY JSON: {"messages": [{"sender": "name shown, or 'them' / 'me' if no name", "text": "exact text"}]}
Leave out timestamps, read receipts and app buttons. Do not add anything that is not in the image."""

AUDIO_PROMPT = """This is a voice note from a client about a project.
Transcribe exactly what is said, in the words used. If the speaker mixes Hindi and English, write the Hindi words in Latin letters as spoken (Hinglish).
Do not summarise, translate, correct or add anything. Mark words you cannot hear as [unclear].
Return ONLY JSON: {"messages": [{"sender": "Voice note", "text": "the transcript"}]}"""


DOC_PROMPT = """This PDF is a project brief or a message from a client.
Copy its text exactly as written, in reading order, without fixing, summarising or translating. Leave out page numbers and repeated headers.
Return ONLY JSON: {"messages": [{"sender": "Document", "text": "the full text"}]}"""


def transcribe(b64: str, mime: str, timeout: float = 45.0) -> tuple[dict | None, str | None]:
    """Turn a screenshot or a voice note into chat-shaped text with Gemini.
    Returns ({"senders", "messages"}, error). The user checks the text before review."""
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        return None, "Reading screenshots and voice notes needs the AI, which is off on this server."
    prompt = AUDIO_PROMPT if mime.startswith("audio/") else DOC_PROMPT if mime == "application/pdf" else IMAGE_PROMPT
    config = {"responseMimeType": "application/json", "temperature": 0, "thinkingConfig": {"thinkingLevel": "low"}}
    body = {"contents": [{"role": "user", "parts": [{"inline_data": {"mime_type": mime, "data": b64}}, {"text": prompt}]}],
            "generationConfig": config}
    errors = []
    for model in models():
        try:
            try:
                payload = _post(model, key, body, timeout)
            except urllib.error.HTTPError as e:
                if e.code != 400 or "thinkingConfig" not in config:
                    raise
                config.pop("thinkingConfig")
                payload = _post(model, key, body, timeout)
            parts = payload["candidates"][0]["content"]["parts"]
            raw = next(p["text"] for p in parts if "text" in p and not p.get("thought")).strip()
            if raw.startswith("```"):
                raw = raw.strip("`")
                raw = raw[raw.find("{"):]
            chat = to_chat(json.loads(raw).get("messages", []))
            if not chat["senders"]:
                return None, "No text found. Try a clearer screenshot or voice note."
            return chat, None
        except urllib.error.HTTPError as e:
            errors.append(f"{model}: error {e.code}")
        except Exception as e:
            errors.append(f"{model}: {type(e).__name__}")
    return None, "Couldn't read that file (" + "; ".join(errors) + "). Try again, or paste the text."


def to_chat(messages: list) -> dict:
    """Same shape as whatsapp.parse: {"senders": [...], "messages": {name: [text]}}."""
    out: dict[str, list[str]] = {}
    for m in messages:
        if not isinstance(m, dict):
            continue
        name = str(m.get("sender") or "them").strip()[:60] or "them"
        text = str(m.get("text") or "").strip()
        if text:
            out.setdefault(name, []).append(text[:6000])
    senders = sorted(({"name": n, "count": len(v), "chars": sum(map(len, v))} for n, v in out.items()), key=lambda s: -s["chars"])
    return {"senders": senders, "messages": out}
