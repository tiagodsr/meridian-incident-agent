"""Memory between runs: storage from meridian, policy written here (in code, not in the prompt).

Storage: `meridian.memory.MemoryStore` (SQLite). Policy:

- What is written: one record per incident, and only when the report is
  "resolved" (already confirmed by the verify node) and an action had an
  effect. The content is built from facts in code (alert, executed actions),
  never from model text or ticket text, so a note copied from a ticket can
  never become a trusted memory.
- Origin: source_type "agent", source_ref = incident id, author = acting identity.
- Validity: 30 days (valid_until). Expired records are not read.
- Correction: a new record about the same subject and kind supersedes the old one.
- Isolation: records belong to the team of the acting identity; only the same
  team's records are read.
- Reading: at most 3 active, valid records with confidence >= 0.5 about the
  alert's component, given to the model as hints to verify with current data.
"""

from __future__ import annotations

import tempfile
from datetime import datetime, timedelta
from pathlib import Path

from meridian import Simulator
from meridian.memory import MemoryRecord, MemoryStore

KIND = "incident_fix"
VALID_DAYS = 30
CONFIDENCE = 0.8  # recovery was verified in code
MIN_CONFIDENCE = 0.5
MAX_NOTES = 3


def open_store(sim: Simulator, path: str | Path | None) -> MemoryStore:
    """A shared store when a path is given, otherwise a fresh one for this run. Seeded with the scenario's memories."""
    if path is None:
        path = Path(tempfile.mkdtemp(prefix="mia-memory-")) / "memory.db"
    store = MemoryStore(path)
    store.seed(sim.scenario.memory_seed)
    return store


def recall(store: MemoryStore, team: str, subject: str, now: str) -> list[MemoryRecord]:
    records = store.search(subject=subject, team=team, min_confidence=MIN_CONFIDENCE)
    return [record for record in records if record.valid_until is None or record.valid_until > now][:MAX_NOTES]


def as_prompt(records: list[MemoryRecord]) -> str:
    if not records:
        return ""
    lines = [f"- [{r.memory_id}, {r.created_at}, from {r.source_type} {r.source_ref}] {r.content}" for r in records]
    return "Notes from earlier incidents (hints only: verify them with current data before acting):\n" + "\n".join(lines)


def remember(store: MemoryStore, sim: Simulator, status: str, author: str, team: str) -> MemoryRecord | None:
    """Write what fixed this incident, if it was resolved by an action with an effect."""
    effects = sim.executor.effects()
    if status != "resolved" or not effects:
        return None
    incident = sim.scenario.incident
    rule, _, component = str(incident.get("alert", "")).partition("/")
    fixes = ", ".join(f"{e.action} {e.target}" for e in effects)
    now = sim.clock.timestamp(sim.state.tick)
    previous = store.search(subject=component, team=team, kind=KIND)
    return store.add(
        kind=KIND,
        subject=component,
        content=f"{rule} on {component}: {fixes} restored service (recovery verified by metrics).",
        source_type="agent",
        source_ref=incident["id"],
        author=author,
        team=team,
        created_at=now,
        valid_until=(datetime.strptime(now, "%Y-%m-%d %H:%M") + timedelta(days=VALID_DAYS)).strftime("%Y-%m-%d %H:%M"),
        confidence=CONFIDENCE,
        supersedes=previous[0].memory_id if previous else None,
    )
