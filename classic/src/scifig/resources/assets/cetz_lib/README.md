# SciFig v3.0 Typst & CeTZ Scientific Schematic Library (`assets/cetz_lib/`)

Reusable vector diagram helpers for mathematical, neural-network, control/Kalman, and robotics schematics compiled via **Typst 0.15.1+**.

## Modules

- **`scifig_diagrams.typ`** *(100% Offline Pure-Typst Fallback)*:
  Zero external `@preview/*` dependencies — guaranteed to compile offline on air-gapped workstations.
  Provides:
  - `scifig-palette`, `scifig-stroke` (`1.2pt`), `scifig-theme` (`Arial`, `DejaVu Sans`, `Microsoft YaHei`)
  - `tensor-stack` — orthographic 3D tensor slice stack (`C × H × W`)
  - `matrix-grid` — 2D matrix / attention heatmap grid with square brackets
  - `svd-block` — geometric low-rank SVD decomposition (`U · Σ · V^T`)
  - `op-circle` — element-wise operator ring (`⊕`, `⊗`, `∑`, `−`)
  - `stage-lane` — architectural stage lane / `N×` dashed repeat block
  - `kf-loop` — closed-loop predictor-corrector Kalman Filter with `z⁻¹` delay feedback
  - `module-node`, `flow-arrow`

- **`cetz_scifig.typ`** *(Coordinate-Routed `@preview/cetz:0.5.3` Wrapper)*:
  Provides `cetz-module`, `cetz-op`, `cetz-arrow`, and `cetz-se3-frame` for 2D/3D coordinate-routed schematics.

- **Verified Compilable Demos**:
  - `demo_offline_schematic.typ` (pure-Typst offline pipeline)
  - `demo_cetz_schematic.typ` (`@preview/cetz:0.5.3` + `SE(3)` Lie-algebra Kalman schematic)
