# Configs

Reference `multiboot.yaml` files (validate + render; edit IPs for your LAN):

| File | Use |
|------|-----|
| [lab.yaml](lab.yaml) | Topology A lab: Debian + Clonezilla, dedicated DHCP |
| [mixed-install.yaml](mixed-install.yaml) | Linux, WinPE wimboot, rescue, netboot.xyz |
| [topology-b.yaml](topology-b.yaml) | Existing DHCP — no `dhcp:` block |

```bash
multiboot validate -c configs/lab.yaml
multiboot render -c configs/lab.yaml -o ./dist
```

Create a blank copy of the bundled example with `multiboot init -o multiboot.yaml`.
The canonical example is [multiboot/data/multiboot.example.yaml](../multiboot/data/multiboot.example.yaml).
