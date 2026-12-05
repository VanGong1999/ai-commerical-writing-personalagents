"""Self-hosted OpenAI-compatible LLM gateway."""

from .client import ChatMessage, ChatResult, LLMGateway, RateLimitedError, StreamChunk
from .embedding import EmbeddingUnavailableError, EmbeddingResponseError
from .settings import GatewaySettings

__all__ = [
    "ChatMessage",
    "ChatResult",
    "LLMGateway",
    "RateLimitedError",
    "StreamChunk",
    "GatewaySettings",
    "EmbeddingUnavailableError",
    "EmbeddingResponseError",
]
