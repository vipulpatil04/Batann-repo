#!/bin/bash
# Run BatANN on ONE machine: P server processes + 1 client, talking over TCP (ZeroMQ).
# Usage: bash run_local.sh <data_dir> <size_label> <num_partitions> <query.u8bin> <groundtruth> <MODE> [L values...]
#   MODE = STATE_SEND (BatANN)  or  SCATTER_GATHER (baseline)
set -uo pipefail
DATA=$1; SIZE=$2; P=$3; QUERY=$4; GT=$5; MODE=$6; shift 6
LVEC=${*:-"10 20 40 80"}
W=$HOME/workspace/rdma_anns
SRV=$W/build/src/state_send/state_send_server
CLI=$W/build/benchmark/state_send/run_benchmark_state_send_tcp
BEAM=${BEAM:-8}; THREADS=${THREADS:-4}; NQ=${NQ:-10000}

if [[ $MODE == STATE_SEND ]]; then PREFIX=$DATA/global_partitions_${P}/pipeann_${SIZE}_partition
else PREFIX=$DATA/clusters_${P}/pipeann_${SIZE}_cluster; fi

OUT=$HOME/batann_logs/${MODE}_${SIZE}_${P}srv_$(date +%H%M%S); mkdir -p "$OUT"
ADDR=""; for i in $(seq 0 $P); do ADDR+="tcp://127.0.0.1:$((8000+i)) "; done

# serve disk indices from RAM (the node's disk is an HDD; see ramdisk.sh)
bash "$(dirname "$0")/ramdisk.sh" $(for i in $(seq 0 $((P-1))); do echo ${PREFIX}${i}_disk.index; done)

pids=()
for i in $(seq 0 $((P-1))); do
  "$SRV" --server_peer_id=$i --address_list $ADDR --data_type=uint8 \
    --index_path_prefix=$PREFIX --num_search_threads=$THREADS --use_mem_index=true \
    --metric=l2 --num_queries_balance=8 --dist_search_mode=$MODE --use_batching=true \
    --max_batch_size=8 --use_counter_thread=false --counter_csv=$OUT/counter_$i.csv \
    --counter_sleep_ms=100 --use_logging=false --log_file=$OUT/log_$i.txt \
    --num_orchestration_threads=1 --num_scoring_threads=1 \
    > "$OUT/server_$i.log" 2>&1 &
  pids+=($!)
done
trap 'kill -INT ${pids[@]} 2>/dev/null; sleep 1; kill -9 ${pids[@]} 2>/dev/null' EXIT
echo "Started $P servers (${pids[*]}); waiting for index load..."; sleep ${WAIT:-15}

"$CLI" --num_client_thread=1 --dim=128 --query_bin=$QUERY --truthset_bin=$GT \
  --num_queries_to_send=$NQ --L $LVEC --beam_width=$BEAM --K=10 --mem_L=10 --mem_k=10 \
  --record_stats=true --dist_search_mode=$MODE --client_peer_id=$P --send_rate=0 \
  --address_list $ADDR --data_type=uint8 --result_output_folder=$OUT \
  --write_query_csv=false --medoid_file=$DATA/medoids.bin 2>&1 | tee "$OUT/client.log"
echo "Logs in $OUT"
