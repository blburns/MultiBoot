"""Machine inventory: MAC identity, status, assignment, DHCP reservations."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from multi_netboot.site import SiteConfig, site_dir

MachineStatus = Literal[
    "new",
    "ready",
    "allocated",
    "deploying",
    "deployed",
    "failed",
    "released",
]

PowerType = Literal["none", "manual", "ipmi", "redfish"]
_MAC_HEX = re.compile(r"[^0-9a-fA-F]")
_SAFE_HOST = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._:-]*$")


def normalize_mac(mac: str) -> str:
    hexed = _MAC_HEX.sub("", mac)
    if len(hexed) != 12:
        raise ValueError(f"MAC must be 12 hex digits, got {mac!r}")
    pairs = [hexed[i : i + 2].lower() for i in range(0, 12, 2)]
    return ":".join(pairs)


def mac_hexhyp(mac: str) -> str:
    """iPXE ${mac:hexhyp} form (aa-bb-cc-dd-ee-ff)."""
    return normalize_mac(mac).replace(":", "-")


def mac_compact(mac: str) -> str:
    return normalize_mac(mac).replace(":", "")


class PowerConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: PowerType = "none"
    address: str | None = None
    username: str | None = None
    system: str = "1"

    @field_validator("address")
    @classmethod
    def address_safe(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = v.strip()
        if not v or any(c in v for c in " \t\n;|&$()`<>'\""):
            raise ValueError("BMC address contains unsafe characters")
        return v

    @model_validator(mode="after")
    def bmc_needs_address(self) -> PowerConfig:
        if self.type in ("ipmi", "redfish") and not self.address:
            raise ValueError(f"power.type={self.type} requires address")
        return self


class MachineAssignment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    vendor: str
    release: str
    arch: str
    variant: str
    instance: str


class Machine(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[a-zA-Z][a-zA-Z0-9_-]*$")
    hostname: str
    mac: str
    arch: str = "amd64"
    ipv4: str | None = None
    status: MachineStatus = "new"
    pool: str = "default"
    tags: list[str] = Field(default_factory=list)
    assignment: MachineAssignment | None = None
    power: PowerConfig = Field(default_factory=PowerConfig)
    disk: str | None = None

    @field_validator("mac")
    @classmethod
    def mac_normalized(cls, v: str) -> str:
        return normalize_mac(v)

    @field_validator("hostname")
    @classmethod
    def hostname_safe(cls, v: str) -> str:
        v = v.strip()
        if not _SAFE_HOST.match(v):
            raise ValueError(f"invalid hostname {v!r}")
        return v


class MachineInventory(BaseModel):
    model_config = ConfigDict(extra="forbid")

    machines: list[Machine] = Field(default_factory=list)


def machines_path(site_id: str, root: Path | None = None) -> Path:
    return site_dir(site_id, root) / "machines.yaml"


def load_machines(site_id: str, root: Path | None = None) -> list[Machine]:
    path = machines_path(site_id, root)
    if not path.is_file():
        return []
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    inv = MachineInventory.model_validate(raw if isinstance(raw, dict) else {"machines": raw})
    return list(inv.machines)


def save_machines(site_id: str, machines: list[Machine], root: Path | None = None) -> None:
    validate_inventory(machines)
    path = machines_path(site_id, root)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = yaml.safe_dump(
        MachineInventory(machines=machines).model_dump(mode="json", exclude_none=True),
        sort_keys=False,
        default_flow_style=False,
    )
    tmp = path.with_suffix(".yaml.tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def get_machine(machines: list[Machine], machine_id: str) -> Machine:
    for m in machines:
        if m.id == machine_id:
            return m
    raise KeyError(f"machine not found: {machine_id}")


def find_by_mac(machines: list[Machine], mac: str) -> Machine | None:
    want = normalize_mac(mac)
    for m in machines:
        if m.mac == want:
            return m
    return None


def validate_inventory(machines: list[Machine]) -> None:
    ids: set[str] = set()
    macs: set[str] = set()
    ips: set[str] = set()
    for m in machines:
        if m.id in ids:
            raise ValueError(f"duplicate machine id '{m.id}'")
        if m.mac in macs:
            raise ValueError(f"duplicate MAC {m.mac}")
        if m.ipv4:
            if m.ipv4 in ips:
                raise ValueError(f"duplicate IPv4 {m.ipv4}")
            ips.add(m.ipv4)
        ids.add(m.id)
        macs.add(m.mac)


def validate_against_site(site: SiteConfig, machines: list[Machine]) -> None:
    validate_inventory(machines)
    inst = set(site.profile_instances)
    for m in machines:
        if m.assignment and m.assignment.instance not in inst:
            raise ValueError(
                f"machine {m.id} assignment instance "
                f"'{m.assignment.instance}' not in profile_instances"
            )


def dhcp_reservations(machines: list[Machine]) -> list[dict]:
    rows: list[dict] = []
    for m in machines:
        if not m.ipv4:
            continue
        rows.append(
            {
                "mac_address": m.mac,
                "ip_address": m.ipv4,
                "hostname": m.hostname,
                "is_static": True,
            }
        )
    return rows


def enlist_machine(
    machines: list[Machine],
    *,
    mac: str,
    hostname: str | None = None,
    machine_id: str | None = None,
    arch: str = "amd64",
    ipv4: str | None = None,
    pool: str = "default",
    tags: list[str] | None = None,
    power: PowerConfig | None = None,
    disk: str | None = None,
    ready: bool = False,
) -> Machine:
    mac_n = normalize_mac(mac)
    existing = find_by_mac(machines, mac_n)
    if existing:
        raise ValueError(f"MAC {mac_n} already enlisted as {existing.id}")
    mid = machine_id or f"n-{mac_compact(mac_n)}"
    host = hostname or mid
    machine = Machine(
        id=mid,
        hostname=host,
        mac=mac_n,
        arch=arch,
        ipv4=ipv4,
        status="ready" if ready else "new",
        pool=pool,
        tags=tags or [],
        power=power or PowerConfig(),
        disk=disk,
    )
    if any(m.id == machine.id for m in machines):
        raise ValueError(f"machine id '{machine.id}' already exists")
    machines.append(machine)
    validate_inventory(machines)
    return machine


def allocate_machine(machine: Machine) -> Machine:
    if machine.status not in ("new", "ready", "released"):
        raise ValueError(f"cannot allocate from status {machine.status}")
    machine.status = "allocated"
    return machine


def assign_machine(machine: Machine, assignment: MachineAssignment) -> Machine:
    machine.assignment = assignment
    return machine


def deploy_machine(machine: Machine, assignment: MachineAssignment | None = None) -> Machine:
    if assignment is not None:
        machine.assignment = assignment
    if machine.assignment is None:
        raise ValueError("deploy requires an image assignment")
    if machine.status in ("deploying", "deployed"):
        raise ValueError(f"cannot deploy from status {machine.status}; release first")
    if machine.status not in ("new", "ready", "allocated", "failed", "released"):
        raise ValueError(f"cannot deploy from status {machine.status}")
    machine.status = "deploying"
    return machine


def complete_machine(machine: Machine) -> Machine:
    if machine.status != "deploying":
        raise ValueError(f"cannot complete from status {machine.status}")
    machine.status = "deployed"
    return machine


def fail_machine(machine: Machine) -> Machine:
    if machine.status != "deploying":
        raise ValueError(f"cannot fail from status {machine.status}")
    machine.status = "failed"
    return machine


def release_machine(machine: Machine, *, keep_assignment: bool = False) -> Machine:
    if machine.status not in ("allocated", "deploying", "deployed", "failed"):
        raise ValueError(f"cannot release from status {machine.status}")
    machine.status = "ready"
    if not keep_assignment:
        machine.assignment = None
    return machine


def replace_machine(machines: list[Machine], updated: Machine) -> list[Machine]:
    out: list[Machine] = []
    found = False
    for m in machines:
        if m.id == updated.id:
            out.append(updated)
            found = True
        else:
            out.append(m)
    if not found:
        raise KeyError(f"machine not found: {updated.id}")
    validate_inventory(out)
    return out
