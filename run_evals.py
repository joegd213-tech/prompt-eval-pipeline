"""Run the eval suite: generate stories for each case, check them, and gate on the pass rate.

Exit code 0 if the pass rate meets config.PASS_THRESHOLD, otherwise 1.
This calls the Claude API (generator and judge) for every case.
"""

import json
import sys
from datetime import datetime, timezone

import config
from src.checks import CHECK_NAMES, all_passed, run_all_checks
from src.generator import generate_stories
from src.judge import judge_scope
from src.llm import get_client

COLUMNS = ["Case", "Valid JSON", "Story format", "3+ criteria", "Given/When/Then", "Judge", "Result"]


def mark(passed: bool) -> str:
    return "PASS" if passed else "FAIL"


def run_case(case: dict, client) -> dict:
    """Generate, check, and judge one case. Errors fail the case instead of stopping the run."""
    result = {"case": case, "output": "", "checks": {}, "judge": None, "error": ""}
    try:
        result["output"] = generate_stories(case["requirement"], client=client)
    except Exception as exc:  # report and keep going with the other cases
        result["error"] = f"generator error: {exc}"
        return result

    result["checks"] = run_all_checks(result["output"])

    try:
        result["judge"] = judge_scope(case["requirement"], result["output"], client=client)
    except Exception as exc:
        result["error"] = f"judge error: {exc}"
    return result


def case_passed(result: dict) -> bool:
    return (
        not result["error"]
        and all_passed(result["checks"])
        and result["judge"] is not None
        and not result["judge"]["added_scope"]
    )


def row_for(result: dict) -> list:
    checks = result["checks"]
    cells = [result["case"]["id"]]
    cells += [mark(checks[name].passed) if name in checks else "ERROR" for name in CHECK_NAMES]
    judge = result["judge"]
    cells.append("ERROR" if judge is None else ("ADDED SCOPE" if judge["added_scope"] else "IN SCOPE"))
    cells.append(mark(case_passed(result)))
    return cells


def print_table(rows: list) -> None:
    widths = [max(len(str(r[i])) for r in [COLUMNS] + rows) for i in range(len(COLUMNS))]
    line = "+".join("-" * (w + 2) for w in widths)

    def fmt(cells):
        return "|".join(f" {str(c):<{w}} " for c, w in zip(cells, widths))

    print(fmt(COLUMNS))
    print(line)
    for row in rows:
        print(fmt(row))


def write_report(results: list, rows: list, pass_rate: float, gate_passed: bool) -> None:
    passed = sum(case_passed(r) for r in results)
    lines = [
        "# Eval report",
        "",
        f"- Run at: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
        f"- Generator model: `{config.GENERATOR_MODEL}`",
        f"- Judge model: `{config.JUDGE_MODEL}`",
        f"- Passed: {passed} of {len(results)} cases",
        f"- Pass rate: {pass_rate:.0%} (threshold {config.PASS_THRESHOLD:.0%})",
        f"- Overall: **{'PASS' if gate_passed else 'FAIL'}**",
        "",
        "## Results",
        "",
        "| " + " | ".join(COLUMNS) + " |",
        "|" + "|".join("---" for _ in COLUMNS) + "|",
    ]
    lines += ["| " + " | ".join(row) + " |" for row in rows]
    lines += ["", "## Case details", ""]

    for r in results:
        case = r["case"]
        lines.append(f"### {case['id']} ({case['area']}) - {mark(case_passed(r))}")
        lines.append("")
        lines.append(f"**Requirement:** {case['requirement']}")
        if case.get("trap"):
            lines.append("")
            lines.append(f"**Trap case:** {case.get('trap_note', '')}")
        if r["error"]:
            lines += ["", f"**Error:** {r['error']}"]
        failed = [(n, c) for n, c in r["checks"].items() if not c.passed]
        if failed:
            lines += ["", "**Failed checks:**", ""]
            lines += [f"- {name}: {c.detail}" for name, c in failed]
        if r["judge"] is not None:
            verdict = "added scope" if r["judge"]["added_scope"] else "no added scope"
            lines += ["", f"**Judge:** {verdict}. {r['judge']['reason']}"]
        if r["output"]:
            lines += ["", "<details><summary>Generated output</summary>", "", "````", r["output"], "````", "", "</details>"]
        lines.append("")

    config.REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    config.REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    cases = json.loads(config.CASES_PATH.read_text(encoding="utf-8"))
    client = get_client()

    results = []
    for i, case in enumerate(cases, 1):
        print(f"[{i}/{len(cases)}] {case['id']}...", flush=True)
        results.append(run_case(case, client))

    rows = [row_for(r) for r in results]
    passed = sum(case_passed(r) for r in results)
    pass_rate = passed / len(results) if results else 0.0
    gate_passed = pass_rate >= config.PASS_THRESHOLD

    print()
    print_table(rows)
    print()
    for r in results:
        if r["error"]:
            print(f"{r['case']['id']}: {r['error']}")
    print(f"Pass rate: {passed}/{len(results)} = {pass_rate:.0%} (threshold {config.PASS_THRESHOLD:.0%})")
    print(f"Overall: {'PASS' if gate_passed else 'FAIL'}")

    write_report(results, rows, pass_rate, gate_passed)
    print(f"Report written to {config.REPORT_PATH}")
    return 0 if gate_passed else 1


if __name__ == "__main__":
    sys.exit(main())
