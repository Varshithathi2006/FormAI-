from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

LanguageCode = Literal["en", "hi", "mr", "ta", "te", "kn", "ml"]


class SessionCreate(BaseModel):
    selected_language: LanguageCode = "en"


class SessionUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    selected_language: LanguageCode | None = None


class SessionResponse(BaseModel):
    id: str
    created_at: datetime
    updated_at: datetime
    selected_language: LanguageCode
    consent_status: Literal["pending", "granted", "withdrawn"]
    session_status: Literal["active", "completed"]
    current_stage: str


class SessionCreateResponse(SessionResponse):
    csrf_token: str


class SessionResetResponse(BaseModel):
    reset: bool = True


class ConsentCreate(BaseModel):
    consent_given: bool


class ConsentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    session_id: str
    consent_type: str
    consent_given: bool
    timestamp: datetime
    consent_version: str
