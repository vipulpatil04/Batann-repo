# Simulator ablations

Synthetic 40K x 128, 10 clusters, 5 servers, Vamana R=32, L=60 (simulator defaults); final state after all
insert batches. Mean ± sd over 3 seeds. Defaults: cap 1.1, rebalance budget 0.2, insert fraction 0.2.

## 1. Component ablation (defaults)

| Policy | Cross-server edges % | Local-hop % | Imbalance | Moved |
|---|---|---|---|---|
| naive | 17.7 ± 1.2 | 86.5 ± 1.3 | 1.163 ± 0.046 | 0 |
| neighbor | 18.2 ± 0.8 | 85.8 ± 1.3 | 1.069 ± 0.003 | 0 |
| neighbor+rebalance | 12.9 ± 0.9 | 91.6 ± 1.0 | 1.097 ± 0.001 | 1509 |
| full-repartition | 7.4 ± 0.8 | 93.9 ± 0.9 | 1.000 ± 0.000 | 73025 |

## 2. Load cap (max size / average)

| Value | Policy | Cross-server edges % | Imbalance | Moved |
|---|---|---|---|---|
| 1.0 | neighbor | 19.1 ± 0.7 | 1.000 ± 0.000 | 0 |
| 1.05 | neighbor | 18.6 ± 0.7 | 1.031 ± 0.001 | 0 |
| 1.1 | neighbor | 18.2 ± 0.8 | 1.069 ± 0.003 | 0 |
| 1.2 | neighbor | 17.0 ± 0.7 | 1.169 ± 0.001 | 0 |
| 1.5 | neighbor | 14.0 ± 0.7 | 1.305 ± 0.008 | 0 |
| 10 | neighbor | 13.9 ± 0.7 | 1.309 ± 0.008 | 0 |
| 1.0 | neighbor+rebalance | 19.1 ± 0.7 | 1.000 ± 0.000 | 2 |
| 1.05 | neighbor+rebalance | 13.8 ± 0.8 | 1.044 ± 0.002 | 1509 |
| 1.1 | neighbor+rebalance | 12.9 ± 0.9 | 1.097 ± 0.001 | 1509 |
| 1.2 | neighbor+rebalance | 10.7 ± 1.0 | 1.185 ± 0.004 | 1509 |
| 1.5 | neighbor+rebalance | 10.2 ± 0.8 | 1.214 ± 0.007 | 1509 |
| 10 | neighbor+rebalance | 10.2 ± 0.8 | 1.215 ± 0.007 | 1509 |

## 3. Rebalance budget (moves per inserted node)

| Value | Policy | Cross-server edges % | Imbalance | Moved |
|---|---|---|---|---|
| 0.05 | neighbor+rebalance | 16.9 ± 0.7 | 1.095 ± 0.001 | 375 |
| 0.1 | neighbor+rebalance | 15.5 ± 0.8 | 1.099 ± 0.001 | 753 |
| 0.2 | neighbor+rebalance | 12.9 ± 0.9 | 1.097 ± 0.001 | 1509 |
| 0.5 | neighbor+rebalance | 7.4 ± 1.0 | 1.013 ± 0.001 | 3361 |
| 1.0 | neighbor+rebalance | 7.4 ± 1.0 | 1.014 ± 0.001 | 3409 |
| 2.0 | neighbor+rebalance | 7.4 ± 1.0 | 1.014 ± 0.001 | 3470 |

## 4. Insert fraction (share of data arriving after the initial partition)

| Inserted | naive | neighbor | neighbor+rebalance | full-repartition |
|---|---|---|---|---|
| 0.1 | 19.2 ± 0.4 | 19.0 ± 0.6 | 16.5 ± 0.7 | 7.4 ± 0.8 |
| 0.2 | 17.7 ± 1.2 | 18.2 ± 0.8 | 12.9 ± 0.9 | 7.4 ± 0.8 |
| 0.4 | 17.2 ± 1.6 | 16.8 ± 0.4 | 7.3 ± 0.9 | 7.4 ± 0.8 |
| 0.6 | 17.8 ± 2.3 | 14.1 ± 0.9 | 7.4 ± 1.0 | 7.4 ± 0.8 |

## 5. Partition-aware repair penalty λ (after deleting 20%)

| λ | Recall@10 % | Local-hop % | Cross-server edges % | Repair messages |
|---|---|---|---|---|
| 0.0 | 86.1 ± 0.7 | 93.4 ± 1.2 | 6.8 ± 0.8 | 16428 |
| 0.01 | 85.9 ± 0.8 | 93.7 ± 1.2 | 6.2 ± 0.7 | 15734 |
| 0.02 | 85.7 ± 0.9 | 94.4 ± 0.9 | 5.0 ± 0.6 | 14118 |
| 0.03 | 85.6 ± 0.8 | 95.5 ± 1.0 | 3.7 ± 0.5 | 12074 |
| 0.04 | 85.2 ± 0.7 | 96.3 ± 0.9 | 2.6 ± 0.4 | 10274 |
| 0.05 | 84.7 ± 1.0 | 97.3 ± 0.7 | 1.8 ± 0.3 | 8873 |
| 0.07 | 83.7 ± 1.3 | 98.5 ± 0.5 | 0.9 ± 0.1 | 7102 |
| 0.1 | 81.5 ± 2.2 | 99.4 ± 0.2 | 0.4 ± 0.1 | 5866 |
| 0.2 | 77.2 ± 3.3 | 99.9 ± 0.0 | 0.1 ± 0.0 | 4810 |
| 0.5 | 76.5 ± 3.4 | 100.0 ± 0.0 | 0.0 ± 0.0 | 4420 |
| 1.0 | 76.5 ± 3.4 | 100.0 ± 0.0 | 0.0 ± 0.0 | 4420 |

Largest λ with recall within 0.5 points of λ=0 (86.1%): **0.03**
