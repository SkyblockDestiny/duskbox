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
