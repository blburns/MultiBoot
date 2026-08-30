"""Per-site overlay schema (owned by Multi-Netboot; never a round-trip blob)."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from multi_netboot.paths import sites_dir


class PXEArchMatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    option: int = 93
    value: int


class PXEArchRule(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    bootfile: str
    match: PXEArchMatch


class PXEConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    next_server: str
    bootfile_bios: str = "undionly.kpxe"
    bootfile_uefi: str = "ipxe.efi"
    default_arch: Literal["bios", "uefi"] = "bios"
    arch_rules: list[PXEArchRule] | None = None

    @model_validator(mode="after")
    def fill_arch_rules(self) -> PXEConfig:
        if self.arch_rules is None:
            self.arch_rules = [
                PXEArchRule(
                    name="bios",
                    bootfile=self.bootfile_bios,
                    match=PXEArchMatch(option=93, value=0),
                ),
                PXEArchRule(
                    name="uefi_x64",
                    bootfile=self.bootfile_uefi,
                    match=PXEArchMatch(option=93, value=7),
                ),
                PXEArchRule(
                    name="uefi_arm64",
                    bootfile=self.bootfile_uefi,
                    match=PXEArchMatch(option=93, value=11),
                ),
            ]
        return self


class DHCPConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = True
    subnet_name: str = "netboot"
    network: str
    range_start: str
    range_end: str
    gateway: str
    dns_servers: list[str] = Field(default_factory=lambda: ["8.8.8.8"])
    domain_name: str = "netboot.local"
    lease_time: int = 86400
    max_lease_time: int = 172800
    listen_addresses: list[str] = Field(default_factory=lambda: ["0.0.0.0:67"])
    pxe: PXEConfig | None = None


class TFTPConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = True
    root_directory: str = "/var/tftp"
    listen_address: str = "0.0.0.0"
    listen_port: int = 69
    ipv6_enabled: bool = False
    max_file_size: int = 33554432
    allowed_extensions: list[str] = Field(
        default_factory=lambda: ["kpxe", "efi", "pxe", "ipxe", "0"]
    )


class HTTPConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = True
    document_root: str = "/srv/http"
    listen: list[str] = Field(default_factory=lambda: ["0.0.0.0:80"])
    directory_listing: bool = False
    range_requests: bool = True
    index_files: list[str] = Field(default_factory=list)


class UploadConfig(BaseModel):
    """Operator upload via simple-sftpd (FTP/FTPS). Not a PXE path."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    listen_address: str = "0.0.0.0"
    listen_port: int = 21
    chroot_directory: str = "/srv/http/netboot"
    tftp_root: str | None = "/var/tftp"
    run_as_user: str = "ftp"
    run_as_group: str = "ftp"
    username: str = "netboot"
    home_directory: str | None = None
    allow_anonymous: bool = False
    require_ssl: bool = False
    max_connections: int = 20
    max_file_size: int = 8589934592


class DaemonFlags(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dhcp: bool = True
    tftp: bool = True
    http: bool = True
    upload: bool = False


class AgentRef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[a-zA-Z][a-zA-Z0-9_-]*$")
    label: str
    address: str
    local: bool = False
    port: int = Field(default=8744, ge=1, le=65535)
    daemons: DaemonFlags = Field(default_factory=DaemonFlags)

    @field_validator("address")
    @classmethod
    def address_safe(cls, v: str) -> str:
        v = v.strip()
        if not v or any(c in v for c in " \t\n;|&$()`<>'\""):
            raise ValueError("agent address contains unsafe characters")
        return v


class MenuSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = "Multi-Netboot"
    timeout_ms: int = 8000
    default: str = "local"


class ProfileInstance(BaseModel):
    model_config = ConfigDict(extra="forbid")

    profile: str
    vars: dict[str, object] = Field(default_factory=dict)


class ProfileBinding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    vendor: str
    release: str
    arch: str
    variant: str
    instance: str


class SiteConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[a-zA-Z][a-zA-Z0-9_-]*$")
    label: str
    topology: Literal["A", "B"] = Field(
        description="A = this site is DHCP; B = existing DHCP (options/proxy)"
    )
    http_base_url: str
    next_server: str
    menu: MenuSettings = Field(default_factory=MenuSettings)
    mirror_map: dict[str, str] = Field(default_factory=dict)
    profile_instances: dict[str, ProfileInstance] = Field(default_factory=dict)
    bindings: list[ProfileBinding] = Field(default_factory=list)
    dhcp: DHCPConfig | None = None
    tftp: TFTPConfig = Field(default_factory=TFTPConfig)
    http: HTTPConfig = Field(default_factory=HTTPConfig)
    upload: UploadConfig = Field(default_factory=UploadConfig)
    agents: list[AgentRef] = Field(default_factory=list)

    @field_validator("http_base_url")
    @classmethod
    def strip_slash(cls, v: str) -> str:
        return v.rstrip("/")

    @model_validator(mode="after")
    def topology_and_bindings(self) -> SiteConfig:
        ids = [a.id for a in self.agents]
        if len(ids) != len(set(ids)):
            raise ValueError(f"duplicate agent ids: {ids}")
        inst = set(self.profile_instances)
        for b in self.bindings:
            if b.instance not in inst:
                raise ValueError(f"binding instance '{b.instance}' not in profile_instances")
        if self.topology == "A":
            if self.dhcp is None or not self.dhcp.enabled:
                raise ValueError("topology A requires dhcp.enabled")
            if self.dhcp.pxe is None:
                self.dhcp.pxe = PXEConfig(next_server=self.next_server)
        if self.topology == "B" and self.dhcp and self.dhcp.enabled:
            raise ValueError("topology B must not enable DHCP on the agent (use existing DHCP)")
        return self


def site_dir(site_id: str, root: Path | None = None) -> Path:
    return (root or sites_dir()) / site_id


def load_site(site_id: str, root: Path | None = None) -> SiteConfig:
    path = site_dir(site_id, root) / "site.yaml"
    if not path.is_file():
        raise FileNotFoundError(f"site not found: {path}")
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    site = SiteConfig.model_validate(raw)
    if site.id != site_id:
        raise ValueError(f"site.yaml id '{site.id}' does not match directory '{site_id}'")
    return site


def list_sites(root: Path | None = None) -> list[str]:
    d = root or sites_dir()
    if not d.is_dir():
        return []
    return sorted(p.name for p in d.iterdir() if p.is_dir() and (p / "site.yaml").is_file())


def load_secrets(site_id: str, root: Path | None = None) -> dict[str, object]:
    path = site_dir(site_id, root) / "secrets.yaml"
    if not path.is_file():
        return {}
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    return raw if isinstance(raw, dict) else {}


def save_site(site: SiteConfig, root: Path | None = None) -> None:
    """Atomic write of a validated site overlay (no extra keys)."""
    SiteConfig.model_validate(site.model_dump())
    path = site_dir(site.id, root) / "site.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    text = yaml.safe_dump(
        site.model_dump(mode="json", exclude_none=True),
        sort_keys=False,
        default_flow_style=False,
    )
    tmp = path.with_suffix(".yaml.tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)
