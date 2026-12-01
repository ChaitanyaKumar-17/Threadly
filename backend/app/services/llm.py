"""LLM provider abstraction with config-driven models, retries, and fallback."""

from collections.abc import AsyncIterator, Sequence
from typing import Literal

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import BaseMessage
from langchain_groq import ChatGroq
from pydantic import SecretStr

from app.config import get_settings

LLMRole = Literal["writing", "fast"]


class LLMNotConfiguredError(RuntimeError):
    """Raised when no configured LLM API key is available."""


def _build_groq_model(model_name: str, api_key: str, temperature: float) -> BaseChatModel:
    """Build a ChatGroq instance."""
    return ChatGroq(
        model=model_name,
        api_key=SecretStr(api_key),
        temperature=temperature,
        max_retries=2,
    )


def get_llm(
    role: LLMRole = "writing",
    *,
    model_override: str | None = None,
    fast_model_override: str | None = None,
    temperature: float | None = None,
) -> BaseChatModel:
    """Return a configured LangChain chat model for the given role."""
    settings = get_settings()
    model_id = (
        (model_override or settings.LLM_MODEL)
        if role == "writing"
        else (fast_model_override or settings.LLM_FAST_MODEL)
    )
    temp = temperature if temperature is not None else (0.55 if role == "writing" else 0.1)

    provider = settings.LLM_PROVIDER.lower().strip()
    if provider == "groq":
        if not settings.GROQ_API_KEY:
            raise LLMNotConfiguredError(
                "GROQ_API_KEY is not set. Add it to .env to run LLM calls."
            )
        primary = _build_groq_model(model_id, settings.GROQ_API_KEY, temp)
        if (
            settings.FALLBACK_PROVIDER.lower().strip() == "groq"
            and settings.FALLBACK_MODEL
            and settings.GROQ_API_KEY
        ):
            fallback = _build_groq_model(settings.FALLBACK_MODEL, settings.GROQ_API_KEY, temp)
            return primary.with_fallbacks([fallback])  # type: ignore[return-value]
        return primary

    raise LLMNotConfiguredError(f"Unsupported LLM_PROVIDER: {settings.LLM_PROVIDER}")


def _extract_text(content: object) -> str:
    """Normalize LangChain message content into plain text."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and "text" in item:
                parts.append(str(item["text"]))
        return "".join(parts)
    return str(content or "")


async def invoke_llm(
    role: LLMRole,
    messages: Sequence[BaseMessage],
    *,
    model_override: str | None = None,
    fast_model_override: str | None = None,
    temperature: float | None = None,
) -> str:
    """Invoke the configured LLM and return plain text."""
    llm = get_llm(
        role,
        model_override=model_override,
        fast_model_override=fast_model_override,
        temperature=temperature,
    )
    response = await llm.ainvoke(list(messages))
    return _extract_text(response.content)


async def stream_llm(
    role: LLMRole,
    messages: Sequence[BaseMessage],
    *,
    model_override: str | None = None,
    fast_model_override: str | None = None,
    temperature: float | None = None,
) -> AsyncIterator[str]:
    """Stream text deltas from the configured LLM."""
    llm = get_llm(
        role,
        model_override=model_override,
        fast_model_override=fast_model_override,
        temperature=temperature,
    )
    async for chunk in llm.astream(list(messages)):
        delta = _extract_text(chunk.content)
        if delta:
            yield delta
