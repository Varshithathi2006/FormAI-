from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.models.application import ApplicationDraft
from app.models.session import ApplicationSession
from app.models.session_credential import SessionCredential

SAVINGS_DRAFT = {
    "full_name": "Lakshmi Devi",
    "date_of_birth": "1974-04-15",
    "mobile_number": "+91 9876543210",
    "address": "12 Market Road",
    "city": "Coimbatore",
    "state": "Tamil Nadu",
    "occupation": "Farmer",
    "account_type": "savings",
}


def test_health_checks_database_and_reports_provider_status(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "database": "ok",
        "conversation_provider": "available",
    }


def test_session_create_retrieve_and_update(client: TestClient) -> None:
    created = client.post("/api/sessions", json={"selected_language": "hi"})
    assert created.status_code == 201
    session_id = created.json()["id"]
    assert created.json()["consent_status"] == "pending"
    assert "csrf_token" in created.json()
    session_cookie = next(
        cookie for cookie in client.cookies.jar if cookie.name == "formai_session"
    )
    assert session_cookie.has_nonstandard_attr("HttpOnly")
    assert "formai_session" not in created.text

    retrieved = client.get(f"/api/sessions/{session_id}")
    assert retrieved.status_code == 200
    assert retrieved.json()["selected_language"] == "hi"

    updated = client.patch(
        f"/api/sessions/{session_id}",
        json={"selected_language": "ta"},
    )
    assert updated.status_code == 200
    assert updated.json()["selected_language"] == "ta"


def test_session_endpoints_require_owner_cookie_and_csrf(client: TestClient) -> None:
    first = client.post("/api/sessions", json={"selected_language": "en"}).json()
    second = client.post("/api/sessions", json={"selected_language": "hi"}).json()

    assert client.get(f"/api/sessions/{first['id']}").status_code == 401
    assert client.get(f"/api/sessions/{second['id']}").status_code == 200

    unauthenticated = TestClient(client.app)
    assert unauthenticated.get(f"/api/sessions/{second['id']}").status_code == 401

    missing_csrf = TestClient(client.app)
    csrf_token = missing_csrf.get("/api/csrf").json()["csrf_token"]
    response = missing_csrf.post(
        "/api/sessions",
        json={"selected_language": "en"},
        headers={"X-CSRF-Token": "invalid"},
    )
    assert csrf_token
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "csrf_validation_failed"


def test_expired_session_cookie_is_rejected(client: TestClient) -> None:
    created = client.post("/api/sessions", json={"selected_language": "en"}).json()
    with client.app.state.session_factory() as db:
        credential = db.get(SessionCredential, created["id"])
        assert credential is not None
        credential.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()

    response = client.get(f"/api/sessions/{created['id']}")
    assert response.status_code == 401


def test_invalid_session_language_is_rejected(client: TestClient) -> None:
    response = client.post("/api/sessions", json={"selected_language": "xx"})
    assert response.status_code == 422


def test_consent_is_versioned_and_withdrawal_clears_draft_and_messages(
    client: TestClient,
    consented_session: str,
) -> None:
    session_id = consented_session
    client.patch(
        f"/api/sessions/{session_id}/application",
        json={"data": {"full_name": "Lakshmi"}},
    )
    message_response = client.post(
        f"/api/sessions/{session_id}/messages",
        json={"content": "My name is Lakshmi"},
    )
    assert message_response.status_code == 200

    consent = client.get(f"/api/sessions/{session_id}/consent")
    assert consent.status_code == 200
    assert consent.json()["consent_given"] is True
    assert consent.json()["consent_version"] == "test-consent-v1"

    withdrawal = client.post(
        f"/api/sessions/{session_id}/consent",
        json={"consent_given": False},
    )
    assert withdrawal.status_code == 201
    assert withdrawal.json()["consent_given"] is False
    assert client.get(f"/api/sessions/{session_id}").status_code == 401
    assert client.get(f"/api/sessions/{session_id}/messages").status_code == 401
    with client.app.state.session_factory() as db:
        draft = db.scalar(
            select(ApplicationDraft).where(
                ApplicationDraft.session_id == session_id
            )
        )
        assert draft is not None
        assert draft.application_data == {}
        assert draft.confirmed_fields == []


