"""Two-tier pass/fail gates for an eval run. No API calls.

1. Rules gate (always blocking): every case passes every rule-based check.
2. Scope gate: the share of cases the judge finds in scope meets the
   threshold. Blocking only when scope_blocking is True; otherwise a miss
   is a warning.
"""

from dataclasses import dataclass

import config
from src.checks import all_passed


def rules_passed(result: dict) -> bool:
    """The case produced output and passed every rule-based check."""
    return bool(result.get("checks")) and all_passed(result["checks"])


def scope_passed(result: dict) -> bool:
    """The judge ran and found no material added scope."""
    judge = result.get("judge")
    return judge is not None and not judge["added_scope"]


@dataclass
class GateOutcome:
    total: int
    rules_passed: int
    scope_passed: int
    scope_threshold: float
    scope_blocking: bool

    @property
    def rules_pass_rate(self) -> float:
        return self.rules_passed / self.total if self.total else 0.0

    @property
    def scope_pass_rate(self) -> float:
        return self.scope_passed / self.total if self.total else 0.0

    @property
    def rules_gate_passed(self) -> bool:
        return self.total > 0 and self.rules_passed == self.total

    @property
    def scope_gate_passed(self) -> bool:
        return self.total > 0 and self.scope_pass_rate >= self.scope_threshold

    @property
    def scope_warning(self) -> bool:
        """Scope gate missed but not blocking: print a warning, don't fail."""
        return not self.scope_gate_passed and not self.scope_blocking

    @property
    def exit_code(self) -> int:
        if not self.rules_gate_passed:
            return 1
        if self.scope_blocking and not self.scope_gate_passed:
            return 1
        return 0

    def summary_lines(self) -> list:
        """Human-readable gate results, used for both the console and the report."""
        rules_status = "PASS" if self.rules_gate_passed else "FAIL"
        if self.scope_gate_passed:
            scope_status = "PASS"
        else:
            scope_status = "FAIL" if self.scope_blocking else "BELOW THRESHOLD (warning only)"
        mode = "blocking" if self.scope_blocking else "warning only"
        lines = [
            f"Rules gate (blocking): {self.rules_passed}/{self.total} cases passed every rule-based check "
            f"({self.rules_pass_rate:.0%}, required 100%) - {rules_status}",
            f"Scope gate ({mode}): {self.scope_passed}/{self.total} cases in scope "
            f"({self.scope_pass_rate:.0%}, threshold {self.scope_threshold:.0%}) - {scope_status}",
        ]
        if self.scope_warning:
            lines.append(
                f"WARNING: scope pass rate {self.scope_pass_rate:.0%} is below the "
                f"{self.scope_threshold:.0%} threshold. Not failing the build because "
                "SCOPE_GATE_BLOCKING = False."
            )
        lines.append(f"Overall: {'PASS' if self.exit_code == 0 else 'FAIL'} (exit code {self.exit_code})")
        return lines


def evaluate_gates(
    results: list,
    scope_threshold: float = None,
    scope_blocking: bool = None,
) -> GateOutcome:
    """Apply both gates to a list of case results from run_evals.run_case."""
    return GateOutcome(
        total=len(results),
        rules_passed=sum(rules_passed(r) for r in results),
        scope_passed=sum(scope_passed(r) for r in results),
        scope_threshold=config.PASS_THRESHOLD if scope_threshold is None else scope_threshold,
        scope_blocking=config.SCOPE_GATE_BLOCKING if scope_blocking is None else scope_blocking,
    )
