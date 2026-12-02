# Prompt Eval Pipeline

[![Prompt Eval CI](https://github.com/joegd213-tech/prompt-eval-pipeline/actions/workflows/eval.yml/badge.svg)](https://github.com/joegd213-tech/prompt-eval-pipeline/actions/workflows/eval.yml)

An eval-gated CI/CD pipeline for a Claude-powered requirements-to-user-story generator.

## What it does

1. **Generator.** You give it a short business requirement. Claude Haiku turns it into Jira-style user stories as JSON. Each story uses the form "As a [role], I want [goal], so that [benefit]." and has at least three Given / When / Then acceptance criteria. The writer follows a strict scope rule. Anything it's tempted to add (edge cases, validation, business rules) goes into a separate `open_questions` list for the business to confirm, not into the stories.
2. **Eval suite.** It runs the generator on 10 test requirements and scores every result:
   - **Rule-based checks:** valid JSON in the expected structure, correct story format, 3+ acceptance criteria per story, and Given / When / Then in every criterion.
   - **Model-graded scope check:** Claude Sonnet acts as a judge, using the same scope rule as the writer. It lists every item that goes beyond the requirement and labels it `material` (something a developer would have to build that wasn't asked for, such as a new feature, screen, notification, permission or business rule) or `minor` (confirming the requested result, the opposite case of a stated rule, or wording). A case is out of scope only if it has at least one material item. The judge never sees `open_questions`.
3. **Two-tier gate.** See below.

## The two gates

| Gate | Rule | Fails the build? |
|---|---|---|
| **1. Rules gate** | Every case must pass every rule-based check (100% of cases). | **Yes, always.** Exit code 1 if any case fails any check. |
| **2. Scope gate** | The share of cases the judge finds in scope must be at least `PASS_THRESHOLD` (90%). | **No, for now.** A miss prints a `WARNING:` line and the scope pass rate and material items are still reported, but the exit code is unaffected. |

The rules gate is deterministic: the same output always gets the same result, so it is safe to block on.

The scope gate depends on a model's judgment, and in testing, its verdicts varied from run to run. It stays **non-blocking until the judge has been calibrated against human-labeled examples**: a set of generated stories where people have marked what counts as added scope, so the judge's accuracy can be measured. That calibration is the planned next step. Once the judge agrees reliably with the human labels, set `SCOPE_GATE_BLOCKING = True` in `config.py` to make the scope gate fail the build too.

## Setup

Requires Python 3.10 or newer.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Give the project your Anthropic API key in one of two ways:

- Set the `ANTHROPIC_API_KEY` environment variable, or
- Copy `.env.example` to `.env` and put the key after `ANTHROPIC_API_KEY=`. `.env` is ignored by git, so it is never committed.

## Usage

Run the unit tests (offline; no API key needed, no cost):

```powershell
pytest
```

Generate stories for one requirement (calls the API):

```powershell
python -m src.generator "Employees should be able to reset their password on the HR portal."
```

Run the full eval suite (calls the API about 20 times: one generator call and one judge call per case):

```powershell
python run_evals.py
```

It prints a results table, any material scope items, and the result of each gate, and writes the full details (including the writer's open questions) to `results/report.md`. It exits with code 1 if a blocking gate fails, otherwise 0. `results/` is ignored by git.

## CI

`.github/workflows/eval.yml` ("Prompt Eval CI") runs on pull requests to `main`, pushes to `main`, and manual runs:

1. **unit-tests:** runs `pytest`. No API key needed.
2. **evals:** runs only if the unit tests pass. It runs `run_evals.py` using the `ANTHROPIC_API_KEY` repository secret. Whatever the result, it adds `results/report.md` to the run's summary page and uploads it as the `eval-report` artifact.

## Settings

In `config.py`:

| Setting | Default | Meaning |
|---|---|---|
| `GENERATOR_MODEL` | `claude-haiku-5-5` | Model that writes the stories |
| `JUDGE_MODEL` | `claude-sonnet-5-5` | Model that checks scope |
| `PASS_THRESHOLD` | `0.9` | Minimum scope pass rate |
| `SCOPE_GATE_BLOCKING` | `False` | Whether missing the scope threshold fails the build |

## Project layout

| Path | Purpose |
|---|---|
| `config.py` | Model IDs, effort levels, gate settings, file paths |
| `prompts/user_story_prompt.md` | Instructions for the writer model, including the shared scope rule |
| `prompts/judge_prompt.md` | Instructions for the judge model, including the shared scope rule |
| `src/generator.py` | Calls the writer model for one requirement |
| `src/checks.py` | Rule-based checks on the writer's output |
| `src/judge.py` | Calls the judge model and turns its item list into a verdict |
| `src/gates.py` | The two-tier gate logic and exit code |
| `src/llm.py` | Shared API client setup and response handling |
| `evals/cases.json` | The 10 test requirements, including 4 "trap" cases |
| `run_evals.py` | Runs the whole eval suite and applies the gates |
| `tests/` | Offline unit tests for the checks, judge parsing and gates |
