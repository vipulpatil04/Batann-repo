"""
BatANN dynamic-data simulator.

Simulates BatANN's distributed search (one global Vamana-style graph split
across servers, query state passed to the server that owns the best
candidate) and measures how inserts and deletes affect locality.

It does NOT measure real throughput or latency: hop counts and baton passes
depend only on the graph and the partition, not on the hardware.

Usage:
  python3 batann_sim.py                       # synthetic clustered data
  python3 batann_sim.py --data base.u8bin --n 100000   # real BIGANN subset
"""
import argparse, json, os, time
import numpy as np
import faiss
import pymetis

# ----------------------------------------------------------------- data
def load_bin(path, n):
    """Read the first n vectors of a big-ann-benchmarks .u8bin/.i8bin/.fbin file."""
    dtype = {".u8bin": np.uint8, ".i8bin": np.int8, ".fbin": np.float32}[os.path.splitext(path)[1]]
    with open(path, "rb") as f:
        total, dim = np.fromfile(f, dtype=np.int32, count=2)
        n = min(n, int(total))
        x = np.fromfile(f, dtype=dtype, count=n * int(dim)).reshape(n, int(dim))
    return x.astype(np.float32)

def synthetic(n, dim, n_clusters, rng, a_scale=0.45):
    """Clustered data: a mixture of Gaussians, like real embeddings."""
    centers = rng.normal(0, 1, (n_clusters, dim)).astype(np.float32) * a_scale
    labels = rng.integers(0, n_clusters, n)
    x = centers[labels] + rng.normal(0, 1, (n, dim)).astype(np.float32)
    return x, labels, centers

# ----------------------------------------------------------------- graph
def robust_prune(p, cand, X, alpha, R, part=None, lam=0.0):
    """Vamana's RobustPrune. With lam > 0 (partition-aware), candidates on a
    different server than p look (1+lam) times farther, so near-ties favour
    same-server neighbours."""
    cand = np.unique(cand[cand != p])
    if len(cand) == 0:
        return cand
    d = np.linalg.norm(X[cand] - X[p], axis=1)
    if lam > 0 and part is not None:
        d = d * np.where(part[cand] == part[p], 1.0, 1.0 + lam)
    order = np.argsort(d)
    cand, d = cand[order], d[order]
    alive = np.ones(len(cand), bool)
    keep = []
    for i in range(len(cand)):
        if not alive[i]:
            continue
        keep.append(cand[i])
        if len(keep) == R:
            break
        rest = np.nonzero(alive)[0]
        rest = rest[rest > i]
        if len(rest):
            dd = np.linalg.norm(X[cand[rest]] - X[cand[i]], axis=1)
            alive[rest[alpha * dd <= d[rest]]] = False
    return np.array(keep, dtype=np.int64)

def build_graph(X, R, K, alpha):
    """kNN candidates -> RobustPrune -> add reverse edges -> prune again."""
    index = faiss.IndexFlatL2(X.shape[1]); index.add(X)
    _, knn = index.search(X, K + 1)
    adj = [robust_prune(p, knn[p], X, alpha, R) for p in range(len(X))]
    rev = [[] for _ in range(len(X))]
    for p, nbrs in enumerate(adj):
        for q in nbrs:
            rev[q].append(p)
    for q in range(len(X)):
        if rev[q]:
            merged = np.concatenate([adj[q], np.array(rev[q], dtype=np.int64)])
            adj[q] = robust_prune(q, merged, X, alpha, R) if len(np.unique(merged)) > R else np.unique(merged)
    return adj

# ----------------------------------------------------------------- partition
def metis_partition(adj, nodes, n_parts):
    """Balanced min-edge-cut partition of the subgraph on `nodes` (like BatANN's
    graph partitioning). Returns labels for every node (-1 = not placed)."""
    nodes = np.asarray(nodes)
    pos = -np.ones(len(adj), dtype=np.int64); pos[nodes] = np.arange(len(nodes))
    nb = [set() for _ in range(len(nodes))]
    for i, p in enumerate(nodes):
        for q in adj[p]:
            j = pos[q]
            if j >= 0 and j != i:
                nb[i].add(j); nb[j].add(i)
    _, memb = pymetis.part_graph(n_parts, adjacency=[sorted(s) for s in nb])
    part = -np.ones(len(adj), dtype=np.int64); part[nodes] = memb
    return part

def edge_cut(adj, part, usable):
    cut = tot = 0
    for p in np.nonzero(usable)[0]:
        for q in adj[p]:
            if usable[q]:
                tot += 1; cut += part[p] != part[q]
    return cut / max(tot, 1)

