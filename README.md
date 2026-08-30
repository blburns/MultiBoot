# Multi-Netboot

Catalog-driven PXE control plane for [SimpleDaemons](https://github.com) (`simple-dhcpd`, `simple-tftpd`, `simple-httpd`, `simple-sftpd`). Nested vendor/version/arch iPXE menus, named mirrors, unattended profiles, and a site-agent model from lab VLAN through enterprise.

The previous generator lives in [`ORIG/`](ORIG/) as a frozen reference. Do not add features there.

## Layout

| Path | Role |
|------|------|
| `data/catalogs/` | Vendor trees (Debian, Ubuntu, Rocky/Alma/CentOS Stream/RHEL, tools) |
| `data/profiles/` | preseed / autoinstall / kickstart / late-bash templates |
| `data/mirrors.yaml` | Named mirror IDs |
| `sites/<id>/` | Per-site overlay (`site.yaml`; `secrets.yaml` is gitignored) |
| `bundles/` | Pinned `simple-*` binaries (fetched, not committed; linux-amd64/arm64, darwin-arm64/amd64) |
| `src/multi_netboot/` | Package (`import multi_netboot`, CLI `multi-netboot`) |

## Install

Use the project `venv/` (not `.venv`):

```bash
python3 -m venv venv
./venv/bin/pip install -e ".[dev]"
./venv/bin/multi-netboot validate --site lab
./venv/bin/multi-netboot render --site lab -o ./var/sites/lab
./venv/bin/pytest
```

## Commands

```text
multi-netboot validate --site lab
multi-netboot render --site lab -o ./var/sites/lab
multi-netboot apply --site lab            # render only
multi-netboot apply --site lab --restart  # requires MULTI_NETBOOT_ALLOW_CONTROL=1
multi-netboot bundles fetch --dry-run
multi-netboot assets-status --site lab
multi-netboot serve                       # control plane UI (http://127.0.0.1:8743)
multi-netboot agent --site lab            # site appliance API (:8744)
```

Apply never auto-restarts PXE daemons when you edit the catalog. Restart is explicit.

## Lab vs enterprise

- **Lab (macOS):** run `multi-netboot serve` on the Mac. Prefer a Linux VM/container for UDP 67/69. Darwin-arm64 bundles are optional.
- **Enterprise:** one control plane, N site agents. Topology A (agent is DHCP) vs B (existing DHCP + options/proxy) is a **per-site** flag.

See [docs/architecture.md](docs/architecture.md), [docs/lab.md](docs/lab.md), and [docs/agent.md](docs/agent.md).
