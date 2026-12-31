"""Generate an offline template and style gallery."""

from __future__ import annotations

import csv
import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any

try:  # pragma: no cover - depends on sibling modules being present
    from .paths import (  # type: ignore
        CONFIG_DIR,
        EXAMPLES_DIR,
        GALLERY_DIR,
        PROJECT_ROOT,
        REGISTRY_DIR,
        TEMPLATES_DIR,
    )
except Exception:  # pragma: no cover
    PROJECT_ROOT = Path(__file__).resolve().parents[2]
    CONFIG_DIR = PROJECT_ROOT / "config"
    REGISTRY_DIR = PROJECT_ROOT / "registry"
    TEMPLATES_DIR = PROJECT_ROOT / "templates"
    GALLERY_DIR = PROJECT_ROOT / "gallery"
    EXAMPLES_DIR = PROJECT_ROOT / "examples"

PROJECT_ROOT = Path(PROJECT_ROOT)
CONFIG_DIR = Path(CONFIG_DIR)
REGISTRY_DIR = Path(REGISTRY_DIR)
TEMPLATES_DIR = Path(TEMPLATES_DIR)
GALLERY_DIR = Path(GALLERY_DIR)
EXAMPLES_DIR = Path(EXAMPLES_DIR)


# ---------------------------------------------------------------------------
# Loading helpers
# ---------------------------------------------------------------------------
def _load_yaml(path: Path) -> Any:
    try:
        import yaml

        with open(path, "r", encoding="utf-8") as fh:
            return yaml.safe_load(fh)
    except Exception:
        return None


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return ""


def _rel(target: Path, base_dir: Path) -> str:
    try:
        rel = os.path.relpath(str(target), str(base_dir))
    except Exception:
        rel = str(target)
    return rel.replace("\\", "/")


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return list(value)
    if isinstance(value, str):
        parts = [p.strip() for p in re.split(r"[,，;；]", value) if p.strip()]
        return parts if len(parts) > 1 else ([value.strip()] if value.strip() else [])
    return [value]


def _extract_cli_args(source: str) -> list[str]:
    flags = re.findall(r"add_argument\(\s*[\"'](--[A-Za-z0-9_-]+)[\"']", source or "")
    seen: list[str] = []
    for f in flags:
        if f not in seen:
            seen.append(f)
    return seen


def _data_schema(entry: dict[str, Any], out_dir: Path) -> dict[str, Any]:
    if isinstance(entry.get("data_schema"), (dict, list)):
        return {"file": entry.get("data"), "schema": entry["data_schema"]}
    rel_data = entry.get("data")
    schema: dict[str, Any] = {"file": rel_data or ""}
    if not rel_data:
        return schema
    data_path = PROJECT_ROOT / str(rel_data)
    if not data_path.is_file():
        schema["note"] = "示例数据文件尚未生成（待模板生成后重建图库）"
        return schema
    suffix = data_path.suffix.lower()
    schema["format"] = suffix.lstrip(".") or "unknown"
    if suffix == ".csv":
        try:
            with open(data_path, "r", encoding="utf-8-sig", newline="") as fh:
                reader = csv.reader(fh)
                header = next(reader, [])
                rows = 0
                for _ in reader:
                    rows += 1
            schema["columns"] = [str(c) for c in header]
            schema["rows"] = rows
        except Exception as exc:  # noqa: BLE001
            schema["error"] = str(exc)
    else:
        schema["bytes"] = data_path.stat().st_size
    return schema


def _load_templates(out_dir: Path) -> list[dict[str, Any]]:
    data = _load_yaml(REGISTRY_DIR / "templates.yaml")
    raw_entries: list[Any] = []
    if isinstance(data, dict):
        raw_entries = data.get("templates") or data.get("items") or []
    elif isinstance(data, list):
        raw_entries = data
    templates: list[dict[str, Any]] = []
    for idx, entry in enumerate(raw_entries):
        if not isinstance(entry, dict):
            continue
        tid = str(entry.get("id") or entry.get("name") or entry.get("template") or f"template_{idx + 1}")
        title = str(entry.get("title") or entry.get("title_zh") or entry.get("display_name") or tid)
        title_en = str(entry.get("title_en") or entry.get("title_english") or "")
        category = str(entry.get("category") or entry.get("group") or "uncategorized")
        domain_raw = entry.get("domain") or entry.get("domains") or entry.get("research_domain") or []
        domains = [str(d) for d in _as_list(domain_raw)] or ["general"]
        tags = [str(t) for t in _as_list(entry.get("tags") or entry.get("keywords"))]
        desc_zh = str(entry.get("description_zh") or entry.get("description") or entry.get("summary") or entry.get("desc") or "")
        desc_en = str(entry.get("description_en") or "")
        if not desc_zh and desc_en:
            desc_zh = desc_en

        script_rel = entry.get("script") or entry.get("file") or ""
        if not script_rel:
            dir_rel = entry.get("path") or ""
            if dir_rel:
                candidate = PROJECT_ROOT / str(dir_rel) / "template.py"
                if candidate.is_file():
                    script_rel = candidate.relative_to(PROJECT_ROOT).as_posix()
        script_path = (PROJECT_ROOT / str(script_rel)) if script_rel else None
        source = _read_text(script_path) if script_path and script_path.is_file() else ""

        preview_path = out_dir / "previews" / f"{tid}.png"
        preview_rel = _rel(preview_path, out_dir) if preview_path.is_file() else ""
        vector_rel = pdf_rel = ""
        data_rel = str(entry.get("data") or "")
        cli = f"scifig-classic plot {tid} --out figures/{tid} --formats png,svg,pdf --dpi 300"

        parameters = entry.get("parameters") or entry.get("params") or {}
        cli_flags = _extract_cli_args(source)
        if not parameters and cli_flags:
            parameters = {"script_flags": cli_flags}
        if not parameters:
            parameters = {"note": "模板脚本支持通过 scifig-classic plot 传入 --data / --out / --style / --formats / --dpi"}

        source_rel = ""  # source code is embedded directly
        data_schema = _data_schema(entry, out_dir)
        search_text = " ".join(
            [tid, title, title_en, category, " ".join(domains), " ".join(tags), desc_zh, desc_en, cli]
        ).lower()

        templates.append(
            {
                "id": tid,
                "title": title,
                "title_en": title_en,
                "category": category,
                "domain": domains[0],
                "domains": domains,
                "tags": tags,
                "description": desc_zh,
                "description_en": desc_en,
                "preview": preview_rel,
                "preview_exists": bool(preview_path is not None and preview_path.is_file()),
                "vector": vector_rel,
                "pdf": pdf_rel,
                "source_path": script_rel,
                "source_rel": source_rel,
                "source_exists": bool(script_path is not None and script_path.is_file()),
                "source": source,
                "data_path": data_rel,
                "data_schema": data_schema,
                "parameters": parameters,
                "cli": cli,
                "version": str(entry.get("version") or ""),
                "search_text": search_text,
            }
        )
    return templates