def imbalance(part, usable, n_parts):
    sizes = np.bincount(part[usable], minlength=n_parts)
    return sizes.max() / sizes.mean()

# ----------------------------------------------------------------- search
def batann_search(q, X, adj, part, usable, tomb, head, L, W, k):
    """BatANN beam search (Algorithm 2). usable = node exists in the index;
    tomb = deleted but not yet repaired (traversed, never returned)."""
    hs = head[usable[head]]
    start = hs[np.argmin(np.linalg.norm(X[hs] - q, axis=1))]   # in-memory head index
    cur = part[start]
    dist = {start: float(np.linalg.norm(X[start] - q))}
    explored, visited = set(), {start}
    hops = passes = wasted = 0
    while True:
        beam = sorted(dist, key=dist.get)[:L]
        V = [v for v in beam if v not in explored][:W]
        if not V:
            break
        local = [v for v in V if part[v] == cur]
        if not local:                        # pass the baton to the owner of the best node
            cur = part[V[0]]; passes += 1
            local = [v for v in V if part[v] == cur]
        for v in local:
            explored.add(v); hops += 1; wasted += bool(tomb[v])
            nbrs = [u for u in adj[v] if usable[u] and u not in visited]
            if nbrs:
                visited.update(nbrs)
                dd = np.linalg.norm(X[nbrs] - q, axis=1)
                dist.update(zip(nbrs, dd.tolist()))
        if len(dist) > 4 * L:                 # keep the candidate pool small
            dist = {u: dist[u] for u in sorted(dist, key=dist.get)[:L]}
    res = [u for u in sorted(dist, key=dist.get) if not tomb[u]][:k]
    return res, hops, passes, wasted

def evaluate(Q, X, adj, part, usable, tomb, head, L, W, k=10):
    live = np.nonzero(usable & ~tomb)[0]
    idx = faiss.IndexFlatL2(X.shape[1]); idx.add(X[live])
    _, gt = idx.search(Q, k); gt = live[gt]
    rec = hops = passes = wasted = 0
    for qi, q in enumerate(Q):
        res, h, p, w = batann_search(q, X, adj, part, usable, tomb, head, L, W, k)
        rec += len(set(res) & set(gt[qi].tolist())) / k
        hops += h; passes += p; wasted += w
    n = len(Q)
    return dict(recall=rec / n, hops=hops / n, passes=passes / n,
                wasted=wasted / n, local_ratio=1 - passes / max(hops, 1))

# ----------------------------------------------------------------- insert policies
def centroids(X, part, usable, n_parts):
    return np.stack([X[usable & (part == s)].mean(0) for s in range(n_parts)])

def place_nearest_centroid(v, X, cents):
    return int(np.argmin(np.linalg.norm(cents - X[v], axis=1)))

def place_neighbor_aware(v, adj, radj, part, usable, sizes, cap):
    """Server holding most of v's graph neighbours (out + in), penalised by load
    (LDG-style). Returns -1 if v has no placed neighbours."""
    nb = [u for u in np.concatenate([adj[v], radj[v]]) if usable[u]]
    if not nb:
        return -1
    counts = np.bincount(part[nb], minlength=len(sizes)).astype(float)
    score = counts * np.maximum(0.0, 1 - sizes / cap)
    return int(np.argmax(score)) if score.max() > 0 else int(np.argmin(sizes))

def local_rebalance(adj, radj, part, usable, n_parts, budget, cap):
    """Move up to `budget` boundary nodes whose neighbours mostly live on another
    server, respecting the size cap. Returns the number of nodes moved."""
    sizes = np.bincount(part[usable], minlength=n_parts).astype(float)
    gains = []
    for p in np.nonzero(usable)[0]:
        nb = [u for u in np.concatenate([adj[p], radj[p]]) if usable[u]]
        if not nb:
            continue
        c = np.bincount(part[nb], minlength=n_parts)
        best = int(np.argmax(c))
        g = c[best] - c[part[p]]
        if g > 0:
            gains.append((g, p, best))
    gains.sort(reverse=True)
    moved = 0
    for g, p, best in gains:
        if moved >= budget:
            break
        if sizes[best] + 1 > cap:
            continue
        sizes[part[p]] -= 1; sizes[best] += 1; part[p] = best; moved += 1
    return moved

def matched_moves(old, new, mask, n_parts):
    """Nodes whose server changed, after relabelling `new` to best match `old`."""
    from scipy.optimize import linear_sum_assignment
    m = np.zeros((n_parts, n_parts))
    np.add.at(m, (old[mask], new[mask]), 1)
    r, c = linear_sum_assignment(-m)
    relabel = np.empty(n_parts, dtype=np.int64); relabel[c] = r
    return int((relabel[new[mask]] != old[mask]).sum()), relabel[new]

