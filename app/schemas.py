from enum import Enum
from pydantic import BaseModel, Field


class Verdict(str, Enum):
    allow = "allow"
    flag = "flag"
    block = "block"


class ScreenRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=20000)


class ScreenResponse(BaseModel):
    verdict: Verdict
    score: float = Field(..., ge=0.0, le=1.0)
    reasons: list[str] = []
    active_layers: list[str] = Field(default_factory=list)
    cache_hit: bool = False
    llm_called: bool = False
    llm_skip_reason: str | None = None


class DetectorResult(BaseModel):
    score: float = 0.0
    reasons: list[str] = []


class OutputRequest(BaseModel):
    response: str = Field(..., min_length=1, max_length=50000)
    system_prompt: str | None = Field(None, max_length=20000)


class OutputResult(BaseModel):
    verdict: Verdict
    score: float = Field(..., ge=0.0, le=1.0)
    reasons: list[str] = []
    redacted_text: str
