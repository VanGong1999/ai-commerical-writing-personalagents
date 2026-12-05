"""Conservative final-request accounting, shared by API and every gateway attempt.

UTF-8 byte length is deliberately an upper bound for byte-based text tokenizers,
not an exact provider tokenizer. Never infer a deployment's window from a model
name: operators configure actual windows (including local server limits).
"""
from __future__ import annotations

import json
from typing import Any


class ContextBudgetExceeded(ValueError):
    code = 'context_budget_exceeded'
    retryable = False

    def __init__(self, *, estimated: int, available: int, window: int):
        self.estimated_tokens = estimated
        self.available_tokens = available
        self.window_tokens = window
        super().__init__(f'完整请求超出上下文预算（估算输入 {estimated}，可用 {available}，窗口 {window}）；'
                         '原稿与引用已保留，请拆分请求、减少引用或配置更大窗口后重试。')


def request_tokens(payload: dict[str, Any]) -> int:
    # Count all final payload fields: schema, reasoning, names, tool IDs, protocol.
    text = json.dumps(payload, ensure_ascii=False, separators=(',', ':'))
    return len(text.encode('utf-8')) + 256 + 32 * len(payload.get('messages') or [])


def request_budget(settings: Any, model: str, max_tokens: int | None = None) -> dict[str, int]:
    window = settings.llm_model_context_windows.get(model, settings.llm_context_window_tokens)
    reserve = max_tokens if max_tokens is not None else settings.llm_context_output_reserve_tokens
    margin = settings.llm_context_safety_margin_tokens
    return {'windowTokens': window, 'outputTokens': reserve, 'marginTokens': margin,
            'inputTokens': max(0, window - reserve - margin)}


def enforce_request_budget(payload: dict[str, Any], settings: Any) -> dict[str, int]:
    # Set an explicit cap when the caller omitted it, so reserved output is real.
    if payload.get('max_tokens') is None and payload.get('max_completion_tokens') is None:
        payload['max_tokens'] = settings.llm_context_output_reserve_tokens
    output = max(int(payload.get('max_tokens') or 0), int(payload.get('max_completion_tokens') or 0))
    budget = request_budget(settings, str(payload.get('model') or ''), output)
    estimated = request_tokens(payload)
    if output <= 0 or estimated > budget['inputTokens']:
        raise ContextBudgetExceeded(estimated=estimated, available=budget['inputTokens'], window=budget['windowTokens'])
    return budget
