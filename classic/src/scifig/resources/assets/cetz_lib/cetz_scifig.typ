// ============================================================================
// SciFig v3.0 — CeTZ 0.5.3 Coordinate Canvas Helpers
// Wraps @preview/cetz:0.5.3 with SciFig v3 color tokens, 1.2pt strokes,
// orthogonal connectors, module blocks, operator rings, and SE(3) frames.
// ============================================================================

#import "@preview/cetz:0.5.3"
#import "scifig_diagrams.typ": scifig-palette, scifig-stroke, scifig-theme

#let cetz-module(
  pos,
  size: (2.8, 1.1),
  title: [],
  subtitle: none,
  fill-color: scifig-palette.blue-light,
  accent: scifig-palette.blue,
  radius: 0.14,
  name: none,
) = {
  let (x, y) = pos
  let (w, h) = size
  cetz.draw.rect(
    (x - w / 2, y - h / 2),
    (x + w / 2, y + h / 2),
    fill: fill-color,
    stroke: scifig-stroke + accent,
    radius: radius,
    name: name,
  )
  if subtitle != none {
    cetz.draw.content((x, y + 0.18), text(weight: "bold", size: 8.5pt, fill: scifig-palette.ink)[#title])
    cetz.draw.content((x, y - 0.22), text(size: 7.4pt, fill: scifig-palette.slate)[#subtitle])
  } else {
    cetz.draw.content((x, y), text(weight: "bold", size: 8.5pt, fill: scifig-palette.ink)[#title])
  }
}

#let cetz-op(
  pos,
  symbol: $+$,
  radius: 0.32,
  fill-color: scifig-palette.blue-light,
  accent: scifig-palette.blue,
  name: none,
) = {
  cetz.draw.circle(pos, radius: radius, fill: fill-color, stroke: scifig-stroke + accent, name: name)
  cetz.draw.content(pos, text(weight: "bold", size: 9.5pt, fill: accent)[#symbol])
}

#let cetz-arrow(
  from,
  to,
  color: scifig-palette.blue,
  dashed: false,
  label: none,
) = {
  let st = if dashed {
    (paint: color, thickness: 1.15pt, dash: "dashed")
  } else {
    (paint: color, thickness: 1.15pt)
  }
  cetz.draw.line(from, to, stroke: st, mark: (end: "stealth", fill: color, scale: 0.75))
  if label != none {
    let mid = ((from.at(0) + to.at(0)) / 2, (from.at(1) + to.at(1)) / 2 + 0.24)
    cetz.draw.content(mid, text(size: 7.4pt, fill: color)[#label])
  }
}

#let cetz-se3-frame(origin, scale-len: 1.0, label: $upright("SE")(3)$) = {
  let (ox, oy) = origin
  cetz.draw.line(origin, (ox + scale-len * 0.95, oy + scale-len * 0.22), stroke: 1.2pt + scifig-palette.teal, mark: (end: "stealth", fill: scifig-palette.teal, scale: 0.65))
  cetz.draw.line(origin, (ox - scale-len * 0.65, oy - scale-len * 0.48), stroke: 1.2pt + scifig-palette.orange, mark: (end: "stealth", fill: scifig-palette.orange, scale: 0.65))
  cetz.draw.line(origin, (ox, oy + scale-len * 1.05), stroke: 1.2pt + scifig-palette.blue, mark: (end: "stealth", fill: scifig-palette.blue, scale: 0.65))
  cetz.draw.circle(origin, radius: 0.07, fill: scifig-palette.white, stroke: 1.1pt + scifig-palette.ink)
  cetz.draw.content((ox - scale-len * 0.8, oy - scale-len * 0.56), text(size: 7.8pt, fill: scifig-palette.orange)[$x$])
  cetz.draw.content((ox + scale-len * 1.12, oy + scale-len * 0.24), text(size: 7.8pt, fill: scifig-palette.teal)[$y$])
  cetz.draw.content((ox, oy + scale-len * 1.24), text(size: 7.8pt, fill: scifig-palette.blue)[$z$])
  if label != none {
    cetz.draw.content((ox + scale-len * 0.72, oy + scale-len * 0.88), text(size: 7.2pt, weight: "bold", fill: scifig-palette.slate)[#label])
  }
}
