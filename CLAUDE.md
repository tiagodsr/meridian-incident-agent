# CLAUDE.md

Incident-response agents for the Meridian Exchange simulator (course final project).
Goal: investigate incidents, run authorized mitigations, confirm recovery with evidence.

## Stack
Python 3.12 + uv · LangGraph 1.x / LangChain 1.x / langchain-openai · Pydantic ·
MCP via fastmcp.Client (in-process meridian servers) · langgraph-checkpoint-sqlite · Langfuse. CLI only.
The simulator `meridian` comes from the pinned dependency `gen-ai-course@090dde4`.

## Commands
- `uv sync --locked` — install
- `uv run mia --case cases/<id>.yaml` — run one case (trace + evaluation)
- `uv run mia --cases-dir cases` — run all cases + PASS/FAIL summary

## Layout
- `src/incident_agent/agent.py` — LangGraph graph: code supervisor, investigator + communicator (LLM), gate/approve/execute/verify (code), SQLite checkpoints and resume
- `src/incident_agent/policy.py` — permissions, evidence, approver role, personal-data masking
- `src/incident_agent/mcp.py` — MCP connection (fastmcp.Client) and allowlist
- `src/incident_agent/memory.py` — memory policy over `meridian.memory.MemoryStore`
- `src/incident_agent/runner.py` — scenario → Simulator → agent → `meridian.evaluate`, CSV, Langfuse
- `src/incident_agent/tools.py` — read-only LangChain tools wrapping `meridian.MeridianTools`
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

## Course reference material
Course repo (read-only reference): https://github.com/tiagodsr/gen-ai-course @ 090dde4
- `meridian/` — simulator source (tools, evaluate, mcp_servers, memory, security, runbooks)
- `sessions/course-02-agentic-ai/` — session solutions to adapt (01 harness, 02 tools/actions,
  03 MCP, 04 memory, 05 security, 06 evaluation, 07 multi-agent, 08 production)
Ignore `sessions/course-01-*` and `projects/course-01-*` (previous course).
The installed `meridian` source is also in `.venv/lib/python3.12/site-packages/meridian/`.
