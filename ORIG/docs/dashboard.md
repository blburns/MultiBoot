# MultiBoot dashboard

Browser UI and JSON API for editing `multiboot.yaml`, managing boot environments, previewing iPXE, and optionally copying rendered files to daemon paths.

## Start

```bash
.venv/bin/pip install -e ".[dev]"
.venv/bin/multiboot serve -c configs/lab.yaml -o ./dist --host 127.0.0.1 --port 8080
```

Open [http://127.0.0.1:8080/](http://127.0.0.1:8080/). OpenAPI (ClusterControl contract): [http://127.0.0.1:8080/docs](http://127.0.0.1:8080/docs).

## Pages

| Route | Purpose |
|-------|---------|
| `/` | Overview — counts, health, readiness, recent history |
| `/environments` | Drag-and-drop menu, clone, default star, enable toggle, templates |
| `/environments/new` | Add environment; `?template=` pre-fills a catalog preset |
| `/environments/{id}` | Edit environment |
| `/preview` | In-memory `menu.ipxe` / `boot.ipxe` / DHCP YAML / per-entry block |
| `/settings` | General, network, DHCP+PXE, TFTP, HTTP, menu meta |
| `/config` | Raw YAML editor (CodeMirror), import/export, backup, history restore |
| `/assets` | Referenced files vs tree under `document_root/netboot/`, SHA256 |
| `/unattended` | Edit files under `netboot/unattended/` |
| `/render` | Run `render_all` to `dist/` |
| `/deploy` | Dry-run / apply copy (gated) |
| `/status` | Config, dist freshness, asset coverage, HEAD `boot.ipxe`, optional systemd |
| `/fleet` | Hosts: local or SSH probes, systemd units, optional `simple-tftpd status --json` |

UI uses **AdminLTE 3** (vendored under `multiboot/dashboard/static/adminlte/`), plus SortableJS and CodeMirror 5.

## API (`/api/v1`)

### Config and settings

| Method | Path | Notes |
|--------|------|-------|
| GET | `/config` | Full config JSON |
| PUT | `/config` | Replace entire config |
| GET | `/config/yaml` | Raw YAML text |
| PUT | `/config/yaml` | `{yaml: "..."}` — validate then atomic save |
| GET | `/config/backup` | Last `.bak` text |
| GET | `/config/export` | Download attachment |
| POST | `/config/import?replace=true` | YAML/JSON body or multipart `file` |
| GET/PUT | `/settings/network` | `http_base_url` |
| GET/PUT | `/settings/dhcp` | `null` body disables DHCP block |
| GET/PUT | `/settings/tftp` | `null` body disables TFTP block |
| GET/PUT | `/settings/http` | `null` body disables HTTP block |
| GET/PUT | `/settings/sftp` | `null` body disables SFTP block |
| GET/PUT | `/settings/menu` | title, timeout_ms, default |
| PUT | `/settings/menu/default` | `{"default": "id"}` |
| PUT | `/settings/general` | `tftp_chain_boot`, optional `deploy` paths |

### Environments

| Method | Path | Notes |
|--------|------|-------|
| GET | `/environments` | Entries with `key` and `index` |
| POST | `/environments` | Append entry |
| PUT | `/environments/{key}` | Replace; gaps use `gap-{index}` |
| PATCH | `/environments/{key}` | `{enabled?, label?}` |
| DELETE | `/environments/{key}` | Cannot delete `menu.default` |
| POST | `/environments/{key}/clone` | Copy with `{id}-copy` suffix |
| PUT | `/environments/order` | `{"ids": ["local", "gap-1", ...]}` |
| POST | `/environments/bulk-delete` | `{"ids": [...]}` |
| GET | `/templates` | Catalog presets for the new-environment wizard |

Disabled entries (`enabled: false`) are omitted from generated `menu.ipxe`.

### Preview, validate, assets

| Method | Path | Notes |
|--------|------|-------|
| GET | `/preview/menu.ipxe` | Generated menu text |
| GET | `/preview/boot.ipxe` | Entry chain script |
| GET | `/preview/dhcp` | DHCP YAML (or comment if omitted) |
| GET | `/preview/sftp` | simple-sftpd YAML (or comment if omitted) |
| GET | `/preview/environment/{key}` | Single-entry iPXE block |
| POST | `/validate` | Optional body = full config; empty validates the file |
| GET | `/assets` | `{path, exists, size}` for referenced files |
| GET | `/assets/tree` | Walk `document_root/netboot/` |
| GET | `/assets/checksum?path=` | SHA256 of a file under netboot root |
| GET | `/unattended` | List relative paths |
| GET/PUT | `/unattended/{path}` | Read/write; path must stay under `unattended/` |

### Operations

| Method | Path | Notes |
|--------|------|-------|
| POST | `/render` | Write `dist/`; returns file list |
| GET | `/status` | `{ok, checks: [{name, ok, detail}]}` |
| GET | `/hosts` | Configured fleet hosts (no secrets) |
| POST | `/hosts` | Add host |
| PUT/DELETE | `/hosts/{id}` | Replace or remove |
| GET | `/hosts/status` | Probe every host |
| GET | `/hosts/{id}/status` | Probe one host (SSH or local systemd, HEAD boot.ipxe, tftpd JSON) |
| GET | `/deploy/plan` | Copy operations |
| POST | `/deploy/dry-run` | Same as plan |
| POST | `/deploy` | Copy `dist/` artifacts; requires `MULTIBOOT_ALLOW_DEPLOY=1` |
| GET | `/history` | Timestamped snapshots (last 20 saves) |
| POST | `/history/{id}/restore` | Restore + validate |
| GET | `/meta` | Version, paths, feature flags |
| GET | `/overview` | Aggregated stats for ClusterControl |

Deploy never restarts daemons. After a successful copy, restart `simple-dhcpd` / `simple-tftpd` / `simple-httpd` yourself.

## Environment variables

| Variable | Default | Purpose |
|----------|---------|---------|
| `MULTIBOOT_CONFIG` | `multiboot.yaml` | Config file path |
| `MULTIBOOT_DIST` | `dist` | Render output directory |
| `MULTIBOOT_TOKEN` | unset | If set, require `X-Multiboot-Token` on `/api/*` |
| `MULTIBOOT_ALLOW_DEPLOY` | unset | Set to `1` to allow `POST /deploy` file copies |
| `MULTIBOOT_SSH_KEY` | unset | Path to SSH private key for Fleet probes (`hosts[].ssh_key_env` may name a different variable) |
| `MULTIBOOT_WEBHOOK_URL` | unset | POST JSON `{event, ...}` on save / render / deploy |

Optional deploy destinations can live in `deploy:` in `multiboot.yaml` (Settings → General) or a sidecar `multiboot.deploy.yaml` next to the config:

```yaml
paths:
  dhcp: /etc/simple-dhcpd/netboot.yaml
  tftp_json: /etc/simple-tftpd/netboot.json
  httpd: /etc/simple-httpd/netboot.yaml
  http_netboot: /srv/http/netboot
  tftp_root: /var/tftp
  sftp: /etc/simple-sftpd/netboot.yaml
```

## ClusterControl

ClusterControl can manage MultiBoot by calling `/api/v1` only (no HTML). Use the same token header when `MULTIBOOT_TOKEN` is set. Typical flow: `GET /overview` → mutate environments → `POST /validate` → `GET /preview/menu.ipxe` → `POST /render` → `POST /deploy/dry-run` (then `POST /deploy` only on the netboot host with the env gate set).

## Persistence

Saves are atomic (`multiboot.yaml.tmp` → rename) with one backup (`multiboot.yaml.bak`) and a rolling history under `.multiboot/history/` (last 20). Last render time is stored in `multiboot.meta.json` beside the config.
