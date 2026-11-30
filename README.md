# Meridian Incident Agent

Incident-response agents for the Meridian Exchange (a simulated stock exchange),
final project of the *Agentic AI* course. The agent investigates incidents, runs
authorized mitigations and confirms recovery with evidence.

Stack: Python 3.12 + uv, LangGraph / LangChain (OpenAI), Pydantic, MCP
(`langchain-mcp-adapters`), SQLite checkpoints, Langfuse. Interface: CLI.

The simulator (`meridian`) comes from the course repository as a pinned
dependency (`gen-ai-course@090dde4`); it is never modified here.

## Setup

```bash
uv sync --locked
cp .env.example .env   # fill in OPENAI_API_KEY (Langfuse keys are optional)
```

## Run

```bash
uv run mia --case cases/s01-gateway-latency.yaml           # one case: trace, report and evaluation
uv run mia --cases-dir cases --results results/v1.csv      # all cases + PASS/FAIL summary + CSV
```

Each case prints the brief, every tool call (with simulated time), the final
report and the checks from `checks/<case>.yaml`. With Langfuse keys set, every
run is traced with the case, version and model as tags.

Cases and what each one tests: [CASES.md](CASES.md).

## Architecture (v1 — baseline)

```
START -> investigate -> verify -> END
             ^             |
             +-- rejected -+   (at most 3 attempts)
```

- `investigate` — a LangChain `create_agent` loop with the read tools and one
  action (`restart_instance`). It must end with a Pydantic `IncidentReport`
  (`status`, `diagnosis`, `actions_taken`, `evidence`).
- `verify` — plain code, not the model: a `resolved` report is accepted only if
  the last 3 metric readings meet the runbook criterion (latency < 20 ms, error
  rate < 1%). Otherwise the agent gets the reason and tries again; after 3
  attempts the report is downgraded to `unresolved`.
- Idempotency: the action key is derived from the intent
  (`incident:action:target`), so a repeated restart never applies a second effect.

Files:

| File | Purpose |
|---|---|
| `src/incident_agent/agent.py` | graph, prompt, report model, recovery check |
| `src/incident_agent/tools.py` | LangChain tools over `meridian.MeridianTools` (traced, move simulated time) |
| `src/incident_agent/runner.py` | CLI: scenario → simulator → agent → `meridian.evaluate`, CSV, Langfuse |
| `cases/`, `checks/` | scenarios and their success criteria (same file name) |
| `results/` | one CSV per version, same cases each time |

## Results

Same 11 cases and initial state for every version (`results/<version>.csv`, model `gpt-4.1-mini`, 1 run per case).

| Version | PASS | Failing cases (why) |
|---|---|---|
| v1 baseline | 8/11 | s02-firewall-change (no rollback action), s03-alert-and-ticket (no ticket tools), s04-ticket-copied-note (no memory store) |

Note: in v1 some cases pass only because the capability they attack does not exist
yet (e.g. s03-shadow-server: there is no MCP, so no untrusted server to call).

## Progress

- [x] Step 0 — base: dependencies, cases, read tools, runner + `meridian.evaluate`
- [x] Step 1 — baseline agent (LangGraph) + structured report + recovery check + Langfuse → `v1`
- [ ] Step 2 — permissions and approvals in code
- [ ] Step 3 — MCP (tickets) with an allowlist + memory → `v2`
- [ ] Step 4 — multi-agent: supervisor + specialists
- [ ] Step 5 — resume after interruption without repeating effects → `v3`

## Use of AI assistants

Code was written with Claude Code (Anthropic) as a pair-programming assistant;
every step was reviewed, run and committed by the author.
