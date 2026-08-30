# SimpleDaemons stack

MultiBoot is the **config and menu generator**. The boot path is three [SimpleDaemons](https://github.com/SimpleDaemons) processes on the netboot host (often the same IP):

| Daemon | Repo | Port | MultiBoot output |
|--------|------|------|------------------|
| **simple-dhcpd** | [simple-dhcpd](https://github.com/SimpleDaemons/simple-dhcpd) | UDP 67 | `dist/dhcp/multiboot-dhcp.yaml` |
| **simple-tftpd** | [simple-tftpd](https://github.com/SimpleDaemons/simple-tftpd) | UDP 69 | `dist/tftp/multiboot-tftpd.json` + `dist/tftp-root/boot.ipxe` |
| **simple-httpd** | [simple-httpd](https://github.com/SimpleDaemons/simple-httpd) | TCP 80 | `dist/http/multiboot-httpd.yaml` + `dist/http/netboot/` |

```text
PXE firmware  →  simple-dhcpd  (lease + next-server + bootfile)
              →  simple-tftpd  (undionly.kpxe / ipxe.efi)
iPXE runtime  →  simple-httpd  (/netboot/boot.ipxe → menu → kernels/WIMs)
```

MultiBoot does **not** vendor or start those binaries. Install them from their repos, then point each at the rendered file.

## `multiboot.yaml` blocks

| Key | Daemon | Skip render |
|-----|--------|-------------|
| `dhcp:` | simple-dhcpd | omit `dhcp:` (Topology B) |
| `tftp:` | simple-tftpd | omit `tftp:` |
| `http:` | simple-httpd | `http: null` (defaults apply if the key is omitted) |

`network.http_base_url` must match what clients use to reach **simple-httpd** (scheme, host, `/netboot` prefix).

## Deploy (Topology A, one host)

```bash
multiboot render -c configs/lab.yaml -o ./dist

sudo cp dist/dhcp/multiboot-dhcp.yaml /etc/simple-dhcpd/netboot.yaml
sudo cp dist/tftp/multiboot-tftpd.json /etc/simple-tftpd/netboot.json
sudo cp dist/http/multiboot-httpd.yaml /etc/simple-httpd/netboot.yaml
sudo mkdir -p /srv/http /var/tftp
sudo cp -a dist/http/netboot /srv/http/
sudo cp dist/tftp-root/boot.ipxe /var/tftp/
# plus undionly.kpxe and ipxe.efi into /var/tftp

sudo cp examples/systemd/simple-*-netboot.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now simple-dhcpd-netboot simple-tftpd-netboot simple-httpd-netboot
```

CLI flags (`-c`, `start --config`) vary by daemon version — match [examples/systemd/](../examples/systemd/).

## Per-daemon notes

- **simple-dhcpd** — PXE keys and BIOS/UEFI classes: [dhcp-pxe.md](dhcp-pxe.md).
- **simple-tftpd** — read-only NBP allowlist: [tftp-layout.md](tftp-layout.md).
- **simple-httpd** — document root, Range, MIME: [integration-simple-httpd.md](integration-simple-httpd.md).

Align generated keys with the daemon release you actually run (these projects are pre–1.0). If a field is ignored, keep the rest and map the missing one from that project's docs.
