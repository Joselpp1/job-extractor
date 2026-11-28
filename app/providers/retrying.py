"""Retry wrapper for LLM providers: exponential backoff with full jitter."""

import logging
import random
import time
from collections.abc import Callable

from pydantic import BaseModel

from app.providers.base import LLMProvider, LLMProviderTemporaryError

logger = logging.getLogger(__name__)


class RetryingProvider(LLMProvider):
    """Wraps another provider and retries only temporary failures.

    Permanent errors (bad request, invalid API key, etc.) are raised immediately,
    because repeating the same request would fail the same way.
    """

    def __init__(
        self,
        inner: LLMProvider,
        *,
        max_attempts: int = 3,
        base_delay: float = 1.0,
        max_delay: float = 8.0,
        sleep: Callable[[float], None] = time.sleep,
        rand: Callable[[float, float], float] = random.uniform,
    ) -> None:
        if max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")
        self._inner = inner
        self._max_attempts = max_attempts
        self._base_delay = base_delay
        self._max_delay = max_delay
        self._sleep = sleep
        self._rand = rand

    def _backoff_delay(self, retry_index: int) -> float:
        """Full jitter: a random delay between 0 and an exponentially growing cap."""
        cap = min(self._base_delay * 2**retry_index, self._max_delay)
        return self._rand(0, cap)

    def generate_json(self, prompt: str, schema: type[BaseModel]) -> str:
        for attempt in range(1, self._max_attempts + 1):
            try:
                return self._inner.generate_json(prompt, schema)
            except LLMProviderTemporaryError:
                if attempt == self._max_attempts:
                    raise
                delay = self._backoff_delay(attempt - 1)
                logger.warning(
                    "Temporary AI provider error (attempt %d/%d). Retrying in %.1fs.",
                    attempt,
                    self._max_attempts,
                    delay,
                )
                self._sleep(delay)
        raise AssertionError("unreachable")  # the loop always returns or raises