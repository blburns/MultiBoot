"""Stack health checks for the dashboard overview."""

from __future__ import annotations

import shutil
import subprocess
import urllib.error
import urllib.request
from typing import Any

from multiboot.dashboard.assets import missing_asset_count, scan_assets
from multiboot.schema import MultibootConfig
from multiboot.store import ConfigStore


def run_checks(store: ConfigStore, cfg: MultibootConfig | None = None) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    loaded: MultibootConfig | None = cfg
    try:
        loaded = cfg or store.load()
        checks.append({"name": "config_valid", "ok": True, "detail": str(store.config_path)})
    except Exception as exc:
        checks.append({"name": "config_valid", "ok": False, "detail": str(exc)})
        return {"ok": False, "checks": checks}

    ts = store.last_render_time()
    cfg_mtime = store.config_path.stat().st_mtime if store.config_path.is_file() else 0
    if ts is None:
        checks.append({"name": "dist_fresh", "ok": False, "detail": "never rendered"})
    elif ts + 1 < cfg_mtime:
        checks.append({"name": "dist_fresh", "ok": False, "detail": "config newer than last render"})
    else:
        checks.append({"name": "dist_fresh", "ok": True, "detail": "render is current"})

    assets = scan_assets(loaded)
    missing = missing_asset_count(loaded)
    total = len(assets)
    pct = int(100 * (total - missing) / total) if total else 100
    checks.append(
        {
            "name": "asset_coverage",
            "ok": missing == 0,
            "detail": f"{total - missing}/{total} present ({pct}%)",
        }
    )

    url = f"{loaded.network.http_base_url}/boot.ipxe"
    try:
        req = urllib.request.Request(url, method="HEAD")
        with urllib.request.urlopen(req, timeout=3) as resp:
            checks.append(
                {"name": "http_menu", "ok": 200 <= resp.status < 400, "detail": f"HEAD {url} → {resp.status}"}
            )
    except urllib.error.HTTPError as exc:
        checks.append({"name": "http_menu", "ok": False, "detail": f"HEAD {url} → HTTP {exc.code}"})
    except Exception as exc:
        checks.append({"name": "http_menu", "ok": False, "detail": f"HEAD {url} failed: {exc}"})

    systemctl = shutil.which("systemctl")
    if systemctl:
        for unit in (
            "simple-dhcpd-netboot",
            "simple-tftpd-netboot",
            "simple-httpd-netboot",
            *(("simple-sftpd-netboot",) if loaded.sftp else ()),
        ):
            try:
                r = subprocess.run(
                    [systemctl, "is-active", unit],
                    capture_output=True,
                    text=True,
                    timeout=2,
                    check=False,
                )
                active = r.stdout.strip() == "active"
                checks.append(
                    {
                        "name": f"systemd_{unit}",
                        "ok": active,
                        "detail": r.stdout.strip() or r.stderr.strip() or "unknown",
                    }
                )
            except Exception as exc:
                checks.append({"name": f"systemd_{unit}", "ok": False, "detail": str(exc)})
    else:
        checks.append({"name": "systemd", "ok": True, "detail": "systemctl not available (skipped)"})

    return {"ok": all(c["ok"] for c in checks if not c["name"].startswith("systemd")), "checks": checks}