# ----------------------------------------------------------------- experiments
def insert_experiment(X, labels, Q, adj, a, rng):
    n = len(X)
    radj = [[] for _ in range(n)]
    for p in range(n):
        for q in adj[p]:
            radj[q].append(p)
    radj = [np.array(r, dtype=np.int64) for r in radj]
    # New data = a few whole clusters that are new topics + some random points.
    if labels is not None:
        new_clusters = rng.choice(labels.max() + 1, a.new_clusters, replace=False)
        shifted = np.isin(labels, new_clusters)
    else:
        shifted = np.zeros(n, bool)
    rand_extra = rng.random(n) < max(0.0, a.insert_frac - shifted.mean())
    is_new = shifted | rand_extra
    new_ids = rng.permutation(np.nonzero(is_new)[0])
    base = ~is_new
    head = rng.choice(n, max(50, n // 100), replace=False)
    print(f"[insert] base {base.sum()}, arriving later {len(new_ids)} "
          f"({len(new_ids)/n:.1%}; {shifted.sum()} from {a.new_clusters} new clusters)")
    part0 = metis_partition(adj, np.nonzero(base)[0], a.servers)
    tomb = np.zeros(n, bool)
    policies = ["naive", "neighbor", "neighbor+rebalance", "full-repartition"]
    parts = {p: part0.copy() for p in policies}
    moved_total = {p: 0 for p in policies}
    rows = []
    batches = np.array_split(new_ids, a.batches)
    usable = base.copy()
    m = evaluate(Q, X, adj, part0, usable, tomb, head, a.L, a.W)
    for p in policies:
        rows.append(dict(policy=p, inserted=0.0, **m, edge_cut=edge_cut(adj, part0, usable),
                         imbalance=imbalance(part0, usable, a.servers), moved=0))
    for bi, batch in enumerate(batches, 1):
        prev_usable = usable.copy()
        usable[batch] = True
        cap = a.cap * usable.sum() / a.servers
        for p in policies:
            part = parts[p]
            if p == "full-repartition":
                new = metis_partition(adj, np.nonzero(usable)[0], a.servers)
                mv, new = matched_moves(part, new, prev_usable, a.servers)
                parts[p] = part = new; moved_total[p] += mv
            else:
                placed = prev_usable.copy()
                sizes = np.bincount(part[placed], minlength=a.servers).astype(float)
                cents = centroids(X, part, placed, a.servers)
                for v in batch:
                    s = -1
                    if p != "naive":
                        s = place_neighbor_aware(v, adj, radj, part, placed, sizes, cap)
                    if s < 0:
                        s = place_nearest_centroid(v, X, cents)
                    part[v] = s; placed[v] = True; sizes[s] += 1
                if p == "neighbor+rebalance":
                    moved_total[p] += local_rebalance(adj, radj, part, usable, a.servers,
                                                      int(a.rebalance_budget * len(batch)), cap)
            m = evaluate(Q, X, adj, part, usable, tomb, head, a.L, a.W)
            rows.append(dict(policy=p, inserted=float(sum(len(b) for b in batches[:bi]) / n),
                             **m, edge_cut=edge_cut(adj, part, usable),
                             imbalance=imbalance(part, usable, a.servers), moved=moved_total[p]))
            r = rows[-1]
            print(f"  batch {bi:2d} {p:20s} local {r['local_ratio']:.3f} cut {r['edge_cut']:.3f} "
                  f"recall {r['recall']:.3f} imb {r['imbalance']:.2f} moved {r['moved']}", flush=True)
    return rows

def delete_experiment(X, Q, adj0, a, rng):
    n = len(X)
    part = metis_partition(adj0, np.arange(n), a.servers)
    head = rng.choice(n, max(50, n // 100), replace=False)
    order = rng.permutation(n)
    to_delete = order[: int(a.delete_frac * n)]
    batches = np.array_split(to_delete, a.batches)
    rng = np.random.default_rng(a.seed + 1)      # same deletions whatever else runs
    head = rng.choice(n, max(50, n // 100), replace=False)
    to_delete = rng.permutation(n)[: int(a.delete_frac * n)]
    batches = np.array_split(to_delete, a.batches)
    if a.lams:
        strategies = {f"partition-aware λ={l}": float(l) for l in a.lams.split(",")}
    else:
        strategies = {"tombstone-only": None, "standard-repair": 0.0,
                      f"partition-aware λ={a.lam}": a.lam}
    rows = []
    for name, lam in strategies.items():
        adj = [x.copy() for x in adj0]
        usable = np.ones(n, bool); tomb = np.zeros(n, bool)
        repair_msgs = 0
        m = evaluate(Q, X, adj, part, usable, tomb, head, a.L, a.W)
        rows.append(dict(strategy=name, deleted=0.0, **m,
                         edge_cut=edge_cut(adj, part, usable), repair_msgs=0))
        for bi, batch in enumerate(batches, 1):
            tomb[batch] = True
            if lam is not None:
                dead = tomb.copy()
                for p in np.nonzero(usable & ~dead)[0]:
                    bad = adj[p][dead[adj[p]]]
                    if len(bad) == 0:
                        continue
                    # neighbour lists of deleted nodes on other servers must be fetched
                    repair_msgs += len(set(part[bad].tolist()) - {part[p]})
                    cand = [adj[p][~dead[adj[p]]]] + [adj[v][~dead[adj[v]]] for v in bad]
                    adj[p] = robust_prune(p, np.concatenate(cand), X, a.alpha, a.R, part, lam)
                usable &= ~dead; tomb[:] = False       # purge after repair
            m = evaluate(Q, X, adj, part, usable, tomb, head, a.L, a.W)
            rows.append(dict(strategy=name, deleted=float(sum(len(b) for b in batches[:bi]) / n),
                             **m, edge_cut=edge_cut(adj, part, usable & ~tomb),
                             repair_msgs=repair_msgs))
            r = rows[-1]
            print(f"  batch {bi} {name:24s} recall {r['recall']:.3f} local {r['local_ratio']:.3f} "
                  f"hops {r['hops']:.1f} wasted {r['wasted']:.1f} cut {r['edge_cut']:.3f} "
                  f"msgs {repair_msgs}", flush=True)
    return rows

# ----------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", help="big-ann-benchmarks .u8bin/.i8bin/.fbin file (default: synthetic)")
    ap.add_argument("--n", type=int, default=40000)
    ap.add_argument("--dim", type=int, default=128)
    ap.add_argument("--clusters", type=int, default=10)
    ap.add_argument("--scale", type=float, default=0.45, help="cluster separation (lower = more overlap)")
    ap.add_argument("--queries", type=int, default=300)
    ap.add_argument("--servers", type=int, default=5)
    ap.add_argument("--R", type=int, default=32)
    ap.add_argument("--K", type=int, default=64)
    ap.add_argument("--alpha", type=float, default=1.2)
    ap.add_argument("--L", type=int, default=60)
    ap.add_argument("--W", type=int, default=1)
    ap.add_argument("--batches", type=int, default=5)
    ap.add_argument("--insert_frac", type=float, default=0.2)
    ap.add_argument("--new_clusters", type=int, default=1)
    ap.add_argument("--delete_frac", type=float, default=0.2)
    ap.add_argument("--cap", type=float, default=1.1, help="max partition size / average")
    ap.add_argument("--rebalance_budget", type=float, default=0.2, help="moves per inserted node")
    ap.add_argument("--lam", type=float, default=0.1, help="partition-aware repair penalty")
    ap.add_argument("--lams", default="", help="comma list: run only partition-aware repair at these λ")
    ap.add_argument("--skip_inserts", action="store_true")
    ap.add_argument("--out", default="results")
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    rng = np.random.default_rng(a.seed)
    os.makedirs(a.out, exist_ok=True)

    if a.data:
        X = load_bin(a.data, a.n); labels = None
        Q = X[rng.choice(len(X), a.queries, replace=False)] + rng.normal(0, 1, (a.queries, X.shape[1])).astype(np.float32)
    else:
        X, labels, centers = synthetic(a.n, a.dim, a.clusters, rng, a.scale)
        ql = rng.integers(0, a.clusters, a.queries)
        Q = centers[ql] + rng.normal(0, 1, (a.queries, a.dim)).astype(np.float32)
    t = time.time()
    adj = build_graph(X, a.R, a.K, a.alpha)
    print(f"graph built: {len(X)} nodes, avg degree {np.mean([len(x) for x in adj]):.1f}, {time.time()-t:.0f}s")

    if not a.skip_inserts:
        ins = insert_experiment(X, labels, Q, adj, a, rng)
        json.dump(ins, open(f"{a.out}/inserts.json", "w"), indent=1)
    dele = delete_experiment(X, Q, adj, a, rng)
    json.dump(dele, open(f"{a.out}/deletes.json", "w"), indent=1)
    json.dump(vars(a), open(f"{a.out}/config.json", "w"), indent=1)
    print("saved to", a.out)

if __name__ == "__main__":
    main()