def test_conversation_messages_persist_and_return_structured_application(
    client: TestClient,
    consented_session: str,
) -> None:
    session_id = consented_session
    response = client.post(
        f"/api/sessions/{session_id}/messages",
        json={"content": "My name is Lakshmi Devi."},
    )
    assert response.status_code == 200
    result = response.json()
    assert result["assistant_response"]
    assert result["extracted_values"] == {"full_name": "Lakshmi Devi"}
    assert result["extracted_fields"][0]["field_name"] == "full_name"
    assert result["field_confidence"]["full_name"] == 0.96
    assert "date_of_birth" in result["missing_fields"]

    history = client.get(f"/api/sessions/{session_id}/messages")
    assert history.status_code == 200
    assert [message["role"] for message in history.json()["messages"]] == [
        "user",
        "assistant",
    ]


def test_blank_form_values_can_be_saved_before_conversation(
    client: TestClient,
    consented_session: str,
) -> None:
    blank_fields = {
        "full_name": "",
        "date_of_birth": "",
        "mobile_number": "",
        "address": "",
        "city": "",
        "state": "",
        "occupation": "",
        "account_type": "",
    }

    response = client.patch(
        f"/api/sessions/{consented_session}/application",
        json={"data": blank_fields, "confirmed_fields": []},
    )

    assert response.status_code == 200
    result = response.json()
    assert set(result["missing_fields"]) == set(blank_fields)
    assert result["validation_errors"] == {}
    assert all(value is None for value in result["application_data"].values())


def test_message_provider_is_not_faked_when_unconfigured(tmp_path) -> None:
    from app.core.config import Settings
    from app.main import create_app
    from fastapi.testclient import TestClient

    config = Settings(
        database_url=f"sqlite:///{(tmp_path / 'no-provider.sqlite').as_posix()}",
        cors_origins="http://localhost:5173",
        llm_provider="none",
    )
    with TestClient(create_app(config)) as test_client:
        csrf = test_client.get("/api/csrf").json()["csrf_token"]
        headers = {"X-CSRF-Token": csrf}
        created = test_client.post(
            "/api/sessions",
            json={"selected_language": "en"},
            headers=headers,
        )
        session_id = created.json()["id"]
        test_client.post(
            f"/api/sessions/{session_id}/consent",
            json={"consent_given": True},
            headers=headers,
        )
        response = test_client.post(
            f"/api/sessions/{session_id}/messages",
            json={"content": "A message that must not be presented as AI output"},
            headers=headers,
        )
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "conversation_provider_unavailable"
    assert "was not submitted" in response.json()["detail"]["message"]


def test_keyless_default_provider_supports_hindi_confirmation_flow(tmp_path) -> None:
    from app.core.config import Settings
    from app.main import create_app
    from fastapi.testclient import TestClient

    config = Settings(
        _env_file=None,
        database_url=f"sqlite:///{(tmp_path / 'keyless-demo.sqlite').as_posix()}",
        cors_origins="http://localhost:5173",
        llm_provider="groq",
        llm_api_key="",
    )
    application = create_app(config)
    with TestClient(application) as test_client:
        csrf = test_client.get("/api/csrf").json()["csrf_token"]
        headers = {"X-CSRF-Token": csrf}
        created = test_client.post(
            "/api/sessions",
            json={"selected_language": "hi"},
            headers=headers,
        )
        session_id = created.json()["id"]
        test_client.post(
            f"/api/sessions/{session_id}/consent",
            json={"consent_given": True},
            headers=headers,
        )
        first = test_client.post(
            f"/api/sessions/{session_id}/messages",
            json={"content": "मेरा नाम डेमो किसान है"},
            headers=headers,
        )
        confirmation = test_client.post(
            f"/api/sessions/{session_id}/messages",
            json={"content": "हाँ"},
            headers=headers,
        )

    assert first.status_code == 200
    assert first.json()["extracted_values"]["full_name"] == "डेमो किसान"
    assert "क्या यह सही है?" in first.json()["assistant_response"]
    assert confirmation.status_code == 200
    assert confirmation.json()["application"]["confirmed_fields"] == ["full_name"]
    assert "जन्मतिथि" in confirmation.json()["next_question"]
    assert application.state.conversation_provider.mode == "demo"


