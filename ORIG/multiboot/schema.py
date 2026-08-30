"""Pydantic schema for multiboot.yaml."""

from __future__ import annotations

from typing import Annotated, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class NetworkConfig(BaseModel):
    """HTTP URL for iPXE assets (scheme + host + path prefix, no trailing slash)."""

    model_config = ConfigDict(extra="forbid")

    http_base_url: str

    @field_validator("http_base_url")
    @classmethod
    def strip_trailing_slash(cls, v: str) -> str:
        return v.rstrip("/")


class PXEArchMatch(BaseModel):
    """Match a DHCP client class (typically option 93, client architecture)."""

    model_config = ConfigDict(extra="forbid")

    option: int = Field(default=93, description="DHCP option number (93 = client architecture)")
    value: int = Field(description="Option value: 0=BIOS, 7=UEFI x64, 9=EFI EBC, 11=ARM64")


class PXEArchRule(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    bootfile: str
    match: PXEArchMatch


class PXEConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    next_server: str = Field(description="TFTP server IP for DHCP option / next-server")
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
            ]
        return self


class DHCPConfig(BaseModel):
    """Subnet + PXE hints for simple-dhcpd (align keys with your daemon version)."""

    model_config = ConfigDict(extra="forbid")

    subnet_name: str = "netboot"
    network: str = Field(examples=["192.168.50.0/24"])
    range_start: str = "192.168.50.100"
    range_end: str = "192.168.50.200"
    gateway: str = "192.168.50.1"
    dns_servers: list[str] = Field(default_factory=lambda: ["192.168.50.1", "8.8.8.8"])
    domain_name: str = "netboot.local"
    lease_time: int = 86400
    max_lease_time: int = 172800
    listen_addresses: list[str] = Field(default_factory=lambda: ["0.0.0.0:67"])
    pxe: PXEConfig | None = None


class TFTPConfig(BaseModel):
    """simple-tftpd — TFTP root for iPXE NBPs only."""

    model_config = ConfigDict(extra="forbid")

    root_directory: str = "/var/tftp"
    listen_address: str = "0.0.0.0"
    listen_port: int = 69
    ipv6_enabled: bool = False
    max_file_size: int = 33554432
    allowed_extensions: list[str] = Field(
        default_factory=lambda: ["kpxe", "efi", "pxe", "ipxe", "0"]
    )


class HTTPConfig(BaseModel):
    """simple-httpd — static document root that exposes /netboot/."""

    model_config = ConfigDict(extra="forbid")

    document_root: str = Field(
        default="/srv/http",
        description="simple-httpd document root; place rendered netboot/ under this path",
    )
    listen: list[str] = Field(default_factory=lambda: ["0.0.0.0:80"])
    directory_listing: bool = False
    range_requests: bool = True
    index_files: list[str] = Field(default_factory=list)


class SFTPConfig(BaseModel):
    """simple-sftpd — operator upload of netboot assets (FTP/FTPS). Not a PXE path."""

    model_config = ConfigDict(extra="forbid")

    listen_address: str = "0.0.0.0"
    listen_port: int = 21
    chroot_directory: str = Field(
        default="/srv/http/netboot",
        description="Jail for the operator account; typically document_root/netboot",
    )
    tftp_root: str | None = Field(
        default="/var/tftp",
        description="Documented second tree (NBPs); not the FTP chroot",
    )
    run_as_user: str = "ftp"
    run_as_group: str = "ftp"
    username: str = Field(default="netboot", description="FTP login; set the password on the daemon host")
    home_directory: str | None = None
    allow_anonymous: bool = False
    require_ssl: bool = False
    max_connections: int = 20
    max_file_size: int = 8589934592


class HostDaemons(BaseModel):
    """Which netboot daemons this host is expected to run."""

    model_config = ConfigDict(extra="forbid")

    dhcp: bool = True
    tftp: bool = True
    http: bool = True
    sftp: bool = False


