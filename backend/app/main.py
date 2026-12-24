"""ENERGY INFINITY PWA — Solar + Wind Intelligence FastAPI Application Entrypoint."""

from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config.settings import get_settings
from app.routes import bill, cad, ei_reports, engineering, ocr, report, solar, wind
from app.services.runtime_state import SlidingWindowRateLimiter, cad_store, document_store

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s - %(message)s",
)

settings = get_settings()
rate_limiter = SlidingWindowRateLimiter(max_requests_per_minute=settings.rate_limit_per_minute)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    document_store.cleanup_expired()
    cad_store.cleanup_expired()
    yield
    document_store.cleanup_expired()
    cad_store.cleanup_expired()


app = FastAPI(
    title="ENERGY INFINITY PWA API",
    version="2.0.0",
    description="Unified Solar + Wind Intelligence API: Electricity Bill OCR, 25-year ROI, CAD-to-3D reconstruction, panel placement, and 12 engineering deliverables.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Accept"],
)


@app.middleware("http")
async def security_and_rate_limit_middleware(request: Request, call_next):
    client_ip = request.client.host if request.client else "unknown"
    if request.url.path.startswith("/api/") and not rate_limiter.allow(client_ip):
        return JSONResponse(
            status_code=429,
            content={"detail": "Rate limit exceeded. Please wait a moment before retrying."},
        )

    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


@app.get("/api/health")
async def health_check():
    return {"status": "ok", "service": "energy-infinity-pwa-api"}


app.include_router(bill.router)
app.include_router(ocr.router)
app.include_router(solar.router)
app.include_router(wind.router)
app.include_router(report.router)
app.include_router(cad.router)
app.include_router(engineering.router)
app.include_router(ei_reports.router)
