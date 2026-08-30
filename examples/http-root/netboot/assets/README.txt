Place OS netboot assets here:

  debian/vmlinuz          debian/initrd.gz
  ubuntu/vmlinuz          ubuntu/initrd
  rocky/vmlinuz           rocky/initrd.img
  clonezilla/vmlinuz      clonezilla/initrd.img
  systemrescue/vmlinuz    systemrescue/initrd.img
  winpe/wimboot BCD boot.sdi boot.wim

Reference them from menu.ipxe with ${netboot_root}/assets/<os>/...
See docs/asset-staging.md. Do not redistribute copyrighted media without license compliance.
