from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.models.user import User
from app.schemas.ai import AIChatRequest, AIChatResponse
from app.services.ai_service import answer_financial_question, generate_rule_based_insights

router = APIRouter(prefix="/ai", tags=["AI Assistant"])


@router.post("/chat", response_model=AIChatResponse)
async def ai_chat(
    payload: AIChatRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    result = await answer_financial_question(db, user.id, payload.message)
    return AIChatResponse(**result)


@router.get("/insights")
def ai_insights(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    settings = get_settings()
    return {
        "llm_configured": settings.is_llm_configured,
        "provider": "llm_ready" if settings.is_llm_configured else "rule_based_fallback",
        "insights": generate_rule_based_insights(db, user.id),
    }
