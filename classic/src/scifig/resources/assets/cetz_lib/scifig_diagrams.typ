// ============================================================================
// SciFig v3.0 — 100% Offline Pure-Typst Scientific Vector Diagram Library
// Zero external @preview network imports required. Compiles cleanly air-gapped
// on Typst >= 0.13 (verified on Typst 0.15.1) with full native math & CJK.
// ============================================================================

#let scifig-palette = (
  blue: rgb("#09699E"),
  blue-light: rgb("#EAF2F8"),
  blue-mid: rgb("#BBD8EC"),
  blue-dark: rgb("#064E77"),
  orange: rgb("#C85A17"),
  orange-light: rgb("#FDF2E9"),
  orange-mid: rgb("#F5CBA7"),
  teal: rgb("#1B8A6B"),
  teal-light: rgb("#E8F6F3"),
  teal-mid: rgb("#A9DFBF"),
  slate: rgb("#475569"),
  slate-mid: rgb("#94A3B8"),
  slate-grid: rgb("#CBD5E1"),
  slate-bg: rgb("#F8FAFC"),
  slate-fill: rgb("#F1F5F9"),
  ink: rgb("#1E293B"),
  white: rgb("#FFFFFF"),
)

#let scifig-stroke = 1.2pt

// Apply SciFig publication typography (Latin + Math + Chinese Microsoft YaHei)
#let scifig-theme(
  font-size: 8.5pt,
  fonts: ("Arial", "DejaVu Sans", "Microsoft YaHei"),
  body,
) = {
  set text(font: fonts, size: font-size, fill: scifig-palette.ink)
  body
}

// Crisp horizontal or vertical vector arrow with optional math/text annotation
#let flow-arrow(
  length: 22pt,
  color: scifig-palette.blue,
  dashed: false,
  label: none,
  sublabel: none,
  direction: "right",
) = {
  let dash-pat = if dashed { (3.5pt, 2pt) } else { none }
  let stroke-spec = stroke(paint: color, thickness: 1.15pt, cap: "round", dash: dash-pat)
  if direction == "right" or direction == "left" {
    let shaft = box(width: length - 4.5pt, height: 6pt)[
      #place(horizon, line(length: length - 4.5pt, stroke: stroke-spec))
    ]
    let head-pts = if direction == "right" {
      ((0pt, 0.5pt), (5.2pt, 3pt), (0pt, 5.5pt), (1.3pt, 3pt))
    } else {
      ((5.2pt, 0.5pt), (0pt, 3pt), (5.2pt, 5.5pt), (3.9pt, 3pt))
    }
    let head = box(width: 5.2pt, height: 6pt)[
      #place(horizon, polygon(fill: color, stroke: none, ..head-pts))
    ]
    let arrow-row = if direction == "right" {
      stack(dir: ltr, spacing: 0pt, shaft, head)
    } else {
      stack(dir: ltr, spacing: 0pt, head, shaft)
    }
    box(baseline: 50% - 3pt)[
      #align(center)[
        #if label != none [
          #text(size: 7.2pt, fill: color)[#label]
          #v(-3.5pt)
        ]
        #arrow-row
        #if sublabel != none [
          #v(-3.5pt)
          #text(size: 6.8pt, fill: scifig-palette.slate)[#sublabel]
        ]
      ]
    ]
  } else {
    let shaft = box(width: 6pt, height: length - 4.5pt)[
      #place(center, line(angle: 90deg, length: length - 4.5pt, stroke: stroke-spec))
    ]
    let head-pts = if direction == "down" {
      ((0.5pt, 0pt), (3pt, 5.2pt), (5.5pt, 0pt), (3pt, 1.3pt))
    } else {
      ((0.5pt, 5.2pt), (3pt, 0pt), (5.5pt, 5.2pt), (3pt, 3.9pt))
    }
    let head = box(width: 6pt, height: 5.2pt)[
      #place(center, polygon(fill: color, stroke: none, ..head-pts))
    ]
    if direction == "down" {
      stack(dir: ttb, spacing: 0pt, shaft, head)
    } else {
      stack(dir: ttb, spacing: 0pt, head, shaft)
    }
  }
}

