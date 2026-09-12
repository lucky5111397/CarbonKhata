from fastapi import APIRouter
from ..models.schemas import ChatRequest, ChatResponse
from ..services.chat_engine import process_chat

router = APIRouter(prefix="/chat", tags=["AI Advisor Chat"])

@router.post("", response_model=ChatResponse)
def handle_chat(request: ChatRequest) -> ChatResponse:
    return process_chat(request)
