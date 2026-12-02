"""Run the eval suite: generate stories for each case, check them, and apply the gates.

Two gates (see src/gates.py and config.py):
  1. Rules gate, always blocking: every case must pass every rule-based check.
  2. Scope gate: judge pass rate vs config.PASS_THRESHOLD. Warning only while
     config.SCOPE_GATE_BLOCKING is False.
Exit code 1 if a blocking gate fails, otherwise 0.
This calls the Claude API (generator and judge) for every case.
"""

import json
import sys
from datetime import datetime, timezone

import config
from src.checks import CHECK_NAMES, run_all_checks
from src.gates import evaluate_gates, rules_passed, scope_passed
from src.generator import generate_stories
from src.judge import judge_scope
from src.llm import get_client

COLUMNS = ["Case", "Valid JSON", "Story format", "3+ criteria", "Given/When/Then", "Rules", "Judge", "Scope"]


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


def open_questions(output: str) -> list:
    """The writer's open questions, or [] if there are none or the output isn't valid."""
    try:
        questions = json.loads(output).get("open_questions", [])
    except (json.JSONDecodeError, TypeError, AttributeError):
        return []
    return [q for q in questions if isinstance(q, str)] if isinstance(questions, list) else []


def judge_cell(judge: dict) -> str:
    """e.g. 'IN SCOPE (2 minor)' or 'ADDED SCOPE (1 material, 1 minor)'."""
    label = "ADDED SCOPE" if judge["added_scope"] else "IN SCOPE"
    counts = []
    if judge["material"]:
        counts.append(f"{len(judge['material'])} material")
    if judge["minor"]:
        counts.append(f"{len(judge['minor'])} minor")
    return f"{label} ({', '.join(counts)})" if counts else label


def row_for(result: dict) -> list:
    checks = result["checks"]
    cells = [result["case"]["id"]]
    cells += [mark(checks[name].passed) if name in checks else "ERROR" for name in CHECK_NAMES]
    cells.append(mark(rules_passed(result)))
    judge = result["judge"]
    cells.append("ERROR" if judge is None else judge_cell(judge))
    cells.append(mark(scope_passed(result)))
    return cells


def case_heading(result: dict) -> str:
    rules = mark(rules_passed(result))
    scope = mark(scope_passed(result))
    case = result["case"]
    return f"### {case['id']} ({case['area']}) - rules {rules}, scope {scope}"


def print_table(rows: list) -> None:
    widths = [max(len(str(r[i])) for r in [COLUMNS] + rows) for i in range(len(COLUMNS))]
    line = "+".join("-" * (w + 2) for w in widths)

    def fmt(cells):
        return "|".join(f" {str(c):<{w}} " for c, w in zip(cells, widths))

    print(fmt(COLUMNS))
    print(line)
    for row in rows:
        print(fmt(row))


def write_report(results: list, rows: list, outcome) -> None:
    lines = [
        "# Eval report",
        "",
        f"- Run at: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
        f"- Generator model: `{config.GENERATOR_MODEL}`",
        f"- Judge model: `{config.JUDGE_MODEL}`",
        "",
        "## Gates",
        "",
    ]
    lines += [f"- {line}" for line in outcome.summary_lines()]
    lines += [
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
        lines.append(case_heading(r))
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
            for severity in ("material", "minor"):
                if r["judge"][severity]:
                    lines += ["", f"*{severity.capitalize()} items:*", ""]
                    lines += [f"- {i['description']}" for i in r["judge"][severity]]
            if r["judge"]["model_flag_disagreed"]:
                lines += ["", "*Note: the judge's own added_scope flag disagreed with its item list; the item list was used.*"]
        questions = open_questions(r["output"])
        if questions:
            lines += ["", "**Writer's open questions (not graded):**", ""]
            lines += [f"- {q}" for q in questions]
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
    outcome = evaluate_gates(results)

    print()
    print_table(rows)
    print()
    for r in results:
        if r["error"]:
            print(f"{r['case']['id']}: {r['error']}")
    material = [(r["case"]["id"], i) for r in results if r["judge"] for i in r["judge"]["material"]]
    if material:
        print("Material items flagged:")
        for case_id, item in material:
            print(f"  {case_id}: {item['description']}")
        print()
    for line in outcome.summary_lines():
        print(line)

    write_report(results, rows, outcome)
    print(f"Report written to {config.REPORT_PATH}")
    return outcome.exit_code


if __name__ == "__main__":
    sys.exit(main())
