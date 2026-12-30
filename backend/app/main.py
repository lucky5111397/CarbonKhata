"""CarbonKhata FastAPI application entrypoint.

No automatic migrations, database seeding, database drops, or live AI diagnostics
run at startup. All database setup and seed actions are explicit manual steps.
"""

from __future__ import annotations

import logging
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import get_settings
from .routers import (
    audit,
    auth,
    chat,
    documents,
    evidence,
    factors,
    financing,
    ledger,
    orgs,
    planning,
    recommend,
    reports,
    simulate,
    targets,
)

logger = logging.getLogger(__name__)

settings = get_settings()

app = FastAPI(
    title="CarbonKhata API",
    description="Evidence-linked carbon accounting and financial decision-support API for MSME suppliers",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=not settings.allow_all_cors_origins,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-CSRF-Token", "Accept", "Authorization", "Cache-Control"],
)


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next) -> Response:
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store, private"
    return response


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    _request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    # Return sanitized field errors without echoing raw sensitive payloads/inputs.
    safe_errors = [
        {
            "loc": list(err.get("loc", ())),
            "msg": str(err.get("msg", "Invalid value")),
            "type": str(err.get("type", "validation_error")),
        }
        for err in exc.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": safe_errors})


@app.exception_handler(HTTPException)
async def http_exception_handler(
    _request: Request,
    exc: HTTPException,
) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail},
        headers=getattr(exc, "headers", None),
    )


@app.exception_handler(Exception)
async def global_exception_handler(
    _request: Request,
    exc: Exception,
) -> JSONResponse:
    # Log only exception class name — never leak raw exception text, secrets, or document contents.
    logger.error("Unhandled exception (%s)", type(exc).__name__)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error."},
    )


app.include_router(auth.router, prefix="/api")
app.include_router(orgs.router, prefix="/api")
app.include_router(ledger.router, prefix="/api")
app.include_router(documents.router, prefix="/api")
app.include_router(evidence.router, prefix="/api")
app.include_router(factors.router, prefix="/api")
app.include_router(planning.router, prefix="/api")
app.include_router(financing.router, prefix="/api")
app.include_router(targets.router, prefix="/api")
app.include_router(reports.router, prefix="/api")
app.include_router(audit.router, prefix="/api")
app.include_router(recommend.router, prefix="/api")
app.include_router(simulate.router, prefix="/api")
app.include_router(chat.router, prefix="/api")


@app.get("/health")
def health_check() -> dict:
    return {
        "status": "healthy",
        "service": "carbonkhata-api",
        "name": "CarbonKhata Backend",
        "version": "2.0.0",
        "environment": settings.app_env,
    }


@app.get("/")
def root() -> dict:
    return {
        "message": "CarbonKhata API: Evidence-linked carbon accounting and financial decision-support for MSME suppliers",
        "service": "carbonkhata-api",
        "documentation": "/docs",
        "endpoints": [
            "/api/auth/*",
            "/api/orgs/*",
            "/api/ledger/*",
            "/api/documents/*",
            "/api/evidence/*",
            "/api/factors/*",
            "/api/planning/*",
            "/api/financing/*",
            "/api/targets/*",
            "/api/reports/*",
            "/api/audit/*",
            "/api/recommend/generate",
            "/api/simulate/scenario",
            "/api/chat",
            "/api/chat/status",
        ],
    }