// Compact module node with optional math formula subtitle
#let module-node(
  title,
  subtitle: none,
  fill: scifig-palette.blue-light,
  accent: scifig-palette.blue,
  radius: 3.5pt,
  inset: (x: 7pt, y: 5pt),
  double-border: false,
) = {
  let inner = box(
    fill: fill,
    stroke: scifig-stroke + accent,
    radius: radius,
    inset: inset,
  )[
    #align(center + horizon)[
      #text(weight: "bold", fill: scifig-palette.ink)[#title]
      #if subtitle != none [
        #linebreak()
        #text(size: 7.5pt, fill: scifig-palette.slate)[#subtitle]
      ]
    ]
  ]
  if double-border {
    box(
      fill: scifig-palette.white,
      stroke: scifig-stroke + accent,
      radius: radius + 1.8pt,
      inset: 1.8pt,
    )[#inner]
  } else {
    inner
  }
}

// 1. op-circle: Element-wise operator ring (⊕, ⊗, ∑)
#let op-circle(
  symbol: $+$,
  size: 16pt,
  fill: scifig-palette.blue-light,
  stroke-color: scifig-palette.blue,
) = {
  box(
    width: size,
    height: size,
    radius: size / 2,
    fill: fill,
    stroke: scifig-stroke + stroke-color,
  )[
    #align(center + horizon)[
      #text(size: size * 0.62, weight: "bold", fill: stroke-color)[#symbol]
    ]
  ]
}

// 2. matrix-grid: 2D Matrix grid with optional heatmap weights & square brackets
#let matrix-grid(
  rows: 4,
  cols: 4,
  cell: 8pt,
  highlight-row: none,
  highlight-col: none,
  diagonal-only: false,
  weights: none,
  accent: scifig-palette.blue,
  light-fill: scifig-palette.blue-light,
  mid-fill: scifig-palette.blue-mid,
  brackets: true,
  label: none,
) = {
  let cells = ()
  for r in range(rows) {
    for c in range(cols) {
      let cell-fill = if diagonal-only {
        if r == c { mid-fill } else { scifig-palette.white }
      } else if weights != none {
        let w = weights.at(r).at(c)
        accent.transparentize((1.0 - calc.clamp(w, 0.08, 0.95)) * 100%)
      } else if (highlight-row != none and r == highlight-row) and (highlight-col != none and c == highlight-col) {
        scifig-palette.orange-mid
      } else if (highlight-row != none and r == highlight-row) or (highlight-col != none and c == highlight-col) {
        mid-fill
      } else if calc.rem(r + c, 2) == 0 {
        light-fill
      } else {
        scifig-palette.white
      }
      cells.push(
        rect(
          width: cell,
          height: cell,
          fill: cell-fill,
          stroke: 0.75pt + accent,
        )
      )
    }
  }
  let g = box(
    stroke: 1.05pt + accent,
    grid(columns: (cell,) * cols, rows: (cell,) * rows, ..cells)
  )
  let total-h = rows * cell + 3pt
  let bracketed = if brackets {
    stack(
      dir: ltr,
      spacing: 1.8pt,
      box(width: 3pt, height: total-h, stroke: (left: 1.1pt + scifig-palette.slate, top: 1.1pt + scifig-palette.slate, bottom: 1.1pt + scifig-palette.slate)),
      align(horizon, g),
      box(width: 3pt, height: total-h, stroke: (right: 1.1pt + scifig-palette.slate, top: 1.1pt + scifig-palette.slate, bottom: 1.1pt + scifig-palette.slate)),
    )
  } else {
    g
  }
  align(center)[
    #bracketed
    #if label != none [
      #v(2.5pt)
      #text(size: 7.5pt, fill: scifig-palette.ink)[#label]
    ]
  ]
}

