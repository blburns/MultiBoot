Stage Windows PE / wimboot files here (you must have rights to the media):

  wimboot      from https://ipxe.org/wimboot
  BCD          from WinPE  boot/BCD
  boot.sdi     from WinPE  boot/boot.sdi
  boot.wim     from WinPE  sources/boot.wim
  bootmgr      optional (BIOS)
  bootmgr.efi  optional (UEFI)

Build WinPE with the Windows ADK (copype). See docs/asset-staging.md
and https://ipxe.org/howto/winpe.

Test both BIOS and UEFI VMs after staging. Do not commit WIM binaries.
