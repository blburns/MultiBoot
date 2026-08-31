"""Atomic YAML writes for operator-edited files."""

from __future__ import annotations

import re
from pathlib import Path

import yaml

SAFE_ID = re.compile(r"^[a-zA-Z][a-zA-Z0-9_-]*$")
SAFE_TEMPLATE = re.compile(r"^[a-zA-Z0-9_.-]+\.j2$")


def require_id(value: str, *, what: str = "id") -> str:
    text = (value or "").strip()
    if not SAFE_ID.match(text):
        raise ValueError(f"invalid {what} {value!r}")
    return text


def atomic_yaml(path: Path, data: dict | list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = yaml.safe_dump(data, sort_keys=False, default_flow_style=False)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def atomic_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)
