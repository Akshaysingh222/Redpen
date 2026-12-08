"""RedPen web app (FastAPI). Vercel runs the `app` object in this file."""

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from redpen import engine, evaluate, llm, whatsapp

app = FastAPI(title="RedPen", docs_url=None, redoc_url=None, openapi_url=None)

INDEX_HTML = (Path(__file__).parent / "static" / "index.html").read_text(encoding="utf-8")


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


class ReviewIn(BaseModel):
    text: str = Field(min_length=3, max_length=engine.MAX_CHARS)
    use_ai: bool = True
    custom: Custom | None = None


class ReplyIn(BaseModel):
    text: str = Field(min_length=2, max_length=engine.MAX_CHARS)
    project_type: str = Field(default="general", max_length=20)
    custom: Custom | None = None


class ChatIn(BaseModel):
    text: str = Field(min_length=10, max_length=300_000)


class ImageIn(BaseModel):
    data: str = Field(min_length=100, max_length=6_000_000)  # base64
    mime: str = Field(pattern=r"^image/(jpeg|png|webp)$")


def _custom(c: Custom | None) -> dict | None:
    return c.model_dump() if c else None


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return INDEX_HTML


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "ai": llm.is_configured(), "models": llm.models() if llm.is_configured() else []}


@app.post("/api/review")
def review(body: ReviewIn) -> dict:
    """Mark up one pasted request."""
    return engine.analyse(body.text, use_ai=body.use_ai, custom=_custom(body.custom))


@app.post("/api/reply")
def reply(body: ReplyIn) -> dict:
    """Read the client's answer and report which open decisions it settles."""
    return engine.analyse_reply(body.text, body.project_type, custom=_custom(body.custom))


@app.post("/api/whatsapp")
def whatsapp_chat(body: ChatIn) -> dict:
    """Split an exported WhatsApp chat into each person's messages."""
    return whatsapp.parse(body.text)


@app.post("/api/screenshot")
def screenshot(body: ImageIn) -> dict:
    """Transcribe a chat screenshot (AI vision). The user checks the text before review."""
    chat, error = llm.read_image(body.data, body.mime)
    if chat is None:
        raise HTTPException(status_code=503, detail=error)
    return chat


@app.get("/api/results")
def results() -> dict:
    """Live accuracy numbers on the hand-labelled test set."""
    return evaluate.results()
