"""Unit tests for src/checks.py using hard-coded outputs. These never call the API."""

import copy
import json

import pytest

from src.checks import (
    all_passed,
    check_given_when_then,
    check_min_criteria,
    check_story_format,
    check_structure,
    is_given_when_then,
    run_all_checks,
)

GOOD = {
    "stories": [
        {
            "title": "Reset password",
            "story": "As an employee, I want to reset my password on the HR portal, so that I can regain access to my account.",
            "acceptance_criteria": [
                "Given I am on the HR portal login page, when I choose to reset my password, then I am shown the password reset form.",
                "Given I am on the password reset form, when I enter a new password and confirm it, then my password is changed.",
                "Given I am on the password reset form, when I leave the new password empty, then the reset is rejected and I am asked to enter a password.",
            ],
        },
        {
            "title": "Log in with new password",
            "story": "As a portal user, I want to log in with my new password, so that I can use the portal again.",
            "acceptance_criteria": [
                "Given my password was reset, when I log in with the new password, then I am signed in.",
                "Given my password was reset, when I log in with the old password, then the login is rejected.",
                "given my password was reset, when I log in, then I see the portal home page.",
            ],
        },
    ]
}


def raw(data) -> str:
    return json.dumps(data)


def modified(**changes):
    """Copy of GOOD with fields of the first story replaced."""
    data = copy.deepcopy(GOOD)
    data["stories"][0].update(changes)
    return data


# --- Good output ---------------------------------------------------------------

def test_good_output_passes_every_check():
    results = run_all_checks(raw(GOOD))
    assert all_passed(results), {k: v.detail for k, v in results.items()}


def test_good_output_with_surrounding_whitespace_passes():
    assert all_passed(run_all_checks("\n  " + raw(GOOD) + "\n"))


# --- JSON and structure ----------------------------------------------------------

@pytest.mark.parametrize(
    "bad_raw",
    [
        "",
        "Here are your stories: " + raw(GOOD),
        "```json\n" + raw(GOOD) + "\n```",
        raw(GOOD)[:-5],
    ],
    ids=["empty", "leading-prose", "code-fence", "truncated"],
)
def test_invalid_json_fails_and_skips_other_checks(bad_raw):
    results = run_all_checks(bad_raw)
    assert not results["valid_json"].passed
    assert not results["story_format"].passed
    assert "skipped" in results["story_format"].detail
    assert not all_passed(results)


@pytest.mark.parametrize(
    "data",
    [
        [],
        {"stories": []},
        {"stories": "not a list"},
        {"user_stories": GOOD["stories"]},
        {"stories": GOOD["stories"], "notes": "extra key"},
        {"stories": ["not an object"]},
    ],
    ids=["top-level-list", "empty-stories", "stories-not-list", "wrong-key", "extra-top-key", "story-not-object"],
)
def test_wrong_structure_fails(data):
    assert not check_structure(data).passed
    assert not run_all_checks(raw(data))["valid_json"].passed


def test_story_missing_key_fails():
    data = copy.deepcopy(GOOD)
    del data["stories"][0]["title"]
    assert not check_structure(data).passed


def test_story_extra_key_fails():
    assert not check_structure(modified(priority="High")).passed


def test_empty_title_fails():
    assert not check_structure(modified(title="  ")).passed


def test_criteria_not_a_list_fails():
    assert not check_structure(modified(acceptance_criteria="Given x, when y, then z.")).passed


def test_criteria_with_non_string_fails():
    criteria = GOOD["stories"][0]["acceptance_criteria"][:2] + [42]
    assert not check_structure(modified(acceptance_criteria=criteria)).passed


# --- open_questions (optional) ---------------------------------------------------

@pytest.mark.parametrize(
    "questions",
    [
        ["Should a quantity of zero be accepted?", "Who can edit a submitted requisition?"],
        [],
    ],
    ids=["with-questions", "empty-list"],
)
def test_open_questions_list_is_allowed(questions):
    data = {**copy.deepcopy(GOOD), "open_questions": questions}
    results = run_all_checks(raw(data))
    assert all_passed(results), {k: v.detail for k, v in results.items()}


def test_open_questions_can_be_left_out():
    assert "open_questions" not in GOOD
    assert check_structure(GOOD).passed


