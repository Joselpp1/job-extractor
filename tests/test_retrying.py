"""Tests for RetryingProvider. No real waiting and no network."""

import pytest
from pydantic import BaseModel

from app.providers.base import (
    LLMProvider,
    LLMProviderError,
    LLMProviderTemporaryError,
)
from app.providers.retrying import RetryingProvider

VALID_JSON = '{"title": "Backend Developer"}'


class SequenceProvider(LLMProvider):
    """Fake provider that returns or raises each outcome in order."""

    def __init__(self, outcomes: list) -> None:
        self._outcomes = list(outcomes)
        self.calls = 0

    def generate_json(self, prompt: str, schema: type[BaseModel]) -> str:
        self.calls += 1
        outcome = self._outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def make_provider(outcomes: list, **kwargs):
    inner = SequenceProvider(outcomes)
    sleeps: list[float] = []
    provider = RetryingProvider(
        inner,
        sleep=sleeps.append,
        rand=lambda low, high: high,  # deterministic: always the maximum delay
        **kwargs,
    )
    return provider, inner, sleeps


def temporary() -> LLMProviderTemporaryError:
    return LLMProviderTemporaryError("service unavailable")


def test_returns_immediately_on_success():
    provider, inner, sleeps = make_provider([VALID_JSON])
    assert provider.generate_json("prompt", BaseModel) == VALID_JSON
    assert inner.calls == 1
    assert sleeps == []


def test_retries_temporary_error_then_succeeds():
    provider, inner, sleeps = make_provider([temporary(), VALID_JSON])
    assert provider.generate_json("prompt", BaseModel) == VALID_JSON
    assert inner.calls == 2
    assert sleeps == [1.0]


def test_gives_up_after_max_attempts():
    provider, inner, sleeps = make_provider([temporary() for _ in range(3)])
    with pytest.raises(LLMProviderTemporaryError):
        provider.generate_json("prompt", BaseModel)
    assert inner.calls == 3
    assert sleeps == [1.0, 2.0]


def test_does_not_retry_permanent_error():
    provider, inner, sleeps = make_provider([LLMProviderError("bad request")])
    with pytest.raises(LLMProviderError):
        provider.generate_json("prompt", BaseModel)
    assert inner.calls == 1
    assert sleeps == []


def test_delay_is_capped_at_max_delay():
    provider, _, sleeps = make_provider(
        [temporary() for _ in range(6)], max_attempts=6
    )
    with pytest.raises(LLMProviderTemporaryError):
        provider.generate_json("prompt", BaseModel)
    assert sleeps == [1.0, 2.0, 4.0, 8.0, 8.0]


def test_temporary_error_is_still_an_llm_provider_error():
    # main.py's 502 handler catches LLMProviderError, so it must also cover this one.
    assert issubclass(LLMProviderTemporaryError, LLMProviderError)


def test_rejects_invalid_max_attempts():
    with pytest.raises(ValueError):
        RetryingProvider(SequenceProvider([]), max_attempts=0)