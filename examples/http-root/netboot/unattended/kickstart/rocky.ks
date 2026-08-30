# Rocky Linux / RHEL-family kickstart stub.
# cmdline: inst.ks=http://192.168.50.10/netboot/unattended/kickstart/rocky.ks
#          inst.repo=http://192.168.50.10/netboot/assets/rocky/os

#version=RHEL9
# cdrom
# url --url="http://192.168.50.10/netboot/assets/rocky/os"
text
lang en_US.UTF-8
keyboard us
timezone UTC --utc
network --bootproto=dhcp --device=link --activate --onboot=on

# rootpw --iscrypted <hash>
# user --name=operator --groups=wheel --iscrypted --password=<hash>

# autopart --type=lvm
# clearpart --all --initlabel
# bootloader --location=mbr

# %packages
# @^minimal-environment
# openssh-server
# %end

# %post
# echo "Edit this kickstart before production use"
# %end
