from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field

from pydantic_settings import BaseSettings, SettingsConfigDict


class GatewaySettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    minimax_api_key: str = ""
    minimax_base_url: str = "https://api.minimaxi.com/v1"
    minimax_model: str = "MiniMax-M3.1-Flash"
    minimax_reasoning_effort: Literal["low", "medium", "high", "max"] = "low"

    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-flash"
    llm_default_provider: str = "minimax"

    openai_compat_api_key: str = ""
    openai_compat_base_url: str = ""
    openai_compat_model: str = "gpt-4o-mini"

    embedding_base_url: str = ""
    embedding_api_key: str = ""
    embedding_model: str = "text-embedding-3-small"

    llm_context_window_tokens: int = Field(default=32768, ge=512)
    llm_model_context_windows: dict[str, Annotated[int, Field(ge=512)]] = Field(default_factory=dict)
    llm_context_output_reserve_tokens: int = Field(default=8192, ge=1)
    llm_context_safety_margin_tokens: int = Field(default=1024, ge=0)

    request_timeout_s: float = 120.0
