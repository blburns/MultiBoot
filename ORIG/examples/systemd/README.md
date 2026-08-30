# systemd unit templates

Run **simple-dhcpd**, **simple-tftpd**, **simple-httpd**, and optionally **simple-sftpd** on the netboot host. Paths and users are examples — adjust for your install prefix. Stack: [docs/simpledaemons.md](../../docs/simpledaemons.md).

## Install

```bash
sudo cp simple-dhcpd-netboot.service simple-tftpd-netboot.service simple-httpd-netboot.service \
  simple-sftpd-netboot.service \
  /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now \
  simple-dhcpd-netboot.service simple-tftpd-netboot.service simple-httpd-netboot.service
```

On Topology B, skip **simple-dhcpd-netboot** and use [dnsmasq-proxy-dhcp.conf](../dnsmasq-proxy-dhcp.conf) or router PXE options.

## Order

Start **simple-tftpd** and **simple-httpd** before clients PXE-boot. On Topology A, **simple-dhcpd** must be the only DHCP server. Avoid running **dnsmasq** as a second lease server on the same interface.
