import logging
import re
from datetime import date
from typing import Any
import re
import unicodedata

from fastapi import HTTPException, status
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.application import ApplicationDraft
from app.models.extraction import ConversationExtraction
from app.models.message import ConversationMessage
from app.models.session import ApplicationSession
from app.providers.llm.base import LanguageModelProvider
from app.schemas.application import ApplicationData, ApplicationResponse, FieldStatus
from app.schemas.conversation import (
    ConversationResult,
    ExtractedField,
    MessageCreate,
    ProviderConversationResult,
)
from app.schemas.form_fields import (
    APPLICATION_FIELDS,
    APPLICATION_FIELD_IDS,
    REQUIRED_FIELD_IDS,
)
from app.services.application_service import get_draft_or_404, make_application_response
from app.services.conversation_state import (
    APPLICATION_IN_PROGRESS,
    APPROVED,
    CLARIFICATION_REQUIRED,
    COMPLETED,
    CONSENT_GIVEN,
    REVIEW_REQUIRED,
    transition_session,
)
from app.services.privacy_service import redact_sensitive_content
from app.services.validation_service import MOBILE_NUMBER_PATTERN

logger = logging.getLogger(__name__)
_CORRECTION_INTENT = re.compile(
    r"(?:\b(?:actually|correction|correct that|change (?:my|the)|wrong|instead|remove|forget|"
    r"not\s+\w+\s*,?\s+(?:it is|it's|but)|update (?:my|the))\b|"
    r"असल\s+में|गलत|नहीं|सही\s+नाम|बदल(?:ें|ो)|दुरुस्ती|"
    r"திருத்தம்|தவறு|சரியில்லை|இல்லை|மாற்று|ತಪ್ಪು|ಬದಲಾಯಿಸಿ|"
    r"సవరణ|తప్పు|కాదు|మార్చు|തിരുത്ത്|തെറ്റ്|മാറ്റുക|ശരിയല്ല|അല്ല)",
    re.IGNORECASE,
)
_LANGUAGE_PRIVACY_WARNINGS = {
    "en": "Please do not share Aadhaar, PAN, passwords, PINs, OTPs, or bank credentials.",
    "hi": "कृपया आधार, पैन, पासवर्ड, पिन, ओटीपी या बैंक की जानकारी साझा न करें।",
    "ml": "ആധാർ, പാൻ, പാസ്‌വേഡ്, പിൻ, ഒടിപി അല്ലെങ്കിൽ ബാങ്ക് വിവരങ്ങൾ പങ്കിടരുത്.",
    "mr": "कृपया आधार, पॅन, पासवर्ड, पिन, ओटीपी किंवा बँकेची माहिती शेअर करू नका.",
    "ta": "ஆதார், பான், கடவுச்சொல், PIN, OTP அல்லது வங்கி விவரங்களைப் பகிர வேண்டாம்.",
    "te": "ఆధార్, పాన్, పాస్‌వర్డ్, పిన్, ఓటీపీ లేదా బ్యాంక్ వివరాలను పంచుకోవద్దు.",
    "kn": "ಆಧಾರ್, ಪ್ಯಾನ್, ಪಾಸ್‌ವರ್ಡ್, ಪಿನ್, ಒಟಿಪಿ ಅಥವಾ ಬ್ಯಾಂಕ್ ವಿವರಗಳನ್ನು ಹಂಚಿಕೊಳ್ಳಬೇಡಿ.",
}
_FIELD_BY_ID = {field.id: field for field in APPLICATION_FIELDS}
_FIELD_ORDER = [field.id for field in APPLICATION_FIELDS]
_FIELD_ORDER_INDEX = {field_id: index for index, field_id in enumerate(_FIELD_ORDER)}
_MIN_AUTO_ACCEPT_CONFIDENCE = 0.85
_EXPLICIT_DATE_EVIDENCE = re.compile(
    r"(?:\b\d{4}[-/]\d{1,2}[-/]\d{1,2}\b|"
    r"\b\d{1,2}[-/]\d{1,2}[-/]\d{4}\b|"
    r"\b(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
    r"jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|"
    r"dec(?:ember)?)\s+\d{1,2}(?:,)?\s+\d{4}\b|"
    r"\b\d{1,2}\s+(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|"
    r"may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|"
    r"nov(?:ember)?|dec(?:ember)?)\s+\d{4}\b)",
    re.IGNORECASE,
)