// 3. tensor-stack: Orthographic 3D tensor slice stack (zero fake perspective!)
#let tensor-stack(
  slices: 3,
  rows: 3,
  cols: 4,
  cell: 7.5pt,
  dx: 4pt,
  dy: 4pt,
  label: none,
) = {
  let w = cols * cell + (slices - 1) * dx
  let h = rows * cell + (slices - 1) * dy
  let slice-styles = (
    (scifig-palette.slate-fill, scifig-palette.slate),
    (scifig-palette.teal-light, scifig-palette.teal),
    (scifig-palette.blue-light, scifig-palette.blue),
    (scifig-palette.orange-light, scifig-palette.orange),
  )
  let canvas-box = box(width: w + 2pt, height: h + 2pt)[
    #for s in range(slices) {
      let rev = slices - 1 - s
      let ox = rev * dx
      let oy = s * dy
      let pair = slice-styles.at(calc.rem(s, slice-styles.len()))
      let fl = pair.at(0)
      let st = pair.at(1)
      let subcells = ()
      for _ in range(rows * cols) {
        subcells.push(rect(width: cell, height: cell, fill: fl, stroke: 0.55pt + st.transparentize(35%)))
      }
      place(
        top + left,
        dx: ox,
        dy: oy,
        box(
          stroke: 1.15pt + st,
          grid(columns: (cell,) * cols, rows: (cell,) * rows, ..subcells),
        ),
      )
    }
  ]
  align(center)[
    #canvas-box
    #if label != none [
      #v(2.5pt)
      #text(size: 7.5pt, fill: scifig-palette.ink)[#label]
    ]
  ]
}

// 4. svd-block: Geometric SVD low-rank decomposition U * Sigma * V^T
#let svd-block(
  m-rows: 4,
  rank: 2,
  n-cols: 4,
  cell: 7.2pt,
  label-u: $bold(U)_(m times r)$,
  label-s: $bold(Sigma)_(r times r)$,
  label-vt: $bold(V)^top_(r times n)$,
) = {
  box(
    fill: scifig-palette.slate-bg,
    stroke: 0.9pt + scifig-palette.slate-grid,
    radius: 4pt,
    inset: (x: 7pt, y: 6pt),
  )[
    #grid(
      columns: (auto, auto, auto, auto, auto),
      column-gutter: 4pt,
      align: horizon + center,
      matrix-grid(
        rows: m-rows,
        cols: rank,
        cell: cell,
        accent: scifig-palette.blue,
        light-fill: scifig-palette.blue-light,
        mid-fill: scifig-palette.blue-mid,
        brackets: false,
        label: label-u,
      ),
      text(size: 10pt, weight: "bold", fill: scifig-palette.slate)[$dot.c$],
      matrix-grid(
        rows: rank,
        cols: rank,
        cell: cell + 1pt,
        diagonal-only: true,
        accent: scifig-palette.orange,
        light-fill: scifig-palette.orange-light,
        mid-fill: scifig-palette.orange-mid,
        brackets: false,
        label: label-s,
      ),
      text(size: 10pt, weight: "bold", fill: scifig-palette.slate)[$dot.c$],
      matrix-grid(
        rows: rank,
        cols: n-cols,
        cell: cell,
        accent: scifig-palette.teal,
        light-fill: scifig-palette.teal-light,
        mid-fill: scifig-palette.teal-mid,
        brackets: false,
        label: label-vt,
      ),
    )
  ]
}

