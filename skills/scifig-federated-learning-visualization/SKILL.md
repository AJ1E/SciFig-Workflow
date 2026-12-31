---
name: scifig-federated-learning-visualization
description: "Compare federated methods by round, independent runs, client outcomes or communication budget. 比较联邦学习的轮次、种子间波动、客户端差异与通信开销。"
---

# Show federated training and client variation

## Workflow

1. Record method, run seed, round, client sampling rate, partition rule, evaluation cohort and test metric. Define whether the global metric pools examples or weights clients equally. Keep client identifiers local and use aggregate outputs where appropriate.
2. Validate one global result per method, seed and round. Align the evaluation grid. Compute the mean and sample SD across independent runs at each round and record the count. If only one run exists, display its trace. Report failed or missing runs.
3. For a client-level view, compare the same evaluation population at the same checkpoint. Sort per-client accuracies, average the lowest `ceil(0.1 * client_count)` values and report the median beside that lower-tail mean. Give the number of clients and aggregation rule.
4. For communication efficiency, sum actual transmitted bytes through each round. Specify whether both directions and retries are counted. Mark unmet targets explicitly. Return the summary table, chart, run-count series and evaluation protocol.

## Example

Save this synthetic UTF-8 table as `input.csv` in a fresh directory. Each row summarizes three runs as mean ± one sample SD in percentage points. For example, 65, 67 and 69 yield 67 ± 2.

```csv
method,round,mean_pct,low,high
A,1,67,65,69
A,3,72,70,74
A,5,77,75,79
A,7,79,77,81
A,9,83,81,85
B,1,61,58,64
B,3,66,64,68
B,5,72,70,74
B,7,84,82,86
B,9,88,86,90
```

```sh
scifig-workflow plot input.csv --x round --y mean_pct --group method --low low --high high --xlabel "Server round" --ylabel "Accuracy (%)" --out training
scifig-workflow check training/figure.pdf --width-mm 160
```

## Checks and limits

Verify A at round 1 spans 65–69 in `training/figure.png`. Only odd rounds were evaluated. The connecting segments cannot locate a precise crossover time. The CLI consumes the provided bounds. It cannot recover seed variation from an aggregate. The presence or absence of overlap between SD bars does not test a method difference. For matched seeds, analyze within-seed differences. Keep round, epoch and transmitted bytes distinct.
