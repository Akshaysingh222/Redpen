"""RedPen web app (FastAPI). Vercel runs the `app` object in this file."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from redpen import engine, llm

app = FastAPI(title="RedPen", docs_url=None, redoc_url=None, openapi_url=None)

INDEX_HTML = (Path(__file__).parent / "static" / "index.html").read_text(encoding="utf-8")


class ReviewIn(BaseModel):
    text: str = Field(min_length=3, max_length=engine.MAX_CHARS)
    use_ai: bool = True


class ReplyIn(BaseModel):
    text: str = Field(min_length=2, max_length=engine.MAX_CHARS)
    project_type: str = Field(default="general", max_length=20)


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return INDEX_HTML


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "ai": llm.is_configured()}


@app.post("/api/review")
def review(body: ReviewIn) -> dict:
    """Mark up one pasted request."""
    return engine.analyse(body.text, use_ai=body.use_ai)


@app.post("/api/reply")
def reply(body: ReplyIn) -> dict:
    """Read the client's answer and report which open decisions it settles."""
    return engine.analyse_reply(body.text, body.project_type)
