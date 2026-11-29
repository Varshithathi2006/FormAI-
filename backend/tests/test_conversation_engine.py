from fastapi.testclient import TestClient
from sqlalchemy import select

from app.models.application import ApplicationDraft
from app.models.extraction import ConversationExtraction
from app.models.message import ConversationMessage
from app.providers.llm.demo import DemoConversationProvider
from app.schemas.conversation import ExtractedField, ProviderConversationResult


class ScriptedProvider:
    def __init__(self, result: ProviderConversationResult) -> None:
        self.result = result
        self.calls: list[dict[str, object]] = []

    async def process_message(self, **kwargs) -> ProviderConversationResult:
        self.calls.append(kwargs)
        return self.result


def _field(
    field_name: str,
    value: str,
    evidence: str,
    *,
    confidence: float = 0.96,
    status: str = "new",
    needs_clarification: bool = False,
) -> ExtractedField:
    return ExtractedField(
        field_name=field_name,
        value=value,
        confidence=confidence,
        evidence=evidence,
        status=status,
        needs_clarification=needs_clarification,
    )


def test_demo_multifield_extraction_persists_partial_data_and_correction(
    client: TestClient,
    consented_session: str,
) -> None:
    client.app.state.conversation_provider = DemoConversationProvider()
    session_path = f"/api/sessions/{consented_session}"
    message = (
        "My full name is Demo User and my date of birth is 11 [unclear] 2006, "
        "mobile number is 9360 445442, address is 44 Demo Road, "
        "city is Chennai, state is Tamil Nadu, occupation is engineering, "
        "account type is savings."
    )

    response = client.post(f"{session_path}/messages", json={"content": message})

    assert response.status_code == 200
    result = response.json()
    assert result["extracted_values"] == {
        "full_name": "Demo User",
        "mobile_number": "9360445442",
        "address": "44 Demo Road",
        "city": "Chennai",
        "state": "Tamil Nadu",
        "occupation": "engineering",
        "account_type": "savings",
    }
    assert result["application"]["application_data"]["date_of_birth"] is None
    assert "date_of_birth" in result["needs_clarification"]
    assert result["next_question"] == (
        "What is your date of birth? Please say day, month, and year."
    )
    assert result["assistant_response"] == result["next_question"]
    assert result["application"]["field_status"]["date_of_birth"]["status"] == "invalid"
    assert result["application"]["validation_errors"]["date_of_birth"]

    persisted = client.get(f"{session_path}/application").json()
    assert persisted["application_data"]["full_name"] == "Demo User"
    assert persisted["application_data"]["mobile_number"] == "9360445442"
    assert persisted["application_data"]["occupation"] == "engineering"
    assert persisted["application_data"]["date_of_birth"] is None

    corrected = client.post(
        f"{session_path}/messages",
        json={"content": "Actually, my full name is Updated Demo."},
    )
    assert corrected.status_code == 200
    corrected_draft = client.get(f"{session_path}/application").json()
    assert corrected_draft["application_data"]["full_name"] == "Updated Demo"
    assert corrected_draft["application_data"]["mobile_number"] == "9360445442"
    assert corrected_draft["application_data"]["occupation"] == "engineering"
    assert corrected_draft["application_data"]["date_of_birth"] is None


