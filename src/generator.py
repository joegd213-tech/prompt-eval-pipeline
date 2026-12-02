"""Turn one business requirement into user stories using the generator model."""

import config
from src.llm import get_client, response_text


def load_prompt() -> str:
    return config.GENERATOR_PROMPT_PATH.read_text(encoding="utf-8")


def generate_stories(requirement: str, client=None) -> str:
    """Return the model's raw output for one requirement.

    The output is returned as-is, without cleanup, so the checks in
    src/checks.py see exactly what the model produced.
    """
    client = client or get_client()
    response = client.messages.create(
        model=config.GENERATOR_MODEL,
        max_tokens=16000,
        system=load_prompt(),
        output_config={"effort": config.GENERATOR_EFFORT},
        messages=[
            {
                "role": "user",
                "content": f"<requirement>\n{requirement}\n</requirement>",
            }
        ],
    )
    return response_text(response)


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        sys.exit('Usage: python -m src.generator "<business requirement>"')
    print(generate_stories(" ".join(sys.argv[1:])))
