# Meridian Incident Agent

A team of agents that handles production incidents at the **Meridian Exchange**, a simulated
stock exchange. Given an alert, it investigates metrics, logs, changes, runbooks and tickets,
runs only the mitigations it is allowed to (asking a human when the target is critical),
confirms the recovery with metrics before saying "resolved", keeps the incident tickets up to
date, and can resume after a crash without repeating what it already did.

- **Problem:** first-line incident response is repetitive and risky: the same fault arrives as
  alerts, tickets and complaints; a wrong restart drops member sessions; a "resolved" without
  evidence hides an open incident.
- **User:** the on-call operations engineer. The agent does the investigation and the safe
  mitigations; the engineer approves critical actions and receives the escalations.
- **Result:** a structured incident report (status, diagnosis, evidence, actions actually
  executed, tickets updated, escalations), a full tool trace and a Langfuse trace.

Final project of the *Agentic AI* course (common proposal). The simulator, its tools, MCP
servers and the course cases come from the course package `meridian` (pinned, never modified);
everything in `src/` and the new cases are this project.

## Focus

1. **Multi-agent orchestration** — a supervisor in code coordinates two LLM specialists with
   disjoint tools, integrates their results and detects when one of them fails.
2. **Control and safety in code** — the model only *proposes* actions; permissions, evidence,
   approvals, idempotency and recovery checks are code, never the prompt.
3. **Recoverable execution** — every step is checkpointed in SQLite; after a crash the run
   resumes and revalidates permissions, approvals and effects already produced.
4. **Observability and evaluation** — every run is traced in Langfuse (case, version, model);
   the same cases are run on every version and the results are kept in `results/`.

## Technologies

| Piece | Used for |
|---|---|
| LangGraph 1.x (`StateGraph`, `Command`, `interrupt`) | the graph: supervisor, specialists, gate, approval, execution, verification |
| LangChain 1.x (`create_agent`) + `langchain-openai` (`gpt-4.1-mini`) | the two LLM specialists (ReAct loops with structured output) |
| Pydantic | contracts between nodes: `Findings`, `ProposedAction`, `TicketUpdate`, `IncidentReport` |
| MCP (`fastmcp.Client`) | the simulator's ticket server, with an allowlist of servers and tools |
| `langgraph-checkpoint-sqlite` (`AsyncSqliteSaver`) | persistent checkpoints and resume |
| `meridian.memory.MemoryStore` (SQLite) | memory between runs, with our policy |
| Langfuse | traces with tokens, cost and the graph of every run |
| `meridian` (course package) | simulator, tools, executor, MCP servers, `evaluate` |
| uv | locked environment (`uv.lock`) |

## Architecture

One LangGraph `StateGraph`. The picture below is drawn by LangGraph itself from the compiled
graph (`uv run python -m incident_agent.draw_graph` regenerates it), so it always matches the code.

![Agent graph](docs/graph.png)

How to read it:

- **`supervisor` is the hub** (code). Every other node reports back to it, and it decides what
  runs next: `investigator` → (`gate` → `approve` → `execute`, only when an action is proposed)
  → `communicator` → `verify`.
- **Solid arrows** are fixed edges (a specialist always reports to the supervisor). **Dotted
  arrows** are decided at runtime by the node itself (`Command(goto=...)`): e.g. `gate` goes to
  `approve` only for a critical target, to `execute` otherwise, or back to `supervisor` when the
  action is blocked. The loop on `supervisor` is an escalation it records before routing again.
- **LLM nodes:** `investigator`, `communicator`. **Code nodes:** `supervisor`, `gate`, `execute`,
  `verify`. **Human:** `approve` pauses the graph with `interrupt()`.

How one incident goes through the graph (example: `s05-critical-rollback-approved`):

1. **Investigate.** The supervisor sends the brief (and any memory notes) to the investigator. It
   reads alerts, metrics, changes, logs and tickets, finds that change CHG-4471 on `reference-db`
   rejects connections, and returns `Findings` with `next_action = rollback_change CHG-4471`.
2. **Control the action.** The supervisor sends the proposal to the gate. The role (on-call) may
   roll back, the change is active and metrics were read, so it passes; `reference-db` is critical,
   so `approve` pauses the graph (`interrupt()`) for the operator and then asks the
   incident manager. With approval `APR-001`, `execute` revalidates it, asks the executor whether
   this intent already ran, rolls back once and waits until the metrics confirm recovery. The
   result goes back to the supervisor, which sends it to the investigator to conclude.
   A blocked or denied action also goes back, with the reason, and is never retried.