def test_extracts_multiple_fields_and_never_derives_dob_from_age(
    client: TestClient,
    consented_session: str,
) -> None:
    message = (
        "My name is Lakshmi. I am 45 years old, I am a farmer, "
        "and I live near Pollachi."
    )
    provider = ScriptedProvider(
        ProviderConversationResult(
            assistant_response="I noted your name, work, and town.",
            extracted_fields=[
                _field("full_name", "Lakshmi", "My name is Lakshmi"),
                _field("occupation", "Farmer", "I am a farmer"),
                _field(
                    "city",
                    "Pollachi",
                    "I live near Pollachi",
                    confidence=0.72,
                    needs_clarification=True,
                ),
            ],
            next_question="Could you confirm the town name?",
            next_question_field="city",
        )
    )
    client.app.state.conversation_provider = provider

    response = client.post(
        f"/api/sessions/{consented_session}/messages",
        json={"content": message},
    )

    assert response.status_code == 200
    result = response.json()
    assert result["extracted_values"] == {
        "full_name": "Lakshmi",
        "occupation": "Farmer",
        "city": "Pollachi",
    }
    assert result["application"]["application_data"]["date_of_birth"] is None
    assert result["completion_percentage"] == 38
    assert result["needs_confirmation"] == [
        "full_name",
        "city",
        "occupation",
    ]
    assert result["needs_clarification"] == ["city"]
    assert result["next_question"] == "Could you confirm the town name?"
    assert result["conversation_stage"] == "CLARIFICATION_REQUIRED"
    session_factory = client.app.state.session_factory
    with session_factory() as db:
        audit = db.scalars(
            select(ConversationExtraction).where(
                ConversationExtraction.message_id.in_(
                    select(ConversationMessage.id).where(
                        ConversationMessage.session_id == consented_session
                    )
                )
            )
        ).all()
        assert len(audit) == 3


def test_conversation_context_is_limited_and_passed_to_provider(
    client: TestClient,
    consented_session: str,
) -> None:
    provider = ScriptedProvider(
        ProviderConversationResult(assistant_response="Please tell me more.")
    )
    client.app.state.conversation_provider = provider

    for index in range(6):
        response = client.post(
            f"/api/sessions/{consented_session}/messages",
            json={"content": f"Message {index}"},
        )
        assert response.status_code == 200

    assert len(provider.calls[-1]["conversation_history"]) == 8
    assert provider.calls[-1]["conversation_history"][-1] == {
        "role": "assistant",
        "content": "Please tell me more.",
    }


def test_sensitive_saved_field_is_withheld_from_provider_context(
    client: TestClient,
    consented_session: str,
) -> None:
    sensitive_test_value = "Aadhaar 1234 5678 9012"
    with client.app.state.session_factory() as db:
        draft = db.scalar(
            select(ApplicationDraft).where(
                ApplicationDraft.session_id == consented_session
            )
        )
        assert draft is not None
        draft.application_data = {"address": sensitive_test_value}
        db.commit()

    provider = ScriptedProvider(
        ProviderConversationResult(
            assistant_response="What address should appear on the draft?"
        )
    )
    client.app.state.conversation_provider = provider
    response = client.post(
        f"/api/sessions/{consented_session}/messages",
        json={"content": "Please help me finish the application."},
    )

    assert response.status_code == 200
    assert provider.calls[0]["application_data"]["address"] is None
    assert "address" in provider.calls[0]["missing_fields"]
    assert sensitive_test_value not in str(provider.calls[0])


def test_sensitive_provider_extraction_is_redacted_before_return_and_audit(
    client: TestClient,
    consented_session: str,
) -> None:
    sensitive_test_value = "Aadhaar 1234 5678 9012"
    client.app.state.conversation_provider = ScriptedProvider(
        ProviderConversationResult(
            assistant_response="I will ask for the correct information.",
            extracted_fields=[
                _field(
                    "full_name",
                    sensitive_test_value,
                    "Aadhaar 1234 5678 9012",
                )
            ],
        )
    )

    response = client.post(
        f"/api/sessions/{consented_session}/messages",
        json={"content": "Please continue with my draft."},
    )

    assert response.status_code == 200
    assert sensitive_test_value not in response.text
    assert response.json()["extracted_fields"][0]["value"] == "[redacted]"
    with client.app.state.session_factory() as db:
        records = db.scalars(select(ConversationExtraction)).all()
        assert all(sensitive_test_value not in record.value for record in records)


