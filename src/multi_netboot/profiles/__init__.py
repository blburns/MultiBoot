"""Profile metadata and unattended file rendering."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from jinja2 import Environment, FileSystemLoader, StrictUndefined
from pydantic import BaseModel, ConfigDict, Field

from multi_netboot.catalog import VendorCatalog
from multi_netboot.catalog.load import load_catalogs
from multi_netboot.menu.compile import unattended_dir
from multi_netboot.mirrors import ResolvedMirror, resolve_for_release
from multi_netboot.paths import profiles_dir
from multi_netboot.site import SiteConfig, load_secrets


class ProfileOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    template: str
    filename: str


class ProfileDef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    family: str
    label: str
    outputs: list[ProfileOutput]
    defaults: dict[str, Any] = Field(default_factory=dict)


def load_profile_defs(directory: Path | None = None) -> dict[str, ProfileDef]:
    d = directory or profiles_dir()
    found: dict[str, ProfileDef] = {}
    for path in sorted(d.glob("*.yaml")):
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        pdef = ProfileDef.model_validate(raw)
        found[pdef.id] = pdef
    return found


def _jinja_env(directory: Path | None = None) -> Environment:
    d = directory or profiles_dir()
    return Environment(
        loader=FileSystemLoader(str(d)),
        undefined=StrictUndefined,
        keep_trailing_newline=True,
        trim_blocks=True,
        lstrip_blocks=True,
    )


def render_profile(
    profile: ProfileDef,
    *,
    vars: dict[str, Any],
    mirror: ResolvedMirror | None = None,
    secrets: dict[str, Any] | None = None,
    site: SiteConfig | None = None,
    templates_dir: Path | None = None,
) -> dict[str, str]:
    env = _jinja_env(templates_dir)
    ctx: dict[str, Any] = {**profile.defaults, **vars}
    if mirror is not None:
        ctx["mirror"] = mirror.model_dump()
    ctx["secrets"] = secrets or {}
    if site is not None:
        ctx["site"] = {
            "id": site.id,
            "label": site.label,
            "http_base_url": site.http_base_url,
            "domain": site.dhcp.domain_name if site.dhcp else "netboot.local",
        }
    files: dict[str, str] = {}
    for out in profile.outputs:
        files[out.filename] = env.get_template(out.template).render(**ctx)
    return files


def render_site_unattended(
    site: SiteConfig,
    *,
    catalogs: list[VendorCatalog] | None = None,
    secrets: dict[str, Any] | None = None,
    templates_dir: Path | None = None,
) -> dict[str, str]:
    """Return relative HTTP paths → rendered unattended files."""
    catalogs = catalogs if catalogs is not None else load_catalogs()
    defs = load_profile_defs(templates_dir)
    secrets = secrets if secrets is not None else load_secrets(site.id)
    by_vendor = {c.vendor: c for c in catalogs}
    files: dict[str, str] = {}
    for binding in site.bindings:
        inst = site.profile_instances[binding.instance]
        if inst.profile not in defs:
            raise KeyError(f"unknown profile '{inst.profile}'")
        vendor = by_vendor[binding.vendor]
        release = next(r for r in vendor.releases if r.id == binding.release)
        mirror = resolve_for_release(
            site, vendor, release.version, binding.arch, release.codename
        )
        rendered = render_profile(
            defs[inst.profile],
            vars=inst.vars,
            mirror=mirror,
            secrets=secrets,
            site=site,
            templates_dir=templates_dir,
        )
        prefix = unattended_dir(binding.vendor, release.version, binding.arch)
        for name, text in rendered.items():
            files[f"{prefix}/{name}"] = text
    return files


def list_profile_families() -> list[str]:
    return sorted({p.family for p in load_profile_defs().values()})
