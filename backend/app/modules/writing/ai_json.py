import json
from typing import Any

from app.core import usage
from app.core.ai import AIError, AIProvider
from app.core.config import get_settings


def generate_json(
    ai: AIProvider, db: Any, user_id: Any, system: str, prompt: str, purpose: str
) -> tuple[dict[str, Any], str]:
    """Run one metered AI call that must answer with a JSON object."""
    usage.check(db, user_id, ("ai_generate",), get_settings().ai_daily_limit)
    try:
        result = ai.generate(system, prompt, json_output=True, temperature=0.5)
    except AIError:
        usage.record(
            db, user_id, ai.name, "ai_generate", succeeded=False, meta={"purpose": purpose}
        )
        raise
    usage.record(
        db,
        user_id,
        ai.name,
        "ai_generate",
        meta={
            "purpose": purpose,
            "input_tokens": result.input_tokens,
            "output_tokens": result.output_tokens,
        },
    )
    try:
        data = result.json()
    except (ValueError, json.JSONDecodeError) as exc:
        raise AIError("The AI answer was not valid JSON. Try again.") from exc
    if not isinstance(data, dict):
        raise AIError("The AI answer had an unexpected shape. Try again.")
    return data, f"{result.provider}:{result.model}"


def text_field(data: dict[str, Any], key: str, limit: int) -> str | None:
    value = data.get(key)
    return value.strip()[:limit] if isinstance(value, str) and value.strip() else None
