from typing import Any, Literal

from pydantic import BaseModel, Field


class Message(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str = Field(min_length=1)


class ChatRequest(BaseModel):
    session_id: str | None = None
    messages: list[Message] = Field(min_length=1)
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    max_tokens: int | None = Field(default=None, gt=0)


class ChatResponse(BaseModel):
    reply: str
    model: str
    usage: dict[str, Any] | None = None
    session_id: str | None = None


class ProfileSummaryRequest(BaseModel):
    messages: list[Message] = Field(min_length=1)
    output_language: str = "zh-CN"


class ProfileSummaryPayload(BaseModel):
    tags: list[str]
    preferences: list[str]
    communication_style: str
    goals: list[str]
    risks: list[str]
    evidence: list[str]


class ProfileSummaryResponse(BaseModel):
    profile_json: ProfileSummaryPayload
    profile_report: str
    model: str
    usage: dict[str, Any] | None = None


class HealthResponse(BaseModel):
    status: Literal["ok"]
