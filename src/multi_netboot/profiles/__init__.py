"""Profile metadata and unattended file rendering."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from jinja2 import Environment, FileSystemLoader, StrictUndefined
from pydantic import BaseModel, ConfigDict, Field

from multi_netboot.catalog import VendorCatalog
from multi_netboot.catalog.load import load_catalogs
from multi_netboot.machines import Machine
from multi_netboot.menu.compile import machine_unattended_dir, unattended_dir
from multi_netboot.mirrors import ResolvedMirror, resolve_for_release
from multi_netboot.paths import profiles_dir
from multi_netboot.site import SiteConfig, load_secrets
from multi_netboot.yamlutil import SAFE_TEMPLATE, atomic_text, atomic_yaml, require_id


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


def profile_file(profile_id: str, directory: Path | None = None) -> Path:
    return (directory or profiles_dir()) / f"{require_id(profile_id, what='profile')}.yaml"


def load_profile_templates(
    profile: ProfileDef,
    directory: Path | None = None,
) -> dict[str, str]:
    d = directory or profiles_dir()
    files: dict[str, str] = {}
    for out in profile.outputs:
        name = Path(out.template).name
        path = d / name
        files[name] = path.read_text(encoding="utf-8") if path.is_file() else ""
    return files


def save_profile_def(
    profile: ProfileDef,
    templates: dict[str, str] | None = None,
    directory: Path | None = None,
) -> Path:
    require_id(profile.id, what="profile")
    d = directory or profiles_dir()
    path = profile_file(profile.id, d)
    atomic_yaml(path, profile.model_dump(mode="json", exclude_none=True))
    files = dict(templates or {})
    for out in profile.outputs:
        name = Path(out.template).name
        files.setdefault(name, (d / name).read_text(encoding="utf-8") if (d / name).is_file() else "")
    for name, text in files.items():
        base = Path(name).name
        if not SAFE_TEMPLATE.match(base):
            raise ValueError(f"invalid template name {name!r}")
        atomic_text(d / base, text)
    return path


def delete_profile_def(profile_id: str, directory: Path | None = None) -> None:
    d = directory or profiles_dir()
    defs = load_profile_defs(d)
    if profile_id not in defs:
        raise FileNotFoundError(f"profile not found: {profile_id}")
    pdef = defs[profile_id]
    others = {p.id: p for pid, p in defs.items() if pid != profile_id}
    used_templates = {
        Path(out.template).name
        for other in others.values()
        for out in other.outputs
    }
    profile_file(profile_id, d).unlink()
    for out in pdef.outputs:
        name = Path(out.template).name
        path = d / name
        if path.is_file() and name not in used_templates:
            path.unlink()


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


def render_machine_unattended(
    site: SiteConfig,
    machine: Machine,
    *,
    catalogs: list[VendorCatalog] | None = None,
    secrets: dict[str, Any] | None = None,
    templates_dir: Path | None = None,
) -> dict[str, str]:
    """Hostname/disk from the machine record under unattended/machines/{id}/."""
    if machine.status != "deploying" or machine.assignment is None:
        return {}
    catalogs = catalogs if catalogs is not None else load_catalogs()
    defs = load_profile_defs(templates_dir)
    secrets = secrets if secrets is not None else load_secrets(site.id)
    assignment = machine.assignment
    if assignment.instance not in site.profile_instances:
        raise KeyError(f"unknown profile instance '{assignment.instance}'")
    inst = site.profile_instances[assignment.instance]
    if inst.profile not in defs:
        raise KeyError(f"unknown profile '{inst.profile}'")
    by_vendor = {c.vendor: c for c in catalogs}
    vendor = by_vendor[assignment.vendor]
    release = next(r for r in vendor.releases if r.id == assignment.release)
    mirror = resolve_for_release(
        site, vendor, release.version, assignment.arch, release.codename
    )
    vars_ = dict(inst.vars)
    vars_["hostname"] = machine.hostname
    if machine.disk:
        vars_["disk"] = machine.disk
    if site.dhcp and site.dhcp.domain_name:
        vars_.setdefault("domain", site.dhcp.domain_name)
    rendered = render_profile(
        defs[inst.profile],
        vars=vars_,
        mirror=mirror,
        secrets=secrets,
        site=site,
        templates_dir=templates_dir,
    )
    prefix = machine_unattended_dir(machine.id)
    return {f"{prefix}/{name}": text for name, text in rendered.items()}


def list_profile_families() -> list[str]:
    return sorted({p.family for p in load_profile_defs().values()})
