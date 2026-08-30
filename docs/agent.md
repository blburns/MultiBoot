# Site agent and bundled daemons

Each site runs `multi-netboot agent --site <id>` (default `:8744`). The control plane lists agents on the Fleet page.

## Endpoints

| Method | Path | Notes |
|--------|------|--------|
| GET | `/health` | site id, topology, version |
| GET | `/status` | process plan, listen ports, log tail (token if set) |
| POST | `/apply` | render generated tree; reload daemons only if `MULTI_NETBOOT_ALLOW_CONTROL=1` |

Header: `X-Multi-Netboot-Token` matching `MULTI_NETBOOT_TOKEN`. Terminate TLS at a reverse proxy in production.

## Supervisor

Binaries come from `bundles/<platform>/` after `multi-netboot bundles fetch`. Configs are **generated** under `var/sites/<id>/` (never a round-trip of `site.yaml`).

| Daemon | Role |
|--------|------|
| simple-dhcpd | Topology A only |
| simple-tftpd | iPXE NBPs |
| simple-httpd | menus, unattended, staged kernels (HTTP Range on) |
| simple-sftpd | Operator **upload** (FTP/FTPS), not a PXE path |

`simple-tftpd status --json` can be scraped when present; DHCP REST is often still roadmap — use logs until it exists.

Agent **never** restarts daemons because you edited the catalog. Apply is explicit (same lesson as the old `MULTIBOOT_ALLOW_DEPLOY` gate).
