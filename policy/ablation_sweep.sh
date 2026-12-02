#!/bin/bash
# Simulator ablations: load cap, rebalance budget, partition-aware lambda, insert fraction. 3 seeds each.
# Usage: bash policy/ablation_sweep.sh [out_dir]   then   python3 policy/summarize_ablation.py <out_dir>
set -uo pipefail
H=$(cd "$(dirname "$0")/.." && pwd); O=${1:-$H/results/ablation}; mkdir -p $O/runs
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
SEEDS="0 1 2"
{
for s in $SEEDS; do
  for c in 1.0 1.05 1.1 1.2 1.5 10;   do echo "cap_$c-s$s --cap $c --seed $s --lams 0.1"; done
  for b in 0.05 0.1 0.5 1.0 2.0;      do echo "budget_$b-s$s --rebalance_budget $b --seed $s --lams 0.1"; done
  for f in 0.1 0.4 0.6;               do echo "insert_$f-s$s --insert_frac $f --seed $s --lams 0.1"; done
  echo "lam-s$s --skip_inserts --lams 0,0.05,0.1,0.2,0.5,1.0 --seed $s"
  echo "lamfine-s$s --skip_inserts --lams 0.01,0.02,0.03,0.04,0.07 --seed $s"
done
} | xargs -P 40 -L 1 bash -c 'n=$0; [ -f '$O'/runs/$n/config.json ] && exit 0;
  python3 '$H'/policy/batann_sim.py --out '$O'/runs/$n "$@" > '$O'/runs/$n.log 2>&1 && echo "done $n" || echo "FAILED $n"'
