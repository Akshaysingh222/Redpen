"""RedPen web app (FastAPI). Vercel runs the `app` object in this file."""

import base64
import json
import binascii
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field

from redpen import docs, engine, evaluate, llm, whatsapp

app = FastAPI(title="RedPen", docs_url=None, redoc_url=None, openapi_url=None)

INDEX_HTML = (Path(__file__).parent / "static" / "index.html").read_text(encoding="utf-8")
TYPES = {"website", "app", "design", "video", "content", "approval", "general"}
AUDIO = {"audio/ogg", "audio/opus", "audio/mpeg", "audio/mp3", "audio/wav", "audio/x-wav", "audio/aac", "audio/mp4", "audio/x-m4a", "audio/flac", "audio/webm"}
IMAGE = {"image/jpeg", "image/png", "image/webp"}
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


class CustomField(BaseModel):
    label: str = Field(max_length=40)
    question: str = Field(default="", max_length=200)
    keywords: list[str] = Field(default_factory=list, max_length=10)


class CustomVague(BaseModel):
    word: str = Field(max_length=40)
    question: str = Field(default="", max_length=200)


class Custom(BaseModel):
    fields: list[CustomField] = Field(default_factory=list, max_length=15)
    vague: list[CustomVague] = Field(default_factory=list, max_length=30)
    ignore: list[str] = Field(default_factory=list, max_length=50)


class ReviewIn(BaseModel):
    text: str = Field(min_length=3, max_length=engine.MAX_CHARS)
    use_ai: bool = True
    custom: Custom | None = None
    project_type: str | None = Field(default=None, max_length=20)


class ReplyIn(BaseModel):
    text: str = Field(min_length=2, max_length=engine.MAX_CHARS)
    project_type: str = Field(default="general", max_length=20)
    custom: Custom | None = None


class ChatIn(BaseModel):
    text: str | None = Field(default=None, max_length=300_000)
    zip: str | None = Field(default=None, max_length=5_500_000)  # base64 of an iPhone .zip export


class MediaIn(BaseModel):
    data: str = Field(min_length=100, max_length=5_500_000)  # base64, about 4 MB of file
    mime: str = Field(max_length=40)


class ScoreIn(BaseModel):
    id: str = Field(max_length=10)
    use_ai: bool = True


def _custom(c: Custom | None) -> dict | None:
    return c.model_dump() if c else None


@app.exception_handler(RequestValidationError)
async def friendly_validation(_: Request, exc: RequestValidationError) -> JSONResponse:
    """Plain-language message instead of a raw validation dump."""
    errs = exc.errors()
    err = errs[0] if errs else {}
    field = ".".join(str(x) for x in err.get("loc", [])[1:]) or "input"
    if field == "text":
        msg = "The message must be between 3 and 6,000 characters."
    else:
        msg = f"Please check the {field}: {err.get('msg', 'invalid value')}."
    return JSONResponse(status_code=422, content={"detail": msg})


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return INDEX_HTML


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "ai": llm.is_configured(), "models": llm.models() if llm.is_configured() else []}


@app.post("/api/review")
def review(body: ReviewIn) -> dict:
    """Mark up one pasted request."""
    if not body.text.strip():
        raise HTTPException(422, "Paste the client's message first.")
    force = body.project_type if body.project_type in TYPES else None
    return engine.analyse(body.text, use_ai=body.use_ai, custom=_custom(body.custom), force_type=force)


@app.post("/api/reply")
def reply(body: ReplyIn) -> dict:
    """Read the client's answer and report which open decisions it settles."""
    return engine.analyse_reply(body.text, body.project_type, custom=_custom(body.custom))


@app.post("/api/whatsapp")
def whatsapp_chat(body: ChatIn) -> dict:
    """Split an exported WhatsApp chat (.txt, or an iPhone .zip) into each person's messages."""
    if body.zip:
        try:
            text = whatsapp.from_zip(base64.b64decode(body.zip, validate=True))
        except ValueError as e:
            raise HTTPException(422, str(e) if "chat" in str(e) else "That isn't a readable .zip file.")
        except Exception:
            raise HTTPException(422, "That isn't a readable WhatsApp .zip export.")
    elif body.text:
        text = body.text
    else:
        raise HTTPException(422, "Choose an exported WhatsApp chat first.")
    chat = whatsapp.parse(text)
    if not chat["senders"]:
        raise HTTPException(422, "No WhatsApp messages found in that file. In WhatsApp, open the chat, then Export chat → Without media.")
    return chat


@app.post("/api/transcribe")
def transcribe(body: MediaIn) -> dict:
    """Turn a screenshot or a voice note into text with Gemini. The user checks it before review."""
    mime = body.mime.split(";")[0].strip().lower()
    if mime == "audio/opus":
        mime = "audio/ogg"  # WhatsApp voice notes are Opus in an Ogg container
    if mime == DOCX:   # Word briefs are read in code, no AI needed
        try:
            text = docs.docx_text(base64.b64decode(body.data, validate=True))
        except (binascii.Error, ValueError) as e:
            raise HTTPException(422, str(e) if "docx" in str(e).lower() or "text" in str(e) or "big" in str(e) else "That file couldn't be read.")
        return llm.to_chat([{"sender": "Document", "text": text}])
    if mime not in AUDIO | IMAGE | {"application/pdf"}:
        raise HTTPException(415, "Use a screenshot (JPG, PNG), a voice note (OPUS, OGG, MP3, M4A, WAV), or a PDF or Word brief.")
    try:
        base64.b64decode(body.data[:1000] + "=" * (-len(body.data[:1000]) % 4), validate=True)
    except binascii.Error:
        raise HTTPException(422, "That file couldn't be read.")
    chat, error = llm.transcribe(body.data, mime)
    if chat is None:
        raise HTTPException(503, error)
    return chat


@app.get("/api/results")
def results() -> dict:
    """Live accuracy numbers on the hand-labelled test set (rules only)."""
    measured = json.loads((Path(__file__).parent / "redpen" / "ai_measured.json").read_text(encoding="utf-8"))
    return {**evaluate.results(), "replies": evaluate.reply_results(), "privacy": evaluate.privacy_results(), "ai_measured": measured}


@app.post("/api/score")
def score(body: ScoreIn) -> dict:
    """Score one test case with the AI on, so the Results page can compare AI on vs off."""
    try:
        return evaluate.score_one(body.id, use_ai=body.use_ai)
    except KeyError:
        raise HTTPException(404, "No test case with that id.")
