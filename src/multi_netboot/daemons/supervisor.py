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
from multi_netboot.site import DaemonFlags, SiteConfig

CONTROL_ENV = "MULTI_NETBOOT_ALLOW_CONTROL"

KNOWN_DAEMONS = (
    "simple-dhcpd",
    "simple-tftpd",
    "simple-httpd",
    "simple-sftpd",
)
_TCP_PROBE = {"simple-httpd", "simple-sftpd"}
_ROLES = {
    "simple-dhcpd": "PXE DHCP (topology A)",
    "simple-tftpd": "iPXE NBP TFTP",
    "simple-httpd": "menus, unattended, kernels",
    "simple-sftpd": "operator upload (FTP/FTPS), not PXE",
}


def control_allowed() -> bool:
    return os.environ.get(CONTROL_ENV) == "1"


class ControlGated(PermissionError):
    """Raised when start/stop is requested without MULTI_NETBOOT_ALLOW_CONTROL=1."""


def daemon_flags_for_site(site: SiteConfig) -> DaemonFlags:
    for agent in site.agents:
        if agent.local:
            return agent.daemons
    if site.agents:
        return site.agents[0].daemons
    return DaemonFlags()


def normalize_names(names: list[str] | None) -> list[str] | None:
    if not names:
        return None
    out: list[str] = []
    for raw in names:
        name = (raw or "").strip()
        if name not in KNOWN_DAEMONS:
            raise ValueError(f"unknown daemon '{name}'; known: {', '.join(KNOWN_DAEMONS)}")
        out.append(name)
    return out


@dataclass
class ProcState:
    name: str
    running: bool
    pid: int | None = None
    cmd: list[str] = field(default_factory=list)
    listen: str | None = None
    log_tail: str = ""
    note: str = ""
    enabled: bool = True
    config: str | None = None
    binary: str | None = None
    role: str = ""


