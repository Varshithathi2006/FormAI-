import asyncio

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