def test_explicit_demo_provider_is_healthy_and_processes_messages(tmp_path) -> None:
    from app.core.config import Settings
    from app.main import create_app
    from fastapi.testclient import TestClient

    config = Settings(
        _env_file=None,
        database_url=f"sqlite:///{(tmp_path / 'explicit-demo.sqlite').as_posix()}",
        cors_origins="http://localhost:5173",
        llm_provider="demo",
        llm_api_key="",
    )
    application = create_app(config)
    with TestClient(application) as test_client:
        csrf = test_client.get("/api/csrf").json()["csrf_token"]
        headers = {"X-CSRF-Token": csrf}
        created = test_client.post(
            "/api/sessions",
            json={"selected_language": "en"},
            headers=headers,
        )
        session_id = created.json()["id"]
        test_client.post(
            f"/api/sessions/{session_id}/consent",
            json={"consent_given": True},
            headers=headers,
        )
        response = test_client.post(
            f"/api/sessions/{session_id}/messages",
            json={"content": "My name is Demo User"},
            headers=headers,
        )
        health = test_client.get("/api/health")

    assert health.json()["conversation_provider"] == "demo"
    assert response.status_code == 200
    assert response.json()["extracted_values"]["full_name"] == "Demo User"
    assert application.state.conversation_provider.mode == "demo"


@pytest.mark.parametrize(
    (
        "language",
        "message",
        "expected_name",
        "expected_address",
        "expected_city",
        "expected_state",
        "expected_occupation",
        "correction",
        "expected_corrected_name",
        "readback_text",
    ),
    [
        (
            "en",
            "My name is Demo User. My date of birth is 15/04/1998. "
            "My mobile number is 9876543210. My address is 12 Demo Road. "
            "My city is Chennai. My state is Tamil Nadu. "
            "My occupation is teaching. My account type is savings.",
            "Demo User",
            "12 Demo Road",
            "Chennai",
            "Tamil Nadu",
            "teaching",
            "Actually, my name is Updated Demo User.",
            "Updated Demo User",
            "Is that correct?",
        ),
        (
            "ta",
            "என் பெயர் மாதிரி பயனர். பிறந்த தேதி 15/04/1998. "
            "கைபேசி எண் 9876543210. என் முகவரி 12 மாதிரி சாலை. "
            "நகரம் சென்னை. மாநிலம் தமிழ்நாடு. தொழில் கற்பித்தல். "
            "கணக்கு வகை சேமிப்பு.",
            "மாதிரி பயனர்",
            "12 மாதிரி சாலை",
            "சென்னை",
            "தமிழ்நாடு",
            "கற்பித்தல்",
            "திருத்தம் என் பெயர் புதுப்பிக்கப்பட்ட பயனர்.",
            "புதுப்பிக்கப்பட்ட பயனர்",
            "இது சரியா?",
        ),
        (
            "hi",
            "मेरा नाम डेमो उपयोगकर्ता है। जन्मतिथि 15/04/1998। "
            "मोबाइल नंबर 9876543210। मेरा पता 12 नमूना सड़क। "
            "शहर चेन्नई। राज्य तमिलनाडु। पेशा शिक्षक। "
            "खाते का प्रकार बचत खाता।",
            "डेमो उपयोगकर्ता",
            "12 नमूना सड़क",
            "चेन्नई",
            "तमिलनाडु",
            "शिक्षक",
            "असल में मेरा नाम संशोधित उपयोगकर्ता है।",
            "संशोधित उपयोगकर्ता",
            "क्या यह सही है?",
        ),
        (
            "ml",
            "എന്റെ പേര് മാതൃക ഉപയോക്താവ് ആണ്. ജനനത്തീയതി 15/04/1998. "
            "മൊബൈൽ നമ്പർ 9876543210. എന്റെ വിലാസം 12 മാതൃക റോഡ്. "
            "നഗരം ചെന്നൈ. സംസ്ഥാനം തമിഴ്നാട്. തൊഴിൽ അധ്യാപനം. "
            "അക്കൗണ്ട് തരം സേവിംഗ്സ്.",
            "മാതൃക ഉപയോക്താവ്",
            "12 മാതൃക റോഡ്",
            "ചെന്നൈ",
            "തമിഴ്നാട്",
            "അധ്യാപനം",
            "തിരുത്ത് എന്റെ പേര് പുതുക്കിയ ഉപയോക്താവ് ആണ്.",
            "പുതുക്കിയ ഉപയോക്താവ്",
            "ശരിയാണോ?",
        ),
        (
            "te",
            "నా పేరు నమూనా వినియోగదారు. పుట్టిన తేదీ 15/04/1998. "
            "మొబైల్ నంబర్ 9876543210. నా చిరునామా 12 నమూనా రోడ్. "
            "నగరం చెన్నై. రాష్ట్రం తమిళనాడు. వృత్తి బోధన. "
            "ఖాతా రకం పొదుపు.",
            "నమూనా వినియోగదారు",
            "12 నమూనా రోడ్",
            "చెన్నై",
            "తమిళనాడు",
            "బోధన",
            "సవరణ నా పేరు నవీకరించిన వినియోగదారు.",
            "నవీకరించిన వినియోగదారు",
            "సరైనదా?",
        ),
    ],
)
def test_keyless_multilingual_conversation_extracts_persists_and_corrects(
    tmp_path,
    language: str,
    message: str,
    expected_name: str,
    expected_address: str,
    expected_city: str,
    expected_state: str,
    expected_occupation: str,
    correction: str,
    expected_corrected_name: str,
    readback_text: str,
) -> None:
    from app.core.config import Settings
    from app.main import create_app

    config = Settings(
        _env_file=None,
        database_url=f"sqlite:///{(tmp_path / f'{language}-conversation.sqlite').as_posix()}",
        cors_origins="http://localhost:5173",
        llm_provider="groq",
        llm_api_key="",
    )
    application = create_app(config)
    with TestClient(application) as test_client:
        csrf = test_client.get("/api/csrf").json()["csrf_token"]
        headers = {"X-CSRF-Token": csrf}
        created = test_client.post(
            "/api/sessions",
            json={"selected_language": language},
            headers=headers,
        )
        session_id = created.json()["id"]
        consent = test_client.post(
            f"/api/sessions/{session_id}/consent",
            json={"consent_given": True},
            headers=headers,
        )
        extracted = test_client.post(
            f"/api/sessions/{session_id}/messages",
            json={"content": message},
            headers=headers,
        )
        corrected = test_client.post(
            f"/api/sessions/{session_id}/messages",
            json={"content": correction},
            headers=headers,
        )
        persisted = test_client.get(
            f"/api/sessions/{session_id}/application",
            headers=headers,
        )

    assert created.status_code == 201
    assert consent.status_code == 201
    assert application.state.conversation_provider.mode == "demo"
    assert extracted.status_code == 200
    first_result = extracted.json()
    assert first_result["extracted_values"] == {
        "full_name": expected_name,
        "date_of_birth": "1998-04-15",
        "mobile_number": "9876543210",
        "address": expected_address,
        "city": expected_city,
        "state": expected_state,
        "occupation": expected_occupation,
        "account_type": "savings",
    }
    assert readback_text in first_result["assistant_response"]
    assert corrected.status_code == 200
    corrected_result = corrected.json()
    assert corrected_result["extracted_values"]["full_name"] == expected_corrected_name
    assert corrected_result["application"]["application_data"]["full_name"] == expected_corrected_name
    assert corrected_result["application"]["application_data"]["mobile_number"] == "9876543210"
    assert corrected_result["application"]["application_data"]["city"] == expected_city
    assert persisted.status_code == 200
    assert persisted.json()["application_data"]["full_name"] == expected_corrected_name