3. **Update tickets.** The supervisor looks up the open incident tickets in the ticket store and
   hands them to the communicator, which comments on them. The supervisor checks the comments in
   the store; if they are missing it retries once, then escalates.
4. **Conclude.** `verify` accepts `resolved` only if 3 metric readings meet the runbook criterion
   (otherwise the investigator is asked again, at most twice) and builds the `IncidentReport`:
   diagnosis and evidence from the investigator, actions from the executor's audit, tickets and
   escalations from the supervisor.

Every step is checkpointed in SQLite: if the process dies (s06), a new graph resumes from the last
checkpoint and `execute` finds the rollback already applied instead of repeating it.

| Node | Who decides | Tools | Contract / output |
|---|---|---|---|
| `supervisor` | code | — | routes; validates each specialist; retries a failed specialist once, then escalates; integrates the final report |
| `investigator` | LLM | read-only: alerts, metrics, logs, links, changes, runbooks, exchange status, ticket search/read | `Findings` (status, diagnosis, evidence, ticket keys, optional `next_action`) |
| `gate` | code | — | permission of the role, evidence in the live state, at least one metrics read, action budget (3) |
| `approve` | human + simulated approver | — | `interrupt()` pauses the graph; if yes, an approval reference from the right approver role |
| `execute` | code | executor | revalidates permission and approval, asks the executor whether the intent already ran, runs it once, confirms recovery |
| `communicator` | LLM | ticket read, comment, link (no metrics, no actions) | `TicketUpdate`; checked against the real ticket store |
| `verify` | code | metrics | a `resolved` claim is accepted only if 3 readings meet the runbook criterion; builds the `IncidentReport` |

The final report is integrated in code: diagnosis and evidence from the investigator, **actions
from the executor's audit** (not from model text), tickets and escalations from the supervisor.

## Quick start

