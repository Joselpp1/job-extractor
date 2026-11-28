import os

from dotenv import load_dotenv
from google import genai
from google.genai import errors, types
from pydantic import BaseModel

from app.providers.base import LLMProvider, LLMProviderError, LLMProviderTemporaryError

DEFAULT_MODEL = "gemini-3.5-flash-lite"

# Server-side failures that usually go away if we try again later.
TEMPORARY_STATUS_CODES = frozenset({500, 503, 504})


def is_temporary_status(code: int | None) -> bool:
    """Return True when an HTTP status code means a temporary server failure."""
    return code in TEMPORARY_STATUS_CODES


class GeminiProvider(LLMProvider):
    def __init__(self, api_key: str, model: str = DEFAULT_MODEL) -> None:
        self._client = genai.Client(api_key=api_key)
        self._model = model

    @classmethod
    def from_env(cls) -> "GeminiProvider":
        """Build the provider from the GEMINI_API_KEY and GEMINI_MODEL variables."""
        load_dotenv()
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise LLMProviderError("GEMINI_API_KEY is not set. Add it to your .env file.")
        return cls(api_key=api_key, model=os.getenv("GEMINI_MODEL", DEFAULT_MODEL))

    def generate_json(self, prompt: str, schema: type[BaseModel]) -> str:
        try:
            response = self._client.models.generate_content(
                model=self._model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=schema,
                ),
            )
        except errors.APIError as exc:
            if is_temporary_status(exc.code):
                raise LLMProviderTemporaryError(f"Gemini temporary error: {exc}") from exc
            raise LLMProviderError(f"Gemini API error: {exc}") from exc

        if not response.text:
            raise LLMProviderError("Gemini returned an empty response.")
        return response.text