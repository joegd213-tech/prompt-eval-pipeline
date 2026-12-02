"""Shared helpers for calling the Claude API."""

import os

import anthropic
from dotenv import load_dotenv


class LLMError(RuntimeError):
    """The model call finished but did not produce usable text."""


def get_client() -> anthropic.Anthropic:
    """Build an API client from ANTHROPIC_API_KEY.

    A local .env file is loaded if present. Values already set in the
    environment win over the .env file.
    """
    load_dotenv()
    api_key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not api_key:
        raise LLMError(
            "ANTHROPIC_API_KEY is not set. Set it as an environment variable, "
            "or copy .env.example to .env and fill it in."
        )
    return anthropic.Anthropic(api_key=api_key)


def response_text(response) -> str:
    """Return the text of a response, or raise if the model stopped early."""
    if response.stop_reason == "refusal":
        details = getattr(response, "stop_details", None)
        category = getattr(details, "category", None) if details else None
        raise LLMError(f"Model refused the request (category: {category}).")
    if response.stop_reason == "max_tokens":
        raise LLMError("Model hit max_tokens before finishing its answer.")
    return "".join(b.text for b in response.content if b.type == "text").strip()
