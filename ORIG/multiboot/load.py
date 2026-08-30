"""Load multiboot.yaml."""

from __future__ import annotations

from pathlib import Path

import yaml

from multiboot.schema import MultibootConfig


def load_config(path: Path) -> MultibootConfig:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("config must be a YAML mapping")
    return MultibootConfig.model_validate(raw)
