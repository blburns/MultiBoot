"""Emit DHCP YAML skeleton for simple-dhcpd."""

from __future__ import annotations

from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from multiboot.schema import MultibootConfig


def _templates_dir() -> Path:
    return Path(__file__).resolve().parent.parent / "templates"


def render_dhcp_text(cfg: MultibootConfig) -> str | None:
    if not cfg.dhcp:
        return None
    env = Environment(
        loader=FileSystemLoader(_templates_dir()),
        autoescape=select_autoescape(enabled_extensions=()),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    return env.get_template("dhcp.yaml.j2").render(
        dhcp=cfg.dhcp.model_dump(), network=cfg.network.model_dump()
    )


def render_dhcp(cfg: MultibootConfig, dest: Path) -> None:
    text = render_dhcp_text(cfg)
    if text is None:
        return
    dest.write_text(text, encoding="utf-8")
