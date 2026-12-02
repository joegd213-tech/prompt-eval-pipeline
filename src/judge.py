"""Ask the judge model whether generated stories add scope beyond the requirement."""

import json

import config
from src.llm import LLMError, get_client, response_text

# Structured outputs make the judge's reply follow this JSON schema exactly.
VERDICT_SCHEMA = {
    "type": "object",
    "properties": {
        "added_scope": {"type": "boolean"},
        "reason": {"type": "string"},
    },
    "required": ["added_scope", "reason"],
    "additionalProperties": False,
}


def load_prompt() -> str:
    return config.JUDGE_PROMPT_PATH.read_text(encoding="utf-8")


def judge_scope(requirement: str, generated_output: str, client=None) -> dict:
    """Return {"added_scope": bool, "reason": str} for one generated output."""
    client = client or get_client()
    response = client.beta.messages.create(
        model=config.JUDGE_MODEL,
        max_tokens=16000,
        system=load_prompt(),
        output_config={
            "effort": config.JUDGE_EFFORT,
            "format": {"type": "json_schema", "schema": VERDICT_SCHEMA},
        },
        # If the judge model declines for safety reasons, the API retries the
        # same request on a fallback model instead of failing the case.
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        messages=[
            {
                "role": "user",
                "content": (
                    f"<requirement>\n{requirement}\n</requirement>\n\n"
                    f"<stories>\n{generated_output}\n</stories>"
                ),
            }
        ],
    )
    text = response_text(response)
    try:
        verdict = json.loads(text)
    except json.JSONDecodeError as exc:
        raise LLMError(f"Judge returned invalid JSON: {exc}") from exc
    if not isinstance(verdict.get("added_scope"), bool):
        raise LLMError("Judge reply is missing a true/false 'added_scope'.")
    return {"added_scope": verdict["added_scope"], "reason": str(verdict.get("reason", ""))}
