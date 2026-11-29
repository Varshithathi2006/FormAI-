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
