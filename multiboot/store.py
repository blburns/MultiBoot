"""Atomic load/save for multiboot.yaml."""

from __future__ import annotations

import json
import os
import shutil
import time
from pathlib import Path

import yaml

from multiboot.load import load_config
from multiboot.schema import MultibootConfig


class ConfigStore:
    """Read/write multiboot.yaml and track render metadata."""

    def __init__(self, config_path: Path, dist_path: Path) -> None:
        self.config_path = config_path.resolve()
        self.dist_path = dist_path.resolve()
        self._meta_path = self.config_path.with_suffix(".meta.json")

    @classmethod
    def from_env(cls) -> ConfigStore:
        config = Path(os.environ.get("MULTIBOOT_CONFIG", "multiboot.yaml"))
        dist = Path(os.environ.get("MULTIBOOT_DIST", "dist"))
        return cls(config, dist)

    def load(self) -> MultibootConfig:
        if not self.config_path.is_file():
            raise FileNotFoundError(f"config not found: {self.config_path}")
        return load_config(self.config_path)

    def save(self, cfg: MultibootConfig) -> None:
        MultibootConfig.model_validate(cfg.model_dump())
        text = dump_config_yaml(cfg)
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.config_path.with_suffix(".yaml.tmp")
        tmp.write_text(text, encoding="utf-8")
        if self.config_path.is_file():
            bak = self.config_path.with_suffix(".yaml.bak")
            shutil.copy2(self.config_path, bak)
        tmp.replace(self.config_path)
        self._archive_history(text)

    def read_yaml(self) -> str:
        if not self.config_path.is_file():
            raise FileNotFoundError(f"config not found: {self.config_path}")
        return self.config_path.read_text(encoding="utf-8")

    def save_yaml(self, text: str) -> MultibootConfig:
        cfg = MultibootConfig.model_validate(yaml.safe_load(text))
        self.save(cfg)
        return cfg

    def backup_text(self) -> str | None:
        bak = self.config_path.with_suffix(".yaml.bak")
        if bak.is_file():
            return bak.read_text(encoding="utf-8")
        return None

    def history_dir(self) -> Path:
        return self.config_path.parent / ".multiboot" / "history"

    def list_history(self) -> list[dict]:
        d = self.history_dir()
        if not d.is_dir():
            return []
        items = []
        for p in sorted(d.glob("*.yaml"), reverse=True):
            items.append({"id": p.stem, "path": str(p), "mtime": p.stat().st_mtime})
        return items

    def restore_history(self, history_id: str) -> MultibootConfig:
        p = self.history_dir() / f"{history_id}.yaml"
        if not p.is_file():
            raise FileNotFoundError(f"history not found: {history_id}")
        cfg = load_config(p)
        self.save(cfg)
        return cfg

    def _archive_history(self, text: str) -> None:
        d = self.history_dir()
        d.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%dT%H%M%S")
        dest = d / f"{stamp}.yaml"
        dest.write_text(text, encoding="utf-8")
        files = sorted(d.glob("*.yaml"))
        extra = files[:-20]
        for old in extra:
            old.unlink(missing_ok=True)

    def last_render_time(self) -> float | None:
        if not self._meta_path.is_file():
            return None
        try:
            data = json.loads(self._meta_path.read_text(encoding="utf-8"))
            return float(data.get("last_render_time"))
        except (json.JSONDecodeError, TypeError, ValueError):
            return None

    def record_render(self) -> float:
        ts = time.time()
        self._meta_path.write_text(
            json.dumps({"last_render_time": ts}, indent=2) + "\n",
            encoding="utf-8",
        )
        return ts


def dump_config_yaml(cfg: MultibootConfig) -> str:
    """Serialize config to YAML preserving explicit null sections."""
    data = cfg.model_dump(mode="json")
    return yaml.safe_dump(data, sort_keys=False, default_flow_style=False)


def config_to_dict(cfg: MultibootConfig) -> dict:
    return cfg.model_dump(mode="json")
