"""Ask the judge model whether generated stories add scope beyond the requirement."""

import json

import config
from src.llm import LLMError, get_client, response_text

SEVERITIES = ("material", "minor")

# Structured outputs make the judge's reply follow this JSON schema exactly.
VERDICT_SCHEMA = {
    "type": "object",
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "description": {"type": "string"},
                    "severity": {"type": "string", "enum": list(SEVERITIES)},
                },
                "required": ["description", "severity"],
                "additionalProperties": False,
            },
        },
        "added_scope": {"type": "boolean"},
        "reason": {"type": "string"},
    },
    "required": ["items", "added_scope", "reason"],
    "additionalProperties": False,
}

# Note on temperature: it can't be set to 0. The installed SDK (anthropic 2.x)
# no longer accepts a temperature argument, because the current API version
# rejects sampling parameters on every model, and Claude Sonnet 5.5 rejects
# non-default values in any case. Consistency comes from the itemized
# material/minor verdict instead.


def load_prompt() -> str:
    return config.JUDGE_PROMPT_PATH.read_text(encoding="utf-8")


def stories_only(generated_output: str) -> str:
    """Remove the writer's open_questions so the judge grades only the stories.

    Output that isn't a JSON object is passed through unchanged.
    """
    try:
        data = json.loads(generated_output)
    except (json.JSONDecodeError, TypeError):
        return generated_output
    if not isinstance(data, dict) or "open_questions" not in data:
        return generated_output
    data = {k: v for k, v in data.items() if k != "open_questions"}
    return json.dumps(data, indent=2, ensure_ascii=False)


def parse_verdict(verdict) -> dict:
    """Validate the judge's reply and derive added_scope from its items.

    added_scope is true only when at least one item is material. It is
    recomputed here rather than trusted from the model, so the pass/fail
    decision always follows the item list.
    """
    if not isinstance(verdict, dict):
        raise LLMError("Judge reply is not a JSON object.")
    items = verdict.get("items")
    if not isinstance(items, list):
        raise LLMError("Judge reply is missing an 'items' list.")
    clean = []
    for item in items:
        if not isinstance(item, dict) or item.get("severity") not in SEVERITIES:
            raise LLMError(f"Judge item has no valid severity: {item!r}")
        clean.append({"description": str(item.get("description", "")), "severity": item["severity"]})
    material = [i for i in clean if i["severity"] == "material"]
    return {
        "added_scope": bool(material),
        "items": clean,
        "material": material,
        "minor": [i for i in clean if i["severity"] == "minor"],
        "reason": str(verdict.get("reason", "")),
        "model_flag_disagreed": verdict.get("added_scope") is not bool(material),
    }


def judge_scope(requirement: str, generated_output: str, client=None) -> dict:
    """Return the parsed verdict (see parse_verdict) for one generated output.

    Only the stories are sent to the judge; open_questions are removed first.
    """
    client = client or get_client()
    generated_output = stories_only(generated_output)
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
    return parse_verdict(verdict)
