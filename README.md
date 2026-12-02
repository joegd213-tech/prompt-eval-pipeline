# Prompt Eval Pipeline

An eval-gated CI/CD pipeline for a Claude-powered requirements-to-user-story generator.

## What it does

1. **Generator.** You give it a short business requirement. Claude Haiku turns it into Jira-style user stories as JSON. Each story uses the form "As a [role], I want [goal], so that [benefit]." and has at least three Given / When / Then acceptance criteria. The prompt tells the model to stay strictly within the requirement.
2. **Eval suite.** It runs the generator on 10 test requirements and scores every result:
   - **Rule-based checks:** valid JSON in the expected structure, correct story format, 3+ acceptance criteria per story, and Given / When / Then in every criterion.
   - **Model-graded check:** Claude Sonnet acts as a judge and decides whether the stories add scope the requirement didn't ask for.
   - A case passes only if all rule-based checks pass **and** the judge finds no added scope.
3. **Gate.** If the pass rate is below `PASS_THRESHOLD` (90%), the eval exits with code 1, so a CI pipeline can block the change. A CI workflow will be added later.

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

It prints a results table and the pass rate, writes `results/report.md`, and exits with code 0 if the pass rate meets the threshold or 1 if it doesn't.

## Project layout

| Path | Purpose |
|---|---|
| `config.py` | Model IDs, effort levels, pass threshold, file paths |
| `prompts/user_story_prompt.md` | Instructions for the generator model |
| `prompts/judge_prompt.md` | Instructions for the judge model |
| `src/generator.py` | Calls the generator model for one requirement |
| `src/checks.py` | Rule-based checks on the generator's output |
| `src/judge.py` | Calls the judge model to check for added scope |
| `src/llm.py` | Shared API client setup and response handling |
| `evals/cases.json` | The 10 test requirements, including 4 "trap" cases |
| `run_evals.py` | Runs the whole eval suite and applies the pass/fail gate |
| `tests/test_checks.py` | Offline unit tests for `src/checks.py` |
