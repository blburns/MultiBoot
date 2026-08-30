# Installable systems and utilities (reference list)

This document lists **categories** of operating systems and tools commonly delivered over **PXE → iPXE → HTTP** (or related methods) on a **datacenter / management network**. Not every entry uses the same boot path (kernel+initrd vs WinPE/wimboot vs ISO/memdisk vs vendor installer); each row notes the typical approach.

**Licensing:** You are responsible for redistribution rights, EULAs, and media for Windows, commercial imaging tools, and vendor-specific recovery images.

---

## Legend

| Boot style | Meaning |
|------------|---------|
| **K+I** | Linux-style `kernel` + `initrd` over HTTP (iPXE). |
| **ISO** | Boot from ISO — see [booting-isos.md](booting-isos.md) (memdisk, extract K+I, limits on UEFI/size). |
| **WIM** | Windows PE via **wimboot** + `boot.wim` ([iPXE winpe](https://ipxe.org/howto/winpe)). |
| **WDS/MDT** | Chain to Microsoft deployment services. |
| **Netinst** | Distro netboot installer (mirror URLs). |

---

## Linux — general-purpose installers

| System | Typical boot | Notes |
|--------|--------------|-------|
| **Debian** | Netinst / K+I | Preseed/autoinstall; very common PXE target. |
| **Ubuntu Server** | Subiquity autoinstall / K+I | Cloud-init / autoinstall YAML. |
| **Ubuntu Desktop** | K+I or ISO | Heavier; often network install from mirror. |
| **Rocky Linux** | K+I + kickstart | RHEL-family. |
| **AlmaLinux** | K+I + kickstart | RHEL-family. |
| **CentOS Stream** | K+I + kickstart | RHEL-family. |
| **Red Hat Enterprise Linux** | K+I + kickstart | Subscription + content. |
| **Oracle Linux** | K+I + kickstart | RHEL-compatible. |
| **Fedora** | K+I + kickstart | Fast-moving; good test bed. |
| **openSUSE Leap / Slowroll** | K+I + AutoYaST | YaST-based automation. |
| **openSUSE Tumbleweed** | K+I | Rolling. |
| **SUSE Linux Enterprise** | K+I | Commercial. |
| **Arch Linux** | K+I | archinstall / scripted. |
| **Gentoo** | K+I | Minimal + stage3. |
| **Alpine Linux** | K+I | Tiny; containers/edge. |
| **NixOS** | K+I | Declarative config. |
| **Void Linux** | K+I | musl/glibc variants. |
| **Kali Linux** | K+I | Security auditing. |
| **Linux Mint** | ISO / derivative of Ubuntu | Often ISO-based install. |
| **Pop!_OS** | ISO | OEM-style images. |
| **elementary OS** | ISO | Desktop-focused. |
| **Clear Linux** | Vendor-specific | Intel; check current netboot story. |

---

## Linux — minimal / appliance / hypervisor hosts

| System | Typical boot | Notes |
|--------|--------------|-------|
| **Proxmox VE** | ISO / embedded installer | Datacenter VMs. |
| **VMware ESXi** | Vendor PXE | `mboot.c32` / UEFI; vendor docs. |
| **XCP-ng / Citrix Hypervisor** | ISO / vendor flow | Enterprise virtualization. |
| **KVM host (generic)** | Any distro K+I | Manual libvirt stack. |
| **Harvester** | ISO | HCI on Kubernetes. |
| **Flatcar / Fedora CoreOS** | Ignition / PXE | Immutable / Kubernetes nodes. |
| **Ubuntu Core** | Snap-based | Appliances. |

---

## BSD

| System | Typical boot | Notes |
|--------|--------------|-------|
| **FreeBSD** | `bsdinstall` / PXE | `boot/pxeboot`, kernel, mfsroot. |
| **OpenBSD** | `bsd.rd` network install | Documented install over TFTP/HTTP. |
| **NetBSD** | INSTALL kernel + sets | Traditional netboot. |
| **TrueNAS CORE** | ISO | FreeBSD-based NAS. |
| **TrueNAS SCALE** | ISO | Debian-based (Linux); listed for completeness. |
| **pfSense / OPNsense** | ISO | Firewalls; often ISO boot then install. |
| **GhostBSD** | ISO | Desktop BSD. |

---

## Windows (install and PE)

| System / image | Typical boot | Notes |
|----------------|--------------|-------|
| **Windows PE (WinPE)** | **WIM** | Custom ADK images; drivers, tools, DISM. |
| **Windows Setup (10/11/Server)** | WIM / MDT / WDS | Unattend.xml; large WIM/ESD. |
| **Microsoft Deployment Toolkit (MDT)** | WDS or iPXE chain | Lite Touch deployment. |
| **Windows Deployment Services** | PXE → TFTP | Chain from iPXE per [iPXE WDS](https://ipxe.org/appnote:chainload_wds). |
| **Windows Recovery Environment** | WIM | WinRE inside recovery workflows. |

---

## Backup, imaging, and recovery (Linux-based)

| Utility | Typical boot | Notes |
|---------|--------------|-------|
| **Clonezilla** | K+I | Disk clone/imaging; very common PXE. |
| **Redo Rescue** | K+I / ISO | Backup/recovery GUI. |
| **Rescuezilla** | K+I | Clonezilla GUI fork. |
| **SystemRescue** | K+I | Former SystemRescueCd; tools + arch. |
| **GParted Live** | K+I | Partition editing. |
| **Parted Magic** | Commercial ISO | Paid; broad disk tools. |
| **Knoppix** | ISO / K+I | Live rescue. |
| **Grml** | K+I | Admin live system. |
| **Finnix** | K+I | Small rescue. |
| **ShredOS** | K+I | Secure erase. |
| **DBAN** | ISO | Deprecated; use ShredOS / vendor wipe. |
| **Memtest86+** | EFI/binary | RAM test (also some PXE builds). |
| **MemTest86** | EFI | Commercial free tier; USB/EFI common. |
| **Ultimate Boot CD (UBCD)** | ISO | Collection of DOS/Linux tools. |
| **Hiren’s BootCD PE** | ISO/WIM | Third-party WinPE-based; check license. |

---

## Imaging / deployment platforms (often self-hosted)

| Platform | Typical boot | Notes |
|----------|--------------|-------|
| **FOG Project** | PXE menu → client image | Open-source imaging; captures/deploys. |
| **CloneDeploy / Theopenem** | PXE | Imaging (successor ecosystems vary). |
| **Symantec Ghost** | DOS/WinPE/Ghost client | Legacy **.gho/.giv**; commercial; Ghost Solution Suite. |
| **Acronis Snap Deploy / Cyber Protect** | WinPE / vendor | Commercial. |
| **Macrium Reflect** | WinPE | Backup/recovery media. |
| **Veeam Recovery Media** | WinPE | Restore agents. |
| **Red Hat Satellite / Foreman** | PXE + Kickstart | Provisioning at scale. |
| **Canonical MAAS** | PXE | Bare-metal Ubuntu/cloud. |

---

## Firmware / hardware maintenance (management network)

| Utility | Typical boot | Notes |
|---------|--------------|-------|
| **Vendor diagnostics ISOs** | ISO | Dell SupportAssist, Lenovo diagnostics, HPE SPP, etc. |
| **IPMI / BMC serial** | N/A | Often alongside PXE on same mgmt VLAN. |
| **UEFI shell** | EFI binary | Some netboot via iPXE. |

---

## Containers / Kubernetes bootstrap (advanced)

| Tool | Typical boot | Notes |
|------|--------------|-------|
| **Talos Linux** | K+I | Kubernetes nodes. |
| **Flatcar / CoreOS** | Ignition PXE | Cluster workers. |

---

## Suggested menu groups for a datacenter management net

1. **Install — Linux** — Debian, Ubuntu Server, Rocky, Alma, RHEL-family kickstart.  
2. **Install — BSD** — FreeBSD, OpenBSD.  
3. **Install — Hypervisors** — Proxmox, ESXi (if licensed), etc.  
4. **Install — Windows** — MDT/WDS entry or WinPE + setup WIM.  
5. **Recovery** — Clonezilla, SystemRescue, GParted, Memtest.  
6. **Imaging** — FOG, Ghost client boot, custom WinPE with your tools.  
7. **Wipe / secure erase** — ShredOS.  
8. **Vendor** — Placeholder ISOs or chain URLs per site.

---

## Next steps in MultiBoot

- [configs/lab.yaml](../configs/lab.yaml) — Debian preseed + Clonezilla (`linux` entries).
- [configs/mixed-install.yaml](../configs/mixed-install.yaml) — Ubuntu autoinstall, Rocky kickstart, WinPE **`wimboot`**, memdisk, netboot.xyz `chain`.
- Stage files per [asset-staging.md](asset-staging.md); Windows/ADK media is not shipped.

See also [ipxe-menus.md](ipxe-menus.md) and [integration-simple-httpd.md](integration-simple-httpd.md).
