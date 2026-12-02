"""Unit tests for the two-tier gates in src/gates.py. These never call the API."""

import pytest

import config
from src.checks import CheckResult
from src.gates import evaluate_gates, rules_passed, scope_passed

ALL_PASS = {name: CheckResult(True) for name in ("valid_json", "story_format", "min_criteria", "given_when_then")}


def case(rules=True, in_scope=True, judge_ran=True, generated=True):
    """A fake case result shaped like run_evals.run_case output."""
    checks = dict(ALL_PASS)
    if not rules:
        checks["story_format"] = CheckResult(False, "bad story")
    judge = {"added_scope": not in_scope, "material": [], "minor": []} if judge_ran else None
    return {
        "checks": checks if generated else {},
        "judge": judge if generated else None,
        "error": "" if (generated and judge_ran) else "some error",
    }


def run(results, threshold=0.9, blocking=False):
    return evaluate_gates(results, scope_threshold=threshold, scope_blocking=blocking)


# --- Per-case helpers --------------------------------------------------------------

def test_case_helpers():
    assert rules_passed(case()) and scope_passed(case())
    assert not rules_passed(case(rules=False))
    assert not scope_passed(case(in_scope=False))
    assert not scope_passed(case(judge_ran=False))
    assert not rules_passed(case(generated=False))


# --- Rules gate (always blocking) -------------------------------------------------

def test_everything_passes():
    outcome = run([case()] * 10)
    assert outcome.rules_gate_passed and outcome.scope_gate_passed
    assert not outcome.scope_warning
    assert outcome.exit_code == 0


def test_one_rule_failure_fails_the_build():
    outcome = run([case()] * 9 + [case(rules=False)])
    assert outcome.rules_pass_rate == pytest.approx(0.9)
    assert not outcome.rules_gate_passed
    assert outcome.exit_code == 1


def test_generator_error_fails_the_rules_gate():
    outcome = run([case()] * 9 + [case(generated=False)])
    assert not outcome.rules_gate_passed
    assert outcome.exit_code == 1


def test_rule_failure_fails_even_when_scope_is_blocking_and_passing():
    outcome = run([case()] * 9 + [case(rules=False)], blocking=True)
    assert outcome.scope_gate_passed
    assert outcome.exit_code == 1


def test_no_cases_fails():
    assert run([]).exit_code == 1


# --- Scope gate: warning only ------------------------------------------------------

def test_low_scope_rate_warns_but_does_not_fail():
    outcome = run([case()] * 5 + [case(in_scope=False)] * 5)
    assert outcome.rules_gate_passed
    assert not outcome.scope_gate_passed
    assert outcome.scope_warning
    assert outcome.exit_code == 0
    assert any(line.startswith("WARNING:") for line in outcome.summary_lines())


def test_judge_error_counts_as_scope_miss_not_rules_failure():
    outcome = run([case()] * 9 + [case(judge_ran=False)])
    assert outcome.rules_gate_passed
    assert outcome.scope_pass_rate == pytest.approx(0.9)
    assert outcome.exit_code == 0


def test_scope_exactly_at_threshold_passes_without_warning():
    outcome = run([case()] * 9 + [case(in_scope=False)])
    assert outcome.scope_gate_passed
    assert not outcome.scope_warning
    assert not any(line.startswith("WARNING:") for line in outcome.summary_lines())


# --- Scope gate: blocking -----------------------------------------------------------

def test_blocking_scope_gate_fails_the_build():
    outcome = run([case()] * 8 + [case(in_scope=False)] * 2, blocking=True)
    assert not outcome.scope_gate_passed
    assert not outcome.scope_warning
    assert outcome.exit_code == 1
    assert not any(line.startswith("WARNING:") for line in outcome.summary_lines())


def test_blocking_scope_gate_passes_at_threshold():
    outcome = run([case()] * 9 + [case(in_scope=False)], blocking=True)
    assert outcome.exit_code == 0


# --- Config defaults ----------------------------------------------------------------

def test_config_defaults():
    assert config.SCOPE_GATE_BLOCKING is False
    assert config.PASS_THRESHOLD == 0.9
    outcome = evaluate_gates([case()] * 5 + [case(in_scope=False)] * 5)
    assert outcome.scope_blocking is False
    assert outcome.scope_threshold == 0.9
    assert outcome.exit_code == 0


def test_summary_reports_both_gates_and_exit_code():
    lines = run([case()] * 9 + [case(rules=False)]).summary_lines()
    assert lines[0].startswith("Rules gate (blocking): 9/10")
    assert lines[1].startswith("Scope gate (warning only):")
    assert lines[-1] == "Overall: FAIL (exit code 1)"