class Supervisor:
    """Start bundled daemons against generated configs in a site runtime dir."""

    def __init__(self, site: SiteConfig, runtime: Path, flags: DaemonFlags | None = None):
        self.site = site
        self.runtime = runtime
        self.flags = flags or daemon_flags_for_site(site)
        self._procs: dict[str, subprocess.Popen] = {}
        self._logs: dict[str, object] = {}

    def _pid_dir(self) -> Path:
        path = self.runtime / "pids"
        path.mkdir(parents=True, exist_ok=True)
        return path

    def _pid_path(self, name: str) -> Path:
        return self._pid_dir() / f"{name}.pid"

    def _read_pid(self, name: str) -> int | None:
        path = self._pid_path(name)
        if not path.is_file():
            return None
        try:
            pid = int(path.read_text(encoding="utf-8").strip())
        except ValueError:
            path.unlink(missing_ok=True)
            return None
        if _pid_alive(pid):
            return pid
        path.unlink(missing_ok=True)
        return None

    def _write_pid(self, name: str, pid: int) -> None:
        self._pid_path(name).write_text(f"{pid}\n", encoding="utf-8")

    def _clear_pid(self, name: str) -> None:
        self._pid_path(name).unlink(missing_ok=True)

    def planned(self) -> list[ProcState]:
        plans: list[ProcState] = []
        flags = self.flags
        if self.site.topology == "A" and self.site.dhcp and self.site.dhcp.enabled:
            plan = self._plan_dhcp()
            if not flags.dhcp:
                plan = _disabled(plan, "disabled on this agent")
            plans.append(plan)
        else:
            plans.append(
                ProcState(
                    name="simple-dhcpd",
                    running=False,
                    enabled=False,
                    role=_ROLES["simple-dhcpd"],
                    note="topology B: existing DHCP; agent does not bind UDP 67",
                )
            )
        if self.site.tftp.enabled:
            plan = self._plan_tftp()
            if not flags.tftp:
                plan = _disabled(plan, "disabled on this agent")
            plans.append(plan)
        if self.site.http.enabled:
            plan = self._plan_http()
            if not flags.http:
                plan = _disabled(plan, "disabled on this agent")
            plans.append(plan)
        if self.site.upload.enabled:
            plan = self._plan_upload()
            if not flags.upload:
                plan = _disabled(plan, "disabled on this agent")
            plans.append(plan)
        elif flags.upload:
            plans.append(
                ProcState(
                    name="simple-sftpd",
                    running=False,
                    enabled=False,
                    role=_ROLES["simple-sftpd"],
                    note="upload not enabled on this site",
                )
            )
        return plans

    def _plan_dhcp(self) -> ProcState:
        cfg = self.runtime / "dhcp" / "multi-netboot-dhcp.yaml"
        return self._plan("simple-dhcpd", cfg, self.site.dhcp.listen_addresses[0] if self.site.dhcp else "0.0.0.0:67")

    def _plan_tftp(self) -> ProcState:
        cfg = self.runtime / "tftp" / "multi-netboot-tftpd.json"
        listen = f"{self.site.tftp.listen_address}:{self.site.tftp.listen_port}"
        return self._plan("simple-tftpd", cfg, listen)

    def _plan_http(self) -> ProcState:
        cfg = self.runtime / "http" / "multi-netboot-httpd.yaml"
        listen = self.site.http.listen[0] if self.site.http.listen else "0.0.0.0:80"
        return self._plan("simple-httpd", cfg, listen)

    def _plan_upload(self) -> ProcState:
        cfg = self.runtime / "upload" / "multi-netboot-sftpd.yaml"
        listen = f"{self.site.upload.listen_address}:{self.site.upload.listen_port}"
        return self._plan("simple-sftpd", cfg, listen)

    def _plan(self, name: str, cfg: Path, listen: str) -> ProcState:
        binp = binary_path(name)
        notes: list[str] = []
        cmd: list[str] = []
        if binp is None:
            notes.append("binary not found (bundles fetch or PATH)")
        elif not cfg.is_file():
            notes.append("config missing; apply/render first")
            cmd = [str(binp), "-c", str(cfg)]
        else:
            cmd = [str(binp), "-c", str(cfg)]
        if name == "simple-sftpd":
            notes.append(_ROLES[name])
        return ProcState(
            name=name,
            running=False,
            cmd=cmd,
            listen=listen,
            note="; ".join(n for n in notes if n),
            enabled=True,
            config=str(cfg),
            binary=str(binp) if binp else None,
            role=_ROLES[name],
        )

    def status(self) -> list[ProcState]:
        out: list[ProcState] = []
        for plan in self.planned():
            proc = self._procs.get(plan.name)
            if proc is not None and proc.poll() is None:
                plan.running = True
                plan.pid = proc.pid
            else:
                pid = self._read_pid(plan.name)
                if pid is not None:
                    plan.running = True
                    plan.pid = pid
                    plan.note = (plan.note + " pidfile").strip()
                elif plan.enabled and plan.listen and plan.name in _TCP_PROBE:
                    if _tcp_open(plan.listen):
                        plan.running = True
                        plan.note = (plan.note + " listen-open").strip()
            log_path = self.runtime / "logs" / f"{plan.name}.log"
            if log_path.is_file():
                plan.log_tail = log_path.read_text(encoding="utf-8", errors="replace")[-4000:]
            out.append(plan)
        return out

    def start(self, names: list[str] | None = None, *, dry_run: bool = False) -> list[ProcState]:
        if not dry_run and not control_allowed():
            raise ControlGated(f"set {CONTROL_ENV}=1 to start daemons")
        wanted = set(normalize_names(names) or [])
        started: list[ProcState] = []
        self.runtime.joinpath("logs").mkdir(parents=True, exist_ok=True)
        for plan in self.planned():
            if wanted and plan.name not in wanted:
                continue
            if not plan.enabled:
                started.append(plan)
                continue
            live = self._read_pid(plan.name)
            proc = self._procs.get(plan.name)
            if proc is not None and proc.poll() is None:
                live = proc.pid
            if live:
                plan.running = True
                plan.pid = live
                plan.note = "already running"
                started.append(plan)
                continue
            if dry_run:
                if not plan.cmd or (plan.config and not Path(plan.config).is_file()):
                    plan.note = plan.note or "cannot start"
                else:
                    plan.note = "dry-run"
                started.append(plan)
                continue
            if not plan.cmd:
                plan.note = plan.note or "cannot start"
                started.append(plan)
                continue
            cfg = Path(plan.config) if plan.config else None
            if cfg is not None and not cfg.is_file():
                plan.note = "config missing; apply/render first"
                started.append(plan)
                continue
            log_path = self.runtime / "logs" / f"{plan.name}.log"
            logf = log_path.open("ab")
            self._logs[plan.name] = logf
            try:
                proc = subprocess.Popen(
                    plan.cmd,
                    stdout=logf,
                    stderr=subprocess.STDOUT,
                    start_new_session=True,
                )
            except OSError as exc:
                plan.note = str(exc)
                started.append(plan)
                continue
            self._procs[plan.name] = proc
            self._write_pid(plan.name, proc.pid)
            plan.running = True
            plan.pid = proc.pid
            plan.note = "started"
            started.append(plan)
        return started

    def stop(self, names: list[str] | None = None, *, dry_run: bool = False) -> list[ProcState]:
        if not dry_run and not control_allowed():
            raise ControlGated(f"set {CONTROL_ENV}=1 to stop daemons")
        wanted = set(normalize_names(names) or [])
        stopped: list[ProcState] = []
        for plan in self.planned():
            if wanted and plan.name not in wanted:
                continue
            pid = self._read_pid(plan.name)
            proc = self._procs.get(plan.name)
            if proc is not None and proc.poll() is None:
                pid = proc.pid
            if dry_run:
                plan.note = "dry-run stop" if pid else "not running"
                plan.pid = pid
                plan.running = bool(pid)
                stopped.append(plan)
                continue
            if pid is None:
                plan.note = "not running"
                stopped.append(plan)
                continue
            _terminate(pid)
            if proc is not None:
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                self._procs.pop(plan.name, None)
            self._clear_pid(plan.name)
            plan.running = False
            plan.pid = None
            plan.note = "stopped"
            stopped.append(plan)
        return stopped

    def reload(self, names: list[str] | None = None, *, dry_run: bool = False) -> list[ProcState]:
        """Explicit apply path: stop then start. Never called on catalog save."""
        self.stop(names, dry_run=dry_run)
        time.sleep(0 if dry_run else 0.2)
        return self.start(names, dry_run=dry_run)


def _disabled(plan: ProcState, note: str) -> ProcState:
    plan.enabled = False
    plan.cmd = []
    plan.note = note
    return plan


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def _terminate(pid: int) -> None:
    try:
        os.kill(pid, signal.SIGTERM)
    except OSError:
        return
    deadline = time.time() + 5
    while time.time() < deadline:
        if not _pid_alive(pid):
            return
        time.sleep(0.1)
    try:
        os.kill(pid, signal.SIGKILL)
    except OSError:
        return


def _tcp_open(listen: str) -> bool:
    host, _, port_s = listen.rpartition(":")
    if host in ("0.0.0.0", "::", ""):
        host = "127.0.0.1"
    try:
        with socket.create_connection((host, int(port_s)), timeout=0.3):
            return True
    except OSError:
        return False