def test_provider_sensitive_request_is_replaced_with_safe_prompt(
    client: TestClient,
    consented_session: str,
) -> None:
    client.app.state.conversation_provider = ScriptedProvider(
        ProviderConversationResult(
            assistant_response="Please tell me your Aadhaar number.",
            next_question="What is your PIN?",
            next_question_field="full_name",
        )
    )

    response = client.post(
        f"/api/sessions/{consented_session}/messages",
        json={"content": "Please continue with my draft."},
    )

    assert response.status_code == 200
    assert "Please tell me your Aadhaar number" not in response.text
    assert response.json()["assistant_response"].startswith("Please do not share")
    assert response.json()["next_question"] == "What is your full name?"


def test_invalid_extracted_value_is_not_saved_and_is_reported(
    client: TestClient,
    consented_session: str,
) -> None:
    provider = ScriptedProvider(
        ProviderConversationResult(
            assistant_response="Please check the mobile number.",
            extracted_fields=[
                _field(
                    "mobile_number",
                    "123",
                    "my number is 123",
                )
            ],
        )
    )
    client.app.state.conversation_provider = provider

    response = client.post(
        f"/api/sessions/{consented_session}/messages",
        json={"content": "my number is 123"},
    )

    assert response.status_code == 200
    result = response.json()
    assert result["application"]["application_data"]["mobile_number"] is None
    assert "mobile_number" in result["validation_errors"]
    assert "mobile_number" in result["needs_clarification"]


def test_age_is_never_accepted_as_date_of_birth(
    client: TestClient,
    consented_session: str,
) -> None:
    client.app.state.conversation_provider = ScriptedProvider(
        ProviderConversationResult(
            assistant_response="Please tell me your complete date of birth.",
            extracted_fields=[
                _field(
                    "date_of_birth",
                    "1981-01-01",
                    "I am 45 years old",
                )
            ],
        )
    )

    response = client.post(
        f"/api/sessions/{consented_session}/messages",
        json={"content": "I am 45 years old"},
    )

    assert response.status_code == 200
    result = response.json()
    assert result["application_data"]["date_of_birth"] is None
    assert "date_of_birth" in result["validation_errors"]


def test_correction_updates_existing_value_but_requires_user_confirmation(
    client: TestClient,
    consented_session: str,
) -> None:
    session_id = consented_session
    saved = client.patch(
        f"/api/sessions/{session_id}/application",
        json={
            "data": {"full_name": "Lakshmi"},
            "confirmed_fields": ["full_name"],
        },
    )
    assert saved.status_code == 200
    provider = ScriptedProvider(
        ProviderConversationResult(
            assistant_response="I corrected your name.",
            extracted_fields=[
                _field(
                    "full_name",
                    "Lakshmi Devi",
                    "My name is actually Lakshmi Devi",
                    status="updated",
                )
            ],
        )
    )
    client.app.state.conversation_provider = provider

    response = client.post(
        f"/api/sessions/{session_id}/messages",
        json={"content": "My name is actually Lakshmi Devi"},
    )

    assert response.status_code == 200
    result = response.json()
    assert result["application"]["application_data"]["full_name"] == "Lakshmi Devi"
    assert "full_name" in result["needs_confirmation"]
    assert result["application"]["approval_status"] == "not_approved"


def test_ambiguous_overwrite_is_not_applied(
    client: TestClient,
    consented_session: str,
) -> None:
    session_id = consented_session
    client.patch(
        f"/api/sessions/{session_id}/application",
        json={"data": {"city": "Pollachi"}},
    )
    client.app.state.conversation_provider = ScriptedProvider(
        ProviderConversationResult(
            assistant_response="Could you clarify the town?",
            extracted_fields=[_field("city", "Anaimalai", "near Anaimalai")],
        )
    )

    response = client.post(
        f"/api/sessions/{session_id}/messages",
        json={"content": "I live near Anaimalai"},
    )

    assert response.status_code == 200
    assert response.json()["application"]["application_data"]["city"] == "Pollachi"
    assert response.json()["needs_clarification"] == ["city"]


