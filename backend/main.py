from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles

# Load .env from project root first, then backend/.env (allowing local override)
BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")
load_dotenv(BASE_DIR / "backend" / ".env", override=True)

from .analyzer import (
    AnalyzerError,
    build_prompt_from_text,
    build_prompt_from_url,
    generate_blueprint,
    generate_chat_reply,
    get_api_key,
    get_fallback_model_name,
    get_model_name,
)
from .schemas import (
    AnalyzeRequest,
    AnalyzeResponse,
    ChatRequest,
    ChatResponse,
    ExportZipRequest,
    SourceMeta,
)
from .scraper import ScrapeError, fetch_and_extract
from .zipper import build_blueprint_zip

app = FastAPI(
    title="Deconstruct API",
    description="Application Architecture Backtracker & Free-Stack Blueprint Generator (project: backtaking)",
    version="1.0.0",
)

# Configure CORS for local frontend development
raw_origins = os.getenv(
    "CORS_ORIGINS",
    "*",
)
allowed_origins = [origin.strip() for origin in raw_origins.split(",") if origin.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type"],
    expose_headers=["Content-Disposition"],
)


@app.get("/api/health")
async def health_check() -> dict:
    return {
        "status": "ok",
        "project": "backtaking",
        "gemini_configured": bool(get_api_key()),
        "model": get_model_name(),
        "fallback_model": get_fallback_model_name(),
    }


@app.post("/api/analyze", response_model=AnalyzeResponse)
async def analyze_application(payload: AnalyzeRequest) -> AnalyzeResponse:
    value = payload.value.strip()
    if not value:
        raise HTTPException(status_code=400, detail="Input value cannot be empty.")

    source_url = None
    page_title = None
    detected_clues: list[str] = []

    if payload.input_type == "url":
        try:
            page = await fetch_and_extract(value)
        except ScrapeError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        source_url = page.url
        page_title = page.title or None
        detected_clues = page.tech_clues
        prompt = build_prompt_from_url(page)
    else:
        if len(value) < 10:
            raise HTTPException(
                status_code=400,
                detail="Please provide a slightly more detailed app description (at least 10 characters).",
            )
        prompt = build_prompt_from_text(value)

    try:
        blueprint, model_name = await generate_blueprint(prompt)
    except AnalyzerError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    return AnalyzeResponse(
        **blueprint.model_dump(),
        source_meta=SourceMeta(
            input_type=payload.input_type,
            source_url=source_url,
            page_title=page_title,
            detected_clues=detected_clues,
            model=model_name,
        ),
    )


@app.post("/api/chat", response_model=ChatResponse)
async def chat(payload: ChatRequest) -> ChatResponse:
    """Real AI chat for the Levi AI Chat prototype, using server GEMINI_API_KEY."""
    message = payload.message.strip()
    if not message:
        raise HTTPException(status_code=400, detail="Message cannot be empty.")
    try:
        reply, model_name = await generate_chat_reply(message, payload.history)
    except AnalyzerError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return ChatResponse(reply=reply, model=model_name)


@app.post("/api/export-zip")
async def export_zip(payload: ExportZipRequest) -> StreamingResponse:
    if not payload.folder_structure.strip():
        raise HTTPException(status_code=400, detail="folder_structure cannot be empty.")

    zip_buffer, filename = build_blueprint_zip(
        app_name=payload.app_name,
        folder_structure=payload.folder_structure,
        readme_markdown=payload.readme_markdown,
    )

    return StreamingResponse(
        zip_buffer,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


# Convenience: if frontend directory exists, serve it cleanly on "/" when run directly
FRONTEND_DIR = BASE_DIR / "frontend"
if FRONTEND_DIR.is_dir():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
