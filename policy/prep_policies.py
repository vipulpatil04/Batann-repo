"""Real-BatANN validation, step 1: build BatANN's graph, then compute one server placement per policy.

  python3 policy/prep_policies.py --out ~/exp/bigann1M --base ~/data/bigann/1M/base.1M.u8bin \
          --query ~/data/bigann/1M/query.public.10K.u8bin --size 1M --servers 4
  python3 policy/prep_policies.py --out ~/exp/synth100K --synthetic 100000 --size 100K --servers 4

Insert scenario (same as the simulator): one whole cluster plus random points (~20% total) arrive
later in 5 batches. The graph is built on all data, so only placement differs between policies.
Writes <out>/<policy>/pipeann_<size>_partition{i}_ids_uint32.bin + _partition_assignment.bin.
"""
import argparse, os, struct, subprocess, sys, json
import numpy as np, faiss
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from batann_sim import (synthetic, metis_partition, edge_cut, imbalance, centroids,
                        place_nearest_centroid, place_neighbor_aware, local_rebalance, matched_moves)

ap = argparse.ArgumentParser()
ap.add_argument("--out", required=True); ap.add_argument("--size", required=True)
ap.add_argument("--base"); ap.add_argument("--query"); ap.add_argument("--synthetic", type=int)
ap.add_argument("--servers", type=int, default=4); ap.add_argument("--clusters", type=int, default=10)
ap.add_argument("--new_frac", type=float, default=0.2); ap.add_argument("--seed", type=int, default=0)
ap.add_argument("--policies", default="random,naive,neighbor+rebalance,full-repartition",
                help="comma list; neighbor+rebalance@B sets rebalance budget B (moves per inserted node, default 0.2)")
ap.add_argument("--cap", type=float, default=1.1, help="load cap: max partition size / average")
a = ap.parse_args()
D = os.path.expanduser(a.out); os.makedirs(D, exist_ok=True)
W = os.path.expanduser("~/workspace/rdma_anns"); P = a.servers
rng = np.random.default_rng(a.seed)

def rbin(path, dtype):
    n, d = np.fromfile(path, dtype=np.uint32, count=2)
    return np.fromfile(path, dtype=dtype, offset=8, count=int(n) * int(d)).reshape(int(n), int(d))
def wbin(path, arr):
    arr = np.ascontiguousarray(arr)
    with open(path, "wb") as f:
        f.write(struct.pack("<II", arr.shape[0], arr.shape[1] if arr.ndim > 1 else 1)); arr.tofile(f)

# ---------------- data
if a.synthetic:
    Xf, labels, centers = synthetic(a.synthetic, 128, a.clusters, rng, 0.45)
    ql = rng.integers(0, a.clusters, 1000)
    Qf = (centers[ql] + rng.normal(0, 1, (1000, 128))).astype(np.float32)
    lo, hi = np.percentile(Xf, 0.1), np.percentile(Xf, 99.9)
    q8 = lambda x: np.clip((x - lo) / (hi - lo) * 255, 0, 255).round().astype(np.uint8)
    X, Q = q8(Xf), q8(Qf)
else:
    X, Q = rbin(os.path.expanduser(a.base), np.uint8), rbin(os.path.expanduser(a.query), np.uint8)
    Xf = X.astype(np.float32)
    km = faiss.Kmeans(X.shape[1], a.clusters, niter=20, seed=a.seed, verbose=False)
    km.train(Xf[rng.choice(len(Xf), min(len(Xf), 200000), replace=False)])
    labels = km.index.search(Xf, 1)[1].ravel()          # real data: k-means regions stand in for clusters
N = len(X); print(f"data: {N} x {X.shape[1]} uint8, {len(Q)} queries", flush=True)
BASE = f"{D}/base.u8bin"
if not os.path.exists(BASE): wbin(BASE, X)
wbin(f"{D}/query.u8bin", Q)
if not os.path.exists(f"{D}/gt"):
    idx = faiss.IndexFlatL2(X.shape[1]); idx.add(X.astype(np.float32))
    Dd, I = idx.search(Q.astype(np.float32), 100)
    with open(f"{D}/gt", "wb") as f:
        f.write(struct.pack("<II", len(Q), 100)); I.astype(np.uint32).tofile(f); Dd.astype(np.float32).tofile(f)
    print("ground truth done", flush=True)