def test_user_requested_removal_clears_value_and_confirmation(
    client: TestClient,
    consented_session: str,
) -> None:
    session_id = consented_session
    client.patch(
        f"/api/sessions/{session_id}/application",
        json={
            "data": {"full_name": "Lakshmi"},
            "confirmed_fields": ["full_name"],
        },
    )
    client.app.state.conversation_provider = ScriptedProvider(
        ProviderConversationResult(
            assistant_response="I removed that name from the draft.",
            removed_fields=["full_name"],
        )
    )

    response = client.post(
        f"/api/sessions/{session_id}/messages",
        json={"content": "Please remove my name."},
    )

    assert response.status_code == 200
    assert response.json()["removed_fields"] == ["full_name"]
    assert response.json()["application"]["application_data"]["full_name"] is None
    assert "full_name" not in response.json()["application"]["confirmed_fields"]


def test_sensitive_values_are_redacted_before_provider_and_persistence(
    client: TestClient,
    consented_session: str,
) -> None:
    message = "My OTP is 123456 and my Aadhaar is 1234 5678 9012."
    provider = ScriptedProvider(
        ProviderConversationResult(
            assistant_response="Please do not share private codes."
        )
    )
    client.app.state.conversation_provider = provider

    response = client.post(
        f"/api/sessions/{consented_session}/messages",
        json={"content": message},
    )

    assert response.status_code == 200
    passed_to_provider = str(provider.calls[0]["message"])
    assert "123456" not in passed_to_provider
    assert "1234 5678 9012" not in passed_to_provider
    assert "123456" not in response.text
    history = client.get(
        f"/api/sessions/{consented_session}/messages"
    ).json()["messages"]
    assert "123456" not in str(history)
    assert "1234 5678 9012" not in str(history)
    assert "do not share" in response.json()["assistant_response"].lower()


def test_unsupported_language_response_is_not_persisted(
    client: TestClient,
    consented_session: str,
) -> None:
    client.app.state.conversation_provider = ScriptedProvider(
        ProviderConversationResult(
            assistant_response="Language is not supported.",
            language_supported=False,
        )
    )

    response = client.post(
        f"/api/sessions/{consented_session}/messages",
        json={"content": "வணக்கம்"},
    )

    assert response.status_code == 422
    history = client.get(f"/api/sessions/{consented_session}/messages").json()
    assert history["messages"] == []


def test_non_demo_provider_cannot_confirm_user_fields(
    client: TestClient,
    consented_session: str,
) -> None:
    client.app.state.conversation_provider = ScriptedProvider(
        ProviderConversationResult(
            assistant_response="Confirmed.",
            confirmed_fields=["full_name"],
        )
    )

    response = client.post(
        f"/api/sessions/{consented_session}/messages",
        json={"content": "Please continue."},
    )

    assert response.status_code == 502
    assert response.json()["detail"]["code"] == "provider_untrusted_confirmation"
    history = client.get(f"/api/sessions/{consented_session}/messages").json()
    assert history["messages"] == []


def test_explanation_intent_does_not_change_application_or_state(
    client: TestClient,
    consented_session: str,
) -> None:
    provider = ScriptedProvider(
        ProviderConversationResult(
            assistant_response="A savings account keeps money available for later use.",
            intent="explanation",
        )
    )
    client.app.state.conversation_provider = provider
    session_id = consented_session

    response = client.post(
        f"/api/sessions/{session_id}/messages",
        json={"content": "What is a savings account?"},
    )

    assert response.status_code == 200
    assert response.json()["extracted_values"] == {}
    assert response.json()["application"]["application_data"]["full_name"] is None
    assert response.json()["conversation_stage"] == "CONSENT_GIVEN"


def test_unsupported_provider_fields_are_rejected_without_saving_message(
    client: TestClient,
    consented_session: str,
) -> None:
    client.app.state.conversation_provider = ScriptedProvider(
        ProviderConversationResult(
            assistant_response="I noted that.",
            extracted_fields=[
                _field("aadhaar_number", "1234", "Aadhaar 1234")
            ],
        )
    )

    response = client.post(
        f"/api/sessions/{consented_session}/messages",
        json={"content": "Aadhaar 1234"},
    )

    assert response.status_code == 502
    assert client.get(
        f"/api/sessions/{consented_session}/messages"
    ).json()["messages"] == []
