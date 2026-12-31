"""The shapes of data that move through the system."""
from typing import Literal, Optional

from pydantic import BaseModel, Field

Status = Literal["PASS", "PARTIAL", "FAIL", "NOT_APPLICABLE", "UNSURE"]
Speaker = Literal["agent", "customer", "unknown"]


class Turn(BaseModel):
    turn: int                      # 1, 2, 3 ... always numbered by our loader
    speaker: Speaker
    text: str
    start: Optional[float] = None  # seconds from the start of the call


class Call(BaseModel):
    call_id: str
    agent_id: Optional[str] = None
    channel: Literal["inbound", "outbound", "unknown"] = "unknown"
    language: str = "unknown"      # worked out by code, see loader.detect_language
    turns: list[Turn]

    def line(self, number):
        """Return turn `number`, or None if it does not exist."""
        return self.turns[number - 1] if 1 <= number <= len(self.turns) else None


class Evidence(BaseModel):
    turn: int
    speaker: str
    text: str                      # copied from the transcript by code


class ItemResult(BaseModel):
    item_id: str
    name: str
    status: Status
    reason: str
    evidence: list[Evidence] = Field(default_factory=list)
    note: str = ""


class AuditResult(BaseModel):
    call: Call
    items: list[ItemResult]
    score: Optional[float] = None  # None means "Not scored"
    score_low: Optional[float] = None
    score_high: Optional[float] = None
    risk: str = ""
    main_reason: str = ""
    main_item: str = ""            # the checklist item behind main_reason
    model: str = ""
    mode: str = "both"
    source: Literal["live", "saved"] = "live"
    audited_at: str = ""
    seconds: float = 0.0
    model_calls: int = 0
    prompt_tokens: int = 0
    output_tokens: int = 0
    errors: list[str] = Field(default_factory=list)
