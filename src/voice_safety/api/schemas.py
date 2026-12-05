from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

Speaker = Literal["customer", "agent", "system"]


class ConversationTurn(BaseModel):
    speaker: Speaker
    text: str = Field(min_length=1, max_length=8000)


class CallIngest(BaseModel):
    call_id: str = Field(min_length=1, max_length=128)
    agent_id: str = Field(min_length=1, max_length=64)
    customer_id: str = Field(min_length=1, max_length=128)
    timestamp: datetime
    conversation: list[ConversationTurn] = Field(min_length=1, max_length=500)

    @field_validator("timestamp")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("timestamp must be timezone-aware (UTC recommended)")
        return value

    @field_validator("conversation")
    @classmethod
    def speakers_present(cls, value: list[ConversationTurn]) -> list[ConversationTurn]:
        roles = {t.speaker for t in value}
        if "customer" not in roles and "agent" not in roles:
            raise ValueError("conversation must include customer or agent turns")
        return value


class BatchIngest(BaseModel):
    calls: list[CallIngest] = Field(min_length=1, max_length=200)


class CallAccepted(BaseModel):
    call_id: str
    audit_id: str
    status: str
    duplicate: bool = False
    event_id: str | None = None


class BatchAccepted(BaseModel):
    accepted: list[CallAccepted]
    rejected: list[dict]


class IncidentUpdate(BaseModel):
    status: Literal["open", "under_review", "escalated", "resolved", "false_positive"]
    notes: str = ""
    assigned_reviewer: str | None = None


class PolicyUpdate(BaseModel):
    enabled: bool


class HealthResponse(BaseModel):
    status: str
    database: str
    llm_provider: str
    audit_sync: bool
    version: str