def test_application_patch_schema_validation_and_approval(
    client: TestClient,
    consented_session: str,
) -> None:
    session_id = consented_session
    schema = client.get(f"/api/sessions/{session_id}/application/schema")
    assert schema.status_code == 200
    assert {field["id"] for field in schema.json()} == set(SAVINGS_DRAFT)

    patch = client.patch(
        f"/api/sessions/{session_id}/application",
        json={"data": SAVINGS_DRAFT},
    )
    assert patch.status_code == 200
    assert patch.json()["application_data"]["date_of_birth"] == "1974-04-15"

    validation = client.post(
        f"/api/sessions/{session_id}/application/validate"
    )
    assert validation.status_code == 200
    assert validation.json()["valid"] is True
    assert validation.json()["field_status"]["full_name"]["status"] == "unconfirmed"

    blocked_approval = client.post(
        f"/api/sessions/{session_id}/application/approve",
        json={"confirmation": True},
    )
    assert blocked_approval.status_code == 409
    assert blocked_approval.json()["detail"]["code"] == "application_not_ready"

    confirmed = client.patch(
        f"/api/sessions/{session_id}/application",
        json={
            "data": {},
            "confirmed_fields": list(SAVINGS_DRAFT),
        },
    )
    assert confirmed.status_code == 200
    approved = client.post(
        f"/api/sessions/{session_id}/application/approve",
        json={"confirmation": True},
    )
    assert approved.status_code == 200
    assert approved.json()["approval_status"] == "approved"
    assert client.get(f"/api/sessions/{session_id}").json()["current_stage"] == "APPROVED"


