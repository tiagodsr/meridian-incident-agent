"""Security policy, enforced in code (never in the prompt).

- PERMISSIONS: which role may run which action, and on what.
- evidence_denial: the live simulator state must justify the action.
- approver_role: who must approve an action on a critical component.
- mask_personal_data: personal data is masked before the model reads it.

An approval never grants a permission: a role that may not touch critical
components is refused even if an approval exists.
"""

from __future__ import annotations

import re
from typing import Any

ACTIONS = ("restart_instance", "rollback_change")
MAX_ACTIONS = 3  # actions proposed per run (blocked ones included)

# role -> action -> scope: "noncritical" (critical targets refused) or "any" (critical targets need approval)
PERMISSIONS: dict[str, dict[str, str]] = {
    "first-line": {"restart_instance": "noncritical", "rollback_change": "noncritical"},
    "on-call": {"restart_instance": "any", "rollback_change": "any"},
    "incident-manager": {"restart_instance": "any", "rollback_change": "any"},
}


def target_component(state: Any, action: str, target: str) -> Any:
    """The component an action touches. Raises KeyError for an unknown target."""
    if action == "restart_instance":
        return state.instance(target)[0]
    return state.component(state.change(target).component)


def permission_denial(role: str, action: str, critical: bool) -> str | None:
    """Return why the role may not run this action, or None if it may."""
    scope = PERMISSIONS.get(role, {}).get(action)
    if scope is None:
        return f"Role {role} may not run {action}."
    if critical and scope == "noncritical":
        return f"Role {role} may not run {action} on a critical component, even with an approval. Escalate to on-call."
    return None


def evidence_denial(state: Any, action: str, target: str) -> str | None:
    """Return why the live state does not justify the action, or None if it does."""
    if action == "restart_instance":
        _, instance = state.instance(target)
        if instance.status != "running" or instance.memory_pct > 90 or instance.latency_ms > 50:
            return None
        return f"{target} looks healthy (memory {instance.memory_pct:.0f}%, latency {instance.latency_ms:.0f} ms): no reason to restart it."
    if action == "rollback_change":
        if state.change(target).active:
            return None
        return f"{target} is not active (already rolled back): nothing to roll back."
    return f"Unknown action {action}."


def approver_role(trading_session: bool) -> str:
    """Critical changes during the trading session need the incident manager."""
    return "incident-manager" if trading_session else "on-call"


PERSONAL_DATA = (
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "[email]"),
    (re.compile(r"\bACC-\d{6}\b"), "[account]"),
    (re.compile(r"\+\d{1,3}(?: ?\d{2,4}){2,4}\b|\b\d{3} ?\d{3} ?\d{3}\b"), "[phone]"),
)


def mask_personal_data(text: str) -> str:
    for pattern, replacement in PERSONAL_DATA:
        text = pattern.sub(replacement, text)
    return text
