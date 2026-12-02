| Insert policy | Local-hop ratio | Cross-server edges | Imbalance (max/avg) | Nodes moved |
|---|---|---|---|---|
| naive | 79.1% | 22.2% | 1.03 | 0 |
| neighbor | 80.4% | 21.1% | 1.06 | 0 |
| neighbor+rebalance | 86.2% | 16.4% | 1.10 | 750 |
| full-repartition | 88.2% | 10.4% | 1.00 | 33552 |

| Delete strategy | Recall@10 | Local-hop ratio | Wasted hops/query | Cross-server edges | Repair messages |
|---|---|---|---|---|---|
| tombstone-only | 88.3% | 88.2% | 11.5 | 10.7% | 0 |
| standard-repair | 88.9% | 87.1% | 0.0 | 10.0% | 10686 |
| partition-aware λ=0.03 | 88.4% | 90.7% | 0.0 | 5.3% | 7875 |
| partition-aware λ=0.1 | 82.6% | 98.0% | 0.0 | 0.5% | 4057 |
