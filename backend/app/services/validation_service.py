import re
from datetime import date
from typing import Any

from pydantic import ValidationError

from app.schemas.application import ApplicationData, FieldStatus
from app.schemas.form_fields import APPLICATION_FIELDS, APPLICATION_FIELD_IDS, REQUIRED_FIELD_IDS

MOBILE_NUMBER_PATTERN = re.compile(r"^(?:\+91[\s-]?)?[6-9]\d{9}$")


def validate_application(
    raw_data: dict[str, Any],
    confirmed_fields: list[str],
) -> tuple[dict[str, FieldStatus], list[str], dict[str, list[str]]]:
    errors: dict[str, list[str]] = {}
    parsed_values: dict[str, Any] = {}

    for field in APPLICATION_FIELDS:
        value = raw_data.get(field.id)
        if value is None or value == "":
            continue
        try:
            parsed = ApplicationData.model_validate({field.id: value})
            parsed_values[field.id] = getattr(parsed, field.id)
        except ValidationError as error:
            messages = [
                item["msg"].removeprefix("Value error, ")
                for item in error.errors()
            ]
            errors[field.id] = messages

    missing_fields = [
        field.id
        for field in APPLICATION_FIELDS
        if field.required and raw_data.get(field.id) in (None, "")
    ]
    statuses: dict[str, FieldStatus] = {}
    for field in APPLICATION_FIELDS:
        value = raw_data.get(field.id)
        if value is None or value == "":
            statuses[field.id] = FieldStatus(status="missing")
        elif field.id in errors:
            statuses[field.id] = FieldStatus(
                status="invalid",
                errors=errors[field.id],
            )
        elif field.id not in confirmed_fields:
            statuses[field.id] = FieldStatus(status="unconfirmed")
        else:
            statuses[field.id] = FieldStatus(status="completed")

    for field_id in confirmed_fields:
        if field_id not in APPLICATION_FIELD_IDS:
            errors.setdefault(field_id, []).append("Unknown application field.")

    for field_id, value in parsed_values.items():
        if field_id == "date_of_birth" and isinstance(value, date) and value > date.today():
            errors.setdefault(field_id, []).append("Date of birth cannot be in the future.")
            statuses[field_id] = FieldStatus(
                status="invalid",
                errors=errors[field_id],
            )
        if field_id == "mobile_number" and not MOBILE_NUMBER_PATTERN.fullmatch(str(value)):
            errors.setdefault(field_id, []).append(
                "Enter a 10-digit Indian mobile number, optionally starting with +91."
            )
            statuses[field_id] = FieldStatus(
                status="invalid",
                errors=errors[field_id],
            )

    return statuses, missing_fields, errors
