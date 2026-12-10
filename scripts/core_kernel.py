#!/usr/bin/env python3
"""Standalone state-machine/expiry/RBAC kernel; standard library only."""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.services.state import core

C = date(2026, 12, 31)
CASES = (
    ("pending_review", "approve", "channel_manager", C, C),
    ("active", "scan_expiry", "system", C, C),
    ("active", "submit_report", "staff", C, C),
    ("pending_review", "approve", "staff", C, C),
    ("terminated", "submit_report", "staff", C, C),
    ("suspended", "submit_report", "staff", C, C),
)
for status, action, role, today, expires_on in CASES:
    print(status, action, role, "->", core(status, action, role, today, expires_on))
