#!/bin/bash
# The Chameleon node's only disk is a 7200rpm HDD (ST9250610NS). BatANN reads *_disk.index with O_DIRECT,
# so every node read is a random seek (~7 QPS). The paper used NVMe. We serve disk indices from a RAM block
# device (brd; tmpfs lacks O_DIRECT on kernel 5.15) so storage is not the bottleneck.
# Usage: bash ramdisk.sh <file>...   -> each file is copied to the RAM disk and replaced by a symlink;
#        the original is kept as <file>.hdd (restored automatically if the RAM disk is gone after a reboot).
set -euo pipefail
M=/mnt/batann_ram
if ! mountpoint -q $M; then
  sudo modprobe brd rd_nr=1 rd_size=$((48*1024*1024))   # 48 GiB max, allocated lazily
  sudo mkfs.ext4 -q -F /dev/ram0
  sudo mkdir -p $M && sudo mount /dev/ram0 $M && sudo chown "$(id -u):$(id -g)" $M
fi
for f in "$@"; do
  if [ -L "$f" ] && [ -e "$f" ]; then continue; fi          # already on the RAM disk
  if [ -L "$f" ]; then rm -f "$f"; mv "$f.hdd" "$f"; fi       # dangling after reboot: restore
  dst=$M/$(echo "$f" | md5sum | cut -c1-12)_$(basename "$f")
  cp "$f" "$dst"; mv "$f" "$f.hdd"; ln -s "$dst" "$f"
done
