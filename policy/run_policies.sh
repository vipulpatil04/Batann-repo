#!/bin/bash
# Real-BatANN validation, step 3: same graph, PQ and queries; only server placement differs.
# Usage: bash policy/run_policies.sh <exp_dir> <size_label> <servers> <results_dir> [reps]
# Env: THREADS (per server, default 8), NQ (default all queries), LS (default "40 80 160 320"),
#      POLICIES (default "full-repartition neighbor+rebalance naive random")
D=$1; SIZE=$2; P=$3; R=$4; REPS=${5:-3}
H=$(cd "$(dirname "$0")/.." && pwd)
export THREADS=${THREADS:-8} NQ=${NQ:-10000} WAIT=${WAIT:-20} BEAM=${BEAM:-8}
LS=${LS:-"40 80 160 320"}
mkdir -p $R
for rep in $(seq 1 $REPS); do
  for POL in ${POLICIES:-full-repartition neighbor+rebalance naive random}; do
    [ -f $D/$POL/global_partitions_$P/pipeann_${SIZE}_partition0_disk.index ] || continue
    pkill -9 -f state_send_server; sleep 2
    timeout 1800 bash $H/scripts/run_local.sh $D/$POL $SIZE $P $D/query.u8bin $D/gt STATE_SEND $LS 2>&1 \
      | grep -E "^ +[0-9]+ +[0-9]+ +[0-9.]+ " > $R/${POL}_rep$rep.txt
    echo "$(date +%T) $POL rep$rep: $(wc -l < $R/${POL}_rep$rep.txt) rows"
  done
done
pkill -9 -f state_send_server
cp $D/partition_summary.json $R/ 2>/dev/null || true
