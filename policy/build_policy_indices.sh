#!/bin/bash
# Real-BatANN validation, step 2: one STATE_SEND index per placement policy.
# Usage: bash policy/build_policy_indices.sh <exp_dir> <size_label> <servers> <policy>...
set -euo pipefail
D=$1; SIZE=$2; P=$3; shift 3
B=$HOME/workspace/rdma_anns/build/src/state_send; G=$D/vamana_64_128_1.2; GP=$D/pipeann_$SIZE; T=$(nproc)
# shared by every server, as in BatANN: PQ codes for all vectors (32 B each) + head index (1% sample)
[ -f ${GP}_pq_pivots.bin ] || $B/create_pq_data uint8 $D/base.u8bin $GP l2 32
if [ ! -f ${GP}_mem.index ]; then
  $B/gen_random_slice uint8 $D/base.u8bin ${GP}_SAMPLE_RATE_0.01 0.01
  $B/build_memory_index uint8 ${GP}_SAMPLE_RATE_0.01_data.bin ${GP}_SAMPLE_RATE_0.01_ids.bin 32 64 1.2 ${GP}_mem.index $T l2
fi
for POL in "$@"; do
  O=$D/$POL/global_partitions_$P
  [ -d $O ] || { echo "skip $POL (no partition yet)"; continue; }
  for i in $(seq 0 $((P-1))); do
    PX=$O/pipeann_${SIZE}_partition$i
    [ ${PX}_disk.index -nt ${PX}_ids_uint32.bin ] && continue   # rebuild if prep rewrote the partition
    rm -f ${PX}_disk.index ${PX}_disk.index.hdd
    $B/create_partition_graph_file $G ${PX}_ids_uint32.bin ${PX}_graph
    $B/create_base_file_from_loc_file uint8 $D/base.u8bin ${PX}_ids_uint32.bin ${PX}.bin
    $B/build_disk_index_from_bin_graph uint8 ${PX}.bin ${PX}_graph ${PX}_disk.index
    for f in _mem.index _mem.index.tags _mem.index.data _pq_compressed.bin _pq_pivots.bin; do ln -sf ${GP}$f ${PX}$f; done
    ln -sf $O/pipeann_${SIZE}_partition_assignment.bin ${PX}_partition_assignment.bin
  done
  echo "built $POL"
done