# ---------------- graph with BatANN's toolchain (ParlayANN Vamana, paper settings)
G = f"{D}/vamana_64_128_1.2"
if not os.path.exists(G):
    subprocess.run([f"{W}/extern/ParlayANN/algorithms/vamana/neighbors", "-R", "64", "-L", "128", "-alpha", "1.2",
                    "-two_pass", "0", "-graph_outfile", G, "-data_type", "uint8", "-dist_func", "Euclidian",
                    "-base_path", BASE], check=True)
raw = np.fromfile(G, dtype=np.uint32)
n, maxdeg = int(raw[0]), int(raw[1]); deg = raw[2:2 + n].astype(np.int64); edges = raw[2 + n:]
assert n == N and len(edges) == deg.sum()
off = np.concatenate([[0], np.cumsum(deg)]).astype(np.int64)
adj = [edges[off[i]:off[i + 1]].astype(np.int64) for i in range(n)]
src = np.repeat(np.arange(n), deg); order = np.argsort(edges, kind="stable")
rdeg = np.bincount(edges, minlength=n); roff = np.concatenate([[0], np.cumsum(rdeg)]).astype(np.int64)
rs = src[order]; radj = [rs[roff[i]:roff[i + 1]] for i in range(n)]
print(f"graph: {n} nodes, avg degree {deg.mean():.1f}", flush=True)

# ---------------- policies
newc = rng.choice(a.clusters, 1, replace=False)
in_newc = np.isin(labels, newc)
is_new = in_newc | (rng.random(N) < max(0.0, a.new_frac - in_newc.mean()))
new_ids = rng.permutation(np.nonzero(is_new)[0]); base = ~is_new
print(f"arriving later: {is_new.sum()} ({is_new.mean():.1%})", flush=True)
part0 = metis_partition(adj, np.nonzero(base)[0], P)
batches = np.array_split(new_ids, 5)
allm = np.ones(N, bool)
SUMF = f"{D}/partition_summary.json"
summary = json.load(open(SUMF)) if os.path.exists(SUMF) else {}
POLS = a.policies.split(",")
def write_policy(pol, part, mv):
    out = f"{D}/{pol}/global_partitions_{P}"; os.makedirs(out, exist_ok=True)
    for s in range(P):
        wbin(f"{out}/pipeann_{a.size}_partition{s}_ids_uint32.bin", np.sort(np.nonzero(part == s)[0]).astype(np.uint32))
    wbin(f"{out}/pipeann_{a.size}_partition_assignment.bin", part.astype(np.uint8))
    summary[pol] = dict(edge_cut=float(edge_cut(adj, part, allm)), imbalance=float(imbalance(part, allm, P)), moved=mv)
    json.dump(summary, open(SUMF, "w"), indent=1)
    print(f"{pol:20s} cross-server edges {summary[pol]['edge_cut']:.3f}  imbalance {summary[pol]['imbalance']:.2f}  moved {mv}", flush=True)

if "random" in POLS: write_policy('random', rng.integers(0, P, N), None)
for pol in [p for p in POLS if p == "naive" or p.startswith("neighbor")]:
    budget = float(pol.split("@")[1]) if "@" in pol else 0.2
    part = part0.copy(); usable = base.copy(); mv = 0
    for b in batches:
        prev = usable.copy(); usable[b] = True
        cap = a.cap * usable.sum() / P
        sizes = np.bincount(part[prev], minlength=P).astype(float)
        cents = centroids(Xf, part, prev, P); placed = prev.copy()
        for v in b:
            s = place_neighbor_aware(v, adj, radj, part, placed, sizes, cap) if pol != "naive" else -1
            if s < 0: s = place_nearest_centroid(v, Xf, cents)
            part[v] = s; placed[v] = True; sizes[s] += 1
        if pol.startswith("neighbor+rebalance"):
            mv += local_rebalance(adj, radj, part, usable, P, int(budget * len(b)), cap)
    write_policy(pol, part, mv)
if "full-repartition" in POLS:
    part = part0.copy(); usable = base.copy(); mv = 0
    for b in batches:
        prev = usable.copy(); usable[b] = True
        new = metis_partition(adj, np.nonzero(usable)[0], P)
        m, part = matched_moves(part, new, prev, P); mv += m
    write_policy("full-repartition", part, mv)
