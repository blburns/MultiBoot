"""Probe configured netboot hosts (local systemd or SSH). No daemon start/stop."""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import urllib.error
import urllib.request
from typing import Any

from multiboot.schema import HostConfig, MultibootConfig

UNITS = {
    "dhcp": "simple-dhcpd-netboot",
    "tftp": "simple-tftpd-netboot",
    "http": "simple-httpd-netboot",
    "sftp": "simple-sftpd-netboot",
}


def list_hosts(cfg: MultibootConfig) -> list[dict[str, Any]]:
    return [h.model_dump() for h in cfg.hosts]


def find_host(cfg: MultibootConfig, host_id: str) -> HostConfig:
    for h in cfg.hosts:
        if h.id == host_id:
            return h
    raise KeyError(host_id)


def probe_all(cfg: MultibootConfig) -> list[dict[str, Any]]:
    return [probe_host(cfg, h) for h in cfg.hosts]


def probe_host(cfg: MultibootConfig, host: HostConfig) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    tftpd: dict[str, Any] | None = None

    if host.local:
        checks.append({"name": "ssh_tcp", "ok": True, "detail": "local host (SSH skipped)"})
    else:
        checks.append(_tcp_probe(host.address, host.ssh_port, "ssh_tcp"))

    base = (host.http_base_url or cfg.network.http_base_url).rstrip("/")
    checks.append(_head_boot(base))

    enabled = host.daemons.model_dump()
    for key, unit in UNITS.items():
        if not enabled.get(key):
            continue
        checks.append(_systemd_active(host, unit))

    if host.daemons.tftp:
        tftpd_check, tftpd = _tftpd_status(host)
        checks.append(tftpd_check)

    return {
        "id": host.id,
        "label": host.label,
        "address": host.address,
        "local": host.local,
        "ok": all(c["ok"] for c in checks if not c["name"].startswith("systemd_")),
        "checks": checks,
        "tftpd": tftpd,
    }


def _tcp_probe(address: str, port: int, name: str) -> dict[str, Any]:
    try:
        with socket.create_connection((address, port), timeout=2):
            return {"name": name, "ok": True, "detail": f"{address}:{port} open"}
    except OSError as exc:
        return {"name": name, "ok": False, "detail": f"{address}:{port} {exc}"}


def _head_boot(base: str) -> dict[str, Any]:
    url = f"{base}/boot.ipxe"
    try:
        req = urllib.request.Request(url, method="HEAD")
        with urllib.request.urlopen(req, timeout=3) as resp:
            ok = 200 <= resp.status < 400
            return {"name": "http_menu", "ok": ok, "detail": f"HEAD {url} → {resp.status}"}
    except urllib.error.HTTPError as exc:
        return {"name": "http_menu", "ok": False, "detail": f"HEAD {url} → HTTP {exc.code}"}
    except Exception as exc:
        return {"name": "http_menu", "ok": False, "detail": f"HEAD {url} failed: {exc}"}


def _run(cmd: list[str], timeout: float = 4) -> tuple[int, str, str]:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
        return r.returncode, r.stdout.strip(), r.stderr.strip()
    except FileNotFoundError:
        return 127, "", cmd[0] + " not found"
    except subprocess.TimeoutExpired:
        return 124, "", "timeout"


def _ssh_prefix(host: HostConfig) -> list[str] | None:
    if host.local:
        return None
    ssh = shutil.which("ssh")
    if not ssh:
        return None
    cmd = [
        ssh,
        "-o",
        "BatchMode=yes",
        "-o",
        "ConnectTimeout=3",
        "-o",
        "StrictHostKeyChecking=accept-new",
        "-p",
        str(host.ssh_port),
    ]
    key = os.environ.get(host.ssh_key_env or "")
    if key:
        cmd += ["-i", key]
    cmd.append(f"{host.ssh_user}@{host.address}")
    return cmd


def _systemd_active(host: HostConfig, unit: str) -> dict[str, Any]:
    name = f"systemd_{unit}"
    systemctl = shutil.which("systemctl")
    if host.local:
        if not systemctl:
            return {"name": name, "ok": True, "detail": "systemctl not available (skipped)"}
        code, out, err = _run([systemctl, "is-active", unit])
        active = out == "active"
        return {"name": name, "ok": active, "detail": out or err or "unknown"}
    prefix = _ssh_prefix(host)
    if prefix is None:
        return {"name": name, "ok": False, "detail": "ssh not available"}
    code, out, err = _run(prefix + ["systemctl", "is-active", unit])
    active = out == "active"
    return {"name": name, "ok": active, "detail": out or err or f"exit {code}"}


def _tftpd_status(host: HostConfig) -> tuple[dict[str, Any], dict[str, Any] | None]:
    name = "tftpd_status"
    argv = ["simple-tftpd", "status", "--json"]
    if host.local:
        if not shutil.which("simple-tftpd"):
            return {"name": name, "ok": True, "detail": "simple-tftpd not on PATH (skipped)"}, None
        code, out, err = _run(argv)
    else:
        prefix = _ssh_prefix(host)
        if prefix is None:
            return {"name": name, "ok": False, "detail": "ssh not available"}, None
        code, out, err = _run(prefix + argv)
    if code != 0:
        return {"name": name, "ok": False, "detail": err or out or f"exit {code}"}, None
    try:
        data = json.loads(out) if out else {}
    except json.JSONDecodeError:
        return {"name": name, "ok": False, "detail": "status --json was not JSON"}, None
    return {"name": name, "ok": True, "detail": "parsed simple-tftpd status"}, data
