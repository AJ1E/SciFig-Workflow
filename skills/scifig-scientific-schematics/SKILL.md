---
name: scifig-scientific-schematics
description: "Build a process diagram from named stages, directed edges and reconciled branch counts. 从节点、方向和分支数量绘制并核对流程图。"
---

# Draw a traceable flow diagram

## Workflow

1. List each node with its stable ID, printed label, unit and optional count. List each edge with source, destination and meaning. Distinguish retained items, exclusions, feedback and repeated visits.
2. For mutually exclusive branches, reconcile input and output counts at each split. If units can re-enter or appear in several branches, document overlap and show the corresponding denominators.
3. Lay out the main path in one direction, with exclusions to the side. Anchor arrowheads to box boundaries and leave clearance for text. Label ambiguous branches explicitly. Keep the editable source and edge list.
4. Read every path against the source list. Inspect the final SVG or PDF for crossed connectors, invisible heads, clipped characters and labels assigned to the wrong edge.

## Example

Generate the fixed five-stage specimen diagram in an empty folder.

```sh
scifig-workflow gallery --case flow --seed 42 --out demo
scifig-workflow check demo/flow/figure.svg --width-mm 135
```

For these synthetic data, trace 240 collected to 225 assayed and 214 analyzed. Verify both splits using `demo/flow/data.csv`. The side branches account for 15 QC exclusions and 11 assay failures.

## Checks and limits

The `flow` case accepts exactly its five stage labels and nonnegative integer counts. To reuse it, preserve the `stage,count` header and supply the matching table via `--input` in a new output folder. For a different graph, draw the listed nodes and edges in custom code. A structural file check cannot establish direction, causation or count conservation for arbitrary diagrams.
