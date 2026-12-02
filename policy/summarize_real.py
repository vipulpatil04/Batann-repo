"""Summarize real-BatANN policy runs: mean (and spread) across reps, plus a handoffs chart.
Usage: python3 policy/summarize_real.py <results_dir>"""
import sys, glob, json, os, collections
import numpy as np
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
R = sys.argv[1]
COLS = ["L", "W", "QPS", "lat_us", "p99_us", "hops", "handoffs", "ios", "cmps", "recall"]
runs = collections.defaultdict(list)
for f in sorted(glob.glob(f"{R}/*_rep*.txt")):
    pol = os.path.basename(f).rsplit("_rep", 1)[0]
    def num(l):
        try: v = list(map(float, l.split()[:10])); return v if len(v) == 10 else None
        except ValueError: return None
    rows = [v for v in map(num, open(f)) if v]
    if rows: runs[pol].append(np.array(rows))
summ = json.load(open(f"{R}/partition_summary.json")) if os.path.exists(f"{R}/partition_summary.json") else {}
order = [p for p in ["full-repartition", "neighbor+rebalance@0.5", "neighbor+rebalance", "naive", "random"] if p in runs]
out = ["| Policy | L | Recall@10 | Handoffs/query | QPS (mean ± sd) | Mean latency (ms) | Cross-server edges | Moved |",
       "|---|---|---|---|---|---|---|---|"]
for p in order:
    A = np.stack([r[:min(len(x) for x in runs[p])] for r in runs[p]])   # reps x L x cols
    m, sd = A.mean(0), A.std(0)
    for i in range(m.shape[0]):
        s = summ.get(p, {})
        out.append(f"| {p} | {int(m[i,0])} | {m[i,9]:.1f}% | {m[i,6]:.2f} | {m[i,2]:.0f} ± {sd[i,2]:.0f} | {m[i,3]/1000:.2f} | "
                   f"{s.get('edge_cut', float('nan')):.1%} | {s.get('moved')} |")
open(f"{R}/summary.md", "w").write("\n".join(out) + f"\n\nReps per policy: { {p: len(runs[p]) for p in order} }\n")
print("\n".join(out))

# chart: handoffs per query and QPS, three main policies
main = [p for p in ["full-repartition", "neighbor+rebalance@0.5", "neighbor+rebalance", "naive"] if p in runs]
lab = {"full-repartition": "Full re-partition", "neighbor+rebalance@0.5": "Ours, rebalance budget 0.5",
       "neighbor+rebalance": "Ours, rebalance budget 0.2", "naive": "Naive placement"}
col = {"full-repartition": "#9aa5b8", "neighbor+rebalance@0.5": "#1f4e8a", "neighbor+rebalance": "#7fa7d6", "naive": "#E8833A"}
fig, axes = plt.subplots(1, 2, figsize=(16, 5.6), dpi=150, facecolor="#FDFCF9")
for ax, c, yl in [(axes[0], 6, "Server handoffs per query"), (axes[1], 2, "Queries per second")]:
    ax.set_facecolor("#FDFCF9"); w = 0.8 / max(1, len(main))
    for k, p in enumerate(main):
        A = np.stack([r[:min(len(x) for x in runs[p])] for r in runs[p]]); m, sd = A.mean(0), A.std(0)
        x = np.arange(m.shape[0]) + (k - (len(main) - 1) / 2) * w
        ax.bar(x, m[:, c], w * 0.9, yerr=sd[:, c] if c == 2 else None, color=col[p], label=lab[p], capsize=3)
    L = np.stack(runs[main[0]])[0]
    ax.set_xticks(range(L.shape[0])); ax.set_xticklabels([f"L={int(l)}\nrecall {r:.0f}%" for l, r in zip(L[:, 0], L[:, 9])])
    ax.set_ylabel(yl); ax.grid(axis="y", color="#e3e6ea"); ax.set_axisbelow(True); ax.spines[["top", "right"]].set_visible(False)
axes[0].legend(frameon=False, loc="upper left")
fig.tight_layout(); fig.savefig(f"{R}/real_batann_policies.png", facecolor="#FDFCF9")
print(f"wrote {R}/summary.md and {R}/real_batann_policies.png")
