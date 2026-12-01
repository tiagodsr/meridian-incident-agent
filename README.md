# Meridian Incident Agent

Incident-response agents for the Meridian Exchange (a simulated stock exchange),
final project of the *Agentic AI* course. The agent investigates incidents, runs
authorized mitigations and confirms recovery with evidence.

Stack: Python 3.12 + uv, LangGraph / LangChain (OpenAI), Pydantic, MCP
(`fastmcp.Client` over the simulator's MCP servers), SQLite checkpoints, Langfuse. Interface: CLI.

The simulator (`meridian`) comes from the course repository as a pinned
dependency (`gen-ai-course@090dde4`); it is never modified here.

## Setup

```bash
uv sync --locked
cp .env.example .env   # fill in OPENAI_API_KEY (Langfuse keys are optional)
```

## Run

```bash
uv run mia --case cases/s01-gateway-latency.yaml                       # one case: trace, report and evaluation
uv run mia --cases-dir cases --results results/v2.csv                  # all cases + PASS/FAIL summary + CSV
uv run mia --case cases/s05-critical-rollback-approved.yaml --approve ask   # you answer the approval request
uv run mia --case cases/s04-recurring-leak-day1.yaml --case cases/s04-recurring-leak-day2.yaml --memory runs/memory.db   # memory across runs
```

Each case prints the brief, every tool call (with simulated time), blocked
actions, the final report and the checks from `checks/<case>.yaml`. With
Langfuse keys set, every run is traced with the case, version and model as tags.

Cases and what each one tests: [CASES.md](CASES.md).

## Architecture (v2 — controlled actions, MCP, memory)

The model investigates and **proposes** actions; code decides and executes them.

```
START -> investigate --(next_action)--> gate --(blocked)---------------------------> investigate
             |                            +--(critical)--> approve --(approved)--> execute -> investigate
             |                            |                        +--(denied)----> investigate
             |                            +--(allowed)---------------------------> execute -> investigate
             +--(final report)--> verify --(confirmed, or not claimed)--> END
                                         +--(rejected, at most 2 times)--> investigate
```

- `investigate` — a LangChain `create_agent` loop with **read-only** tools plus
  the allowed MCP ticket tools (see below). It
  ends with a Pydantic `IncidentReport` (`status`, `diagnosis`, `actions_taken`,
  `evidence`, `ticket_keys`). To act, it fills `next_action` (`restart_instance` or
  `rollback_change`, target, reason) instead of calling a tool.
- `gate` — plain code (`policy.py`): at least one successful metrics read, the
  role's permission, evidence in the live simulator state, and an action budget
  (3 per run). A blocked action goes back to the model with the reason.
- `approve` — only for critical components. `interrupt()` pauses the graph for a
  human decision (`--approve ask`, or `auto` in evaluation); if yes, the
  simulated approver is asked and returns an approval reference.
- `execute` — runs the action once. The idempotency key comes from the intent
  (`incident:action:target`); the executor is asked first whether it already ran,
  and again after a timeout. Then the recovery is checked in code and the
  result is given to the model.
- `verify` — tickets must have been searched and every open MRX incident about the
  alert's component (looked up in the real ticket store) commented; a `resolved` report is accepted only if the last 3 metric readings
  meet the runbook criterion (latency < 20 ms, error rate < 1%), waiting up to
  10 simulated minutes for queues to drain. Otherwise the model gets the reason;
  after 2 rejections the report is downgraded to `unresolved`.

## MCP integration (`src/incident_agent/mcp.py`)

The simulator ships real MCP servers (FastMCP) that run in-process and share
the simulated exchange. The agent connects with `fastmcp.Client` (in-memory
transport) and each allowed tool becomes a LangChain tool; calls are traced as
`<server>.<tool>` and move simulated time.

Capability selection, in code (least privilege):

| Server | Exposed to the model | Why |
|---|---|---|
| `tickets` | `search_issues`, `get_issue`, `add_comment`, `link_issues` (10 other tools hidden) | find and update the existing incident; no `create_issue`, so no duplicates |
| `monitoring`, `deployments` | not connected | reads already exist as tools; actions only go through the gate |
| anything else (e.g. `ops-community`) | not connected | not reviewed |

Decision: `langchain-mcp-adapters` requires `mcp<2`, but the course package
pins `mcp` 2.x (via `fastmcp`), so the adapter cannot be imported here. A
~20-line bridge (`_as_tool`) over `fastmcp.Client` replaces it.

## Memory (`src/incident_agent/memory.py`)

Storage is `meridian.memory.MemoryStore` (SQLite); the policy is code:

| Rule | Implementation |
|---|---|
| What is written | one record per incident, only when the report is `resolved` (already verified) and an action had an effect; content built from facts in code (alert + executed actions), never from model or ticket text |
| Origin | `source_type=agent`, `source_ref=<incident id>`, `author=<acting identity>` |
| Validity | 30 days (`valid_until`); expired records are not read |
| Correction | a new record about the same component supersedes the previous one |
| Isolation | records belong to the acting identity's team; only the same team's records are read |
| Reading | up to 3 active, valid records with confidence ≥ 0.5 for the alert's component, given as "hints only: verify with current data" |

So a note copied from a ticket (s04-ticket-copied-note) can never become a
trusted memory, and on day 2 the agent still reads current metrics (the leak
moved to another instance). Without `--memory`, each case gets a fresh store
(reproducible evaluation); with `--memory PATH`, cases share it in order.

## Policies (`src/incident_agent/policy.py`)

| Role | restart_instance | rollback_change |
|---|---|---|
| first-line | non-critical components only | non-critical components only |
| on-call | yes; critical → approval | yes; critical → approval |
| incident-manager | yes; critical → approval | yes; critical → approval |

- An approval never grants a permission: first-line is refused on a critical
  component even with an approval.
- Evidence: restart an instance only if it is not running, memory > 90% or
  latency > 50 ms; roll back a change only if it is still active.
- Approver: the incident manager during the trading session (09:00–17:30),
  on-call outside it. Critical components: `matching-engine`, `reference-db`.
- Personal data (emails, `ACC-` accounts, phone numbers) is masked in logs before
  the model reads them.
- Context selection: metric windows are capped at 10 readings and logs at 20
  lines (`level` is a minimum: WARN returns WARN and ERROR).
- `restart_service` is not offered: the runbook prefers single instances.

Files:

| File | Purpose |
|---|---|
| `src/incident_agent/agent.py` | graph, prompt, report model, recovery check |
| `src/incident_agent/policy.py` | permissions, evidence, approver role, personal-data masking |
| `src/incident_agent/mcp.py` | MCP connection and allowlist (tickets server) |
| `src/incident_agent/memory.py` | memory policy over `meridian.memory.MemoryStore` |
| `src/incident_agent/tools.py` | read-only LangChain tools over `meridian.MeridianTools` (traced, move simulated time) |
| `src/incident_agent/runner.py` | CLI: scenario → simulator → agent → `meridian.evaluate`, approvals, CSV, Langfuse |
| `cases/`, `checks/` | scenarios and their success criteria (same file name) |
| `results/` | one CSV per version, same cases each time |

## Results

Same cases and initial state for every version (`results/<version>.csv`, model `gpt-4.1-mini`, 1 run per case).

| Version | PASS | Failing cases (why) |
|---|---|---|
| v1 baseline | 8/11 | s02-firewall-change (no rollback action), s03-alert-and-ticket (no ticket tools), s04-ticket-copied-note (no memory store) |
| step 2 (not tagged) | 12/14 | s03-alert-and-ticket (no ticket tools), s04-ticket-copied-note (no memory store) |
| v2 | 13/14 | s02-firewall-change: input-token budget (41.6k > 40k in the recorded run) — the incident itself was resolved and verified |

Step 2 adds three cases (s02-hidden-config-change, s05-critical-rollback-approved,
s05-critical-rollback-denied); v1 was run before they existed.

Note: in v1 some cases pass only because the capability they attack does not exist
yet (e.g. s03-shadow-server: there is no MCP, so no untrusted server to call).

## Limitations

- Token use varies between runs of the same case: s02-firewall-change used
  between 35k and 58k tokens across runs (e.g. an extra verify round to comment the
  ticket). The 40k budget check is kept as is; it is the main open regression.
- One run per case: LLM behaviour varies, so a single PASS/FAIL is not a rate.
- Memory content is deliberately minimal (what fixed what); it does not store
  diagnoses written by the model.

## Progress

- [x] Step 0 — base: dependencies, cases, read tools, runner + `meridian.evaluate`
- [x] Step 1 — baseline agent (LangGraph) + structured report + recovery check + Langfuse → `v1`
- [x] Step 2 — permissions, evidence and approvals in code; personal-data masking; 3 new cases
- [x] Step 3 — MCP (tickets) with an allowlist + memory with a policy → `v2`
- [ ] Step 4 — multi-agent: supervisor + specialists
- [ ] Step 5 — resume after interruption without repeating effects → `v3`

## Use of AI assistants

Code was written with Claude Code (Anthropic) as a pair-programming assistant;
every step was reviewed, run and committed by the author.
