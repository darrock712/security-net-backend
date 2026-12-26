"""Security Net backend.

- /api/extract turns a lease PDF into text
- /api/check compares lease text with Seattle and Washington rules, with no AI and no key
- /api/analyze passes a prompt to Gemini, so the API key never leaves the server
"""
import os

import httpx
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from .extract import MAX_BYTES, ExtractError, pdf_to_text
from .ratelimit import RateLimiter
from .rules import check_lease

load_dotenv()

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


def settings() -> dict:
    return {
        "api_key": os.getenv("GEMINI_API_KEY", "").strip(),
        "model": os.getenv("GEMINI_MODEL", "gemini-2.0-flash").strip(),
        "max_chars": int(os.getenv("MAX_PROMPT_CHARS", "40000")),
        "rate_limit": int(os.getenv("RATE_LIMIT_PER_MINUTE", "30")),
    }


app = FastAPI(title="Security Net API", version="0.2.0")

extra_origins = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=extra_origins,
    # Any unpacked or store-installed Chrome extension id (32 chars a-p).
    allow_origin_regex=r"^chrome-extension://[a-p]{32}$",
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


limiter = RateLimiter()


def rate_limit(request: Request) -> None:
    """Per client address. Behind a proxy, set FORWARDED_ALLOW_IPS so uvicorn passes on the real client."""
    client = request.client.host if request.client else "unknown"
    wait = limiter.check(client, settings()["rate_limit"])
    if wait:
        raise HTTPException(status_code=429, detail=f"Too many requests; try again in {wait}s", headers={"Retry-After": str(wait)})


class AnalyzeRequest(BaseModel):
    prompt: str = Field(min_length=1)


class AnalyzeResponse(BaseModel):
    text: str


class ExtractResponse(BaseModel):
    text: str
    pages: int


class CheckRequest(BaseModel):
    text: str = Field(min_length=1, max_length=400_000)


class LeaseTerm(BaseModel):
    id: str
    label: str
    value: str
    risk: str
    explanation: str
    citation: str
    market_note: str
    excerpt: str


class CheckResponse(BaseModel):
    terms: list[LeaseTerm]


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


@app.post("/api/extract", response_model=ExtractResponse, dependencies=[Depends(rate_limit)])
async def extract(request: Request) -> ExtractResponse:
    """The PDF is the raw request body. It is read in memory and never saved."""
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > MAX_BYTES:  # stop early rather than buffering a huge upload
            raise HTTPException(status_code=413, detail="PDF is larger than 10 MB")
    try:
        text, pages = await run_in_threadpool(pdf_to_text, bytes(data))
    except ExtractError as err:
        raise HTTPException(status_code=err.status, detail=err.message)
    return ExtractResponse(text=text, pages=pages)


@app.post("/api/check", response_model=CheckResponse, dependencies=[Depends(rate_limit)])
def check(req: CheckRequest) -> CheckResponse:
    return CheckResponse(terms=[LeaseTerm(**t) for t in check_lease(req.text)])


@app.post("/api/analyze", response_model=AnalyzeResponse, dependencies=[Depends(rate_limit)])
async def analyze(req: AnalyzeRequest) -> AnalyzeResponse:
    s = settings()
    if not s["api_key"]:
        raise HTTPException(status_code=503, detail="Server is missing GEMINI_API_KEY")
    if len(req.prompt) > s["max_chars"]:
        raise HTTPException(status_code=413, detail="Prompt too long")
    return AnalyzeResponse(text=await call_gemini(req.prompt, s["api_key"], s["model"]))