def _parse_mplstyle(path: Path) -> dict[str, str]:
    params: dict[str, str] = {}
    if not path.is_file():
        return params
    wanted = ("font.size", "axes.labelsize", "axes.linewidth", "lines.linewidth", "savefig.dpi", "pdf.fonttype", "svg.fonttype")
    for line in _read_text(path).splitlines():
        line = line.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        key, val = line.split(":", 1)
        key = key.strip()
        if key in wanted:
            params[key] = val.strip()
    return params


def _load_styles() -> list[dict[str, Any]]:
    data = _load_yaml(REGISTRY_DIR / "styles.yaml")
    styles_raw = data.get("styles") if isinstance(data, dict) else None
    colors_cfg = _load_yaml(CONFIG_DIR / "colors.yaml")
    categorical = ((colors_cfg or {}).get("palettes") or {}).get("categorical") or {}
    styles: list[dict[str, Any]] = []
    if isinstance(styles_raw, dict):
        items = list(styles_raw.items())
    elif isinstance(styles_raw, list):
        items = [(str(s.get("name") or i), s) for i, s in enumerate(styles_raw) if isinstance(s, dict)]
    else:
        items = []
    for name, entry in items:
        if not isinstance(entry, dict):
            continue
        palette = str(entry.get("palette") or "")
        pal_entry = categorical.get(palette)
        pal_colors = pal_entry.get("colors") if isinstance(pal_entry, dict) else pal_entry
        swatches = [str(c) for c in pal_colors] if isinstance(pal_colors, list) else []
        mplstyle_rel = str(entry.get("mplstyle") or "")
        mplstyle_path = PROJECT_ROOT / mplstyle_rel if mplstyle_rel else None
        styles.append(
            {
                "name": str(name),
                "display_name": str(entry.get("display_name") or name),
                "description": str(entry.get("description") or ""),
                "font_profile": str(entry.get("font_profile") or ""),
                "palette": palette,
                "swatches": swatches,
                "default_width_mm": entry.get("default_width_mm"),
                "single_col_mm": entry.get("single_col_mm"),
                "double_col_mm": entry.get("double_col_mm"),
                "compliance": str(entry.get("compliance") or ""),
                "mplstyle": mplstyle_rel,
                "mplstyle_exists": bool(mplstyle_path and mplstyle_path.is_file()),
                "params": _parse_mplstyle(mplstyle_path) if mplstyle_path else {},
            }
        )
    return styles


# ---------------------------------------------------------------------------
# HTML template (static shell; data injected as JSON)
# ---------------------------------------------------------------------------
_HTML_SHELL = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="generator" content="SciFig Classic offline gallery">
<title>SciFig Classic — 科研图库 / Research Visualization Gallery</title>
<style>
:root{
  --bg:#f6f8fb; --surface:#ffffff; --surface-2:#f1f5f9; --border:#e2e8f0; --border-strong:#cbd5e1;
  --text:#0f172a; --text-2:#334155; --muted:#64748b; --accent:#09699E; --accent-dark:#075a88;
  --accent-soft:#e0f2fe; --accent-2:#B84F0B; --accent-2-soft:#fff1e6; --ok:#0f766e; --ok-soft:#ccfbf1;
  --warn:#b45309; --warn-soft:#fef3c7; --radius:14px; --radius-sm:9px;
  --shadow:0 1px 2px rgba(15,23,42,.05),0 8px 24px rgba(15,23,42,.07);
  --shadow-lg:0 24px 64px rgba(15,23,42,.22);
  --sans:-apple-system,BlinkMacSystemFont,"Segoe UI","Microsoft YaHei","Noto Sans SC","PingFang SC",Roboto,Helvetica,Arial,sans-serif;
  --mono:ui-monospace,SFMono-Regular,Menlo,Consolas,"Liberation Mono","Courier New",monospace;
}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--text);font-family:var(--sans);font-size:15px;line-height:1.55;-webkit-font-smoothing:antialiased}
button,input{font-family:inherit}
a{color:var(--accent);text-decoration:none}
a:hover{text-decoration:underline}
code,pre{font-family:var(--mono)}
.hidden{display:none !important}

