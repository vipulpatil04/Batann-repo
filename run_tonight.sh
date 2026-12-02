#!/bin/bash
# Everything, unattended, on the Chameleon node. Each stage commits + pushes its results to GitHub.
#   cd ~/batann-dynamic && tmux new -s batann 'bash run_tonight.sh 2>&1 | tee ~/run_tonight.log'
# Stages: 0 build BatANN | 1 our policies inside real BatANN on real BIGANN-1M | 2 BatANN vs ScatterGather on BIGANN-10M
set -uo pipefail
REPO=$(cd "$(dirname "$0")" && pwd); cd "$REPO"
P=${P:-4}
push() {  # commit whatever is in results/ and push; never kills the run
  git add results logs 2>/dev/null; git commit -qm "$1" && git push -q && echo ">>> pushed: $1" || echo ">>> (nothing to push or push failed: $1)"
}
stage() { echo; echo "################ $1   $(date)"; }
mkdir -p logs

stage "0. build BatANN + python deps"
sudo apt-get install -y -q python3-pip >/dev/null; pip3 install --user -q numpy faiss-cpu pymetis scipy matplotlib 2>/dev/null || \
  pip3 install --user -q --break-system-packages numpy faiss-cpu pymetis scipy matplotlib
[ -x $HOME/workspace/rdma_anns/build/src/state_send/state_send_server ] || bash scripts/setup_batann.sh > logs/setup.log 2>&1
[ -x $HOME/workspace/rdma_anns/build/src/state_send/state_send_server ] || { echo "BUILD FAILED, see logs/setup.log"; tail -40 logs/setup.log; push "build failed log"; exit 1; }
echo "BatANN built"

stage "1. policies inside real BatANN, real BIGANN-1M, $P servers"
bash scripts/get_bigann1M.sh $HOME/data/bigann/1M > logs/get1M.log 2>&1
E=$HOME/exp/bigann1M
python3 policy/prep_policies.py --out $E --base $HOME/data/bigann/1M/base.1M.u8bin \
   --query $HOME/data/bigann/1M/query.public.10K.u8bin --size 1M --servers $P 2>&1 | grep -v "^\[" | tee logs/prep1M.log
bash policy/build_policy_indices.sh $E 1M $P random naive neighbor+rebalance full-repartition > logs/build1M.log 2>&1
grep "^built\|^skip" logs/build1M.log
R=results/bigann1M_policies; mkdir -p $R; cp $E/partition_summary.json $R/
THREADS=8 NQ=10000 bash policy/run_policies.sh $E 1M $P $R 3 | tee logs/run1M.log
python3 policy/summarize_real.py $R
push "real BatANN, BIGANN-1M: placement policies (handoffs, QPS, recall)"

stage "2. reproduce BatANN vs ScatterGather, BIGANN-10M, $P servers"
mkdir -p results/bigann10M_repro
RES=$REPO/results/bigann10M_repro bash scripts/run_all.sh > logs/repro10M.log 2>&1
tail -5 logs/repro10M.log
push "real BatANN vs ScatterGather, BIGANN-10M"

stage "ALL DONE"
