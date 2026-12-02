"""Unit tests for the offline part of src/judge.py. These never call the API."""

import json

import pytest

from src.judge import VERDICT_SCHEMA, parse_verdict, stories_only
from src.llm import LLMError

STORIES = {
    "stories": [
        {
            "title": "Log ticket",
            "story": "As an agent, I want to log a ticket, so that the issue is tracked.",
            "acceptance_criteria": ["Given a, when b, then c."] * 3,
        }
    ]
}


def test_open_questions_are_removed_before_judging():
    output = json.dumps({**STORIES, "open_questions": ["Should the account number be validated?"]})
    sent = stories_only(output)
    assert "open_questions" not in sent
    assert "validated" not in sent
    assert json.loads(sent) == STORIES


def test_output_without_open_questions_is_unchanged():
    output = json.dumps(STORIES)
    assert stories_only(output) == output


def test_invalid_json_is_passed_through():
    output = "```json\n{not json}\n```"
    assert stories_only(output) == output


def test_non_object_json_is_passed_through():
    output = json.dumps(["open_questions"])
    assert stories_only(output) == output


# --- Verdict parsing: material vs minor --------------------------------------------

MATERIAL = {"description": "Adds an email notification", "severity": "material"}
MINOR = {"description": "Criterion confirms the ticket shows status Open", "severity": "minor"}


def verdict(items, added_scope):
    return {"items": items, "added_scope": added_scope, "reason": "test"}


def test_no_items_is_in_scope():
    result = parse_verdict(verdict([], False))
    assert result["added_scope"] is False
    assert result["items"] == [] and result["material"] == [] and result["minor"] == []
    assert result["model_flag_disagreed"] is False


def test_only_minor_items_is_in_scope():
    result = parse_verdict(verdict([MINOR, MINOR], False))
    assert result["added_scope"] is False
    assert len(result["minor"]) == 2
    assert result["material"] == []


def test_one_material_item_is_added_scope():
    result = parse_verdict(verdict([MINOR, MATERIAL], True))
    assert result["added_scope"] is True
    assert result["material"] == [MATERIAL]
    assert result["minor"] == [MINOR]


def test_item_list_overrides_model_flag_when_it_says_added_scope_without_material():
    result = parse_verdict(verdict([MINOR], True))
    assert result["added_scope"] is False
    assert result["model_flag_disagreed"] is True


def test_item_list_overrides_model_flag_when_it_misses_a_material_item():
    result = parse_verdict(verdict([MATERIAL], False))
    assert result["added_scope"] is True
    assert result["model_flag_disagreed"] is True


@pytest.mark.parametrize(
    "bad",
    [
        ["not an object"],
        {"added_scope": False, "reason": "no items key"},
        {"items": "not a list", "added_scope": False, "reason": ""},
        verdict([{"description": "x", "severity": "major"}], True),
        verdict([{"description": "x"}], True),
        verdict(["just a string"], True),
    ],
    ids=["not-object", "missing-items", "items-not-list", "unknown-severity", "missing-severity", "item-not-object"],
)
def test_malformed_verdict_raises(bad):
    with pytest.raises(LLMError):
        parse_verdict(bad)


def test_schema_requires_items_with_material_or_minor():
    assert VERDICT_SCHEMA["required"] == ["items", "added_scope", "reason"]
    severity = VERDICT_SCHEMA["properties"]["items"]["items"]["properties"]["severity"]
    assert severity["enum"] == ["material", "minor"]
