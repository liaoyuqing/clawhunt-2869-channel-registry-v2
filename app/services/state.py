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
# Explicit, fail-closed report admission: unmapped statuses are a server fault.
REPORT_REFUSALS = {
    "pending_review": "409 CHANNEL_NOT_YET_ACTIVE",
    "rejected": "409 CHANNEL_NOT_YET_ACTIVE",
    "suspended": "409 CHANNEL_SUSPENDED",
    "terminated": "410 CHANNEL_TERMINATED",
}


def core(status: str, action: str, role: str, today: date, expires_on: date):
    if action == "submit_report":
        if status == "active":
            return (True, "allowed")
        return (False, REPORT_REFUSALS.get(status, "500 CHANNEL_STATUS_UNKNOWN"))
    if action == "scan_expiry":
        if status == "active" and expires_on <= today:
            return (True, "suspended")
        return (False, "not due")
    if status == "terminated":
        return (False, "410 CHANNEL_TERMINATED")
    if role != "channel_manager" and action in MANAGER_ACTIONS:
        return (False, "403 role channel_manager is required")
    nxt = TRANSITIONS.get((status, action))
    return (True, nxt) if nxt else (False, "409 invalid_transition")
