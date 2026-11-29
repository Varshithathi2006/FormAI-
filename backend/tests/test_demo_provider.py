import asyncio

import pytest

from app.providers.llm.demo import DemoConversationProvider


def test_demo_provider_extracts_hindi_name_and_requests_readback() -> None:
    provider = DemoConversationProvider()

    result = asyncio.run(
        provider.process_message(
            message="मेरा नाम डेमो किसान है",
            language="hi",
            application_data={},
            missing_fields=["full_name"],
            needs_confirmation=[],
            conversation_history=[],
        )
    )

    assert result.extracted_fields[0].field_name == "full_name"
    assert result.extracted_fields[0].value == "डेमो किसान"
    assert "क्या यह सही है?" in result.assistant_response
    assert result.next_question_field == "full_name"


def test_demo_provider_accepts_spoken_confirmation_then_asks_next_field() -> None:
    provider = DemoConversationProvider()

    result = asyncio.run(
        provider.process_message(
            message="हाँ",
            language="hi",
            application_data={"full_name": "डेमो किसान"},
            missing_fields=["date_of_birth", "mobile_number"],
            needs_confirmation=["full_name"],
            conversation_history=[{"role": "assistant", "content": "Read-back"}],
        )
    )

    assert result.confirmed_fields == ["full_name"]
    assert result.next_question_field == "date_of_birth"
    assert "जन्मतिथि" in result.assistant_response


def test_demo_provider_applies_an_explicit_correction() -> None:
    provider = DemoConversationProvider()

    result = asyncio.run(
        provider.process_message(
            message="Actually, my name is Updated Demo",
            language="en",
            application_data={"full_name": "Original Demo"},
            missing_fields=["date_of_birth"],
            needs_confirmation=["full_name"],
            conversation_history=[{"role": "assistant", "content": "Read-back"}],
        )
    )

    assert result.extracted_fields[0].field_name == "full_name"
    assert result.extracted_fields[0].value == "Updated Demo"
    assert result.extracted_fields[0].status == "updated"
    assert result.next_question_field == "full_name"
    assert "Updated Demo" in result.assistant_response


def _process(
    message: str,
    *,
    application_data: dict[str, object] | None = None,
):
    return asyncio.run(
        DemoConversationProvider().process_message(
            message=message,
            language="en",
            application_data=application_data or {},
            missing_fields=[
                "full_name",
                "date_of_birth",
                "mobile_number",
                "address",
                "city",
                "state",
                "occupation",
                "account_type",
            ],
            needs_confirmation=[],
            conversation_history=[],
        )
    )


def test_demo_provider_extracts_multiple_labeled_fields_from_one_message() -> None:
    result = _process(
        "My full name is Demo User and my date of birth is 11/11/2006, "
        "mobile number is 9360 445442, address is 44 Demo Road, "
        "city is Chennai, state is Tamil Nadu, occupation is engineering, "
        "account type is savings account."
    )

    assert {
        field.field_name: field.value
        for field in result.extracted_fields
    } == {
        "full_name": "Demo User",
        "date_of_birth": "2006-11-11",
        "mobile_number": "9360445442",
        "address": "44 Demo Road",
        "city": "Chennai",
        "state": "Tamil Nadu",
        "occupation": "engineering",
        "account_type": "savings",
    }


def test_demo_provider_extracts_city_and_occupation_cleanly_before_savings_clause() -> None:
    result = _process(
        "My full name is Demo User. My date of birth is 2000-01-02. "
        "My mobile number is 9360445442. My address is 44 Test Street. "
        "My city or town is Chennai. My state is Tamil Nadu. "
        "My occupation is engineering. I want a savings account."
    )

    fields = {field.field_name: field.value for field in result.extracted_fields}
    assert fields["full_name"] == "Demo User"
    assert fields["date_of_birth"] == "2000-01-02"
    assert fields["mobile_number"] == "9360445442"
    assert fields["address"] == "44 Test Street"
    assert fields["city"] == "Chennai"
    assert fields["state"] == "Tamil Nadu"
    assert fields["occupation"] == "engineering"
    assert fields["account_type"] == "savings"