def _completion_metrics(
    application: ApplicationResponse,
) -> tuple[int, list[str], list[str]]:
    data = application.application_data.model_dump(mode="json")
    completed_required = [
        field.id
        for field in APPLICATION_FIELDS
        if field.required
        and data.get(field.id) not in (None, "")
        and field.id not in application.validation_errors
    ]
    completed_optional = [
        field.id
        for field in APPLICATION_FIELDS
        if not field.required
        and data.get(field.id) not in (None, "")
        and field.id not in application.validation_errors
    ]
    percentage = (
        round(100 * len(completed_required) / len(REQUIRED_FIELD_IDS))
        if REQUIRED_FIELD_IDS
        else 100
    )
    return percentage, completed_required, completed_optional


def _localized_missing_question(field_id: str, language: str) -> str:
    localized_questions = {
        "hi": {
            "full_name": "आपका पूरा नाम क्या है?",
            "date_of_birth": "आपकी जन्मतिथि क्या है?",
            "mobile_number": "आपका मोबाइल नंबर क्या है?",
            "address": "आपका पता क्या है?",
            "city": "आप किस शहर या गाँव में रहते हैं?",
            "state": "आप किस राज्य में रहते हैं?",
            "occupation": "आप क्या काम करते हैं?",
            "account_type": "क्या आप बचत खाते का आवेदन तैयार करना चाहते हैं?",
        },
        "mr": {
            "full_name": "तुमचे पूर्ण नाव काय आहे?",
            "date_of_birth": "तुमची जन्मतारीख काय आहे?",
            "mobile_number": "तुमचा मोबाईल नंबर काय आहे?",
            "address": "तुमचा पत्ता काय आहे?",
            "city": "तुम्ही कोणत्या शहरात किंवा गावात राहता?",
            "state": "तुम्ही कोणत्या राज्यात राहता?",
            "occupation": "तुम्ही कोणते काम करता?",
            "account_type": "तुम्हाला बचत खात्याचा अर्ज तयार करायचा आहे का?",
        },
        "ta": {
            "full_name": "உங்கள் முழுப் பெயர் என்ன?",
            "date_of_birth": "உங்கள் பிறந்த தேதி என்ன?",
            "mobile_number": "உங்கள் கைபேசி எண் என்ன?",
            "address": "உங்கள் முகவரி என்ன?",
            "city": "நீங்கள் எந்த நகரம் அல்லது கிராமத்தில் வசிக்கிறீர்கள்?",
            "state": "நீங்கள் எந்த மாநிலத்தில் வசிக்கிறீர்கள்?",
            "occupation": "நீங்கள் என்ன வேலை செய்கிறீர்கள்?",
            "account_type": "சேமிப்புக் கணக்கு விண்ணப்பத்தைத் தயாரிக்க விரும்புகிறீர்களா?",
        },
        "ml": {
            "full_name": "നിങ്ങളുടെ പൂർണ്ണ പേര് എന്താണ്?",
            "date_of_birth": "നിങ്ങളുടെ ജനനത്തീയതി എന്താണ്?",
            "mobile_number": "നിങ്ങളുടെ മൊബൈൽ നമ്പർ എന്താണ്?",
            "address": "നിങ്ങളുടെ വിലാസം എന്താണ്?",
            "city": "നിങ്ങൾ ഏത് നഗരത്തിലോ ഗ്രാമത്തിലോ ആണ് താമസിക്കുന്നത്?",
            "state": "നിങ്ങൾ ഏത് സംസ്ഥാനത്താണ് താമസിക്കുന്നത്?",
            "occupation": "നിങ്ങൾ എന്ത് ജോലി ചെയ്യുന്നു?",
            "account_type": "സേവിംഗ്സ് അക്കൗണ്ട് അപേക്ഷ തയ്യാറാക്കണോ?",
        },
        "te": {
            "full_name": "మీ పూర్తి పేరు ఏమిటి?",
            "date_of_birth": "మీ పుట్టిన తేదీ ఏమిటి?",
            "mobile_number": "మీ మొబైల్ నంబర్ ఏమిటి?",
            "address": "మీ చిరునామా ఏమిటి?",
            "city": "మీరు ఏ నగరం లేదా గ్రామంలో నివసిస్తున్నారు?",
            "state": "మీరు ఏ రాష్ట్రంలో నివసిస్తున్నారు?",
            "occupation": "మీరు ఏ పని చేస్తారు?",
            "account_type": "మీరు పొదుపు ఖాతా దరఖాస్తును సిద్ధం చేయాలనుకుంటున్నారా?",
        },
        "kn": {
            "full_name": "ನಿಮ್ಮ ಪೂರ್ಣ ಹೆಸರು ಏನು?",
            "date_of_birth": "ನಿಮ್ಮ ಜನ್ಮ ದಿನಾಂಕ ಯಾವುದು?",
            "mobile_number": "ನಿಮ್ಮ ಮೊಬೈಲ್ ಸಂಖ್ಯೆ ಏನು?",
            "address": "ನಿಮ್ಮ ವಿಳಾಸ ಏನು?",
            "city": "ನೀವು ಯಾವ ನಗರ ಅಥವಾ ಗ್ರಾಮದಲ್ಲಿ ವಾಸಿಸುತ್ತೀರಿ?",
            "state": "ನೀವು ಯಾವ ರಾಜ್ಯದಲ್ಲಿ ವಾಸಿಸುತ್ತೀರಿ?",
            "occupation": "ನೀವು ಯಾವ ಕೆಲಸ ಮಾಡುತ್ತೀರಿ?",
            "account_type": "ಉಳಿತಾಯ ಖಾತೆಯ ಅರ್ಜಿಯನ್ನು ಸಿದ್ಧಪಡಿಸಲು ಬಯಸುವಿರಾ?",
        },
    }
    return localized_questions.get(language, {}).get(
        field_id,
        _FIELD_BY_ID[field_id].question,
    )


