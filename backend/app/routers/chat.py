import os
import json
import urllib.request
from fastapi import APIRouter
from ..models.schemas import ChatRequest, ChatResponse
from ..services.chat_engine import process_chat

router = APIRouter(prefix="/chat", tags=["AI Advisor Chat"])

def check_ollama_available():
    base_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
    try:
        req = urllib.request.Request(f"{base_url}/api/tags", headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=1.5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            models = [m.get("name", "") for m in data.get("models", [])]
            return True, models
    except Exception:
        return False, []

@router.post("", response_model=ChatResponse)
def handle_chat(request: ChatRequest) -> ChatResponse:
    return process_chat(request)

@router.get("/status")
def get_ai_status():
    ollama_ok, ollama_models = check_ollama_available()
    model_name = os.getenv("OLLAMA_MODEL", "qwen3:8b")
    gemini_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    
    if ollama_ok:
        active_model = f"Ollama {model_name}"
        provider = "local_ollama"
    elif gemini_key:
        active_model = "Gemini 2.5 Flash"
        provider = "gemini_cloud"
    else:
        active_model = "Industrial Expert Policy Engine"
        provider = "expert_engine"

    return {
        "status": "active",
        "provider": provider,
        "live_ollama": ollama_ok,
        "ollama_model": model_name,
        "ollama_available_models": ollama_models,
        "live_gemini": bool(gemini_key),
        "chat_model": active_model,
        "vision_ocr": "Standard Heuristic Parser",
        "pareto_ai": "Mathematical 80/20 Optimization Engine",
        "circular_ai": "Industrial Symbiosis Recommender",
    }