// 5. stage-lane: Clean architectural stage / repeat container (N×)
// Safe inside both fixed-width pages AND `#set page(width: auto, height: auto)`!
#let stage-lane(
  title,
  badge: none,
  accent: scifig-palette.blue,
  fill: scifig-palette.slate-bg,
  dashed: false,
  width: auto,
  body,
) = {
  let stroke-spec = stroke(
    paint: accent,
    thickness: 1.1pt,
    dash: if dashed { (4.5pt, 2.5pt) } else { none },
  )
  let badge-pill = if badge != none {
    box(
      fill: scifig-palette.white,
      stroke: 0.9pt + accent,
      radius: 8pt,
      inset: (x: 6pt, y: 2pt),
    )[#text(size: 7.2pt, weight: "bold", fill: accent)[#badge]]
  } else {
    none
  }
  let header = if width == auto {
    if badge-pill != none {
      grid(
        columns: (auto, auto),
        column-gutter: 12pt,
        align: (left + horizon, right + horizon),
        text(size: 8.6pt, weight: "bold", fill: accent)[#title],
        badge-pill,
      )
    } else {
      text(size: 8.6pt, weight: "bold", fill: accent)[#title]
    }
  } else {
    grid(
      columns: if badge-pill != none { (1fr, auto) } else { (1fr,) },
      align: (left + horizon, right + horizon),
      text(size: 8.6pt, weight: "bold", fill: accent)[#title],
      ..if badge-pill != none { (badge-pill,) } else { () },
    )
  }
  box(
    width: width,
    fill: fill,
    stroke: stroke-spec,
    radius: 5pt,
    inset: (x: 10pt, top: 7pt, bottom: 9pt),
  )[
    #align(left)[#header]
    #if width != auto [
      #v(4pt)
      #line(length: 100%, stroke: 0.6pt + scifig-palette.slate-grid)
    ]
    #v(6pt)
    #body
  ]
}

// 6. kf-loop: Predictor-Corrector Kalman Filter Closed-Loop Schematic
#let kf-loop(
  prior-title: [时间更新 (预测)],
  prior-math: $hat(bold(x))_(k|k-1), bold(P)_(k|k-1)$,
  gain-title: [卡尔曼增益],
  gain-math: $bold(K)_k = bold(P)^- bold(H)^top bold(S)_k^(-1)$,
  post-title: [量测更新 (后验)],
  post-math: $hat(bold(x))_(k|k), bold(P)_(k|k)$,
  obs-label: [传感器观测 $bold(z)_k$],
  delay-label: $z^(-1)$,
  loop-width: 290pt,
) = {
  box(
    fill: scifig-palette.white,
    stroke: 0.9pt + scifig-palette.slate-grid,
    radius: 5pt,
    inset: (x: 10pt, y: 8pt),
  )[
    #align(center)[
      #grid(
        columns: (auto, auto, auto, auto, auto, auto, auto),
        column-gutter: 4pt,
        row-gutter: 4pt,
        align: center + horizon,
        // Row 1: Observation input feeding down into innovation node (col 3)
        [], [],
        box(
          fill: scifig-palette.teal-light,
          stroke: scifig-stroke + scifig-palette.teal,
          radius: 10pt,
          inset: (x: 7pt, y: 3.5pt),
        )[#text(size: 7.6pt, weight: "bold", fill: scifig-palette.teal)[#obs-label]],
        [], [], [], [],
        // Row 2: Downward observation arrow
        [], [],
        flow-arrow(length: 14pt, direction: "down", color: scifig-palette.teal),
        [], [], [], [],
        // Row 3: Main forward Kalman pipeline
        module-node(
          prior-title,
          subtitle: prior-math,
          fill: scifig-palette.blue-light,
          accent: scifig-palette.blue,
          radius: 10pt,
        ),
        flow-arrow(length: 18pt, color: scifig-palette.blue, label: $bold(H)_k$),
        op-circle(symbol: $-$, size: 16pt, fill: scifig-palette.teal-light, stroke-color: scifig-palette.teal),
        flow-arrow(length: 18pt, color: scifig-palette.teal, label: $tilde(bold(y))_k$),
        module-node(
          gain-title,
          subtitle: gain-math,
          fill: scifig-palette.slate-bg,
          accent: scifig-palette.slate,
        ),
        flow-arrow(length: 16pt, color: scifig-palette.orange),
        module-node(
          post-title,
          subtitle: post-math,
          fill: scifig-palette.orange-light,
          accent: scifig-palette.orange,
          double-border: true,
        ),
      )
      #v(5pt)
      // Closed-loop unit-delay feedback bar z^-1 (explicit length so auto-width pages never collapse)
      #box(width: loop-width, height: 18pt)[
        #place(top + right, line(angle: 90deg, length: 9pt, stroke: 1.1pt + scifig-palette.orange))
        #place(horizon, line(length: loop-width, stroke: (paint: scifig-palette.orange, thickness: 1.1pt, dash: (3.5pt, 2pt))))
        #place(top + left, dx: -2.5pt, polygon(fill: scifig-palette.orange, (0pt, 5pt), (2.6pt, 0pt), (5.2pt, 5pt)))
        #place(top + left, dy: 4pt, line(angle: 90deg, length: 5pt, stroke: 1.1pt + scifig-palette.orange))
        #place(
          center + horizon,
          box(
            fill: scifig-palette.orange-light,
            stroke: 1.1pt + scifig-palette.orange,
            radius: 3pt,
            inset: (x: 7pt, y: 2.2pt),
          )[#text(size: 7.5pt, weight: "bold", fill: scifig-palette.orange)[延迟反馈 #delay-label ($k-1 arrow.r k$)]],
        )
      ]
    ]
  ]
}