def _state_for_application(
    application: ApplicationResponse,
    needs_confirmation: set[str],
) -> str:
    if application.approval_status == "approved":
        return APPROVED
    if application.validation_errors or needs_confirmation:
        return CLARIFICATION_REQUIRED
    if application.missing_fields:
        return APPLICATION_IN_PROGRESS
    return REVIEW_REQUIRED


def _validated_field_value(field: ExtractedField) -> tuple[object | None, str | None]:
    if _has_disallowed_sensitive_value(field.field_name, field.value):
        return None, "Do not include identity numbers or banking credentials."
    if field.field_name == "date_of_birth":
        normalized_evidence = "".join(
            str(unicodedata.digit(character))
            if character.isdigit()
            else character
            for character in field.evidence
        )
        if not _EXPLICIT_DATE_EVIDENCE.search(normalized_evidence):
            return None, "Please provide a complete date of birth; age is not a date."
    try:
        parsed = ApplicationData.model_validate({field.field_name: field.value})
    except ValidationError:
        return None, "This information needs to be checked before it can be added."

    value = getattr(parsed, field.field_name)
    if value is None:
        return None, "This information was empty."
    if field.field_name == "date_of_birth" and value > date.today():
        return None, "Date of birth cannot be in the future."
    if field.field_name == "mobile_number":
        from app.services.validation_service import MOBILE_NUMBER_PATTERN

        if not MOBILE_NUMBER_PATTERN.fullmatch(str(value)):
            return None, "Enter a valid 10-digit Indian mobile number."
    return value, None


def _has_disallowed_sensitive_value(field_id: str, value: str) -> bool:
    if (
        field_id == "mobile_number"
        and MOBILE_NUMBER_PATTERN.fullmatch(value) is not None
    ):
        return False
    return redact_sensitive_content(value)[1]


def _safe_application_context(
    application_data: dict[str, Any],
) -> tuple[dict[str, Any], set[str]]:
    safe_data: dict[str, Any] = {}
    withheld_fields: set[str] = set()
    for field_id, value in application_data.items():
        if (
            isinstance(value, str)
            and _has_disallowed_sensitive_value(field_id, value)
        ):
            safe_data[field_id] = None
            withheld_fields.add(field_id)
        else:
            safe_data[field_id] = value
    return safe_data, withheld_fields


def _get_conversation_context(
    db: Session,
    session_id: str,
) -> list[dict[str, str]]:
    messages = db.scalars(
        select(ConversationMessage)
        .where(ConversationMessage.session_id == session_id)
        .order_by(ConversationMessage.created_at.desc(), ConversationMessage.id.desc())
        .limit(8)
    ).all()
    return [
        {
            "role": message.role,
            "content": redact_sensitive_content(message.content)[0],
        }
        for message in reversed(messages)
    ]