/* Header */
.site-header{position:sticky;top:0;z-index:40;background:rgba(255,255,255,.92);backdrop-filter:blur(10px);border-bottom:1px solid var(--border)}
.header-inner{max-width:1440px;margin:0 auto;padding:14px 24px;display:flex;align-items:center;gap:24px;flex-wrap:wrap}
.brand{display:flex;align-items:center;gap:12px;min-width:220px}
.logo{width:40px;height:40px;border-radius:11px;background:linear-gradient(135deg,var(--accent),#1B8A6B);color:#fff;display:flex;align-items:center;justify-content:center;font-size:20px;font-weight:700;flex:none}
.brand h1{font-size:18px;margin:0;letter-spacing:.2px}
.brand p{margin:0;font-size:12px;color:var(--muted)}
.tabs{display:flex;gap:6px;flex-wrap:wrap;margin-left:auto}
.tab{border:1px solid transparent;background:transparent;color:var(--text-2);padding:8px 14px;border-radius:999px;font-size:14px;font-weight:600;cursor:pointer;display:inline-flex;align-items:center;gap:7px;transition:.15s}
.tab:hover{background:var(--surface-2)}
.tab.active{background:var(--accent-soft);color:var(--accent-dark);border-color:#bae6fd}
.tab .count{font-size:11.5px;background:var(--surface-2);color:var(--muted);padding:1px 7px;border-radius:999px;font-weight:600}
.tab.active .count{background:#fff;color:var(--accent-dark)}

main{max-width:1440px;margin:0 auto;padding:24px 24px 64px}
.tab-panel{display:none}
.tab-panel.active{display:block;animation:fade .18s ease}
@keyframes fade{from{opacity:0;transform:translateY(3px)}to{opacity:1;transform:none}}

/* Toolbar */
.toolbar{background:var(--surface);border:1px solid var(--border);border-radius:var(--radius);padding:16px 18px;box-shadow:var(--shadow);margin-bottom:18px}
.search-wrap{position:relative}
.search-wrap input{width:100%;padding:12px 16px 12px 42px;border:1.5px solid var(--border);border-radius:11px;font-size:15px;color:var(--text);background:var(--bg);outline:none;transition:.15s}
.search-wrap input:focus{border-color:var(--accent);background:#fff;box-shadow:0 0 0 4px rgba(9,105,158,.12)}
.search-wrap::before{content:"⌕";position:absolute;left:15px;top:50%;transform:translateY(-52%);font-size:19px;color:var(--muted);pointer-events:none}
.filter-row{display:flex;align-items:flex-start;gap:10px;margin-top:13px;flex-wrap:wrap}
.filter-label{font-size:12px;font-weight:700;color:var(--muted);text-transform:uppercase;letter-spacing:.06em;padding-top:6px;min-width:66px}
.chips{display:flex;flex-wrap:wrap;gap:7px}
.chip{border:1px solid var(--border);background:var(--surface);color:var(--text-2);padding:5px 12px;border-radius:999px;font-size:13px;cursor:pointer;transition:.13s;display:inline-flex;align-items:center;gap:6px}
.chip:hover{border-color:var(--border-strong);background:var(--surface-2)}
.chip.active{background:var(--accent);color:#fff;border-color:var(--accent);font-weight:600}
.chip .n{font-size:11px;opacity:.75}
.result-info{display:flex;justify-content:space-between;align-items:center;gap:12px;margin:0 2px 14px;color:var(--muted);font-size:13.5px;flex-wrap:wrap}
.result-info strong{color:var(--text)}
.link-btn{background:none;border:none;color:var(--accent);cursor:pointer;font-size:13px;padding:0;font-weight:600}

/* Grid & cards */
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(285px,1fr));gap:18px}
.card{background:var(--surface);border:1px solid var(--border);border-radius:var(--radius);overflow:hidden;box-shadow:var(--shadow);cursor:pointer;display:flex;flex-direction:column;transition:transform .16s ease,box-shadow .16s ease,border-color .16s ease;outline:none}
.card:hover,.card:focus-visible{transform:translateY(-3px);box-shadow:0 12px 34px rgba(15,23,42,.13);border-color:#bae6fd}
.card:focus-visible{box-shadow:0 0 0 3px rgba(9,105,158,.35)}
.thumb{position:relative;aspect-ratio:16/10;background:linear-gradient(180deg,#fbfdff,#f1f5f9);border-bottom:1px solid var(--border);display:flex;align-items:center;justify-content:center;overflow:hidden}
.thumb img{width:100%;height:100%;object-fit:contain;display:block;background:#fff}
.thumb .fallback{display:none;flex-direction:column;align-items:center;gap:6px;color:var(--muted);font-size:12.5px}
.thumb.no-img img{display:none}
.thumb.no-img .fallback{display:flex}
.fallback .ico{font-size:30px;opacity:.55}
.card-body{padding:14px 16px 13px;display:flex;flex-direction:column;gap:7px;flex:1}
.card-top{display:flex;gap:6px;flex-wrap:wrap}
.badge{display:inline-flex;align-items:center;padding:2px 9px;border-radius:999px;font-size:11.5px;font-weight:600;letter-spacing:.01em}
.badge.cat{background:var(--accent-soft);color:var(--accent-dark)}
.badge.domain{background:var(--accent-2-soft);color:var(--accent-2)}
.badge.tag{background:var(--surface-2);color:var(--text-2);font-weight:500}
.card h3{font-size:15.5px;margin:0;line-height:1.35}
.card .en{margin:-3px 0 0;font-size:12.5px;color:var(--muted)}
.card .desc{margin:0;font-size:13.2px;color:var(--text-2);display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden;min-height:60px}
.tags{display:flex;gap:5px;flex-wrap:wrap;margin-top:2px}
.card-foot{margin-top:auto;padding-top:9px;border-top:1px dashed var(--border);display:flex;align-items:center;justify-content:space-between;gap:8px;font-size:12px;color:var(--muted)}
.card-foot code{font-size:11.5px;background:var(--surface-2);padding:2px 6px;border-radius:5px;color:var(--text-2);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.more{color:var(--accent);font-weight:600;white-space:nowrap}

.empty{background:var(--surface);border:1px dashed var(--border-strong);border-radius:var(--radius);padding:54px 24px;text-align:center;color:var(--muted)}
.empty .big{font-size:34px;margin-bottom:8px;opacity:.6}
.empty h3{margin:0 0 6px;color:var(--text-2);font-size:17px}
.empty p{margin:0 auto;max-width:560px;font-size:13.5px}

/* Themes */
.section-intro{background:var(--surface);border:1px solid var(--border);border-radius:var(--radius);padding:16px 20px;margin-bottom:18px;box-shadow:var(--shadow)}
.section-intro h2{margin:0 0 4px;font-size:18px}
.section-intro p{margin:0;color:var(--muted);font-size:13.5px}
.style-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(330px,1fr));gap:18px}
.style-card{background:var(--surface);border:1px solid var(--border);border-radius:var(--radius);padding:18px;box-shadow:var(--shadow);display:flex;flex-direction:column;gap:11px}
.style-head{display:flex;justify-content:space-between;align-items:baseline;gap:10px;flex-wrap:wrap}
.style-head h3{margin:0;font-size:16px}
.style-head code{font-size:11.5px;background:var(--surface-2);padding:2px 7px;border-radius:5px;color:var(--muted)}
.style-card .desc{margin:0;font-size:13.2px;color:var(--text-2)}
.swatches{display:flex;gap:5px;flex-wrap:wrap}
.swatch{width:26px;height:26px;border-radius:7px;border:1px solid rgba(15,23,42,.12);box-shadow:inset 0 0 0 1px rgba(255,255,255,.35)}
dl.meta{display:grid;grid-template-columns:1fr 1fr;gap:7px 14px;margin:0;font-size:12.5px}
dl.meta div{min-width:0}
dl.meta dt{color:var(--muted);font-size:11px;text-transform:uppercase;letter-spacing:.04em}
dl.meta dd{margin:0;color:var(--text-2);overflow-wrap:anywhere}
dl.meta dd code{font-size:11.5px}
.params-row{display:flex;gap:6px;flex-wrap:wrap;margin-top:auto;padding-top:10px;border-top:1px dashed var(--border)}
.kv{font-size:11.5px;background:var(--surface-2);color:var(--text-2);border-radius:6px;padding:3px 8px}
.kv b{color:var(--muted);font-weight:600;margin-right:3px}

/* Cases */
.cases-toolbar{display:flex;align-items:center;justify-content:space-between;gap:14px;flex-wrap:wrap;margin-bottom:18px}
.btn{display:inline-flex;align-items:center;gap:7px;padding:9px 16px;border-radius:10px;font-size:13.5px;font-weight:600;border:1px solid var(--border);background:var(--surface);color:var(--text-2);cursor:pointer;transition:.14s}
.btn:hover{border-color:var(--border-strong);text-decoration:none;background:var(--surface-2)}
.btn.primary{background:var(--accent);border-color:var(--accent);color:#fff}
.btn.primary:hover{background:var(--accent-dark)}
.case-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(420px,1fr));gap:18px}
.case-card{background:var(--surface);border:1px solid var(--border);border-radius:var(--radius);overflow:hidden;box-shadow:var(--shadow);display:flex;flex-direction:column}
.case-body{padding:16px 18px}
.case-body h3{margin:0 0 4px;font-size:16px}
.case-body p{margin:0;color:var(--text-2);font-size:13.4px}
.case-images{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;padding:14px 18px 0}
.case-img{border:1px solid var(--border);border-radius:10px;background:#fff;overflow:hidden}
.case-img img{width:100%;height:auto;display:block}
.case-img .cap{font-size:11.5px;color:var(--muted);padding:5px 9px;border-top:1px solid var(--border);background:var(--surface-2)}
.case-foot{padding:12px 18px 16px;display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-top:auto}
.case-notes{margin:10px 18px 0;padding:9px 12px;background:var(--surface-2);border-radius:8px;font-size:12.5px;color:var(--text-2)}

/* Modal */
.modal-backdrop{position:fixed;inset:0;z-index:100;background:rgba(15,23,42,.55);backdrop-filter:blur(3px);display:flex;align-items:center;justify-content:center;padding:22px;opacity:0;pointer-events:none;transition:opacity .16s ease}
.modal-backdrop.open{opacity:1;pointer-events:auto}
.modal{background:var(--surface);border-radius:18px;box-shadow:var(--shadow-lg);width:min(1080px,100%);max-height:92vh;display:flex;flex-direction:column;overflow:hidden;transform:translateY(10px) scale(.99);transition:transform .18s ease}
.modal-backdrop.open .modal{transform:none}
.modal-close{position:absolute;top:12px;right:14px;z-index:5;width:36px;height:36px;border-radius:999px;border:1px solid var(--border);background:#fff;color:var(--text-2);font-size:21px;line-height:1;cursor:pointer;display:flex;align-items:center;justify-content:center;box-shadow:var(--shadow)}
.modal-close:hover{background:var(--surface-2)}
.modal-scroll{overflow-y:auto;padding:24px 26px 28px;position:relative}
.modal-head{padding-right:44px;margin-bottom:16px}
.modal-head .badges{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px}
.modal-head h2{margin:0;font-size:22px;line-height:1.3}
.modal-head .sub{margin:3px 0 0;color:var(--muted);font-size:13.5px}
.modal-grid{display:grid;grid-template-columns:minmax(0,1.05fr) minmax(0,1fr);gap:22px;align-items:start}
.modal-preview{border:1px solid var(--border);border-radius:12px;background:repeating-conic-gradient(#f8fafc 0% 25%,#fff 0% 50%) 50%/18px 18px;min-height:220px;display:flex;align-items:center;justify-content:center;overflow:hidden}
.modal-preview img{width:100%;height:auto;display:block;background:#fff}
.modal-preview .fallback{display:none;flex-direction:column;align-items:center;gap:6px;color:var(--muted);padding:40px 16px;font-size:13px}
.modal-preview.no-img{background:var(--surface-2)}
.modal-preview.no-img img{display:none}
.modal-preview.no-img .fallback{display:flex}
.modal-info section{margin-bottom:15px}
.modal-info h4,.code-section h4{margin:0 0 6px;font-size:12px;text-transform:uppercase;letter-spacing:.07em;color:var(--muted)}
.modal-info p{margin:0;font-size:13.8px;color:var(--text-2)}
.modal-info .en-desc{color:var(--muted);font-size:12.8px;margin-top:4px}
.code-line{display:flex;gap:8px;align-items:flex-start}
.code-line code{flex:1;display:block;background:#0f172a;color:#e2e8f0;padding:9px 11px;border-radius:8px;font-size:12px;line-height:1.5;overflow-x:auto;white-space:pre-wrap;word-break:break-all}
.copy-btn{border:1px solid var(--border);background:var(--surface);color:var(--text-2);border-radius:7px;padding:6px 10px;font-size:12px;font-weight:600;cursor:pointer;flex:none;transition:.13s}
.copy-btn:hover{background:var(--surface-2);border-color:var(--border-strong)}
.copy-btn.copied{background:var(--ok-soft);color:var(--ok);border-color:#99f6e4}
.json-box{background:var(--surface-2);border:1px solid var(--border);border-radius:8px;padding:9px 11px;font-size:12px;line-height:1.5;overflow-x:auto;white-space:pre-wrap;word-break:break-word;margin:0;max-height:170px;overflow-y:auto}
.pill-row{display:flex;gap:6px;flex-wrap:wrap}
.file-links{display:flex;gap:7px;flex-wrap:wrap}
.file-links a,.file-links span.file{font-size:12.3px;border:1px solid var(--border);border-radius:7px;padding:4px 10px;background:var(--surface);color:var(--accent);font-weight:600}
.file-links span.file{color:var(--muted);font-weight:500;font-family:var(--mono);font-size:11.5px;overflow-wrap:anywhere}
.code-section{margin-top:20px;border-top:1px solid var(--border);padding-top:16px}
.code-head{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:6px}
.code-head h4{margin:0}
pre.source{margin:0;background:#0f172a;color:#e2e8f0;border-radius:11px;padding:14px 16px;font-size:12.2px;line-height:1.55;overflow:auto;max-height:420px;tab-size:4}
pre.source code{white-space:pre;color:inherit;background:none;padding:0}
footer.site-footer{max-width:1440px;margin:0 auto;padding:0 24px 30px;color:var(--muted);font-size:12.5px;display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap}

@media (max-width:820px){
  .header-inner{padding:12px 16px;gap:10px}
  .tabs{margin-left:0;width:100%}
  main{padding:16px 14px 48px}
  .modal-grid{grid-template-columns:1fr}
  .case-grid{grid-template-columns:1fr}
  .modal-backdrop{padding:10px}
  .modal-scroll{padding:18px 16px 22px}
}
</style>
</head>
<body>
<header class="site-header">
  <div class="header-inner">
    <div class="brand">
      <div class="logo" aria-hidden="true">◈</div>
      <div>
        <h1>SciFig 科研图库</h1>
        <p>SciFig Classic v__VERSION__ · 100% 离线画廊</p>
      </div>
    </div>
    <nav class="tabs" role="tablist" aria-label="Gallery sections">
      <button class="tab active" role="tab" data-tab="templates" aria-selected="true">模板图库 <span class="count" id="countTemplates">0</span></button>
      <button class="tab" role="tab" data-tab="themes" aria-selected="false">主题对比 <span class="count" id="countThemes">0</span></button>
    </nav>
  </div>
</header>

<main>
  <section class="tab-panel active" id="tab-templates" role="tabpanel">
    <div class="toolbar">
      <div class="search-wrap">
        <input id="searchInput" type="search" autocomplete="off" placeholder="搜索模板名称、ID、标签、中英文描述…（按 / 聚焦）" aria-label="搜索模板">
      </div>
      <div class="filter-row">
        <span class="filter-label">分类</span>
        <div class="chips" id="categoryChips"></div>
      </div>
      <div class="filter-row">
        <span class="filter-label">研究领域</span>
        <div class="chips" id="domainChips"></div>
      </div>
    </div>
    <div class="result-info">
      <span id="resultInfo">加载中…</span>
      <button class="link-btn hidden" id="resetFilters">清除筛选</button>
    </div>
    <div class="grid" id="templateGrid"></div>
    <div class="empty hidden" id="templateEmpty">
      <div class="big">🔍</div>
      <h3>没有匹配的模板</h3>
      <p>尝试更换关键词、切换分类/研究领域，或清除筛选条件。</p>
    </div>
  </section>

  <section class="tab-panel" id="tab-themes" role="tabpanel">
    <div class="section-intro">
      <h2>期刊/论文主题样式对比</h2>
      <p>所有样式均来自 <code>registry/styles.yaml</code>：包含字体配置、色板、栏宽与参考用途。每个样式通过 <code>scifig-classic plot … --style &lt;name&gt;</code> 或 <code>scifig.styles.use_style("&lt;name&gt;")</code> 应用。</p>
    </div>
    <div class="style-grid" id="themeGrid"></div>
    <div class="empty hidden" id="themeEmpty">
      <div class="big">🎨</div>
      <h3>尚无已注册样式</h3>
      <p>请检查 <code>registry/styles.yaml</code>。</p>
    </div>
  </section>

</main>

<footer class="site-footer">
  <span>SciFig v__VERSION__ · 零外部依赖 / 零 CDN · 生成时间 __GENERATED_AT__</span>
  <span>自动审计不能替代人工视觉审查：请实际打开图像复核。</span>
</footer>

<!-- Modal -->
<div class="modal-backdrop" id="modalBackdrop" aria-hidden="true">
  <div class="modal" role="dialog" aria-modal="true" aria-labelledby="modalTitle" style="position:relative">
    <button class="modal-close" id="modalClose" aria-label="关闭弹窗" title="关闭 (Esc)">×</button>
    <div class="modal-scroll">
      <div class="modal-head">
        <div class="badges" id="mBadges"></div>
        <h2 id="modalTitle"></h2>
        <p class="sub" id="modalSub"></p>
      </div>
      <div class="modal-grid">
        <div class="modal-preview" id="mPreview"></div>
        <div class="modal-info">
          <section>
            <h4>中文说明 / Description</h4>
            <p id="mDesc"></p>
            <p class="en-desc" id="mDescEn"></p>
          </section>
          <section>
            <h4>数据格式 / Data Schema</h4>
            <div id="mData"></div>
          </section>
          <section>
            <h4>参数 / Parameters</h4>
            <div id="mParams"></div>
          </section>
          <section>
            <h4>CLI 命令</h4>
            <div class="code-line">
              <code id="mCli"></code>
              <button class="copy-btn" id="copyCli" title="复制命令">复制</button>
            </div>
          </section>
          <section>
            <h4>文件 / Files</h4>
            <div class="file-links" id="mFiles"></div>
          </section>
        </div>
      </div>
      <section class="code-section">
        <div class="code-head">
          <h4>Python 源码 / Source Code</h4>
          <button class="copy-btn" id="copySource" title="复制源码">复制源码</button>
        </div>
        <pre class="source"><code id="mSource"></code></pre>
      </section>
    </div>
  </div>
</div>

<script id="gallery-data" type="application/json">__GALLERY_JSON__</script>
<script>
(function(){
  "use strict";
  var DATA = JSON.parse(document.getElementById("gallery-data").textContent);
  var state = { tab: "templates", q: "", category: "all", domain: "all" };
  var current = null;
  var lastFocus = null;

  function $(sel, root){ return (root || document).querySelector(sel); }
  function $$(sel, root){ return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }
  function esc(s){
    return String(s == null ? "" : s).replace(/[&<>"']/g, function(c){
      return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c];
    });
  }
  function el(tag, cls, text){
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  }

  /* ---------- Tabs ---------- */
  function switchTab(name){
    state.tab = name;
    $$(".tab").forEach(function(btn){
      var on = btn.getAttribute("data-tab") === name;
      btn.classList.toggle("active", on);
      btn.setAttribute("aria-selected", on ? "true" : "false");
    });
    $$(".tab-panel").forEach(function(panel){
      panel.classList.toggle("active", panel.id === "tab-" + name);
    });
  }
  $$(".tab").forEach(function(btn){
    btn.addEventListener("click", function(){ switchTab(btn.getAttribute("data-tab")); });
  });

  /* ---------- Template filtering ---------- */
  function chip(label, count, active, onClick){
    var b = el("button", "chip" + (active ? " active" : ""));
    b.type = "button";
    b.appendChild(document.createTextNode(label));
    if (count != null){
      var n = el("span", "n", String(count));
      b.appendChild(n);
    }
    b.addEventListener("click", onClick);
    return b;
  }

  function renderChips(){
    var catWrap = $("#categoryChips");
    var domWrap = $("#domainChips");
    catWrap.innerHTML = "";
    domWrap.innerHTML = "";
    var total = DATA.templates.length;
    catWrap.appendChild(chip("全部 All", total, state.category === "all", function(){
      state.category = "all"; renderChips(); applyFilters();
    }));
    DATA.meta.categories.forEach(function(c){
      catWrap.appendChild(chip(c.name, c.count, state.category === c.name, function(){
        state.category = c.name; renderChips(); applyFilters();
      }));
    });
    domWrap.appendChild(chip("全部 All", total, state.domain === "all", function(){
      state.domain = "all"; renderChips(); applyFilters();
    }));
    DATA.meta.domains.forEach(function(d){
      domWrap.appendChild(chip(d.name, d.count, state.domain === d.name, function(){
        state.domain = d.name; renderChips(); applyFilters();
      }));
    });
  }

  function filteredTemplates(){
    var q = state.q.trim().toLowerCase();
    return DATA.templates.filter(function(t){
      if (state.category !== "all" && t.category !== state.category) return false;
      if (state.domain !== "all" && (t.domains || []).indexOf(state.domain) === -1) return false;
      if (q){
        var hay = t.search_text || "";
        if (hay.indexOf(q) === -1) return false;
      }
      return true;
    });
  }

  function thumbHtml(src, alt){
    if (!src) return '<div class="thumb no-img"><div class="fallback"><span class="ico">▧</span><span>暂无预览图</span></div></div>';
    return '<div class="thumb"><img loading="lazy" src="' + esc(src) + '" alt="' + esc(alt) + '" onerror="this.parentElement.classList.add(\'no-img\')"><div class="fallback"><span class="ico">▧</span><span>预览图尚未生成</span></div></div>';
  }

  function renderTemplates(){
    var grid = $("#templateGrid");
    var empty = $("#templateEmpty");
    var list = filteredTemplates();
    grid.innerHTML = "";
    $("#resultInfo").innerHTML = "共 <strong>" + list.length + "</strong> / " + DATA.templates.length + " 个模板";
    var hasFilter = state.q.trim() || state.category !== "all" || state.domain !== "all";
    $("#resetFilters").classList.toggle("hidden", !hasFilter);
    if (!list.length){
      empty.classList.remove("hidden");
      return;
    }
    empty.classList.add("hidden");
    var frag = document.createDocumentFragment();
    list.forEach(function(t){
      var card = document.createElement("article");
      card.className = "card";
      card.tabIndex = 0;
      card.setAttribute("role", "button");
      card.setAttribute("aria-label", "查看模板 " + t.title);
      card.dataset.id = t.id;
      var tags = (t.tags || []).slice(0, 4).map(function(tag){
        return '<span class="badge tag">' + esc(tag) + "</span>";
      }).join("");
      var domainBadges = (t.domains || []).slice(0, 2).map(function(d){
        return '<span class="badge domain">' + esc(d) + "</span>";
      }).join("");
      card.innerHTML =
        thumbHtml(t.preview, t.title) +
        '<div class="card-body">' +
          '<div class="card-top"><span class="badge cat">' + esc(t.category) + "</span>" + domainBadges + "</div>" +
          "<h3>" + esc(t.title) + "</h3>" +
          (t.title_en ? '<p class="en">' + esc(t.title_en) + "</p>" : "") +
          '<p class="desc">' + esc(t.description) + "</p>" +
          '<div class="tags">' + tags + "</div>" +
          '<div class="card-foot"><code>' + esc(t.id) + '</code><span class="more">查看详情 →</span></div>' +
        "</div>";
      frag.appendChild(card);
    });
    grid.appendChild(frag);
  }

  function applyFilters(){
    state.q = $("#searchInput").value || "";
    renderTemplates();
  }

  $("#searchInput").addEventListener("input", applyFilters);
  $("#resetFilters").addEventListener("click", function(){
    state.q = ""; state.category = "all"; state.domain = "all";
    $("#searchInput").value = "";
    renderChips(); applyFilters(); $("#searchInput").focus();
  });
  document.addEventListener("keydown", function(e){
    if (e.key === "/" && document.activeElement !== $("#searchInput") && !$("#modalBackdrop").classList.contains("open")){
      e.preventDefault(); $("#searchInput").focus();
    }
  });
  $("#templateGrid").addEventListener("click", function(e){
    var card = e.target.closest(".card");
    if (card) openModal(card.dataset.id);
  });
  $("#templateGrid").addEventListener("keydown", function(e){
    if (e.key === "Enter" || e.key === " "){
      var card = e.target.closest(".card");
      if (card){ e.preventDefault(); openModal(card.dataset.id); }
    }
  });

  /* ---------- Themes ---------- */
  function renderThemes(){
    var grid = $("#themeGrid");
    grid.innerHTML = "";
    if (!DATA.styles.length){
      $("#themeEmpty").classList.remove("hidden");
      return;
    }
    $("#themeEmpty").classList.add("hidden");
    DATA.styles.forEach(function(s){
      var card = document.createElement("article");
      card.className = "style-card";
      var swatches = (s.swatches || []).map(function(c){
        return '<span class="swatch" style="background:' + esc(c) + '" title="' + esc(c) + '"></span>';
      }).join("");
      var params = Object.keys(s.params || {}).map(function(k){
        return '<span class="kv"><b>' + esc(k) + "</b> " + esc(s.params[k]) + "</span>";
      }).join("");
      card.innerHTML =
        '<div class="style-head"><h3>' + esc(s.display_name) + "</h3><code>" + esc(s.name) + "</code></div>" +
        '<p class="desc">' + esc(s.description) + "</p>" +
        (swatches ? '<div class="swatches" aria-label="色板">' + swatches + "</div>" : "") +
        '<dl class="meta">' +
          "<div><dt>字体配置</dt><dd>" + esc(s.font_profile) + "</dd></div>" +
          "<div><dt>调色板</dt><dd>" + esc(s.palette) + "</dd></div>" +
          "<div><dt>默认宽度</dt><dd>" + esc(s.default_width_mm) + " mm</dd></div>" +
          "<div><dt>单栏 / 双栏</dt><dd>" + esc(s.single_col_mm) + " / " + esc(s.double_col_mm) + " mm</dd></div>" +
          "<div><dt>参考用途</dt><dd>" + esc(s.compliance) + "</dd></div>" +
          "<div><dt>mplstyle</dt><dd><code>" + esc(s.mplstyle) + "</code></dd></div>" +
        "</dl>" +
        (params ? '<div class="params-row">' + params + "</div>" : "");
      grid.appendChild(card);
    });
  }

  /* ---------- Modal ---------- */
  function openModal(id){
    var t = DATA.templates.find(function(x){ return x.id === id; });
    if (!t) return;
    current = t;
    lastFocus = document.activeElement;
    var badges = '<span class="badge cat">' + esc(t.category) + "</span>" +
      (t.domains || []).map(function(d){ return '<span class="badge domain">' + esc(d) + "</span>"; }).join("") +
      '<span class="badge tag">' + esc(t.id) + "</span>";
    $("#mBadges").innerHTML = badges;
    $("#modalTitle").textContent = t.title;
    $("#modalSub").textContent = t.title_en ? (t.title_en + " · " + t.id) : t.id;

    // Preview
    var prev = $("#mPreview");
    prev.innerHTML = "";
    prev.classList.remove("no-img");
    if (t.preview){
      var img = document.createElement("img");
      img.src = t.preview;
      img.alt = t.title + " 预览图";
      img.onerror = function(){ prev.classList.add("no-img"); };
      prev.appendChild(img);
      var fb = el("div", "fallback");
      fb.innerHTML = '<span class="ico">▧</span><span>预览图尚未生成</span>';
      prev.appendChild(fb);
    } else {
      prev.classList.add("no-img");
      prev.innerHTML = '<div class="fallback"><span class="ico">▧</span><span>暂无预览图</span></div>';
    }

    // Description
    $("#mDesc").textContent = t.description || "（暂无描述）";
    var en = $("#mDescEn");
    en.textContent = t.description_en && t.description_en !== t.description ? t.description_en : "";

    // Data schema
    var dataBox = $("#mData");
    dataBox.innerHTML = "";
    var ds = t.data_schema || {};
    var schemaText = "";
    if (ds.columns && ds.columns.length){
      schemaText = "文件: " + (ds.file || "") + "  ·  " + (ds.rows != null ? ds.rows + " 行" : "") + "\n列: " + ds.columns.join(", ");
      var pre = el("pre", "json-box", JSON.stringify(ds, null, 2));
      dataBox.appendChild(pre);
    } else if (ds.schema){
      dataBox.appendChild(el("pre", "json-box", JSON.stringify(ds, null, 2)));
    } else if (ds.file){
      dataBox.appendChild(el("pre", "json-box", JSON.stringify(ds, null, 2)));
    } else {
      dataBox.appendChild(el("p", "", "该模板未登记示例数据文件。"));
    }

    // Parameters
    var pBox = $("#mParams");
    pBox.innerHTML = "";
    if (Array.isArray(t.parameters) && t.parameters.length){
      var row = el("div", "pill-row");
      t.parameters.forEach(function(p){ row.appendChild(el("span", "badge tag", String(p))); });
      pBox.appendChild(row);
    } else if (t.parameters && typeof t.parameters === "object" && Object.keys(t.parameters).length){
      pBox.appendChild(el("pre", "json-box", JSON.stringify(t.parameters, null, 2)));
    } else {
      pBox.appendChild(el("p", "", "无额外参数说明。"));
    }

    // CLI
    $("#mCli").textContent = t.cli || ("scifig-classic plot " + t.id);

    // Files
    var files = $("#mFiles");
    files.innerHTML = "";
    function addLink(href, label){
      if (!href) return;
      var a = el("a", "", label);
      a.href = href;
      a.target = "_blank";
      a.rel = "noopener";
      files.appendChild(a);
    }
    addLink(t.preview, "PNG 预览");
    addLink(t.vector, "SVG 矢量");
    addLink(t.pdf, "PDF");
    addLink(t.source_rel, "Python 脚本");
    if (t.source_path){
      var sp = el("span", "file", t.source_path);
      sp.title = "源码路径: " + t.source_path;
      files.appendChild(sp);
    }
    if (!files.children.length) files.appendChild(el("span", "file", "无关联文件"));

    // Source
    var src = t.source || "";
    $("#mSource").textContent = src || "# 源码文件尚未生成: " + (t.source_path || t.id);
    $("#copySource").disabled = !src;

    var backdrop = $("#modalBackdrop");
    backdrop.classList.add("open");
    backdrop.setAttribute("aria-hidden", "false");
    document.body.style.overflow = "hidden";
    $("#modalClose").focus();
  }

  function closeModal(){
    var backdrop = $("#modalBackdrop");
    backdrop.classList.remove("open");
    backdrop.setAttribute("aria-hidden", "true");
    document.body.style.overflow = "";
    current = null;
    if (lastFocus && lastFocus.focus) lastFocus.focus();
  }

  $("#modalClose").addEventListener("click", closeModal);
  $("#modalBackdrop").addEventListener("mousedown", function(e){
    if (e.target === $("#modalBackdrop")) closeModal();
  });
  document.addEventListener("keydown", function(e){
    if (e.key === "Escape" && $("#modalBackdrop").classList.contains("open")) closeModal();
  });

  function copyText(text, btn){
    function done(){
      if (!btn) return;
      var old = btn.textContent;
      btn.textContent = "已复制 ✓";
      btn.classList.add("copied");
      setTimeout(function(){ btn.textContent = old; btn.classList.remove("copied"); }, 1400);
    }
    if (navigator.clipboard && navigator.clipboard.writeText){
      navigator.clipboard.writeText(text).then(done, function(){ fallbackCopy(text); done(); });
    } else {
      fallbackCopy(text); done();
    }
  }
  function fallbackCopy(text){
    var ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.top = "-1000px";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.focus(); ta.select();
    try { document.execCommand("copy"); } catch (err) {}
    document.body.removeChild(ta);
  }
  $("#copyCli").addEventListener("click", function(){
    if (current) copyText(current.cli || "", this);
  });
  $("#copySource").addEventListener("click", function(){
    if (current && current.source) copyText(current.source, this);
  });

  /* ---------- Init ---------- */
  $("#countTemplates").textContent = DATA.templates.length;
  $("#countThemes").textContent = DATA.styles.length;
  renderChips();
  renderTemplates();
  renderThemes();
})();
</script>
</body>
</html>
"""


def _compute_meta(templates: list[dict[str, Any]], styles: list[dict[str, Any]], cases: list[dict[str, Any]]) -> dict[str, Any]:
    cat_counts: dict[str, int] = {}
    domain_counts: dict[str, int] = {}
    for t in templates:
        cat_counts[t["category"]] = cat_counts.get(t["category"], 0) + 1
        for d in t.get("domains") or [t.get("domain", "general")]:
            domain_counts[d] = domain_counts.get(d, 0) + 1
    return {
        "categories": [{"name": k, "count": v} for k, v in sorted(cat_counts.items(), key=lambda kv: (-kv[1], kv[0]))],
        "domains": [{"name": k, "count": v} for k, v in sorted(domain_counts.items(), key=lambda kv: (-kv[1], kv[0]))],
        "template_count": len(templates),
        "style_count": len(styles),
        "case_count": len(cases),
    }


def build_gallery(output_html: str | Path | None = None) -> dict[str, Any]:
    """Build the self-contained offline HTML5 gallery.

    Parameters
    ----------
    output_html:
        Destination HTML file.  Defaults to ``gallery/index.html``.

    Returns
    -------
    dict
        Summary with ``output``, ``bytes``, counts, categories/domains and
        ``missing_previews``.
    """
    out_path = Path(output_html).expanduser().resolve() if output_html else (GALLERY_DIR / "index.html")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_dir = out_path.parent

    templates = _load_templates(out_dir)
    styles = _load_styles()
    cases, comparison_html = [], ""
    meta = _compute_meta(templates, styles, cases)
    meta["comparison_html"] = comparison_html
    meta["generated_at"] = datetime.now().astimezone().isoformat(timespec="seconds")

    from . import __version__ as version

    payload = {
        "meta": meta,
        "templates": templates,
        "styles": styles,
        "cases": cases,
    }
    json_blob = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    # Prevent breaking out of the <script type="application/json"> element
    json_blob = json_blob.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")

    html = (
        _HTML_SHELL.replace("__VERSION__", version)
        .replace("__GENERATED_AT__", meta["generated_at"])
        .replace("__GALLERY_JSON__", json_blob)
    )
    out_path.write_text(html, encoding="utf-8", newline="\n")

    return {
        "output": str(out_path),
        "bytes": out_path.stat().st_size,
        "templates": len(templates),
        "styles": len(styles),
        "cases": len(cases),
        "categories": [c["name"] for c in meta["categories"]],
        "domains": [d["name"] for d in meta["domains"]],
        "missing_previews": sum(1 for t in templates if not t.get("preview_exists")),
        "comparison_html": comparison_html,
        "generated_at": meta["generated_at"],
        "offline": True,
    }


__all__ = ["build_gallery"]
