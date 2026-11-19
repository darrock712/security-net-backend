"""Security Net backend: a small proxy that keeps the Gemini API key on the server.

The Chrome extension sends a prompt here instead of calling Gemini with a key
stored in the browser.
"""
import os

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

load_dotenv()

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


def settings() -> dict:
    return {
        "api_key": os.getenv("GEMINI_API_KEY", "").strip(),
        "model": os.getenv("GEMINI_MODEL", "gemini-2.0-flash").strip(),
        "max_chars": int(os.getenv("MAX_PROMPT_CHARS", "40000")),
    }


app = FastAPI(title="Security Net API", version="0.1.0")

extra_origins = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=extra_origins,
    # Any unpacked or store-installed Chrome extension id (32 chars a-p).
    allow_origin_regex=r"^chrome-extension://[a-p]{32}$",
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


class AnalyzeRequest(BaseModel):
    prompt: str = Field(min_length=1)


class AnalyzeResponse(BaseModel):
    text: str


@app.get("/health")
def health() -> dict:
    s = settings()
    return {"status": "ok", "model": s["model"], "gemini_configured": bool(s["api_key"])}


async def call_gemini(prompt: str, api_key: str, model: str) -> str:
    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.post(
            GEMINI_URL.format(model=model),
            headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
            json={"contents": [{"parts": [{"text": prompt}]}]},
        )
    if resp.status_code != 200:
        try:
            msg = resp.json().get("error", {}).get("message", "Gemini API error")
        except ValueError:
            msg = "Gemini API error"
        raise HTTPException(status_code=502, detail=msg)
    data = resp.json()
    try:
        return data["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError, TypeError):
        raise HTTPException(status_code=502, detail="Gemini returned no text (possibly blocked)")


@app.post("/api/analyze", response_model=AnalyzeResponse)
async def analyze(req: AnalyzeRequest) -> AnalyzeResponse:
    s = settings()
    if not s["api_key"]:
        raise HTTPException(status_code=503, detail="Server is missing GEMINI_API_KEY")
    if len(req.prompt) > s["max_chars"]:
        raise HTTPException(status_code=413, detail="Prompt too long")
    return AnalyzeResponse(text=await call_gemini(req.prompt, s["api_key"], s["model"]))
