from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ApplicationData(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(default=None, max_length=120)
    date_of_birth: date | None = None
    mobile_number: str | None = Field(default=None, max_length=16)
    address: str | None = Field(default=None, max_length=240)
    city: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    occupation: str | None = Field(default=None, max_length=100)
    account_type: Literal["savings"] | None = None

    @field_validator("full_name", "address", "city", "state", "occupation")
    @classmethod
    def strip_text_fields(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("mobile_number")
    @classmethod
    def strip_mobile_number(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else None


class ApplicationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    data: dict[str, object] = Field(default_factory=dict)
    confirmed_fields: list[str] | None = None


class ApplicationApproval(BaseModel):
    confirmation: Literal[True]


class FieldDefinition(BaseModel):
    id: str
    label: str
    type: str
    required: bool
    question: str
    description: str
    sensitivity: str
    allowed_values: list[str] | None = None
    validation: dict[str, object] = Field(default_factory=dict)


class FieldStatus(BaseModel):
    status: Literal["missing", "invalid", "unconfirmed", "completed"]
    errors: list[str] = Field(default_factory=list)


class ApplicationResponse(BaseModel):
    id: str
    session_id: str
    form_type: str
    application_data: ApplicationData
    confirmed_fields: list[str]
    field_status: dict[str, FieldStatus]
    missing_fields: list[str]
    validation_errors: dict[str, list[str]]
    validation_status: str
    approval_status: str
    created_at: datetime
    updated_at: datetime


class ValidationResponse(BaseModel):
    valid: bool
    missing_fields: list[str]
    validation_errors: dict[str, list[str]]
    field_status: dict[str, FieldStatus]