def test_demo_provider_keeps_valid_partial_fields_when_date_is_unclear() -> None:
    result = _process(
        "My full name is Demo User, date of birth is 11 [unclear] 2006, "
        "mobile number is 9360 445442, occupation is engineering, "
        "account type is savings."
    )

    fields = {field.field_name: field for field in result.extracted_fields}
    assert fields["full_name"].value == "Demo User"
    assert fields["mobile_number"].value == "9360445442"
    assert fields["occupation"].value == "engineering"
    assert fields["account_type"].value == "savings"
    assert fields["date_of_birth"].needs_clarification is True
    assert fields["date_of_birth"].value == "11 [unclear] 2006"
    assert "address" not in fields
    assert "city" not in fields
    assert "state" not in fields


def test_demo_provider_extracts_name_and_spaced_mobile_from_partial_message() -> None:
    result = _process(
        "My name is Demo User and my mobile number is 9360 445442."
    )

    assert {
        field.field_name: field.value
        for field in result.extracted_fields
    } == {
        "full_name": "Demo User",
        "mobile_number": "9360445442",
    }


def test_demo_provider_marks_corrected_existing_value_as_updated() -> None:
    result = _process(
        "Actually, my full name is Updated Demo.",
        application_data={"full_name": "Original Demo"},
    )

    assert len(result.extracted_fields) == 1
    assert result.extracted_fields[0].field_name == "full_name"
    assert result.extracted_fields[0].value == "Updated Demo"
    assert result.extracted_fields[0].status == "updated"


@pytest.mark.parametrize(
    ("language", "message", "expected_name", "expected_city", "expected_state"),
    [
        (
            "en",
            "My name is Demo User. My city is Chennai. My state is Tamil Nadu.",
            "Demo User",
            "Chennai",
            "Tamil Nadu",
        ),
        (
            "ta",
            "என் பெயர் மாதிரி பயனர். நகரம் சென்னை. மாநிலம் தமிழ்நாடு.",
            "மாதிரி பயனர்",
            "சென்னை",
            "தமிழ்நாடு",
        ),
        (
            "hi",
            "मेरा नाम डेमो उपयोगकर्ता है। शहर चेन्नई। राज्य तमिलनाडु।",
            "डेमो उपयोगकर्ता",
            "चेन्नई",
            "तमिलनाडु",
        ),
        (
            "ml",
            "എന്റെ പേര് മാതൃക ഉപയോക്താവ് ആണ്. നഗരം ചെന്നൈ. സംസ്ഥാനം തമിഴ്നാട്.",
            "മാതൃക ഉപയോക്താവ്",
            "ചെന്നൈ",
            "തമിഴ്നാട്",
        ),
        (
            "te",
            "నా పేరు నమూనా వినియోగదారు. నగరం చెన్నై. రాష్ట్రం తమిళనాడు.",
            "నమూనా వినియోగదారు",
            "చెన్నై",
            "తమిళనాడు",
        ),
    ],
)
def test_demo_provider_extracts_labeled_fields_in_priority_languages(
    language: str,
    message: str,
    expected_name: str,
    expected_city: str,
    expected_state: str,
) -> None:
    result = asyncio.run(
        DemoConversationProvider().process_message(
            message=message,
            language=language,
            application_data={},
            missing_fields=[
                "full_name",
                "date_of_birth",
                "mobile_number",
                "address",
                "city",
                "state",
                "occupation",
                "account_type",
            ],
            needs_confirmation=[],
            conversation_history=[],
        )
    )

    assert {
        field.field_name: field.value
        for field in result.extracted_fields
    } == {
        "full_name": expected_name,
        "city": expected_city,
        "state": expected_state,
    }
