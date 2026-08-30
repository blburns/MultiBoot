# MultiBoot application

The **multiboot** Python package generates configs and iPXE scripts from a single **multiboot.yaml**. It does **not** run DHCP, TFTP, HTTP, or FTP; it only **renders** files you feed to **simple-dhcpd**, **simple-tftpd**, **simple-httpd**, and optionally **simple-sftpd**.

## Structure

```text
MultiBoot/
├── multiboot/                 # Python package
│   ├── __init__.py
│   ├── cli.py                 # multiboot init | validate | render | serve
│   ├── store.py               # atomic YAML load/save
│   ├── dashboard/             # AdminLTE UI + FastAPI /api/v1
│   │   ├── app.py
│   │   ├── api.py
│   │   ├── views.py
│   │   ├── templates/
│   │   └── static/
│   ├── schema.py              # Pydantic models for multiboot.yaml
│   ├── load.py                # YAML load + validate
│   ├── data/
│   │   └── multiboot.example.yaml
│   ├── templates/              # Jinja2
│   │   ├── boot.ipxe.j2
│   │   ├── menu.ipxe.j2
│   │   ├── dhcp.yaml.j2
│   │   └── httpd.yaml.j2
│   └── render/
│       ├── all.py             # render_all(cfg, output_dir)
│       ├── ipxe.py             # boot.ipxe, menu.ipxe, tftp chain
│       ├── dhcp.py             # dhcp/multiboot-dhcp.yaml
│       ├── httpd.py            # http/multiboot-httpd.yaml
│       ├── tftp.py             # tftp/multiboot-tftpd.json
│       └── sftp.py             # sftp/multiboot-sftpd.yaml
├── configs/                   # Optional; multiboot init writes multiboot.yaml
├── docs/
├── examples/
├── tests/
└── pyproject.toml
```

## Workflow

1. **Create config:** `multiboot init -o multiboot.yaml` (or copy `multiboot/data/multiboot.example.yaml`).
2. **Edit** `multiboot.yaml`: set `network.http_base_url`, subnets, PXE, and `menu.entries`.
3. **Validate:** `multiboot validate -c multiboot.yaml`.
4. **Render:** `multiboot render -c multiboot.yaml -o ./dist` (or use the dashboard **Render** page).
5. **Dashboard (optional):** `multiboot serve -c multiboot.yaml -o ./dist` — see [dashboard.md](dashboard.md).
6. **Deploy:**
   - `dist/http/multiboot-httpd.yaml` + `dist/http/netboot/` → **simple-httpd**.
   - `dist/tftp/multiboot-tftpd.json` + `dist/tftp-root/` + iPXE NBPs → **simple-tftpd**.
   - `dist/dhcp/multiboot-dhcp.yaml` → **simple-dhcpd**.
   - `dist/sftp/multiboot-sftpd.yaml` → **simple-sftpd** (optional).
   - Details: [simpledaemons.md](simpledaemons.md).

## Output layout (dist/)

| Path | Consumer |
|------|----------|
| `http/netboot/boot.ipxe` | simple-httpd — entry that chains to menu.ipxe |
| `http/netboot/menu.ipxe` | simple-httpd — generated menu |
| `http/multiboot-httpd.yaml` | simple-httpd daemon config |
| `dhcp/multiboot-dhcp.yaml` | simple-dhcpd — `next_server`, options 66/67, BIOS/UEFI `classes` |
| `tftp/multiboot-tftpd.json` | simple-tftpd |
| `sftp/multiboot-sftpd.yaml` | simple-sftpd (operator FTP/FTPS jail) |
| `tftp-root/boot.ipxe` | TFTP root — chain to HTTP boot.ipxe (optional) |

## Menu entry types (schema)

Defined in **multiboot/schema.py**; each `menu.entries[]` has a `type`:

| type | id | Other fields | Effect |
|------|-----|--------------|--------|
| `gap` | — | `label` | Menu separator |
| `local` | `local` | `label` | `exit` (boot local disk) |
| `shell` | `shell` | `label` | iPXE shell |
| `reboot` | `reboot` | `label` | Reboot |
| `linux` | any | `kernel`, `initrd`, `cmdline` | kernel + initrd over HTTP |
| `memdisk_iso` | any | `memdisk`, `iso` | Syslinux memdisk + ISO |
| `wimboot` | any | `wimboot`, `bcd`, `bootsdi`, `bootwim`, optional `bootmgr` / `bootmgr_efi` | WinPE via wimboot |
| `chain` | any | `url` | `chain <url>` |
| `echo` | any | `message` | Echo + prompt (placeholder) |

Non-gap entries also have `enabled` (default `true`). Disabled items are omitted from `menu.ipxe`.

Paths in `kernel`, `initrd`, `memdisk`, `iso` are **relative to netboot root** (e.g. `assets/debian/vmlinuz`).

## Install

```bash
cd MultiBoot
python3 -m venv .venv
.venv/bin/pip install -e .
.venv/bin/multiboot --help
```

## See also

- [dashboard.md](dashboard.md)
- [simpledaemons.md](simpledaemons.md)
- [architecture.md](architecture.md)
- [lab-checklist.md](lab-checklist.md)
- [asset-staging.md](asset-staging.md)
- [integration-simple-httpd.md](integration-simple-httpd.md)
- [ipxe-menus.md](ipxe-menus.md)
