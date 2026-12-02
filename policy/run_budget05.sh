#!/bin/bash
# Real BatANN on BIGANN-1M with the simulator's best rebalance budget (0.5), added to results/bigann1M_policies.
set -uo pipefail
cd "$(dirname "$0")/.."; E=$HOME/exp/bigann1M; P=4; POL="neighbor+rebalance@0.5"; R=results/bigann1M_policies
python3 policy/prep_policies.py --out $E --base $HOME/data/bigann/1M/base.1M.u8bin \
   --query $HOME/data/bigann/1M/query.public.10K.u8bin --size 1M --servers $P --policies "$POL" 2>&1 | grep -v "^\[" | tee logs/prep1M_b05.log
bash policy/build_policy_indices.sh $E 1M $P "$POL" > logs/build1M_b05.log 2>&1; grep "^built\|^skip" logs/build1M_b05.log
cp $E/partition_summary.json $R/
POLICIES="$POL" THREADS=8 NQ=10000 bash policy/run_policies.sh $E 1M $P $R 3 | tee logs/run1M_b05.log
python3 policy/summarize_real.py $R
git add $R logs/*b05.log policy && git commit -qm "real BatANN, BIGANN-1M: rebalance budget 0.5" && git push -q && echo ">>> pushed"
