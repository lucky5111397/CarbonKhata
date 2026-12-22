import os
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .routers import audit, recommend, simulate, chat

load_dotenv()

DEFAULT_CORS_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:4173",
    "http://127.0.0.1:4173",
]


def _get_cors_origins() -> list[str]:
    raw = os.getenv("CORS_ORIGINS", "").strip()
    if not raw:
        return DEFAULT_CORS_ORIGINS
    origins = [origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip()]
    return origins or DEFAULT_CORS_ORIGINS


cors_origins = _get_cors_origins()
allow_all_origins = "*" in cors_origins

app = FastAPI(
    title="CarbonKhata API",
    description="Carbon accounting and financial decision-support API for MSME suppliers",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=not allow_all_origins,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

app.include_router(audit.router, prefix="/api")
app.include_router(recommend.router, prefix="/api")
app.include_router(simulate.router, prefix="/api")
app.include_router(chat.router, prefix="/api")


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "carbonkhata-api",
        "name": "CarbonKhata Backend",
        "version": "1.0.0",
    }


@app.get("/")
def root():
    return {
        "message": "CarbonKhata API: Carbon accounting and financial decision-support for MSME suppliers",
        "service": "carbonkhata-api",
        "documentation": "/docs",
        "endpoints": [
            "/api/audit/calculate",
            "/api/audit/quick-estimate",
            "/api/audit/parse-bill",
            "/api/audit/tariffs",
            "/api/audit/presets",
            "/api/recommend/generate",
            "/api/simulate/scenario",
            "/api/chat",
            "/api/chat/status",
        ],
    }
