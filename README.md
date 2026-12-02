# Keeping BatANN local when the data changes

CS 594 Vector Databases (UIC) · Vipul Patil

BatANN partitions one global Vamana graph across servers and passes the search state ("baton") to the
server that owns the next node. It is fast because most search steps stay on one server, but it only
supports static data. We propose partition-aware update policies and test them in a simulator and inside
the real BatANN code.

| Policy | Where | What it does |
|---|---|---|
| Neighbor-aware placement | insert | put a new vector on the server holding most of its neighbors (load cap 1.1×) |
| Bounded rebalance | after each insert batch | move ≤ 20% of the batch size of boundary vectors to their neighbors' server |
| Partition-aware repair | delete consolidation | RobustPrune scores remote candidates as d·(1+λ), λ = 0.03 |

## Run everything on the Chameleon node
```bash
cd ~/batann-dynamic
tmux new -s batann 'bash run_tonight.sh 2>&1 | tee ~/run_tonight.log'
```
Stage 1 (≈1–1.5 h): policies inside real BatANN on real BIGANN-1M, 4 servers, 3 reps → `results/bigann1M_policies/`.
Stage 2 (≈1–1.5 h): BatANN vs ScatterGather on BIGANN-10M → `results/bigann10M_repro/`.
Each stage commits and pushes, so `git pull` on any machine shows the results.

## Results so far
- `results/simulator/` simulator, 20K synthetic vectors, 5 servers (inserts and deletes).
- `results/sandbox_real_batann/` real BatANN, 100K synthetic vectors, 4 servers on a 2-core VM:
  handoffs/query at 96% recall: naive 7.30, ours 4.80 (3,775 moved), full re-partition 4.50 (221,566 moved).
