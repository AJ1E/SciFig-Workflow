// ============================================================================
// Verified Compilable Demo 2 (@preview/cetz:0.5.3 + cetz_scifig.typ)
// Coordinate-routed neural-control & SE(3) pose estimation schematic.
// ============================================================================

#import "@preview/cetz:0.5.3": canvas, draw
#import "cetz_scifig.typ": scifig-palette, scifig-theme, cetz-module, cetz-op, cetz-arrow, cetz-se3-frame

#set page(width: auto, height: auto, margin: 8pt, fill: white)
#show: scifig-theme.with(font-size: 8.5pt)

#canvas(length: 1cm, {
  cetz-se3-frame((-0.85, -0.08), scale-len: 0.82, label: $upright("SE")(3)$)

  cetz-module(
    (2.6, 0.2),
    size: (3.0, 1.18),
    title: [姿态先验传播],
    subtitle: $bold(T)_(k|k-1) = bold(T)_(k-1) exp(hat(bold(xi))_k)$,
    fill-color: scifig-palette.blue-light,
    accent: scifig-palette.blue,
  )

  cetz-op((5.1, 0.2), symbol: $+$, fill-color: scifig-palette.teal-light, accent: scifig-palette.teal)

  cetz-module(
    (7.6, 0.2),
    size: (3.0, 1.18),
    title: [李代数后验更新],
    subtitle: $delta bold(xi)_k = bold(K)_k bold(r)_k$,
    fill-color: scifig-palette.orange-light,
    accent: scifig-palette.orange,
  )

  cetz-module(
    (5.1, 1.9),
    size: (2.7, 0.92),
    title: [激光/视觉残差],
    subtitle: $bold(z)_k tilde cal(N)(0, bold(R)_k)$,
    fill-color: scifig-palette.teal-light,
    accent: scifig-palette.teal,
  )

  cetz-arrow((0.35, 0.2), (1.1, 0.2), color: scifig-palette.blue)
  cetz-arrow((4.1, 0.2), (4.78, 0.2), color: scifig-palette.blue)
  cetz-arrow((5.1, 1.44), (5.1, 0.52), color: scifig-palette.teal)
  cetz-arrow((5.42, 0.2), (6.1, 0.2), color: scifig-palette.orange, label: $bold(r)_k$)

  // Feedback path with z^-1
  draw.line(
    (7.6, -0.39),
    (7.6, -1.08),
    (2.6, -1.08),
    (2.6, -0.39),
    stroke: (paint: scifig-palette.slate, thickness: 1.1pt, dash: "dashed"),
    mark: (end: "stealth", fill: scifig-palette.slate, scale: 0.7),
  )
  draw.rect((4.5, -1.35), (5.7, -0.81), fill: scifig-palette.slate-bg, stroke: 1.0pt + scifig-palette.slate, radius: 0.1)
  draw.content((5.1, -1.08), text(size: 7.6pt, weight: "bold", fill: scifig-palette.slate)[$z^(-1)$ 闭环])
})
