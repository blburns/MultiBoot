# Integration with simple-httpd

**simple-httpd** is a [SimpleDaemons](https://github.com/SimpleDaemons/simple-httpd) static HTTP server. MultiBoot renders its config (`dist/http/multiboot-httpd.yaml`) and the `/netboot/` file tree. See [simpledaemons.md](simpledaemons.md) for the three-daemon stack.

## Responsibility split

| Owner | Delivers |
|-------|----------|
| **simple-httpd** | Process on TCP 80 (or `http.listen`); GET/HEAD/Range under `document_root`. |
| **MultiBoot** | `multiboot-httpd.yaml` + `boot.ipxe` / `menu.ipxe`. |
| **Operator** | Stage kernels, WIMs, ISOs, unattended files under `document_root/netboot/`. |

## Config

`multiboot.yaml`:

```yaml
http:
  document_root: /srv/http
  listen:
    - 0.0.0.0:80
  directory_listing: false
  range_requests: true
```

Omit `http:` to use those defaults. Set `http: null` to skip rendering the daemon YAML (scripts are still written).

Deploy:

```bash
sudo cp dist/http/multiboot-httpd.yaml /etc/simple-httpd/netboot.yaml
sudo cp -a dist/http/netboot /srv/http/
sudo systemctl enable --now simple-httpd-netboot
```

Hand-written twin: [examples/simple-httpd-netboot.yaml](../examples/simple-httpd-netboot.yaml). Unit: [examples/systemd/simple-httpd-netboot.service](../examples/systemd/simple-httpd-netboot.service). If your simple-httpd build uses different CLI flags or key names, map them — the project is pre–1.0.

## URL and path convention

- **HTTP base path:** `/netboot/`
- **Entry:** `http://<http-host>/netboot/boot.ipxe`
- **Menu:** `http://<http-host>/netboot/menu.ipxe`
- **`network.http_base_url`** in multiboot.yaml must match (no trailing slash).

```text
<document_root>/          # e.g. /srv/http
└── netboot/
    ├── boot.ipxe
    ├── menu.ipxe
    ├── snippets/
    ├── assets/
    ├── isos/
    └── unattended/
```

## Netboot requirements

1. **Static GET** — no CGI required from iPXE.
2. **MIME** — generated config maps `.ipxe` to `text/plain`.
3. **HTTP Range (206)** — set `range_requests: true`; verify with `scripts/verify-http-range.py`.
4. **Directory listing off**.
5. Listen address reachable at `http_base_url`.

## Matching TFTP to HTTP

```ipxe
chain http://192.168.50.10/netboot/boot.ipxe
```

## TLS (HTTPS)

Optional. iPXE needs a build that trusts your CA. Lab setups stay on HTTP.

## Checklist

- [ ] `simple-httpd` running with `multiboot-httpd.yaml`.
- [ ] `GET http://<host>/netboot/boot.ipxe` returns 200.
- [ ] iPXE `http_base_url` matches host and path.
- [ ] Assets referenced in `menu.ipxe` exist under the document root.
- [ ] `python3 scripts/verify-http-range.py http://<host>/netboot/assets/...`
