"""Plot simulator results as slide-ready PNGs (direct labels + distinct markers,
so series are never told apart by color alone)."""
import json, sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

out = sys.argv[1] if len(sys.argv) > 1 else "results"
INK, MUTED, GRID = "#1f2933", "#5b6474", "#e3e6ea"
COLORS = ["#257de0", "#f47230", "#00b894", "#f2a600"]
MARKERS = ["o", "s", "^", "D"]
plt.rcParams.update({"font.size": 15, "axes.edgecolor": GRID, "axes.labelcolor": INK,
                     "xtick.color": MUTED, "ytick.color": MUTED, "font.family": "DejaVu Sans"})

def line_chart(rows, key, xkey, ykey, xlabel, ylabel, title, fname, pct_y=True, nudge=None):
    series = list(dict.fromkeys(r[key] for r in rows))
    fig, ax = plt.subplots(figsize=(11, 5.6), dpi=150, facecolor="#FDFCF9"); ax.set_facecolor("#FDFCF9")
    for i, s in enumerate(series):
        pts = [r for r in rows if r[key] == s]
        x = [100 * r[xkey] for r in pts]
        y = [100 * r[ykey] if pct_y else r[ykey] for r in pts]
        ax.plot(x, y, color=COLORS[i], lw=2, marker=MARKERS[i], ms=8,
                markeredgecolor="white", markeredgewidth=1.5)
        dy = (nudge or {}).get(s, 0)
        ax.annotate(s, (x[-1], y[-1]), xytext=(10, dy), textcoords="offset points",
                    va="center", color=INK, fontsize=14)
    ax.set_xlabel(xlabel); ax.set_ylabel(ylabel)
    ax.set_title(title, loc="left", color=INK, fontsize=17, fontweight="bold", pad=14)
    ax.grid(axis="y", color=GRID); ax.spines[["top", "right"]].set_visible(False)
    ax.set_xlim(left=0, right=max(100 * r[xkey] for r in rows) * 1.32)
    fig.tight_layout(); fig.savefig(f"{out}/{fname}", facecolor="#FDFCF9"); plt.close(fig)

ins = json.load(open(f"{out}/inserts.json"))
dele = json.load(open(f"{out}/deletes.json"))

line_chart(ins, "policy", "inserted", "local_ratio", "New data inserted (% of dataset)",
           "Local-hop ratio (%)", "Locality as new data arrives", "insert_locality.png")
line_chart(ins, "policy", "inserted", "edge_cut", "New data inserted (% of dataset)",
           "Graph edges crossing servers (%)", "Cross-server edges as new data arrives", "insert_edgecut.png")
line_chart(dele, "strategy", "deleted", "recall", "Data deleted (% of dataset)",
           "Recall@10 (%)", "Search quality after deletes", "delete_recall.png",
           nudge={"standard-repair": 12, "partition-aware λ=0.03": 4, "tombstone-only": -14})
line_chart(dele, "strategy", "deleted", "local_ratio", "Data deleted (% of dataset)",
           "Local-hop ratio (%)", "Locality after deletes", "delete_locality.png")
#line_chart(dele, "strategy", "deleted", "wasted", "Data deleted (% of dataset)",
#           "Hops to deleted nodes per query", "Wasted hops to deleted nodes", "delete_wasted.png",
#           pct_y=False)

# summary table (final batch)
def last(rows, key):
    seen = {}
    for r in rows:
        seen[r[key]] = r
    return seen
with open(f"{out}/summary.md", "w") as f:
    f.write("| Insert policy | Local-hop ratio | Cross-server edges | Imbalance (max/avg) | Nodes moved |\n|---|---|---|---|---|\n")
    for p, r in last(ins, "policy").items():
        f.write(f"| {p} | {r['local_ratio']:.1%} | {r['edge_cut']:.1%} | {r['imbalance']:.2f} | {r['moved']} |\n")
    f.write("\n| Delete strategy | Recall@10 | Local-hop ratio | Wasted hops/query | Cross-server edges | Repair messages |\n|---|---|---|---|---|---|\n")
    for p, r in last(dele, "strategy").items():
        f.write(f"| {p} | {r['recall']:.1%} | {r['local_ratio']:.1%} | {r['wasted']:.1f} | {r['edge_cut']:.1%} | {r['repair_msgs']} |\n")
print(open(f"{out}/summary.md").read())
