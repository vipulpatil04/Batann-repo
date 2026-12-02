# batann-dynamic — context for Claude Code

CS 594 (Vector Databases, UIC, Prof. Asudeh) course project by Vipul Patil.
Goal: keep BatANN's search locality when vectors are inserted and deleted.
BatANN = Dang, Landrum, Birman, VecDB 2026 (arXiv 2512.09331), code github.com/namanhboi/rdma_anns.

## What is here
- `scripts/` build and run the real BatANN (authors' C++ code, cloned to ~/workspace/rdma_anns by setup_batann.sh,
  with two tested patches: duplicate ZeroMQ bind in state_send_server.cpp; smaller preallocated buffers).
  `run_local.sh` starts P servers + 1 client on this machine (STATE_SEND = BatANN, SCATTER_GATHER = baseline).
- `policy/` our contribution. `batann_sim.py` = simulator + policies (neighbor-aware placement with load cap,
  bounded local rebalance, partition-aware RobustPrune with remote penalty lambda).
  `prep_policies.py` → `build_policy_indices.sh` → `run_policies.sh` → `summarize_real.py` = policies validated
  inside real BatANN: same graph/PQ/queries, one index per placement policy.
- `results/` committed outputs. `run_tonight.sh` runs everything and pushes after each stage.

## Rules
- Chameleon project CHI-261767 rules: SSH keys only; never open ports or expose services publicly; do not disable
  the firewall; reserve only what is needed. Servers here must bind to 127.0.0.1 only.
- Never commit datasets, indices or graphs (see .gitignore). Commit only `results/` and small logs.
- Report results honestly: handoff counts and recall are deterministic; QPS needs mean ± sd over reps.
- Commit with a clear message and `git push` after each finished experiment.

## Machine
Chameleon bare metal: 2× Xeon E5-2670 v3 (48 threads), 125 GiB RAM, 218 GB disk, Ubuntu 22.04, no GPU.
The only disk is a 7200rpm HDD; BatANN reads disk indices with O_DIRECT, which gave ~7 QPS. `run_local.sh` therefore
serves `*_disk.index` from a RAM block device (`scripts/ramdisk.sh`, brd at /mnt/batann_ram; originals kept as `.hdd`).
Report this when quoting QPS/latency: storage is RAM, not the paper's NVMe SSDs. Handoffs and recall are unaffected.
