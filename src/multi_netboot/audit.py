"""JSONL audit of catalog/profile/apply actions."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from multi_netboot.paths import repo_root


def audit_path() -> Path:
    p = repo_root() / "var" / "audit.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def log_event(action: str, *, who: str, site: str | None = None, detail: dict | None = None) -> None:
    rec = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "who": who,
        "action": action,
        "site": site,
        "detail": detail or {},
    }
    path = audit_path()
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, sort_keys=True) + "\n")


def recent(limit: int = 50) -> list[dict]:
    path = audit_path()
    if not path.is_file():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    out: list[dict] = []
    for line in lines[-limit:]:
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return list(reversed(out))
