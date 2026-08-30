# Examples

| Path | Purpose |
|------|---------|
| [boot.ipxe](boot.ipxe) | TFTP-side one-liner: chain to HTTP `/netboot/boot.ipxe`. |
| [http-root/netboot/](http-root/netboot/) | Copy to **simple-httpd** document root; replace `HTTP_SERVER_PLACEHOLDER`. |
| [http-root/netboot/snippets/](http-root/netboot/snippets/) | Debian, Ubuntu, Clonezilla, WinPE, memdisk fragments. |
| [http-root/netboot/unattended/](http-root/netboot/unattended/) | Preseed, autoinstall, kickstart, unattend stubs. |
| [simple-dhcpd-pxe.yaml](simple-dhcpd-pxe.yaml) | simple-dhcpd PXE (`next_server`, options 66/67, arch classes). |
| [simple-httpd-netboot.yaml](simple-httpd-netboot.yaml) | simple-httpd document root for `/netboot/`. |
| [dnsmasq-proxy-dhcp.conf](dnsmasq-proxy-dhcp.conf) | Topology B proxy DHCP (no leases). |
| [simple-tftpd-netboot.json](simple-tftpd-netboot.json) | simple-tftpd allowlist for NBP extensions. |
| [simple-sftpd-netboot.yaml](simple-sftpd-netboot.yaml) | simple-sftpd chroot for operator uploads. |
| [systemd/](systemd/) | Unit templates. |

After editing placeholders, sync `http-root/` with your **simple-httpd** static root. Stage binaries per [docs/asset-staging.md](../docs/asset-staging.md).