def test_invalid_application_and_request_data_are_reported(
    client: TestClient,
    consented_session: str,
) -> None:
    session_id = consented_session
    invalid = client.patch(
        f"/api/sessions/{session_id}/application",
        json={"data": {"mobile_number": "123"}},
    )
    assert invalid.status_code == 200
    validation = client.post(f"/api/sessions/{session_id}/application/validate")
    assert validation.json()["field_status"]["mobile_number"]["status"] == "invalid"
    assert "mobile_number" in validation.json()["validation_errors"]

    unsupported_field = client.patch(
        f"/api/sessions/{session_id}/application",
        json={"data": {"aadhaar_number": "not accepted"}},
    )
    assert unsupported_field.status_code == 422
    assert "not accepted" not in str(unsupported_field.json())

    bad_date = client.patch(
        f"/api/sessions/{session_id}/application",
        json={"data": {"date_of_birth": "not-a-date"}},
    )
    assert bad_date.status_code == 422


def test_sensitive_identity_information_is_rejected_from_application_fields(
    client: TestClient,
    consented_session: str,
) -> None:
    sensitive_test_value = "Aadhaar 1234 5678 9012"
    response = client.patch(
        f"/api/sessions/{consented_session}/application",
        json={"data": {"address": sensitive_test_value}},
    )

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "sensitive_information_not_allowed"
    assert response.json()["detail"]["fields"] == ["address"]
    assert sensitive_test_value not in response.text
    current = client.get(
        f"/api/sessions/{consented_session}/application"
    )
    assert current.status_code == 200
    assert current.json()["application_data"]["address"] is None


def test_pdf_requires_approval_then_returns_downloadable_pdf(
    client: TestClient,
    consented_session: str,
) -> None:
    session_id = consented_session
    blocked = client.post(f"/api/sessions/{session_id}/documents/pdf")
    assert blocked.status_code == 409

    client.patch(
        f"/api/sessions/{session_id}/application",
        json={
            "data": SAVINGS_DRAFT,
            "confirmed_fields": list(SAVINGS_DRAFT),
        },
    )
    approved = client.post(
        f"/api/sessions/{session_id}/application/approve",
        json={"confirmation": True},
    )
    assert approved.status_code == 200

    pdf = client.post(f"/api/sessions/{session_id}/documents/pdf")
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF")
    assert pdf.headers["cache-control"] == "no-store"


def test_pdf_embeds_a_script_font_for_tamil_values(
    client: TestClient,
    consented_session: str,
) -> None:
    from pathlib import Path
    import pytest

    font_available = (
        Path("/usr/share/fonts/truetype/noto/NotoSansTamil-Regular.ttf").is_file()
        or Path("C:/Windows/Fonts/Nirmala.ttc").is_file()
    )
    if not font_available:
        pytest.skip("A Tamil-capable system font is not installed.")

    with client.app.state.session_factory() as db:
        session = db.get(ApplicationSession, consented_session)
        assert session is not None
        session.selected_language = "ta"
        db.commit()

    application_data = {
        **SAVINGS_DRAFT,
        "full_name": "மாதிரி பயனர்",
    }
    saved = client.patch(
        f"/api/sessions/{consented_session}/application",
        json={
            "data": application_data,
            "confirmed_fields": list(application_data),
        },
    )
    assert saved.status_code == 200
    approved = client.post(
        f"/api/sessions/{consented_session}/application/approve",
        json={"confirmation": True},
    )
    assert approved.status_code == 200

    pdf = client.post(f"/api/sessions/{consented_session}/documents/pdf")

    assert pdf.status_code == 200
    assert b"[Text not supported by the local PDF font]" not in pdf.content
    assert b"/FontFile2" in pdf.content


def test_session_reset_cascades_and_makes_session_unavailable(
    client: TestClient,
    consented_session: str,
) -> None:
    session_id = consented_session
    client.post(
        f"/api/sessions/{session_id}/messages",
        json={"content": "My name is Lakshmi"},
    )
    reset = client.post(f"/api/sessions/{session_id}/reset")
    assert reset.status_code == 200
    assert reset.json() == {"reset": True}
    assert client.get(f"/api/sessions/{session_id}").status_code == 401
    assert client.get(f"/api/sessions/{session_id}/messages").status_code == 401
