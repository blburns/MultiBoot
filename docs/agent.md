# Site agent and bundled daemons

Each site runs `multi-netboot agent --site <id>` (default `:8744`). The control plane lists agents on the Fleet page.

## Endpoints

| Method | Path | Notes |
|--------|------|--------|
| GET | `/health` | site id, topology, version |
| GET | `/status` | process plan, listen ports, log tail (token if set) |
| GET | `/daemons` | planned SimpleDaemons + running/pidfile state |
| POST | `/daemons/start` | `{names?, dry_run?}` — start `simple-*` against generated configs |
| POST | `/daemons/stop` | stop supervised daemons |
| POST | `/daemons/reload` | stop then start (picks up new DHCP/HTTP/TFTP configs) |
| POST | `/apply` | render generated tree; `{restart: true}` reloads daemons only if `MULTI_NETBOOT_ALLOW_CONTROL=1` |
| POST | `/enlist` | register a MAC into `machines.yaml` |
| POST | `/callback` | installer phone-home: `{event: deployed\|failed, mac\|machine_id}` |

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

Live start/stop/reload requires `MULTI_NETBOOT_ALLOW_CONTROL=1` on the **agent** host. The control plane Fleet and Apply pages call `/api/v1/sites/<id>/daemons/{start,stop,reload}`. PID files live under `var/sites/<id>/pids/` so the UI and the agent see the same processes.

CLI:

```text
multi-netboot daemons status --site lab
multi-netboot daemons start --site lab --dry-run
MULTI_NETBOOT_ALLOW_CONTROL=1 multi-netboot daemons start --site lab --name simple-httpd
MULTI_NETBOOT_ALLOW_CONTROL=1 multi-netboot daemons reload --site lab
```

Agent **never** restarts daemons because you edited the catalog. Apply is explicit; service control is a separate action (same lesson as the old `MULTIBOOT_ALLOW_DEPLOY` gate).
