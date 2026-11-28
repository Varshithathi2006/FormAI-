from typing import Protocol

from app.schemas.conversation import ProviderConversationResult


class LanguageModelProvider(Protocol):
    async def process_message(
        self,
        *,
        message: str,
        language: str,
        application_data: dict[str, object],
        missing_fields: list[str],
        needs_confirmation: list[str],
        conversation_history: list[dict[str, str]],
    ) -> ProviderConversationResult:
        """Generate a response and structured extraction without logging user data."""
