"""Probe site agents for the fleet page (HTTP + token; TLS is a reverse-proxy concern)."""

from __future__ import annotations

import os

import httpx

from multi_netboot.agent import runtime_dir
from multi_netboot.daemons.supervisor import Supervisor
from multi_netboot.site import load_site

TOKEN_ENV = "MULTI_NETBOOT_TOKEN"


def probe_site(site_id: str) -> dict:
    site = load_site(site_id)
    agents = []
    for agent in site.agents:
        if agent.local:
            sup = Supervisor(site, runtime_dir(site.id))
            agents.append(
                {
                    "id": agent.id,
                    "label": agent.label,
                    "address": agent.address,
                    "local": True,
                    "reachable": True,
                    "topology": site.topology,
                    "processes": [p.__dict__ for p in sup.status()],
                }
            )
            continue
        url = f"http://{agent.address}:{agent.port}/status"
        headers = {}
        token = os.environ.get(TOKEN_ENV)
        if token:
            headers["X-Multi-Netboot-Token"] = token
        try:
            with httpx.Client(timeout=2.0) as client:
                resp = client.get(url, headers=headers)
            agents.append(
                {
                    "id": agent.id,
                    "label": agent.label,
                    "address": agent.address,
                    "local": False,
                    "reachable": resp.status_code == 200,
                    "status": resp.json() if resp.status_code == 200 else {"error": resp.text},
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
