"""Project settings.

Model IDs were checked against Anthropic's models overview
(https://platform.claude.com/docs/en/about-claude/models/overview) on 2026-12-02.
"""

from pathlib import Path

# Model that writes the user stories (current Claude Haiku).
GENERATOR_MODEL = "claude-haiku-5-5"

# Model that grades the stories for added scope (current Claude Sonnet).
JUDGE_MODEL = "claude-sonnet-5-5"

# How hard each model thinks. Set explicitly so eval runs are repeatable even if
# the API's defaults change.
GENERATOR_EFFORT = "medium"
JUDGE_EFFORT = "high"

# Share of cases that must pass for the eval run to succeed (exit code 0).
PASS_THRESHOLD = 0.9

# Minimum acceptance criteria per story.
MIN_ACCEPTANCE_CRITERIA = 3

# Paths
ROOT = Path(__file__).resolve().parent
GENERATOR_PROMPT_PATH = ROOT / "prompts" / "user_story_prompt.md"
JUDGE_PROMPT_PATH = ROOT / "prompts" / "judge_prompt.md"
CASES_PATH = ROOT / "evals" / "cases.json"
REPORT_PATH = ROOT / "results" / "report.md"
