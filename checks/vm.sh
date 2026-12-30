#!/usr/bin/env bash
# Really installs the virtual machine support, then makes, backs up, damages and restores a small machine.
set -Eeuo pipefail
cd "$(dirname "$0")/.."
bash vm.sh setup
curl -ksf -o /dev/null https://127.0.0.1:9090/ && echo "ok   the control panel answers"
disk=/var/lib/libvirt/images/tiny.qcow2
sudo qemu-img create -q -f qcow2 "$disk" 64M
sudo qemu-io -c "write -P 0xAB 0 1M" "$disk" >/dev/null
sudo virt-install --connect qemu:///system --name tiny --memory 128 --vcpus 1 --import --disk "$disk" --osinfo detect=off,require=off \
  --graphics none --noautoconsole --network network=default
python() { sg libvirt -c "python3 -B -c 'import machines; m = machines.Machines(); $1'"; }
python 'x = m.list(); print(x); assert x == [{"name": "tiny", "state": "on", "memory": 0.1, "cores": 1}]'
python 'assert "error" in m.act("start", "--help"); assert m.act("force", "tiny") == {"ok": True}; assert m.list()[0]["state"] == "off"'
echo "ok   Duskbox sees and controls it"
for _ in 1 2 3 4 5; do bash vm.sh backup tiny; sleep 1; done
[ "$(sudo ls "$HOME/duskbox-machines/tiny" | wc -l)" -eq 3 ]
echo "ok   the last 3 backups are kept"
# Disks from a storage pool, and snapshots, which is how the control panel does it
pool=$(sudo virsh pool-list --all --name | grep -m1 . || true)   # virt-install made one for its own disks
if [ -z "$pool" ]; then pool=images; sudo virsh pool-define-as images dir --target /var/lib/libvirt/images; sudo virsh pool-start images; fi
sudo virsh pool-refresh "$pool" >/dev/null
sudo virsh vol-create-as "$pool" second.qcow2 8M --format qcow2 >/dev/null
printf '<disk type="volume" device="disk"><driver name="qemu" type="qcow2"/><source pool="%s" volume="second.qcow2"/><target dev="vdb" bus="virtio"/></disk>' "$pool" > /tmp/second.xml
sudo virsh attach-device tiny /tmp/second.xml --config
first=$(sudo virsh domblklist tiny | awk '/tiny.qcow2/ { print $1 }')
sudo virsh snapshot-create-as tiny before --disk-only --no-metadata --diskspec "$first",snapshot=external --diskspec vdb,snapshot=no >/dev/null
bash vm.sh backup tiny
last=$(sudo ls "$HOME/duskbox-machines/tiny" | tail -n1)
sudo cat "$HOME/duskbox-machines/tiny/$last/disks"
[ "$(sudo cat "$HOME/duskbox-machines/tiny/$last/disks" | wc -l)" -eq 3 ]   # the disk, what its snapshot added, and the pool disk
echo "ok   pool disks and snapshots are copied whole"
sudo virsh detach-disk tiny vdb --config >/dev/null
printf '<disk type="block" device="disk"><source dev="/dev/loop9"/><target dev="vdc" bus="virtio"/></disk>' > /tmp/block.xml
sudo virsh attach-device tiny /tmp/block.xml --config
before=$(sudo ls "$HOME/duskbox-machines/tiny")
if bash vm.sh backup tiny; then echo "FAIL it claims to have copied a disk it can't"; exit 1; fi
[ "$(sudo ls "$HOME/duskbox-machines/tiny")" = "$before" ]
echo "ok   a disk it can't copy is an error, and older backups stay"
sudo virsh detach-disk tiny vdc --config >/dev/null
sudo virsh undefine tiny >/dev/null
sudo virt-install --connect qemu:///system --name tiny --memory 128 --vcpus 1 --import --disk "$disk" --osinfo detect=off,require=off \
  --graphics none --noautoconsole --network network=default --noreboot
sudo virsh destroy tiny >/dev/null 2>&1 || true
for _ in 1 2 3; do bash vm.sh backup tiny; sleep 1; done
sudo qemu-io -c "write -P 0xCD 0 1M" "$disk" >/dev/null
echo tiny | bash vm.sh restore tiny
sudo qemu-io -c "read -P 0xAB 0 1M" "$disk" | tee /dev/stderr | grep -q "read 1048576" && ! sudo qemu-io -c "read -P 0xAB 0 1M" "$disk" | grep -q "failed"
echo "ok   restoring brings the old contents back"
sudo virsh undefine tiny >/dev/null
echo tiny | bash vm.sh restore tiny
sudo virsh start tiny
echo "ok   even a deleted machine comes back and starts"
# A machine that ignores the request to shut down must be left running, not pulled down
if sudo env WAIT=3 /usr/local/sbin/duskbox-vm-backup backup "$HOME" tiny; then echo "FAIL it should have been skipped"; exit 1; fi
[ "$(sudo virsh domstate tiny | head -n1)" = running ]
echo "ok   a busy machine is never forced off"
mkdir -p /tmp/backups
bash vm.sh nightly /tmp/backups
systemctl list-timers duskbox-vm-backup.timer --no-pager | grep duskbox
systemd-analyze verify /etc/systemd/system/duskbox-vm-backup.service
bash vm.sh nightly off
