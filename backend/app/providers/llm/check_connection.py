import asyncio
import sys

from app.core.config import settings
from app.providers.llm.groq import GroqProvider, GroqProviderError


async def main() -> int:
    if settings.llm_provider != "groq":
        print("Set FORM_AI_LLM_PROVIDER=groq in backend/.env to test Groq.")
        return 1
    if not settings.has_llm_api_key:
        print("Set FORM_AI_LLM_API_KEY in backend/.env before testing Groq.")
        return 1

    try:
        await GroqProvider(settings).check_connection()
    except GroqProviderError as error:
        print(f"Groq connection failed ({error.code}): {error.message}")
        return 1

    print(f"Groq connection successful. Model: {settings.llm_model}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