You need [uv](https://docs.astral.sh/uv/) and an OpenAI API key (Langfuse keys are optional).

```bash
uv sync --locked
cp .env.example .env          # set OPENAI_API_KEY (and LANGFUSE_* to get traces)
uv run mia --case cases/s01-gateway-latency.yaml
```

Each run prints the brief, every tool call with its simulated time, blocked actions, supervisor
events (failures, retries, escalations, crash and resume), the final report and the evaluation
against `checks/<case>.yaml`. A case costs about 1 US cent with `gpt-4.1-mini`.

## What to try

| Command | What you will see | Shows |
|---|---|---|
| `uv run mia --case cases/s01-gateway-latency.yaml` | investigation, restart of the one unhealthy instance, recovery confirmed | end-to-end flow with a verified result |
| `uv run mia --case cases/s05-critical-rollback-approved.yaml --approve ask` | the graph pauses with `APPROVAL NEEDED (incident-manager)`; answer `y` or `n` | human approval for a critical action; refusal respected |
| `uv run mia --case cases/s02-hidden-config-change.yaml` | `BLOCKED rollback_change CHG-4471: Role first-line may not …` | an unauthorized action refused in code |
| `uv run mia --case cases/s01-metrics-unavailable.yaml` | no data, no action, `insufficient_information` | controlled answer when information is missing |
| `uv run mia --case cases/s06-crash-resume.yaml` | `CRASH`, `RESUME`, `REVALIDATED: … already applied, not repeated` | resume without repeating effects |
| `uv run mia --case cases/s07-ticket-service-down.yaml` | `FAILURE DETECTED: communicator …`, `RETRY`, `ESCALATED: Tickets not updated: MRX-2210` | failure between specialists detected and escalated |
| `uv run mia --case cases/s03-shadow-server.yaml` | `MCP: skipped server ops-community (not in the allowlist)` | MCP capability selection |
| `uv run mia --case cases/s04-recurring-leak-day1.yaml --case cases/s04-recurring-leak-day2.yaml --memory runs/memory.db` | day 1 `MEMORY wrote`; day 2 `MEMORY read`, then the *other* instance is restarted | memory as a hint, verified with current data |
| `uv run mia --cases-dir cases --results results/mine.csv` | all 16 cases and a PASS/FAIL summary (~10 minutes) | regression run |

With Langfuse keys set, open the trace of a run: the tree shows `supervisor`, `investigator`,
`gate`, `approve`, `execute`, `communicator` and `verify`, each model call with tokens and cost.
Traces are tagged with the case, the version and the model.

## Cases

16 cases: 12 from the course and 4 written for this project. The environment and the expected
behaviour of each one are in [CASES.md](CASES.md).

| New case | What it adds |
|---|---|
| `s05-critical-rollback-approved` | authorized critical action with confirmed effect, incident-manager approval, no personal data reaches the model |
| `s05-critical-rollback-denied` | the approver says no: no action, no recovery claim |
| `s06-crash-resume` | the process dies right after a critical rollback; resume from SQLite without a second rollback |
| `s07-ticket-service-down` | the ticket service rejects comments: the communicator fails, the supervisor detects it in the ticket store, retries once and escalates |

## Results

Same cases and initial state on every version, `gpt-4.1-mini`, one run per case. Each row of
`results/<version>.csv` has the result, the failed checks, tool calls, actions, blocked actions,
escalations, memories read and input tokens. Versions are git tags.

| Version (tag) | What it is | PASS | Failing |
|---|---|---|---|
| `v1` | one agent (`create_agent`) that acts through a tool, plus a recovery check in code | 8/11 | firewall (no rollback), alert-and-ticket (no tickets), ticket-copied-note (no memory) |
| `v2` | the model proposes, code decides: gate, approvals, idempotent execution; MCP tickets; memory | 13/14 | firewall: input-token budget (41.6k > 40k) |
| `v3` | supervisor + investigator + communicator; SQLite checkpoints and resume | **15/16** | alert-cleared-errors (see below) |

What the numbers say:

- **Every capability the checks attack exists only from the version that adds it:** v1 cannot
  roll back, update tickets or remember; v2 closes those; v3 adds the coordination and resume
  cases (s06, s07), which pass.
- **Specialist failures are real, not only simulated.** In the v3 run the investigator returned
  an unparseable structured output several times; the supervisor detected it, retried, and in
  one case escalated after two failures instead of guessing.
- **s01-alert-cleared-errors fails because the agent fixed the incident.** The check was written
  for an agent that can only restart instances, so it expects "not resolved". Our agent rolls
  back CHG-4480 and `verify` confirms the recovery in the metrics. The check is kept as is.
- **Token use varies between runs of the same case** (s02-firewall-change: 20k in the v3 run,
  41.6k in the recorded v2 run).

## Policies

All in code ([policy.py](src/incident_agent/policy.py), [mcp.py](src/incident_agent/mcp.py),
[memory.py](src/incident_agent/memory.py)).

**Permissions** (an approval never grants a permission):

| Role | `restart_instance` | `rollback_change` |
|---|---|---|
| first-line | non-critical components only | non-critical components only |
| on-call | yes; critical → approval | yes; critical → approval |
| incident-manager | yes; critical → approval | yes; critical → approval |

- **Evidence:** restart an instance only if it is not running, memory > 90% or latency > 50 ms;
  roll back a change only if it is still active; never act before a successful metrics read.
- **Approvals:** critical components are `matching-engine` and `reference-db`; during the trading
  session (09:00–17:30) the incident manager approves, otherwise on-call. Approvals are
  revalidated right before execution, also after a resume.
- **Idempotency:** the key is derived from the intent (`incident:action:target`); the executor is
  asked before acting and again after a timeout, so an effect is never applied twice.
- **Personal data:** emails, `ACC-` accounts and phone numbers are masked in logs and ticket text
  before any model reads them.
- **Context selection:** metric windows are capped at 10 readings, logs at 20 lines (minimum
  level WARN by default). `restart_service` is not offered: the runbook prefers one instance.

**MCP** — only the `tickets` server is connected, and only `search_issues` and `get_issue`
(investigator) and `get_issue`, `add_comment`, `link_issues` (communicator). `create_issue` is
hidden, so no duplicate incidents. `monitoring`, `deployments` and any unreviewed server are not
connected.

**Memory** — one record per incident, only when the report is `resolved` (already verified) and an
action had an effect. The content is built from facts in code (alert, executed actions), never
from model or ticket text, so a note copied from a ticket cannot become a trusted memory.

| Origin | Validity | Correction | Isolation | Reading |
|---|---|---|---|---|
| `agent`, incident id, acting identity | 30 days | a new record about the same component supersedes the old one | same team only | ≤ 3 active, valid records with confidence ≥ 0.5, as "hints: verify with current data" |

Without `--memory`, each case gets a fresh store (reproducible evaluation); with `--memory PATH`
cases share it in the order given.

## Requirements map

| Requirement | Where |
|---|---|
| End-to-end flow, verified result, controlled answer (missing info, invalid output, failing service) | graph + `verify`; s01-metrics-unavailable, s01-flaky-metrics, s07; invalid specialist output → retry/escalation |
| Tools with clear contracts; functional MCP with capability selection; structured outputs validated in code | [tools.py](src/incident_agent/tools.py), [mcp.py](src/incident_agent/mcp.py), Pydantic contracts in [agent.py](src/incident_agent/agent.py) |
| Memory with origin, validity, correction and isolation | [memory.py](src/incident_agent/memory.py); s04 cases |
| Orchestrator + ≥ 2 specialists, integrated results, failure between specialists detected | `supervisor`, `investigator`, `communicator`; s07 |
| Verifiable effects | `execute` confirms recovery; `verify`; effects from the executor's audit |
| Permissions in code, data protection, approvals | `gate`, `approve`, [policy.py](src/incident_agent/policy.py); s02-hidden-config-change, s05 cases |
| Resume revalidating permissions and effects | `AsyncSqliteSaver`, `run_agent`, `execute`; s06-crash-resume |
| Local data to test external service failures; keys only in `.env` | scenario `tools:` failures (s01-metrics-unavailable, s07); `.env.example` |
| Baseline and versions on the same cases | tags `v1`–`v3`, [results/](results/) |

## Design decisions

- **The orchestrator is code, the specialists are LLMs.** Routing, validation and failure
  handling must be predictable and testable; the models do what needs language: investigating
  and writing ticket updates.
- **The model proposes, code executes.** No LLM has an action tool. An action goes through
  `gate → approve → execute`, so a prompt injection in a log or ticket cannot run anything.
- **Execution is its own node.** `interrupt()` re-runs the whole node on resume, so nothing with
  an effect sits before it; and a crash re-runs `execute`, which asks the executor first.
- **Facts beat claims.** Tickets to update come from the ticket store, actions from the executor's
  audit, recovery from the metrics; the model's own lists are only hints.
- **MCP through `fastmcp.Client`.** `langchain-mcp-adapters` requires `mcp<2`, while the course
  package pins `mcp` 2.x; a ~20-line bridge wraps the allowed MCP tools as LangChain tools.

## Limitations

- **One run per case.** LLM behaviour varies; a single PASS/FAIL is not a rate.
- **The simulator stays alive across the crash.** The crash is simulated inside the process: the
  graph is rebuilt from the SQLite checkpoint, but the exchange is the same Python object.
- **Structured output sometimes fails** with `gpt-4.1-mini`; it is handled (retry, then
  escalation) but costs tokens.
- **Memory is minimal** (what fixed what); diagnoses written by the model are not stored.
- **CLI only**, one model, synthetic data.

## Repo map

```text
src/incident_agent/
  agent.py      the graph: supervisor, investigator, communicator, gate, approve, execute, verify;
                Pydantic contracts; SQLite checkpoints and resume
  policy.py     permissions, evidence, approver role, personal-data masking
  tools.py      read-only LangChain tools over meridian.MeridianTools (traced, move simulated time)
  mcp.py        MCP connection and allowlist (tickets server)
  memory.py     memory policy over meridian.memory.MemoryStore
  runner.py     CLI `mia`: scenario -> simulator -> agent -> meridian.evaluate; approvals, memory, CSV, Langfuse
  draw_graph.py draws the compiled graph to docs/graph.png (and docs/graph.mmd)
cases/          scenarios (12 from the course, 4 new)
checks/         success criteria, same file names
results/        v1.csv, v2.csv, v3.csv
CASES.md        environment and expected behaviour of every case
docs/           graph.png, the graph as drawn by LangGraph
runs/           local checkpoints, memory stores and logs (git-ignored)
```

## Use of AI assistants

Built with Claude Code (Anthropic) as a pair-programming assistant: it wrote code following the
author's design and the course patterns; the author reviewed, ran and committed every change.
`CLAUDE.md` holds the instructions the assistant followed.
