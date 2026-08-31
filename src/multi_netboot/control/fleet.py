"""Probe site agents and dispatch daemon start/stop/reload."""

from __future__ import annotations

import os

import httpx

from multi_netboot.agent import runtime_dir
from multi_netboot.daemons.supervisor import (
    Supervisor,
    control_allowed,
    normalize_names,
)
from multi_netboot.site import load_site

TOKEN_ENV = "MULTI_NETBOOT_TOKEN"


def _headers() -> dict[str, str]:
    token = os.environ.get(TOKEN_ENV)
    if token:
        return {"X-Multi-Netboot-Token": token}
    return {}


def local_supervisor(site_id: str) -> Supervisor:
    site = load_site(site_id)
    return Supervisor(site, runtime_dir(site.id))


def _uses_local_supervisor(site) -> bool:
    if not site.agents:
        return True
    return any(a.local for a in site.agents)


def daemon_snapshot(site_id: str) -> dict:
    site = load_site(site_id)
    if _uses_local_supervisor(site):
        sup = local_supervisor(site_id)
        return {
            "ok": True,
            "site": site_id,
            "via": "local",
            "control_allowed": control_allowed(),
            "processes": [p.__dict__ for p in sup.status()],
        }
    agent = site.agents[0]
    url = f"http://{agent.address}:{agent.port}/daemons"
    try:
        with httpx.Client(timeout=5.0) as client:
            resp = client.get(url, headers=_headers())
        if resp.status_code != 200:
            return {
                "ok": False,
                "site": site_id,
                "via": "agent",
                "control_allowed": control_allowed(),
                "processes": [],
                "note": resp.text[:500],
            }
        body = resp.json()
        body["via"] = "agent"
        body["ok"] = True
        return body
    except httpx.HTTPError as exc:
        return {
            "ok": False,
            "site": site_id,
            "via": "agent",
            "control_allowed": control_allowed(),
            "processes": [],
            "note": str(exc),
        }


def daemon_action(
    site_id: str,
    action: str,
    *,
    names: list[str] | None = None,
    dry_run: bool = False,
) -> dict:
    if action not in ("start", "stop", "reload"):
        raise ValueError(f"unknown action {action}")
    names = normalize_names(names)
    site = load_site(site_id)
    if _uses_local_supervisor(site):
        sup = local_supervisor(site_id)
        if action == "start":
            states = sup.start(names, dry_run=dry_run)
        elif action == "stop":
            states = sup.stop(names, dry_run=dry_run)
        else:
            states = sup.reload(names, dry_run=dry_run)
        return {
            "ok": True,
            "site": site_id,
            "action": action,
            "via": "local",
            "dry_run": dry_run,
            "control_allowed": control_allowed(),
            "processes": [p.__dict__ for p in states],
        }
    agent = site.agents[0]
    url = f"http://{agent.address}:{agent.port}/daemons/{action}"
    with httpx.Client(timeout=15.0) as client:
        resp = client.post(
            url,
            headers=_headers(),
            json={"names": names or [], "dry_run": dry_run},
        )
    if resp.status_code == 403:
        raise PermissionError(resp.json().get("detail") or resp.text)
    if resp.status_code >= 400:
        raise RuntimeError(resp.json().get("detail") or resp.text[:500])
    body = resp.json()
    body["via"] = "agent"
    body["action"] = action
    body["dry_run"] = dry_run
    return body


def probe_site(site_id: str) -> dict:
    site = load_site(site_id)
    agents = []
    for agent in site.agents:
        if agent.local:
            snap = daemon_snapshot(site_id)
            agents.append(
                {
                    "id": agent.id,
                    "label": agent.label,
                    "address": agent.address,
                    "local": True,
                    "reachable": True,
                    "topology": site.topology,
                    "control_allowed": snap.get("control_allowed"),
                    "processes": snap.get("processes") or [],
                }
            )
            continue
        url = f"http://{agent.address}:{agent.port}/daemons"
        try:
            with httpx.Client(timeout=2.0) as client:
                resp = client.get(url, headers=_headers())
            data = resp.json() if resp.status_code == 200 else {}
            agents.append(
                {
                    "id": agent.id,
                    "label": agent.label,
                    "address": agent.address,
                    "local": False,
                    "reachable": resp.status_code == 200,
                    "control_allowed": data.get("control_allowed"),
                    "processes": data.get("processes") or [],
                    "status": data if resp.status_code == 200 else {"error": resp.text},
                }
            )
        except httpx.HTTPError as exc:
            agents.append(
                {
                    "id": agent.id,
                    "label": agent.label,
                    "address": agent.address,
                    "local": False,
                    "reachable": False,
                    "processes": [],
                    "error": str(exc),
                }
            )
    return {
        "id": site.id,
        "label": site.label,
        "topology": site.topology,
        "http_base_url": site.http_base_url,
        "agents": agents,
    }
