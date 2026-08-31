# Machines (MAAS-like metal)

Multi-Netboot treats **machines** as first-class: a MAC, hostname, optional IPv4 reservation, image assignment, and BMC handle. The shared vendor menu remains for unknown NICs and for machines that are not deploying.

## Lifecycle

```
enlist → new | ready
ready → allocated (optional) → deploying → deployed
deploying → failed
allocated | deploying | deployed | failed → ready (release)
```

Commissioning images, hardware inventory, and fabrics/VLANs are not in this layer.

| Action | PXE | Unattended | DHCP |
|--------|-----|------------|------|
| Enlist (with IPv4) | shared menu | — | reservation |
| Deploy | `by-mac/${mac:hexhyp}.ipxe` installer | `unattended/machines/{id}/` | reservation kept |
| Complete | `by-mac` `exit` (local disk) | removed on next render | reservation kept |
| Release | MAC file omitted → shared menu | — | reservation kept |

`boot.ipxe` always tries the MAC script first:

```
chain ${netboot_root}/by-mac/${mac:hexhyp}.ipxe || goto menu
```

## Files

- `sites/<id>/machines.yaml` — inventory (no BMC passwords)
- `sites/<id>/secrets.yaml` — `power.<machine_id>` BMC password (gitignored)

```yaml
power:
  node-02: "bmc-secret"
```

## Power

IPMI (`ipmitool -I lanplus`) and Redfish (`/redfish/v1/Systems/1`) target the **operator-supplied** BMC address on the machine record. Default is dry-run. Live commands require `MULTI_NETBOOT_ALLOW_CONTROL=1`. Self-signed BMC certs: `MULTI_NETBOOT_REDFISH_INSECURE=1`.

## CLI

```text
multi-netboot machines list --site lab
multi-netboot machines enlist --site lab --mac aa:bb:cc:dd:ee:03 --id node-03 --ipv4 192.168.50.23
multi-netboot machines deploy node-01 --site lab --vendor debian --release bookworm --variant netinst --instance debian-lab
multi-netboot machines release node-01 --site lab
multi-netboot machines power node-02 cycle --site lab
multi-netboot assets-fetch --site lab          # dry-run
```

Apply still does not restart PXE daemons unless you pass `--restart` with `MULTI_NETBOOT_ALLOW_CONTROL=1`.

## API

`/api/v1/sites/{id}/machines` plus `/deploy`, `/release`, `/complete`, `/fail`, `/allocate`, `/power`. Installer phone-home: `POST /api/v1/sites/{id}/callback` (or the site agent `/callback`) with `{event: deployed|failed, mac|machine_id}`.

## Follow-on (not here)

WinPE, Secure Boot iPXE, MAAS commissioning images, hardware inventory, fabrics/VLAN UI, RBAC/LDAP, auto-restart on save.
