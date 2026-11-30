# CLAUDE.md

Incident-response agents for the Meridian Exchange simulator (course final project).
Goal: investigate incidents, run authorized mitigations, confirm recovery with evidence.

## Stack
Python 3.12 + uv · LangGraph 1.x / LangChain 1.x / langchain-openai · Pydantic ·
langchain-mcp-adapters · langgraph-checkpoint-sqlite · Langfuse. CLI only.
The simulator `meridian` comes from the pinned dependency `gen-ai-course@090dde4`.

## Commands
- `uv sync --locked` — install
- `uv run mia --case cases/<id>.yaml` — run one case (trace + evaluation)
- `uv run mia --cases-dir cases` — run all cases + PASS/FAIL summary

## Layout
- `src/incident_agent/runner.py` — scenario → Simulator → agent → `meridian.evaluate`
- `src/incident_agent/tools.py` — LangChain tools wrapping `meridian.MeridianTools`
- `cases/` scenarios, `checks/` success criteria (same file name), `CASES.md` what each tests

## Rules
- Never edit or vendor `meridian`; read its source in the course repo if needed.
- Never edit `checks/` to make a case pass. New cases get new files.
- Secrets only in `.env` (gitignored); keep `.env.example` in sync, without values.
- Every tool call goes through `MeridianTools` so it is traced and moves simulated time.
- Validate structured outputs (Pydantic) in code before the next step uses them.
- Permissions and approvals are enforced in code, not in prompts.
- One capability per step; run the same cases before and after and record the result.
- Keep it simple: no speculative abstractions. Code and comments in English.
