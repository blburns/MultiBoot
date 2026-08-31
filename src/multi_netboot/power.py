"""Operator BMC power (IPMI / Redfish). Live calls require ALLOW_CONTROL."""

from __future__ import annotations

import os
import shutil
import subprocess
from typing import Literal

import httpx

from multi_netboot.daemons.supervisor import CONTROL_ENV, control_allowed
from multi_netboot.machines import Machine

PowerAction = Literal["on", "off", "cycle", "status"]

_IPMI_MAP = {
    "on": "on",
    "off": "off",
    "cycle": "cycle",
    "status": "status",
}
_REDFISH_RESET = {
    "on": "On",
    "off": "ForceOff",
    "cycle": "ForceRestart",
}


def power_password(secrets: dict, machine_id: str) -> str | None:
    block = secrets.get("power")
    if isinstance(block, dict):
        val = block.get(machine_id)
        if isinstance(val, str) and val:
            return val
    return None


def power_command(
    machine: Machine,
    action: PowerAction,
    *,
    secrets: dict | None = None,
    dry_run: bool = True,
) -> dict:
    """Issue or preview a BMC power action. Never logs the password."""
    if action not in _IPMI_MAP:
        raise ValueError(f"unknown power action {action!r}")
    ptype = machine.power.type
    if ptype == "none":
        return {
            "ok": False,
            "machine": machine.id,
            "action": action,
            "type": ptype,
            "note": "no BMC configured",
        }
    if ptype == "manual":
        return {
            "ok": True,
            "machine": machine.id,
            "action": action,
            "type": ptype,
            "note": f"operator must {action} chassis {machine.hostname} at the rack",
        }

    live = (not dry_run) and control_allowed()
    if ptype == "ipmi":
        return _ipmi(machine, action, secrets or {}, live=live)
    if ptype == "redfish":
        return _redfish(machine, action, secrets or {}, live=live)
    return {"ok": False, "note": f"unsupported power type {ptype}"}


def _ipmi(machine: Machine, action: PowerAction, secrets: dict, *, live: bool) -> dict:
    addr = machine.power.address
    user = machine.power.username or "admin"
    password = power_password(secrets, machine.id)
    cmd = [
        "ipmitool",
        "-I",
        "lanplus",
        "-H",
        str(addr),
        "-U",
        user,
        "-E",
        "chassis",
        "power",
        _IPMI_MAP[action],
    ]
    preview = (
        f"ipmitool -I lanplus -H {addr} -U {user} -E chassis power {_IPMI_MAP[action]}"
    )
    result: dict = {
        "ok": True,
        "machine": machine.id,
        "action": action,
        "type": "ipmi",
        "address": addr,
        "cmd": preview,
        "dry_run": not live,
    }
    if not live:
        if not control_allowed() and not os.environ.get(CONTROL_ENV):
            result["note"] = (
                f"dry-run; set {CONTROL_ENV}=1 to send IPMI to the operator BMC"
            )
        else:
            result["note"] = "dry-run; IPMI not sent"
        return result
    if not shutil.which("ipmitool"):
        result["ok"] = False
        result["note"] = "ipmitool not found on PATH"
        return result
    if not password:
        result["ok"] = False
        result["note"] = f"no password in secrets.yaml power.{machine.id}"
        return result
    env = os.environ.copy()
    env["IPMI_PASSWORD"] = password
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            env=env,
            timeout=30,
            check=False,
        )
    except OSError as exc:
        result["ok"] = False
        result["note"] = str(exc)
        return result
    result["returncode"] = proc.returncode
    result["stdout"] = (proc.stdout or "").strip()[:2000]
    result["ok"] = proc.returncode == 0
    if proc.returncode != 0:
        result["note"] = (proc.stderr or "ipmitool failed").strip()[:500]
    return result


def _redfish(machine: Machine, action: PowerAction, secrets: dict, *, live: bool) -> dict:
    addr = machine.power.address
    user = machine.power.username or "admin"
    password = power_password(secrets, machine.id)
    system = machine.power.system or "1"
    insecure = os.environ.get("MULTI_NETBOOT_REDFISH_INSECURE") == "1"
    if action == "status":
        url = f"https://{addr}/redfish/v1/Systems/{system}"
        method = "GET"
        body = None
    else:
        url = f"https://{addr}/redfish/v1/Systems/{system}/Actions/ComputerSystem.Reset"
        method = "POST"
        body = {"ResetType": _REDFISH_RESET[action]}
    result: dict = {
        "ok": True,
        "machine": machine.id,
        "action": action,
        "type": "redfish",
        "address": addr,
        "method": method,
        "url": url,
        "dry_run": not live,
    }
    if body is not None:
        result["body"] = body
    if not live:
        result["note"] = (
            f"dry-run; set {CONTROL_ENV}=1 to POST Redfish to the operator BMC"
        )
        return result
    if not password:
        result["ok"] = False
        result["note"] = f"no password in secrets.yaml power.{machine.id}"
        return result
    try:
        with httpx.Client(verify=not insecure, timeout=15.0) as client:
            resp = client.request(
                method,
                url,
                json=body,
                auth=(user, password),
            )
        result["status_code"] = resp.status_code
        result["ok"] = 200 <= resp.status_code < 300
        result["note"] = resp.text[:500] if resp.text else f"HTTP {resp.status_code}"
    except httpx.HTTPError as exc:
        result["ok"] = False
        result["note"] = str(exc)
    return result
