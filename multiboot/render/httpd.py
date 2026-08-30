"""Emit simple-httpd YAML for the netboot document root."""

from __future__ import annotations

from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from multiboot.schema import HTTPConfig, MultibootConfig


def _templates_dir() -> Path:
    return Path(__file__).resolve().parent.parent / "templates"


def render_httpd(cfg: MultibootConfig, dest: Path) -> None:
    http = cfg.http or HTTPConfig()
    env = Environment(
        loader=FileSystemLoader(_templates_dir()),
        autoescape=select_autoescape(enabled_extensions=()),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    tpl = env.get_template("httpd.yaml.j2")
    text = tpl.render(http=http.model_dump(), network=cfg.network.model_dump())
    dest.write_text(text, encoding="utf-8")