@pytest.mark.parametrize(
    "questions",
    [
        "Should zero be accepted?",
        ["Should zero be accepted?", 42],
        ["Should zero be accepted?", "  "],
        {"q1": "Should zero be accepted?"},
        None,
    ],
    ids=["string-not-list", "non-string-item", "blank-item", "object", "null"],
)
def test_bad_open_questions_fail(questions):
    data = {**copy.deepcopy(GOOD), "open_questions": questions}
    result = check_structure(data)
    assert not result.passed
    assert "open_questions" in result.detail


def test_open_questions_without_stories_fails():
    assert not check_structure({"open_questions": ["Should zero be accepted?"]}).passed


# --- Story format ----------------------------------------------------------------

@pytest.mark.parametrize(
    "story",
    [
        "As a buyer, I want to save a draft, so that I can finish it later.",
        "As an accounts payable clerk, I want to match invoices, so that only correct invoices are paid.",
        "As a buyer, I want to save a draft, so that I can finish it later",
    ],
    ids=["as-a", "as-an", "no-final-period"],
)
def test_story_format_accepts_valid_stories(story):
    assert check_story_format(modified(story=story)["stories"]).passed


@pytest.mark.parametrize(
    "story",
    [
        "The buyer can save a draft requisition.",
        "As a buyer, I want to save a draft.",
        "As a buyer, so that I can finish later, I want to save a draft.",
        "I want to save a draft, so that I can finish it later.",
        "Story: As a buyer, I want to save a draft, so that I can finish it later.",
    ],
    ids=["plain-sentence", "missing-so-that", "wrong-order", "missing-role", "leading-text"],
)
def test_story_format_rejects_invalid_stories(story):
    result = check_story_format(modified(story=story)["stories"])
    assert not result.passed
    assert "[1]" in result.detail


# --- Minimum acceptance criteria -------------------------------------------------

def test_two_criteria_fails():
    criteria = GOOD["stories"][0]["acceptance_criteria"][:2]
    result = run_all_checks(raw(modified(acceptance_criteria=criteria)))
    assert not result["min_criteria"].passed
    assert result["valid_json"].passed


def test_zero_criteria_fails():
    assert not check_min_criteria(modified(acceptance_criteria=[])["stories"]).passed


def test_more_than_three_criteria_passes():
    criteria = GOOD["stories"][0]["acceptance_criteria"] * 2
    assert check_min_criteria(modified(acceptance_criteria=criteria)["stories"]).passed


# --- Given / When / Then ---------------------------------------------------------

@pytest.mark.parametrize(
    "criterion",
    [
        "Given a draft exists, when I open it, then I can edit it.",
        "GIVEN a draft exists WHEN I open it THEN I can edit it",
        "given a draft exists, when I open it, then I can edit it.",
        # Real output from an eval run that the first version of the check wrongly failed:
        "Given I have submitted one support ticket and then submit another, when both are saved, "
        "then each ticket has a different reference number.",
        "Given a draft I saved when I was offline, when I open it, then I can edit it.",
    ],
    ids=["normal", "upper-case", "lower-case", "extra-then-in-given", "extra-when-in-given"],
)
def test_given_when_then_accepted(criterion):
    assert is_given_when_then(criterion)


@pytest.mark.parametrize(
    "criterion",
    [
        "When I open a draft, then I can edit it.",
        "Given a draft exists, when I open it, I can edit it.",
        "Given a draft exists, then I can edit it.",
        "Then I can edit it, given a draft exists, when I open it.",
        "Forgiven drafts, whenever opened, thenceforth editable.",
        "The draft can be edited.",
    ],
    ids=["missing-given", "missing-then", "missing-when", "wrong-order", "partial-words", "none"],
)
def test_given_when_then_rejected(criterion):
    assert not is_given_when_then(criterion)


def test_one_bad_criterion_fails_the_check_and_names_it():
    criteria = GOOD["stories"][0]["acceptance_criteria"][:2] + ["The password is changed."]
    result = check_given_when_then(modified(acceptance_criteria=criteria)["stories"])
    assert not result.passed
    assert "1.3" in result.detail


# --- Overall -----------------------------------------------------------------------

def test_each_failure_is_reported_separately():
    data = modified(
        story="The employee resets their password.",
        acceptance_criteria=["Password changes.", "Login works."],
    )
    results = run_all_checks(raw(data))
    assert results["valid_json"].passed
    assert not results["story_format"].passed
    assert not results["min_criteria"].passed
    assert not results["given_when_then"].passed