class HostConfig(BaseModel):
    """A netboot server MultiBoot can probe (local systemd or SSH). Passwords are never stored."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[a-zA-Z][a-zA-Z0-9_-]*$")
    label: str
    address: str = Field(description="Hostname or IPv4; used for SSH and TCP probes")
    local: bool = Field(default=False, description="Run probes on this machine (no SSH)")
    ssh_user: str = Field(default="root", pattern=r"^[a-zA-Z][a-zA-Z0-9._-]*$")
    ssh_port: int = Field(default=22, ge=1, le=65535)
    ssh_key_env: str = Field(
        default="MULTIBOOT_SSH_KEY",
        description="Environment variable naming a private-key path (not the key itself)",
    )
    http_base_url: str | None = Field(
        default=None,
        description="Override network.http_base_url for HEAD boot.ipxe on this host",
    )
    daemons: HostDaemons = Field(default_factory=HostDaemons)

    @field_validator("address")
    @classmethod
    def address_safe(cls, v: str) -> str:
        v = v.strip()
        if not v or any(c in v for c in " \t\n;|&$()`<>'\""):
            raise ValueError("host address contains unsafe characters")
        return v

    @field_validator("http_base_url")
    @classmethod
    def strip_http_slash(cls, v: str | None) -> str | None:
        return v.rstrip("/") if v else v


class GapEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["gap"] = "gap"
    label: str = "-------------------------"


class LocalEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["local"] = "local"
    id: str = "local"
    label: str = "Boot local disk"
    enabled: bool = True


class ShellEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["shell"] = "shell"
    id: str = "shell"
    label: str = "iPXE shell"
    enabled: bool = True


class RebootEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["reboot"] = "reboot"
    id: str = "reboot"
    label: str = "Reboot"
    enabled: bool = True


class LinuxEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["linux"] = "linux"
    id: str
    label: str
    kernel: str = Field(description="Path under netboot root, e.g. assets/debian/vmlinuz")
    initrd: str
    cmdline: str = ""
    enabled: bool = True


class MemdiskIsoEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["memdisk_iso"] = "memdisk_iso"
    id: str
    label: str
    memdisk: str = Field(default="isos/memdisk", description="Path to memdisk binary under netboot")
    iso: str = Field(description="Path to .iso under netboot root")
    enabled: bool = True


class ChainEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["chain"] = "chain"
    id: str
    label: str
    url: str = Field(description="Full URL to chain (e.g. another .ipxe script)")
    enabled: bool = True


class EchoEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["echo"] = "echo"
    id: str
    label: str
    message: str = "Configure this entry in multiboot.yaml"
    enabled: bool = True


class WimbootEntry(BaseModel):
    """Windows PE / Setup via iPXE wimboot (paths relative to netboot root)."""

    model_config = ConfigDict(extra="forbid")

    type: Literal["wimboot"] = "wimboot"
    id: str
    label: str
    wimboot: str = Field(default="assets/winpe/wimboot", description="wimboot binary")
    bcd: str = Field(default="assets/winpe/BCD")
    bootsdi: str = Field(default="assets/winpe/boot.sdi")
    bootwim: str = Field(default="assets/winpe/boot.wim")
    bootmgr: str | None = Field(default=None, description="Optional BIOS bootmgr")
    bootmgr_efi: str | None = Field(default=None, description="Optional bootmgr.efi")
    enabled: bool = True


MenuEntry = Annotated[
    Union[
        GapEntry,
        LocalEntry,
        ShellEntry,
        RebootEntry,
        LinuxEntry,
        MemdiskIsoEntry,
        ChainEntry,
        EchoEntry,
        WimbootEntry,
    ],
    Field(discriminator="type"),
]


class MenuConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = "MultiBoot"
    timeout_ms: int = 8000
    default: str = "local"
    entries: list[MenuEntry]

    @model_validator(mode="after")
    def validate_menu(self) -> MenuConfig:
        ids: list[str] = []
        for e in self.entries:
            if isinstance(e, GapEntry):
                continue
            if e.id in ids:
                raise ValueError(f"duplicate menu id: {e.id}")
            ids.append(e.id)
        if self.default not in ids:
            raise ValueError(f"menu.default '{self.default}' must match an entry id: {ids}")
        return self


def _unique_host_ids(hosts: list[HostConfig]) -> None:
    seen: list[str] = []
    for h in hosts:
        if h.id in seen:
            raise ValueError(f"duplicate host id: {h.id}")
        seen.append(h.id)


class DeployConfig(BaseModel):
    """Optional copy destinations for POST /api/v1/deploy (gated by MULTIBOOT_ALLOW_DEPLOY)."""

    model_config = ConfigDict(extra="forbid")

    dhcp: str | None = None
    tftp_json: str | None = None
    httpd: str | None = None
    http_netboot: str | None = None
    tftp_root: str | None = None
    sftp: str | None = None


class MultibootConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: Literal[1] = 1
    network: NetworkConfig
    dhcp: DHCPConfig | None = None
    tftp: TFTPConfig | None = None
    http: HTTPConfig | None = Field(
        default_factory=HTTPConfig,
        description="simple-httpd settings; omit only if you set http: null",
    )
    sftp: SFTPConfig | None = None
    hosts: list[HostConfig] = Field(default_factory=list)
    menu: MenuConfig
    tftp_chain_boot: bool = Field(
        default=True,
        description="Emit tftp-root/boot.ipxe that chains to HTTP boot.ipxe",
    )
    deploy: DeployConfig | None = None

    @model_validator(mode="after")
    def unique_hosts(self) -> MultibootConfig:
        _unique_host_ids(self.hosts)
        return self
