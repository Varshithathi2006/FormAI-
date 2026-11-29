from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.application import ApplicationResponse
from app.schemas.session import LanguageCode


class MessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=4000)


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    session_id: str
    role: Literal["user", "assistant"]
    content: str
    language: LanguageCode
    created_at: datetime


class ExtractedField(BaseModel):
    field_name: str = Field(min_length=1, max_length=40)
    value: str = Field(min_length=1, max_length=240)
    confidence: float = Field(ge=0, le=1)
    evidence: str = Field(min_length=1, max_length=500)
    status: Literal["new", "updated", "needs_confirmation"]
    needs_clarification: bool = False


class ProviderConversationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    assistant_response: str = Field(min_length=1, max_length=2000)
    extracted_fields: list[ExtractedField] = Field(default_factory=list, max_length=16)
    language_supported: bool = True
    intent: Literal["form", "explanation"] = "form"
    next_question: str | None = Field(default=None, max_length=500)
    next_question_field: str | None = Field(default=None, max_length=40)
    removed_fields: list[str] = Field(default_factory=list, max_length=16)
    confirmed_fields: list[str] = Field(default_factory=list, max_length=16)


class ConversationResult(BaseModel):
    assistant_message: str
    assistant_response: str
    application_data: dict[str, object] = Field(default_factory=dict)
    extracted_fields: list[ExtractedField] = Field(default_factory=list)
    extracted_values: dict[str, object] = Field(default_factory=dict)
    field_confidence: dict[str, float] = Field(default_factory=dict)
    application: ApplicationResponse
    missing_fields: list[str]
    validation_errors: dict[str, list[str]]
    needs_confirmation: list[str] = Field(default_factory=list)
    needs_clarification: list[str] = Field(default_factory=list)
    removed_fields: list[str] = Field(default_factory=list)
    next_question: str | None
    conversation_stage: str
    completion_percentage: int = Field(ge=0, le=100)
    required_fields_completed: list[str] = Field(default_factory=list)
    optional_fields_completed: list[str] = Field(default_factory=list)


class ConversationHistory(BaseModel):
    messages: list[MessageResponse]
