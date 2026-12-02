"""Rule-based checks on the generator's raw output. No API calls."""

import json
import re
from dataclasses import dataclass

import config

TOP_LEVEL_KEYS = {"stories", "open_questions"}  # open_questions is optional
STORY_KEYS = {"title", "story", "acceptance_criteria"}

# "As a [role], I want [goal], so that [benefit]." ("As an" is also accepted.)
STORY_PATTERN = re.compile(
    r"As an? (?P<role>.+?), I want (?P<goal>.+?), so that (?P<benefit>.+?)\.?",
    re.DOTALL,
)

GIVEN = re.compile(r"\bgiven\b", re.IGNORECASE)
WHEN = re.compile(r"\bwhen\b", re.IGNORECASE)
THEN = re.compile(r"\bthen\b", re.IGNORECASE)

# Order the checks appear in reports.
CHECK_NAMES = ["valid_json", "story_format", "min_criteria", "given_when_then"]


@dataclass
class CheckResult:
    passed: bool
    detail: str = ""


def parse_output(raw: str):
    """Parse raw output as JSON. Return (data, error_message)."""
    try:
        return json.loads(raw), ""
    except (json.JSONDecodeError, TypeError) as exc:
        return None, f"not valid JSON: {exc}"


def check_structure(data) -> CheckResult:
    """The output matches {"stories": [{"title", "story", "acceptance_criteria"}],
    "open_questions": [...]}, where open_questions is optional."""
    if not isinstance(data, dict):
        return CheckResult(False, "top level is not a JSON object")
    if "stories" not in data or not set(data.keys()) <= TOP_LEVEL_KEYS:
        return CheckResult(
            False,
            f"top-level keys must be 'stories' and optionally 'open_questions', got {sorted(data.keys())}",
        )
    if "open_questions" in data:
        questions = data["open_questions"]
        if not isinstance(questions, list) or not all(isinstance(q, str) and q.strip() for q in questions):
            return CheckResult(False, "'open_questions' must be a list of non-empty strings")
    stories = data["stories"]
    if not isinstance(stories, list) or not stories:
        return CheckResult(False, "'stories' must be a non-empty list")
    for i, story in enumerate(stories, 1):
        if not isinstance(story, dict):
            return CheckResult(False, f"story {i} is not an object")
        if set(story.keys()) != STORY_KEYS:
            return CheckResult(
                False, f"story {i} keys must be {sorted(STORY_KEYS)}, got {sorted(story.keys())}"
            )
        for key in ("title", "story"):
            if not isinstance(story[key], str) or not story[key].strip():
                return CheckResult(False, f"story {i} '{key}' must be a non-empty string")
        criteria = story["acceptance_criteria"]
        if not isinstance(criteria, list) or not all(
            isinstance(c, str) and c.strip() for c in criteria
        ):
            return CheckResult(False, f"story {i} 'acceptance_criteria' must be a list of non-empty strings")
    return CheckResult(True)


def check_story_format(stories) -> CheckResult:
    """Every story reads "As a [role], I want [goal], so that [benefit]."."""
    bad = [i for i, s in enumerate(stories, 1) if not STORY_PATTERN.fullmatch(s["story"].strip())]
    if bad:
        return CheckResult(False, f"stories not in 'As a / I want / so that' form: {bad}")
    return CheckResult(True)


def check_min_criteria(stories, minimum: int = config.MIN_ACCEPTANCE_CRITERIA) -> CheckResult:
    """Every story has at least `minimum` acceptance criteria."""
    bad = [i for i, s in enumerate(stories, 1) if len(s["acceptance_criteria"]) < minimum]
    if bad:
        return CheckResult(False, f"stories with fewer than {minimum} criteria: {bad}")
    return CheckResult(True)


def is_given_when_then(criterion: str) -> bool:
    """The criterion contains Given, When, and Then as whole words, in that order.

    Each keyword is searched for after the previous one, so an ordinary "then"
    or "when" earlier in the sentence (e.g. "Given I save it and then reopen it,
    when ...") doesn't break the order check.
    """
    g = GIVEN.search(criterion)
    w = WHEN.search(criterion, g.end()) if g else None
    t = THEN.search(criterion, w.end()) if w else None
    return bool(t)


def check_given_when_then(stories) -> CheckResult:
    """Every acceptance criterion is written as Given / When / Then."""
    bad = [
        f"{i}.{j}"
        for i, s in enumerate(stories, 1)
        for j, c in enumerate(s["acceptance_criteria"], 1)
        if not is_given_when_then(c)
    ]
    if bad:
        return CheckResult(False, f"criteria not in Given/When/Then form (story.criterion): {bad}")
    return CheckResult(True)


def run_all_checks(raw: str) -> dict:
    """Run every rule-based check. Returns {check name: CheckResult}.

    If the output is not valid JSON in the expected structure, the other
    checks cannot run and are reported as failed.
    """
    data, error = parse_output(raw)
    structure = CheckResult(False, error) if data is None else check_structure(data)
    if not structure.passed:
        skipped = CheckResult(False, "skipped: output is not valid JSON in the expected structure")
        return {
            "valid_json": structure,
            "story_format": skipped,
            "min_criteria": skipped,
            "given_when_then": skipped,
        }
    stories = data["stories"]
    return {
        "valid_json": structure,
        "story_format": check_story_format(stories),
        "min_criteria": check_min_criteria(stories),
        "given_when_then": check_given_when_then(stories),
    }


def all_passed(results: dict) -> bool:
    return all(r.passed for r in results.values())
