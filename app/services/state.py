from __future__ import annotations

from datetime import date

TRANSITIONS = {
    ("pending_review", "approve"): "active",
    ("pending_review", "reject"): "rejected",
    ("active", "suspend"): "suspended",
    ("suspended", "resume"): "active",
    ("active", "terminate"): "terminated",
    ("suspended", "terminate"): "terminated",
}
MANAGER_ACTIONS = frozenset({"approve", "reject", "suspend", "resume", "terminate", "agreement"})


def core(status: str, action: str, role: str, today: date, expires_on: date):
    if action == "submit_report":
        return (status == "active", "allowed" if status == "active" else "report blocked")
    if action == "scan_expiry":
        if status == "active" and expires_on <= today:
            return (True, "suspended")
        return (False, "not due")
    if role != "channel_manager" and action in MANAGER_ACTIONS:
        return (False, "403 role channel_manager is required")
    nxt = TRANSITIONS.get((status, action))
    return (True, nxt) if nxt else (False, "409 invalid_transition")