def _assert_conversation_allowed(session: ApplicationSession) -> None:
    stage = session.current_stage
    if stage in (APPROVED, COMPLETED, "completion"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "conversation_closed",
                "message": "This draft is approved or complete. Start a new session to make another draft.",
            },
        )
    if session.consent_status != "granted" or stage == "CONSENT_PENDING":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "consent_required",
                "message": "Give consent before starting a conversation.",
            },
        )


async def process_message(
    db: Session,
    session: ApplicationSession,
    request: MessageCreate,
    provider: LanguageModelProvider,
    request_id: str | None = None,
) -> ConversationResult:
    _assert_conversation_allowed(session)
    draft = get_draft_or_404(db, session)
    existing_application = make_application_response(draft)
    existing_needs_confirmation = [
        field_id
        for field_id, field_status in existing_application.field_status.items()
        if field_status.status == "unconfirmed"
    ]
    safe_message, contains_sensitive_info = redact_sensitive_content(request.content)
    history = _get_conversation_context(db, session.id)
    safe_application_data, withheld_fields = _safe_application_context(
        draft.application_data or {}
    )
    logger.info(
        "conversation_processing_stage request_id=%s stage=provider",
        request_id or "unknown",
    )
    provider_result = await provider.process_message(
        message=safe_message,
        language=session.selected_language,
        application_data=safe_application_data,
        missing_fields=sorted(
            set(existing_application.missing_fields) | withheld_fields
        ),
        needs_confirmation=existing_needs_confirmation,
        conversation_history=history,
    )
    logger.info(
        "conversation_processing_stage request_id=%s stage=extraction outcome=%s extracted_field_count=%d",
        request_id or "unknown",
        "fields_found" if provider_result.extracted_fields else "no_fields_found",
        len(provider_result.extracted_fields),
    )
    if not provider_result.language_supported:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "language_not_supported",
                "message": (
                    "The conversation provider cannot reliably respond in your "
                    "selected language. No message was saved."
                ),
            },
        )

    assistant_response, assistant_has_sensitive_info = redact_sensitive_content(
        provider_result.assistant_response
    )
    privacy_warning = _LANGUAGE_PRIVACY_WARNINGS.get(
        session.selected_language,
        _LANGUAGE_PRIVACY_WARNINGS["en"],
    )
    if assistant_has_sensitive_info:
        assistant_response = privacy_warning
    elif contains_sensitive_info or withheld_fields:
        assistant_response = (
            f"{assistant_response.rstrip()} {privacy_warning}"
        )

    extraction_details: list[ExtractedField] = []
    accepted_values: dict[str, Any] = {}
    rejected_errors: dict[str, list[str]] = {}
    clarification_fields: set[str] = set()
    confirmation_fields: set[str] = set()
    seen_fields: set[str] = set()
    current_values = draft.application_data or {}
    explicit_correction = bool(_CORRECTION_INTENT.search(safe_message))
    removed_fields: list[str] = []
    audit_records: list[ConversationExtraction] = []

    if provider_result.intent == "form":
        if provider_result.confirmed_fields and getattr(provider, "mode", None) != "demo":
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail={
                    "code": "provider_untrusted_confirmation",
                    "message": "Conversation provider returned an unsupported confirmation.",
                },
            )
        if any(
            field_id not in REQUIRED_FIELD_IDS
            for field_id in provider_result.confirmed_fields
        ):
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail={
                    "code": "provider_invalid_confirmation",
                    "message": "Conversation provider returned an unsupported confirmation field.",
                },
            )
        if provider_result.confirmed_fields:
            draft.confirmed_fields = list(
                dict.fromkeys(
                    [
                        *(draft.confirmed_fields or []),
                        *provider_result.confirmed_fields,
                    ]
                )
            )
        if provider_result.next_question_field and (
            provider_result.next_question_field not in APPLICATION_FIELD_IDS
        ):
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail={
                    "code": "provider_invalid_question_field",
                    "message": "Conversation provider selected an unsupported follow-up field.",
                },
            )
        for field_id in provider_result.removed_fields:
            if field_id not in APPLICATION_FIELD_IDS:
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail={
                        "code": "provider_invalid_fields",
                        "message": "Conversation provider returned an unsupported removal field.",
                    },
                )
            previous_value = current_values.get(field_id)
            if not explicit_correction or previous_value in (None, ""):
                clarification_fields.add(field_id)
                continue
            current_values = dict(current_values)
            current_values.pop(field_id, None)
            removed_fields.append(field_id)
            draft.confirmed_fields = [
                value for value in (draft.confirmed_fields or []) if value != field_id
            ]
            safe_previous_value, contains_sensitive_previous_value = (
                redact_sensitive_content(str(previous_value))
            )
            audit_records.append(
                ConversationExtraction(
                    message_id="",
                    field_name=field_id,
                    value=(
                        "[redacted]"
                        if contains_sensitive_previous_value
                        else safe_previous_value
                    ),
                    confidence=1.0,
                    evidence="[removed at user's request]",
                    status="removed",
                )
            )

        for extracted in provider_result.extracted_fields:
            field_id = extracted.field_name
            if field_id not in APPLICATION_FIELD_IDS:
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail={
                        "code": "provider_invalid_fields",
                        "message": "Conversation provider returned an unsupported field.",
                    },
                )
            if field_id in seen_fields:
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail={
                        "code": "provider_duplicate_fields",
                        "message": "Conversation provider returned a field more than once.",
                    },
                )
            seen_fields.add(field_id)

            if _has_disallowed_sensitive_value(field_id, extracted.value):
                rejected_errors[field_id] = [
                    "Do not include identity numbers or banking credentials."
                ]
                clarification_fields.add(field_id)
                extraction_details.append(
                    extracted.model_copy(
                        update={
                            "status": "needs_confirmation",
                            "needs_clarification": True,
                            "value": "[redacted]",
                            "evidence": "[redacted]",
                        }
                    )
                )
                continue

            old_value = current_values.get(field_id)
            new_value = extracted.value.strip()
            if not new_value:
                continue
            evidence_found = (
                bool(extracted.evidence.strip())
                and extracted.evidence.casefold() in safe_message.casefold()
            )
            if old_value not in (None, "") and str(old_value) != new_value:
                if (
                    extracted.status != "updated"
                    or not explicit_correction
                    or not evidence_found
                ):
                    clarification_fields.add(field_id)
                    confirmation_fields.add(field_id)
                    extraction_details.append(
                        extracted.model_copy(
                            update={
                                "status": "needs_confirmation",
                                "needs_clarification": True,
                            }
                        )
                    )
                    continue
            elif old_value not in (None, "") and str(old_value) == new_value:
                continue

            value, error_message = _validated_field_value(extracted)
            if error_message:
                rejected_errors[field_id] = [error_message]
                clarification_fields.add(field_id)
                safe_value, contains_sensitive_value = redact_sensitive_content(extracted.value)
                safe_evidence, contains_sensitive_evidence = redact_sensitive_content(extracted.evidence)
                extraction_details.append(
                    extracted.model_copy(
                        update={
                            "status": "needs_confirmation",
                            "needs_clarification": True,
                            "value": (
                                "[redacted]"
                                if contains_sensitive_value
                                else safe_value
                            ),
                            "evidence": (
                                "[redacted]"
                                if contains_sensitive_evidence
                                else safe_evidence
                            ),
                        }
                    )
                )
                continue

            needs_confirmation = (
                extracted.status == "needs_confirmation"
                or extracted.needs_clarification
                or extracted.confidence < _MIN_AUTO_ACCEPT_CONFIDENCE
                or not evidence_found
            )
            if needs_confirmation:
                confirmation_fields.add(field_id)
            if extracted.needs_clarification:
                clarification_fields.add(field_id)
            accepted_values[field_id] = value
            extraction_details.append(
                extracted.model_copy(
                    update={
                        "status": (
                            "needs_confirmation"
                            if needs_confirmation
                            else extracted.status
                        ),
                        "needs_clarification": (
                            extracted.needs_clarification or not evidence_found
                        ),
                    }
                )
            )

    if provider_result.intent == "explanation" and (
        provider_result.extracted_fields or provider_result.removed_fields
    ):
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={
                "code": "provider_invalid_response",
                "message": "Conversation provider mixed an explanation with field updates.",
            },
        )

    if accepted_values or removed_fields:
        merged_data = {**current_values, **accepted_values}
        validated_application = ApplicationData.model_validate(merged_data)
        draft.application_data = validated_application.model_dump(
            mode="json",
            exclude_none=True,
        )
        draft.confirmed_fields = [
            field_id
            for field_id in (draft.confirmed_fields or [])
            if field_id not in accepted_values
        ]
        draft.approval_status = "not_approved"

    user_message = ConversationMessage(
        session_id=session.id,
        role="user",
        content=safe_message,
        language=session.selected_language,
    )
    assistant_message = ConversationMessage(
        session_id=session.id,
        role="assistant",
        content=assistant_response,
        language=session.selected_language,
    )
    db.add_all([user_message, assistant_message])
    db.flush()
    audit_records.extend(
        [
            ConversationExtraction(
                message_id=user_message.id,
                field_name=field.field_name,
                value=field.value,
                confidence=field.confidence,
                evidence=field.evidence,
                status=field.status,
            )
            for field in extraction_details
        ]
    )
    for record in audit_records:
        if not record.message_id:
            record.message_id = user_message.id
    db.add_all(audit_records)

    application = make_application_response(draft)
    required_unconfirmed = {
        field_id
        for field_id in REQUIRED_FIELD_IDS
        if field_id not in (draft.confirmed_fields or [])
        and (draft.application_data or {}).get(field_id) not in (None, "")
    }
    confirmation_fields.update(required_unconfirmed)
    logger.info(
        "conversation_processing_stage request_id=%s stage=validation validation_status=%s missing_field_count=%d rejected_field_count=%d",
        request_id or "unknown",
        application.validation_status,
        len(application.missing_fields),
        len(rejected_errors),
    )
    if provider_result.intent == "form":
        transition_session(
            session,
            _state_for_application(application, confirmation_fields),
        )
    db.commit()
    db.refresh(draft)
    application = make_application_response(draft)
    db.commit()
    logger.info(
        "conversation_processing_stage request_id=%s stage=persistence status=committed populated_field_count=%d validation_status=%s",
        request_id or "unknown",
        sum(
            value not in (None, "")
            for value in (draft.application_data or {}).values()
        ),
        application.validation_status,
    )

    validation_errors = dict(application.validation_errors)
    validation_errors.update(rejected_errors)
    if rejected_errors:
        application.validation_errors = validation_errors
        application.validation_status = "invalid"
        for field_id, errors in rejected_errors.items():
            application.field_status[field_id] = FieldStatus(
                status="invalid",
                errors=errors,
            )
    missing_fields = list(application.missing_fields)
    pending_fields = sorted(
        confirmation_fields,
        key=lambda field_id: _FIELD_ORDER_INDEX.get(field_id, len(_FIELD_ORDER)),
    )
    priority_fields = list(dict.fromkeys(
        list(rejected_errors)
        + sorted(
            clarification_fields,
            key=lambda field_id: _FIELD_ORDER_INDEX.get(
                field_id,
                len(_FIELD_ORDER),
            ),
        )
        + pending_fields
        + missing_fields
    ))
    next_question = (
        (
            provider_result.next_question.strip()
            if (
                provider_result.next_question
                and provider_result.next_question_field == priority_fields[0]
            )
            else _localized_missing_question(
                priority_fields[0],
                session.selected_language,
            )
        )
        if priority_fields
        else None
    )
    if next_question and redact_sensitive_content(next_question)[1]:
        next_question = _localized_missing_question(
            priority_fields[0],
            session.selected_language,
        )
    completion, required_completed, optional_completed = _completion_metrics(application)

    return ConversationResult(
        assistant_message=assistant_response,
        assistant_response=assistant_response,
        application_data=application.application_data.model_dump(mode="json"),
        extracted_fields=extraction_details,
        extracted_values=accepted_values,
        field_confidence={
            field.field_name: field.confidence for field in extraction_details
        },
        application=application,
        missing_fields=missing_fields,
        validation_errors=validation_errors,
        needs_confirmation=pending_fields,
        needs_clarification=sorted(clarification_fields),
        removed_fields=removed_fields,
        next_question=next_question,
        conversation_stage=session.current_stage,
        completion_percentage=completion,
        required_fields_completed=required_completed,
        optional_fields_completed=optional_completed,
    )
