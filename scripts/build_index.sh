#!/bin/bash
# Build BatANN (STATE_SEND) indices for a BIGANN subset, P partitions, on ONE machine.
# Usage: bash build_index.sh <data_dir> <base_file> <size_label e.g. 10M> <num_partitions>
# Expects in <data_dir>: the base file (.u8bin). Produces everything else there.
set -euo pipefail
DATA=$1; BASE=$2; SIZE=$3; P=$4
W=$HOME/workspace/rdma_anns
B=$W/build/src/state_send
S=$W/scripts/index_creation
R=64; L=128; ALPHA=1.2          # BatANN paper's graph parameters
SG_R=32; SG_L=64                # scatter-gather baseline graph params (unused by STATE_SEND runs)

PFX=$DATA/global_partitions_${P}/pipeann_${SIZE}
mkdir -p "$DATA/global_partitions_${P}"

echo "== 1. Graph partitioning (Gottesbueren GP, built into BatANN) into $P parts"
"$B/create_partition_loc_files" uint8 "$BASE" "$P" "$PFX"

echo "== 2. Global Vamana graph (ParlayANN) + per-partition graph files"
for i in $(seq 0 $((P-1))); do
  bash "$S/create_graph_files.sh" uint8 l2 "${PFX}_partition${i}_ids_uint32.bin" "$BASE" \
       $R $L $ALPHA "$DATA" "$P" local false
done

echo "== 3. Disk indices + global PQ + head (mem) index"
for i in $(seq 0 $((P-1))); do
  bash "$S/create_indices_v2.sh" bigann "$SIZE" uint8 "${PFX}_partition${i}_ids_uint32.bin" "$BASE" \
       "$DATA/vamana_${R}_${L}_${ALPHA}" $SG_R $SG_L "$P" local l2 "${PFX}_partition_assignment.bin" \
       "$DATA" "$DATA/pipeann_${SIZE}" false
done

echo "== 4. Medoid file"
IDS=$(for i in $(seq 0 $((P-1))); do echo -n "${PFX}_partition${i}_ids_uint32.bin "; done)
"$B/create_medoid_file" --base_file "$BASE" --data_type uint8 --ids_files $IDS \
    --medoid_file "$DATA/medoids.bin" --index_path_prefix "$DATA/pipeann_${SIZE}" || \
    echo "(medoid file step failed - only needed for some modes)"

echo "== DONE. Index files:"; ls -la "$DATA/global_partitions_${P}/" | head -40
