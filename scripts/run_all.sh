#!/bin/bash
# ONE command on the Chameleon node:  bash run_all.sh 2>&1 | tee ~/run_all.log
# Builds BatANN, downloads BIGANN-10M, builds a 4-server index, runs BatANN vs ScatterGather.
set -euo pipefail
H=$(cd "$(dirname "$0")" && pwd)
P=${P:-4}                       # number of BatANN servers (partitions)
D=$HOME/data/bigann/10M

echo "##### [1/4] build BatANN  $(date)"
[ -x $HOME/workspace/rdma_anns/build/src/state_send/state_send_server ] || bash $H/setup_batann.sh

echo "##### [2/4] download BIGANN-10M  $(date)"
[ -f $D/bigann-10M ] || bash $H/get_bigann10M.sh $D

echo "##### [3/4] build index: $P partitions  $(date)"
[ -f $D/global_partitions_${P}/pipeann_10M_partition$((P-1))_disk.index ] || \
  bash $H/build_index.sh $D $D/base.10M.u8bin 10M $P

echo "##### [4/4] experiments  $(date)"
export THREADS=${THREADS:-8} NQ=${NQ:-10000} WAIT=${WAIT:-40}
LS="20 40 80 160 320"
for M in STATE_SEND SCATTER_GATHER; do
  echo "=== $M ($P servers + 1 client) ==="
  bash $H/run_local.sh $D 10M $P $D/query.public.10K.u8bin $D/bigann-10M $M $LS 2>&1 \
    | grep -E "^ +[0-9]+ |L +I/O" | tee ${RES:-$HOME}/result_${M}.txt || true
  pkill -9 -f state_send_server || true; sleep 3
done
echo "##### DONE $(date). Results in ${RES:-$HOME}"
