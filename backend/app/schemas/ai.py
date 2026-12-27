from pydantic import BaseModel, Field


class AIChatRequest(BaseModel):
    message: str = Field(..., min_length=2, max_length=1000)


class AIChatResponse(BaseModel):
    answer: str
    provider: str  # "llm" or "rule_based_fallback"
    llm_configured: bool
    date_range: str
    facts_used: dict
    disclaimer: str
