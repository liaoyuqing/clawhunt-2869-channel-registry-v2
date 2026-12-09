from __future__ import annotations

import re
from pathlib import Path

import pytest

from scripts.seed_actors import parse_keys

ROOT = Path(__file__).resolve().parents[1]
HEX32 = re.compile(r"(?<![0-9a-fA-F])[0-9a-fA-F]{32}(?![0-9a-fA-F])")


@pytest.mark.parametrize(
    "raw",
    [
        None,
        "",
        '{"alice": "changeme"}',
        '{"alice": "' + "0" * 32 + '"}',
        '{"alice": "abc"}',
    ],
)
def test_actor_keys_reject_missing_or_placeholder_values(raw: str | None) -> None:
    with pytest.raises(SystemExit):
        parse_keys(raw)


def test_seed_accepts_only_hex_secrets_of_at_least_32_chars() -> None:
    keys = parse_keys('{"alice": "' + "a1" * 32 + '"}')
    assert keys["alice"]["secret"] == "a1" * 32


def test_source_tree_has_no_hardcoded_hex_secret_or_changeme() -> None:
    offenders: list[str] = []
    for folder in ("app", "scripts"):
        for path in (ROOT / folder).rglob("*.py"):
            text = path.read_text(encoding="utf-8")
            if HEX32.search(text) or "changeme" in text.lower():
                offenders.append(str(path.relative_to(ROOT)))
    assert offenders == []
