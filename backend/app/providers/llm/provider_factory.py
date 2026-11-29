from app.core.config import Settings
from app.providers.llm.base import LanguageModelProvider
from app.providers.llm.demo import DemoConversationProvider
from app.providers.llm.groq import GroqProvider


def create_llm_provider(settings: Settings) -> LanguageModelProvider | None:
    if settings.llm_provider == "none":
        return None
    if settings.llm_provider == "demo":
        return DemoConversationProvider()
    if settings.llm_provider == "groq":
        if not settings.has_llm_api_key:
            return DemoConversationProvider()
        return GroqProvider(settings)
    raise RuntimeError(
        f"Conversation provider '{settings.llm_provider}' is not implemented. "
        "Set FORM_AI_LLM_PROVIDER to 'demo', 'groq', or 'none'."
    )
