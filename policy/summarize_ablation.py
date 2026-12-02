"""Summarize simulator ablations (policy/ablation_sweep.sh): mean ± sd over seeds, final batch of each run.
Usage: python3 policy/summarize_ablation.py results/ablation"""
import glob, json, os, re, sys
from collections import defaultdict
import numpy as np
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt

O = sys.argv[1] if len(sys.argv) > 1 else "results/ablation"
ins, dele = defaultdict(list), defaultdict(list)          # (group, value, policy) -> [final row per seed]
for d in glob.glob(f"{O}/runs/*/"):
    name = os.path.basename(d.rstrip("/")); m = re.match(r"(\w+?)_?([\d.]*)-s(\d+)$", name)
    if not m: continue
    g, v = m.group(1), m.group(2)
    if os.path.exists(f"{d}/inserts.json"):
        rows = json.load(open(f"{d}/inserts.json"))
        for p in {r["policy"] for r in rows}:
            last = [r for r in rows if r["policy"] == p][-1]
            ins[(g, v, p)].append(last)
            if g == "cap" and v == "1.1":                    # default run doubles as budget=0.2 and insert=0.2
                ins[("budget", "0.2", p)].append(last); ins[("insert", "0.2", p)].append(last)
    if g in ("lam", "lamfine") and os.path.exists(f"{d}/deletes.json"):
        rows = json.load(open(f"{d}/deletes.json"))
        for s in {r["strategy"] for r in rows}:
            dele[s].append([r for r in rows if r["strategy"] == s][-1])

def ms(rows, k, pct=False):
    x = np.array([r[k] for r in rows], float) * (100 if pct else 1)
    return x.mean(), x.std(), f"{x.mean():.1f} ± {x.std():.1f}" if pct else f"{x.mean():.3f} ± {x.std():.3f}"

def num(v): return float(v)
out = ["# Simulator ablations", "",
       "Synthetic 40K x 128, 10 clusters, 5 servers, Vamana R=32, L=60 (simulator defaults); final state after all",
       "insert batches. Mean ± sd over 3 seeds. Defaults: cap 1.1, rebalance budget 0.2, insert fraction 0.2.", ""]
fig, ax = plt.subplots(1, 4, figsize=(20, 4.2))
C = {"naive": "#e8833a", "neighbor": "#8fb3dd", "neighbor+rebalance": "#2f6bb0", "full-repartition": "#9ca6b8"}

# 1. component ablation (default run)
out += ["## 1. Component ablation (defaults)", "", "| Policy | Cross-server edges % | Local-hop % | Imbalance | Moved |", "|---|---|---|---|---|"]
for p in ["naive", "neighbor", "neighbor+rebalance", "full-repartition"]:
    r = ins.get(("cap", "1.1", p), [])
    if r: out.append(f"| {p} | {ms(r,'edge_cut',1)[2]} | {ms(r,'local_ratio',1)[2]} | {ms(r,'imbalance')[2]} | {ms(r,'moved')[0]:.0f} |")
# 2/3. cap and budget sweeps
for g, label, i in [("cap", "Load cap (max size / average)", 0), ("budget", "Rebalance budget (moves per inserted node)", 1)]:
    vals = sorted({v for (gg, v, p) in ins if gg == g}, key=num)
    out += ["", f"## {i+2}. {label}", "", "| Value | Policy | Cross-server edges % | Imbalance | Moved |", "|---|---|---|---|---|"]
    pols = ["neighbor", "neighbor+rebalance"] if g == "cap" else ["neighbor+rebalance"]
    for p in pols:
        xs, ys, es = [], [], []
        for v in vals:
            r = ins.get((g, v, p))
            if not r: continue
            out.append(f"| {v} | {p} | {ms(r,'edge_cut',1)[2]} | {ms(r,'imbalance')[2]} | {ms(r,'moved')[0]:.0f} |")
            if g == "cap": xs.append(num(v)); ys.append(ms(r, "edge_cut", 1)[0]); es.append(ms(r, "edge_cut", 1)[1])
            else: xs.append(ms(r, "moved")[0]); ys.append(ms(r, "edge_cut", 1)[0]); es.append(ms(r, "edge_cut", 1)[1])
        ax[i].errorbar(xs, ys, yerr=es, marker="o", capsize=3, color=C[p], label=p)
    for p in ["naive", "full-repartition"]:
        r = ins.get(("cap", "1.1", p))
        if r and g == "budget": ax[i].scatter([ms(r, "moved")[0]], [ms(r, "edge_cut", 1)[0]], color=C[p], s=60, label=p, zorder=3)
        elif r: ax[i].axhline(ms(r, "edge_cut", 1)[0], color=C[p], ls="--", lw=1, label=p)
    ax[i].set_xscale("log"); ax[i].set_ylabel("Cross-server edges (%)")
    ax[i].set_xlabel("Load cap (log)" if g == "cap" else "Nodes moved (log); one point per budget"); ax[i].legend(fontsize=8)
    if g == "budget":
        for v in vals:
            r = ins.get((g, v, "neighbor+rebalance"))
            if r: ax[i].annotate(v, (ms(r, "moved")[0], ms(r, "edge_cut", 1)[0]), fontsize=7, xytext=(4, 4), textcoords="offset points")
