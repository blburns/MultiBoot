"""Optional outbound webhooks (MULTIBOOT_WEBHOOK_URL)."""

from __future__ import annotations

import json
import os
import urllib.request
from typing import Any


def fire(event: str, payload: dict[str, Any] | None = None) -> None:
    url = os.environ.get("MULTIBOOT_WEBHOOK_URL")
    if not url:
        return
    body = json.dumps({"event": event, **(payload or {})}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    try:
        urllib.request.urlopen(req, timeout=5)
    except Exception:
        return
