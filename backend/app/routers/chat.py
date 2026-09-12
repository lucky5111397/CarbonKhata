import os
from fastapi import APIRouter
from ..models.schemas import ChatRequest, ChatResponse
from ..services.chat_engine import process_chat

router = APIRouter(prefix="/chat", tags=["AI Advisor Chat"])

@router.post("", response_model=ChatResponse)
def handle_chat(request: ChatRequest) -> ChatResponse:
    return process_chat(request)

@router.get("/status")
def get_ai_status():
    gemini_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    return {
        "status": "active",
        "live_gemini": bool(gemini_key),
        "chat_model": "Gemini 2.5 Flash" if gemini_key else "Industrial Expert Policy Engine",
        "vision_ocr": "Gemini 2.5 Multimodal" if gemini_key else "Standard Heuristic Parser",
        "pareto_ai": "Mathematical 80/20 Optimization Engine",
        "circular_ai": "Industrial Symbiosis Recommender",
    }
