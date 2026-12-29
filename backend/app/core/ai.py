"""Text generation behind one small interface, so providers can be swapped by configuration.

Gemini is implemented first. Anything a model writes about the user is checked by the calling
module against the user's verified facts; this layer only moves text.
"""

import json
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx
import structlog

from app.core.config import get_settings
from app.core.errors import AppError, ServiceUnavailableError

log = structlog.get_logger(__name__)


class AIError(AppError):
    status_code = 502
    code = "ai_error"
    default_message = "The AI provider did not return a usable answer."


@dataclass
class AIResult:
    text: str
    provider: str
    model: str
    input_tokens: int | None = None
    output_tokens: int | None = None

    def json(self) -> Any:
        cleaned = self.text.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.strip("`")
            cleaned = cleaned[cleaned.find("\n") + 1 :] if "\n" in cleaned else cleaned
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError as exc:
            raise AIError("The AI provider returned malformed JSON.") from exc


class AIProvider(Protocol):
    name: str
    model: str

    def generate(
        self, system: str, prompt: str, *, json_output: bool = False, temperature: float = 0.4
    ) -> AIResult: ...


class GeminiProvider:
    name = "gemini"
    base_url = "https://generativelanguage.googleapis.com/v1beta"

    def __init__(self, api_key: str, model: str, client: httpx.Client | None = None) -> None:
        self._key = api_key
        self.model = model
        self._client = client or httpx.Client(timeout=60)

    def generate(
        self, system: str, prompt: str, *, json_output: bool = False, temperature: float = 0.4
    ) -> AIResult:
        config: dict[str, Any] = {"temperature": temperature}
        if json_output:
            config["responseMimeType"] = "application/json"
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": config,
        }
        try:
            response = self._client.post(
                f"{self.base_url}/models/{self.model}:generateContent",
                headers={"x-goog-api-key": self._key},
                json=body,
            )
        except httpx.HTTPError as exc:
            raise AIError("Could not reach the AI provider.") from exc
        if response.status_code in (401, 403):
            raise AIError("The AI provider rejected the API key.", code="ai_auth_failed")
        if response.status_code == 429:
            raise AIError("The AI provider's rate limit or quota was reached.", code="ai_quota")
        if response.status_code >= 400:
            log.warning("ai_http_error", provider=self.name, status=response.status_code)
            raise AIError()
        payload = response.json()
        candidates = payload.get("candidates") or []
        if not candidates:
            raise AIError("The AI provider returned no answer (it may have been blocked).")
        parts = (candidates[0].get("content") or {}).get("parts") or []
        text = "".join(part.get("text", "") for part in parts)
        if not text.strip():
            reason = candidates[0].get("finishReason", "unknown")
            raise AIError(f"The AI provider returned an empty answer ({reason}).")
        usage = payload.get("usageMetadata") or {}
        return AIResult(
            text=text,
            provider=self.name,
            model=self.model,
            input_tokens=usage.get("promptTokenCount"),
            output_tokens=usage.get("candidatesTokenCount"),
        )


@dataclass
class ScriptedProvider:
    """Test double: returns queued answers and records the prompts it was given."""

    answers: list[str]
    name: str = "scripted"
    model: str = "scripted-1"
    prompts: list[tuple[str, str]] = field(default_factory=list)

    def generate(
        self, system: str, prompt: str, *, json_output: bool = False, temperature: float = 0.4
    ) -> AIResult:
        self.prompts.append((system, prompt))
        if not self.answers:
            raise AIError("No scripted answer left.")
        return AIResult(text=self.answers.pop(0), provider=self.name, model=self.model)


def ai_configured() -> bool:
    settings = get_settings()
    return settings.ai_provider == "gemini" and bool(settings.gemini_api_key.get_secret_value())


def get_ai() -> AIProvider:
    """FastAPI dependency. Fails with a clear 503 until a provider key is configured."""
    settings = get_settings()
    key = settings.gemini_api_key.get_secret_value()
    if settings.ai_provider == "gemini" and key:
        return GeminiProvider(key, settings.gemini_model)
    raise ServiceUnavailableError(
        "AI generation is not configured. Set GEMINI_API_KEY on the server.",
        code="ai_not_configured",
    )


def get_optional_ai() -> AIProvider | None:
    try:
        return get_ai()
    except ServiceUnavailableError:
        return None
