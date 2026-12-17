import json
import logging
import time
from typing import Any, Optional
from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


class LLMService:
    """
    Configurable LLM gateway supporting Azure OpenAI and OpenAI with structured JSON output
    and graceful deterministic fallback when credentials are missing or API calls fail.
    """

    def __init__(self) -> None:
        self.mode = settings.llm_mode
        self._client = None
        self._quota_disabled_until: float = 0.0

    def _is_circuit_open(self) -> bool:
        return time.monotonic() < self._quota_disabled_until

    def _trip_circuit_on_fatal_error(self, exc: Exception) -> None:
        msg = str(exc).lower()
        if any(
            token in msg
            for token in (
                "insufficient_quota",
                "no credits remaining",
                "exceeded your current quota",
                "invalid_api_key",
                "incorrect api key",
                "error code: 401",
                "error code: 429",
            )
        ):
            self._quota_disabled_until = time.monotonic() + 300.0
            logger.warning(
                "LLM provider unavailable due to quota/auth (%s); enabling fast deterministic fallback for 5 minutes.",
                exc,
            )
        else:
            logger.warning("LLM call failed (%s); falling back cleanly.", exc)

    def _get_client(self):
        if self._is_circuit_open():
            return None
        if self._client is not None:
            return self._client
        try:
            if self.mode == "azure_openai":
                from openai import AzureOpenAI

                self._client = AzureOpenAI(
                    api_key=settings.AZURE_OPENAI_API_KEY,
                    azure_endpoint=settings.AZURE_OPENAI_ENDPOINT,
                    api_version=settings.AZURE_OPENAI_API_VERSION,
                    timeout=10.0,
                    max_retries=0,
                )
            elif self.mode == "openai":
                from openai import OpenAI

                self._client = OpenAI(
                    api_key=settings.OPENAI_API_KEY,
                    timeout=10.0,
                    max_retries=0,
                )
        except Exception as exc:
            logger.warning("Failed to initialize OpenAI client: %s", exc)
            self._client = None
        return self._client

    def generate_text(
        self,
        system_prompt: str,
        user_prompt: str,
        fallback_text: str,
        temperature: float = 0.3,
    ) -> tuple[str, str]:
        """Returns (text, mode_used)."""
        client = self._get_client()
        if client is None:
            return fallback_text, "deterministic_fallback"

        model = (
            settings.AZURE_OPENAI_DEPLOYMENT
            if self.mode == "azure_openai"
            else settings.OPENAI_MODEL
        )
        try:
            resp = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=temperature,
                max_tokens=700,
            )
            content = resp.choices[0].message.content or fallback_text
            return content.strip(), self.mode
        except Exception as exc:
            self._trip_circuit_on_fatal_error(exc)
            return fallback_text, "deterministic_fallback"

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        fallback_data: dict[str, Any],
    ) -> tuple[dict[str, Any], str]:
        """Returns (parsed_json_dict, mode_used)."""
        client = self._get_client()
        if client is None:
            return fallback_data, "deterministic_fallback"

        model = (
            settings.AZURE_OPENAI_DEPLOYMENT
            if self.mode == "azure_openai"
            else settings.OPENAI_MODEL
        )
        try:
            resp = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": system_prompt + " Respond with valid JSON only."},
                    {"role": "user", "content": user_prompt},
                ],
                response_format={"type": "json_object"},
                temperature=0.25,
                max_tokens=900,
            )
            raw = resp.choices[0].message.content or ""
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                return parsed, self.mode
        except Exception as exc:
            self._trip_circuit_on_fatal_error(exc)
        return fallback_data, "deterministic_fallback"


llm_service = LLMService()
