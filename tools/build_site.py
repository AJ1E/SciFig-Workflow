"""Build a self-contained bilingual static HTML gallery prototype locally.

Writes to an output folder (default: ``out/site``, gitignored) without requiring
any external web framework or server. Ready for optional GitHub Pages deployment.
"""
from __future__ import annotations

import argparse
from html import escape
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]
GALLERY = ROOT / "gallery"


def build_site(out_dir: Path) -> Path:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    img_dir = out_dir / "assets"
    img_dir.mkdir(parents=True, exist_ok=True)

    cards = []
    for case_dir in sorted(p for p in GALLERY.iterdir() if p.is_dir() and (p / "manifest.json").is_file()):
        meta = json.loads((case_dir / "manifest.json").read_text(encoding="utf-8"))
        case = case_dir.name
        thumb = case_dir / "thumb.png"
        if thumb.is_file():
            shutil.copy2(thumb, img_dir / f"{case}.png")
        cards.append({
            "case": case,
            "rows": meta.get("rows", 0),
            "statistic": meta.get("statistic", ""),
            "command": meta.get("command", ""),
            "has_baseline": (case_dir / "baseline.png").is_file(),
        })
        if (case_dir / "baseline.png").is_file():
            shutil.copy2(case_dir / "baseline.png", img_dir / f"{case}_baseline.png")

    card_html = []
    for c in cards:
        badge = '<span class="badge">Before/After</span>' if c["has_baseline"] else ""
        card_html.append(
            f'<article class="card" data-case="{escape(c["case"])}">'
            f'<img src="assets/{escape(c["case"])}.png" alt="{escape(c["case"])}" loading="lazy">'
            f'<div class="meta"><h3>{escape(c["case"])} {badge}</h3>'
            f'<p>{escape(c["statistic"])}</p>'
            f'<code>{escape(c["command"])}</code></div></article>'
        )

    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>SciFig Workflow — Bilingual Scientific Figure Gallery</title>
<style>
:root {{ --bg:#f8fafc; --fg:#0f172a; --card:#ffffff; --muted:#475569; --border:#cbd5e1; --accent:#155b91; }}
@media (prefers-color-scheme: dark) {{
  :root {{ --bg:#0b1220; --fg:#e2e8f0; --card:#131c2e; --muted:#94a3b8; --border:#25324a; --accent:#60a5fa; }}
}}
body {{ margin:0; font-family:system-ui,-apple-system,"Segoe UI",sans-serif; background:var(--bg); color:var(--fg); }}
header {{ max-width:1180px; margin:0 auto; padding:2rem 1.2rem 1rem; }}
h1 {{ margin:0 0 .4rem; font-size:1.9rem; }}
p.lead {{ color:var(--muted); margin:0 0 1rem; max-width:74ch; }}
.controls {{ display:flex; gap:.75rem; flex-wrap:wrap; margin-top:.8rem; }}
input[type=search] {{ padding:.55rem .8rem; border:1px solid var(--border); border-radius:8px; background:var(--card); color:var(--fg); min-width:260px; }}
main {{ max-width:1180px; margin:0 auto; padding:1rem 1.2rem 3rem; display:grid; grid-template-columns:repeat(auto-fill,minmax(300px,1fr)); gap:1.1rem; }}
.card {{ background:var(--card); border:1px solid var(--border); border-radius:12px; overflow:hidden; display:flex; flex-direction:column; }}
.card img {{ width:100%; height:200px; object-fit:contain; background:#fff; border-bottom:1px solid var(--border); }}
.meta {{ padding:.9rem 1rem 1rem; display:flex; flex-direction:column; gap:.45rem; }}
.meta h3 {{ margin:0; font-size:1.05rem; display:flex; align-items:center; justify-content:space-between; }}
.badge {{ font-size:.72rem; padding:.15rem .45rem; border-radius:999px; background:var(--accent); color:#fff; }}
.meta p {{ margin:0; font-size:.86rem; color:var(--muted); line-height:1.45; }}
code {{ font-size:.76rem; background:rgba(100,116,139,.14); padding:.35rem .5rem; border-radius:6px; overflow-x:auto; display:block; }}
</style>
</head>
<body>
<header>
  <h1>SciFig Workflow · 科研绘图案例图库</h1>
  <p class="lead">21 deterministic, SHA-256 verified scientific figures from CSV tables, plus 13 generic CSV plot kinds, smart chart recommendations, 120-pair figure audit, and 48 optional Classic templates. / 21 个可复现合成图库案例 + 13 种通用 CSV 绘图 + 智能选图 + 120 组自动审图 + 48 套 Classic 模板。</p>
  <div class="controls">
    <input id="q" type="search" placeholder="Filter cases / 按案例或统计关键词筛选..." oninput="filterCards()">
  </div>
</header>
<main id="grid">
{"".join(card_html)}
</main>
<script>
function filterCards() {{
  const q = document.getElementById("q").value.trim().toLowerCase();
  for (const el of document.querySelectorAll(".card")) {{
    el.style.display = el.textContent.toLowerCase().includes(q) ? "" : "none";
  }}
}}
</script>
</body>
</html>
"""
    index = out_dir / "index.html"
    index.write_text(html, encoding="utf-8", newline="\n")
    return index


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "out" / "site")
    args = parser.parse_args()
    out = build_site(args.out)
    print(f"Built bilingual gallery site prototype at {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
