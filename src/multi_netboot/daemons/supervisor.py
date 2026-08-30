"""Supervise bundled simple-* binaries. Start/stop is gated; apply is explicit."""

from __future__ import annotations

import os
import signal
import socket
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

from multi_netboot.daemons.bundles import binary_path
from multi_netboot.site import SiteConfig


CONTROL_ENV = "MULTI_NETBOOT_ALLOW_CONTROL"


def control_allowed() -> bool:
    return os.environ.get(CONTROL_ENV) == "1"


class ControlGated(PermissionError):
    """Raised when start/stop is requested without MULTI_NETBOOT_ALLOW_CONTROL=1."""


@dataclass
class ProcState:
    name: str
    running: bool
    pid: int | None = None
    cmd: list[str] = field(default_factory=list)
    listen: str | None = None
    log_tail: str = ""
    note: str = ""


class Supervisor:
    """Start bundled daemons against generated configs in a site runtime dir."""

    def __init__(self, site: SiteConfig, runtime: Path):
        self.site = site
        self.runtime = runtime
        self._procs: dict[str, subprocess.Popen] = {}

    def planned(self) -> list[ProcState]:
        plans: list[ProcState] = []
        if self.site.topology == "A" and self.site.dhcp and self.site.dhcp.enabled:
            plans.append(self._plan_dhcp())
        elif self.site.topology == "B":
            plans.append(
                ProcState(
                    name="simple-dhcpd",
                    running=False,
                    note="topology B: existing DHCP; agent does not bind UDP 67",
                )
            )
        if self.site.tftp.enabled:
            plans.append(self._plan_tftp())
        if self.site.http.enabled:
            plans.append(self._plan_http())
        if self.site.upload.enabled:
            plans.append(self._plan_upload())
        return plans

    def _plan_dhcp(self) -> ProcState:
        cfg = self.runtime / "dhcp" / "multi-netboot-dhcp.yaml"
        binp = binary_path("simple-dhcpd")
        cmd = [str(binp or "simple-dhcpd"), "-c", str(cfg)]
        listen = (self.site.dhcp.listen_addresses[0] if self.site.dhcp else "0.0.0.0:67")
        return ProcState(name="simple-dhcpd", running=False, cmd=cmd, listen=listen)

    def _plan_tftp(self) -> ProcState:
        cfg = self.runtime / "tftp" / "multi-netboot-tftpd.json"
        binp = binary_path("simple-tftpd")
        cmd = [str(binp or "simple-tftpd"), "-c", str(cfg)]
        listen = f"{self.site.tftp.listen_address}:{self.site.tftp.listen_port}"
        return ProcState(name="simple-tftpd", running=False, cmd=cmd, listen=listen)

    def _plan_http(self) -> ProcState:
        cfg = self.runtime / "http" / "multi-netboot-httpd.yaml"
        binp = binary_path("simple-httpd")
        cmd = [str(binp or "simple-httpd"), "-c", str(cfg)]
        listen = self.site.http.listen[0] if self.site.http.listen else "0.0.0.0:80"
        return ProcState(name="simple-httpd", running=False, cmd=cmd, listen=listen)

    def _plan_upload(self) -> ProcState:
        cfg = self.runtime / "upload" / "multi-netboot-sftpd.yaml"
        binp = binary_path("simple-sftpd")
        cmd = [str(binp or "simple-sftpd"), "-c", str(cfg)]
        listen = f"{self.site.upload.listen_address}:{self.site.upload.listen_port}"
        return ProcState(
            name="simple-sftpd",
            running=False,
            cmd=cmd,
            listen=listen,
            note="operator upload (FTP/FTPS), not PXE",
        )

    def status(self) -> list[ProcState]:
        out: list[ProcState] = []
        for plan in self.planned():
            proc = self._procs.get(plan.name)
            if proc is not None and proc.poll() is None:
                plan.running = True
                plan.pid = proc.pid
            elif plan.listen:
                host, _, port_s = plan.listen.rpartition(":")
                if host in ("0.0.0.0", "::"):
                    host = "127.0.0.1"
                try:
                    with socket.create_connection((host, int(port_s)), timeout=0.3):
                        plan.running = True
                        plan.note = (plan.note + " listen-open").strip()
                except OSError:
                    pass
            log_path = self.runtime / "logs" / f"{plan.name}.log"
            if log_path.is_file():
                plan.log_tail = log_path.read_text(encoding="utf-8", errors="replace")[-4000:]
            out.append(plan)
        return out

    def start(self, names: list[str] | None = None, *, dry_run: bool = False) -> list[ProcState]:
        if not dry_run and not control_allowed():
            raise ControlGated(f"set {CONTROL_ENV}=1 to start daemons")
        started: list[ProcState] = []
        wanted = set(names) if names else None
        self.runtime.joinpath("logs").mkdir(parents=True, exist_ok=True)
        for plan in self.planned():
            if not plan.cmd:
                started.append(plan)
                continue
            if wanted is not None and plan.name not in wanted:
                continue
            if dry_run:
                plan.note = "dry-run"
                started.append(plan)
                continue
            logf = (self.runtime / "logs" / f"{plan.name}.log").open("ab")
            proc = subprocess.Popen(
                plan.cmd,
                stdout=logf,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
            self._procs[plan.name] = proc
            plan.running = True
            plan.pid = proc.pid
            started.append(plan)
        return started

    def stop(self, names: list[str] | None = None, *, dry_run: bool = False) -> list[str]:
        if not dry_run and not control_allowed():
            raise ControlGated(f"set {CONTROL_ENV}=1 to stop daemons")
        stopped: list[str] = []
        wanted = set(names) if names else None
        for name, proc in list(self._procs.items()):
            if wanted is not None and name not in wanted:
                continue
            if dry_run:
                stopped.append(name)
                continue
            if proc.poll() is None:
                proc.send_signal(signal.SIGTERM)
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
            stopped.append(name)
            self._procs.pop(name, None)
        return stopped

    def reload(self, *, dry_run: bool = False) -> list[ProcState]:
        """Explicit apply path: stop then start. Never called on catalog save."""
        self.stop(dry_run=dry_run)
        time.sleep(0 if dry_run else 0.2)
        return self.start(dry_run=dry_run)