# 4. insert fraction
vals = sorted({v for (gg, v, p) in ins if gg == "insert"}, key=num)
out += ["", "## 4. Insert fraction (share of data arriving after the initial partition)", "",
        "| Inserted | " + " | ".join(C) + " |", "|---|" + "---|" * len(C)]
for v in vals:
    out.append(f"| {v} | " + " | ".join(ms(ins[("insert", v, p)], "edge_cut", 1)[2] if ins.get(("insert", v, p)) else "-" for p in C) + " |")
for p in C:
    pts = [(num(v), ms(ins[("insert", v, p)], "edge_cut", 1)) for v in vals if ins.get(("insert", v, p))]
    if pts: ax[2].errorbar([x for x, _ in pts], [m[0] for _, m in pts], yerr=[m[1] for _, m in pts], marker="o", capsize=3, color=C[p], label=p)
ax[2].set_xlabel("Fraction of data inserted later"); ax[2].set_ylabel("Cross-server edges (%)"); ax[2].legend(fontsize=8)
# 5. lambda
def lamv(s): m = re.search(r"λ=([\d.]+)", s); return float(m.group(1)) if m else None
strat = sorted((s for s in dele if lamv(s) is not None), key=lamv)
out += ["", "## 5. Partition-aware repair penalty λ (after deleting 20%)", "",
        "| λ | Recall@10 % | Local-hop % | Cross-server edges % | Repair messages |", "|---|---|---|---|---|"]
for s in strat:
    r = dele[s]; out.append(f"| {lamv(s)} | {ms(r,'recall',1)[2]} | {ms(r,'local_ratio',1)[2]} | {ms(r,'edge_cut',1)[2]} | {ms(r,'repair_msgs')[0]:.0f} |")
if strat:
    L = [lamv(s) for s in strat]; R = [ms(dele[s], "recall", 1) for s in strat]; H = [ms(dele[s], "local_ratio", 1)[0] for s in strat]
    ax[3].errorbar(L, [m[0] for m in R], yerr=[m[1] for m in R], marker="o", capsize=3, color="#2f6bb0", label="Recall@10")
    ax[3].plot(L, H, marker="s", color="#e8833a", label="Local-hop %"); ax[3].set_xscale("symlog", linthresh=0.01)
    ax[3].set_xlabel("λ (symlog)"); ax[3].set_ylabel("%"); ax[3].legend(fontsize=8)
    base = R[0][0] if L[0] == 0 else None
    if base is not None:
        ok = [l for l, m in zip(L, R) if base - m[0] <= 0.5]
        out += ["", f"Largest λ with recall within 0.5 points of λ=0 ({base:.1f}%): **{max(ok)}**"]
for a_, t in zip(ax, ["Load cap", "Rebalance budget: locality vs moves", "Insert fraction", "Partition-aware λ (deletes)"]):
    a_.set_title(t); a_.grid(alpha=0.3)
plt.tight_layout(); plt.savefig(f"{O}/ablation.png", dpi=140)
open(f"{O}/summary.md", "w").write("\n".join(out) + "\n"); print("\n".join(out)); print(f"wrote {O}/summary.md, {O}/ablation.png")
