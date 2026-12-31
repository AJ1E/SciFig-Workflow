// ============================================================================
// Verified Compilable Demo 1 (100% Offline Pure-Typst Vector Primitives)
// Exercises all 6 required scifig_diagrams.typ helpers:
//   tensor-stack, matrix-grid, svd-block, op-circle, stage-lane, kf-loop
// ============================================================================

#import "scifig_diagrams.typ": (
  scifig-palette,
  scifig-theme,
  tensor-stack,
  matrix-grid,
  svd-block,
  op-circle,
  stage-lane,
  kf-loop,
  flow-arrow,
  module-node,
)

#set page(width: auto, height: auto, margin: 8pt, fill: white)

#show: scifig-theme.with(font-size: 8.5pt)

#stack(
  dir: ttb,
  spacing: 7pt,
  // Stage 1: Low-Rank Spatio-Temporal Feature Extraction (tensor-stack + svd-block + matrix-grid + op-circle + stage-lane)
  stage-lane(
    [阶段一：多通道时空张量低秩注意力编码 (Low-Rank Tensor & Attention Encoder)],
    badge: [$N times$ 堆叠层],
    accent: scifig-palette.blue,
    dashed: true,
    width: 152mm,
  )[
    #grid(
      columns: (auto, auto, auto, auto, auto, auto, auto),
      column-gutter: 6pt,
      align: center + horizon,
      tensor-stack(
        slices: 3,
        rows: 3,
        cols: 4,
        cell: 7pt,
        label: [输入张量 $cal(X) in RR^(C times H times W)$],
      ),
      flow-arrow(length: 18pt, label: [展开]),
      svd-block(
        m-rows: 4,
        rank: 2,
        n-cols: 4,
        cell: 6.8pt,
        label-u: $bold(U)_r$,
        label-s: $bold(Sigma)_r$,
        label-vt: $bold(V)_r^top$,
      ),
      flow-arrow(length: 18pt, label: $bold(Q) bold(K)^top$),
      matrix-grid(
        rows: 4,
        cols: 4,
        cell: 7.2pt,
        weights: (
          (0.85, 0.10, 0.05, 0.00),
          (0.20, 0.65, 0.15, 0.00),
          (0.10, 0.20, 0.55, 0.15),
          (0.05, 0.15, 0.25, 0.55),
        ),
        accent: scifig-palette.blue,
        label: [因果注意力 $bold(A)_t$],
      ),
      flow-arrow(length: 16pt, color: scifig-palette.slate, dashed: true, label: [残差]),
      op-circle(symbol: $+$, size: 17pt),
    )
  ],

  // Stage 2: Closed-loop State Estimation (kf-loop)
  stage-lane(
    [阶段二：自适应卡尔曼滤波状态估计闭环 (Predictor-Corrector State Space Loop)],
    badge: [在线推理分支],
    accent: scifig-palette.teal,
    width: 152mm,
  )[
    #kf-loop()
  ],
)
