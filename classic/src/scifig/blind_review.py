"""Phase 8: Multi-agent blind visual review & position-bias swap harness.

Provides randomized anonymization of candidate figure versions (V0 / V1 / V2),
uniform-background side-by-side contact sheet generation (original order and
left-right swapped order), structured JSON judgment schema validation,
swap-consistency checking, and honest unsealing/aggregation.

IMPORTANT DISCLOSURE:
When both generator and reviewer agents belong to the same model family
(e.g., Gemini via two accounts in isolated contexts), review metadata MUST
record `review_protocol = "same_family_isolated_context"` rather than claiming
cross-family independence.
"""
from __future__ import annotations

import hashlib
import json
import random
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from PIL import Image, ImageDraw, ImageFont

VALID_VERDICTS = ("left", "right", "tie", "indeterminate")
SCORE_DIMENSIONS = (
    "data_integrity",
    "statistical_correctness",
    "readability",
    "visual_hierarchy",
    "typography",
    "layout",
    "color",
    "accessibility",
)

DEFAULT_DISCLOSURE = (
    "Same model family (Gemini), independent isolated-context blind review; "
    "NOT a cross-model-family experiment. Small-sample internal evaluation only."
)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_font(size: int = 24) -> ImageFont.ImageFont:
    from matplotlib import get_data_path

    font = Path(get_data_path()) / "fonts" / "ttf" / "DejaVuSans.ttf"
    return ImageFont.truetype(str(font), size=size)


def render_blind_pair_sheet(
    left_path: str | Path,
    right_path: str | Path,
    out_path: str | Path,
    left_label: str = "Option A (Left)",
    right_label: str = "Option B (Right)",
    target_panel_width: int = 1200,
    bg_color: tuple[int, int, int] = (255, 255, 255),
) -> Path:
    """Render two candidate images side-by-side at uniform width & white background."""
    lp, rp, op = Path(left_path), Path(right_path), Path(out_path)
    op.parent.mkdir(parents=True, exist_ok=True)

    im_l = Image.open(lp).convert("RGB")
    im_r = Image.open(rp).convert("RGB")

    def _fit(im: Image.Image) -> Image.Image:
        scale = target_panel_width / max(im.width, 1)
        new_h = max(1, int(round(im.height * scale)))
        return im.resize((target_panel_width, new_h), Image.Resampling.LANCZOS)

    fl = _fit(im_l)
    fr = _fit(im_r)

    pad = 40
    header_h = 64
    gap = 48
    max_h = max(fl.height, fr.height)
    canvas_w = pad * 2 + target_panel_width * 2 + gap
    canvas_h = pad * 2 + header_h + max_h

    canvas = Image.new("RGB", (canvas_w, canvas_h), bg_color)
    draw = ImageDraw.Draw(canvas)
    font = _load_font(26)

    # Neutral divider and subtle panel frames
    lx0 = pad
    rx0 = pad + target_panel_width + gap
    y0 = pad + header_h

    draw.text((lx0 + 8, pad + 14), left_label, fill=(30, 41, 59), font=font)
    draw.text((rx0 + 8, pad + 14), right_label, fill=(30, 41, 59), font=font)

    # Vertically center shorter image for fair visual comparison
    ly = y0 + (max_h - fl.height) // 2
    ry = y0 + (max_h - fr.height) // 2
    canvas.paste(fl, (lx0, ly))
    canvas.paste(fr, (rx0, ry))

    # Subtle neutral border around each panel slot
    border_col = (203, 213, 225)
    draw.rectangle([lx0 - 1, ly - 1, lx0 + fl.width, ly + fl.height], outline=border_col, width=2)
    draw.rectangle([rx0 - 1, ry - 1, rx0 + fr.width, ry + fr.height], outline=border_col, width=2)

    mid_x = pad + target_panel_width + gap // 2
    draw.line([(mid_x, pad), (mid_x, canvas_h - pad)], fill=(226, 232, 240), width=2)

    canvas.save(op, format="PNG")
    return op


def create_blind_session(
    figure_id: str,
    candidates: dict[str, str | Path],
    out_dir: str | Path,
    seed: int | None = None,
    include_swap: bool = True,
    review_protocol: str = "same_family_isolated_context",
    disclosure: str = DEFAULT_DISCLOSURE,
) -> dict[str, Any]:
    """Create anonymized blind-review pair sheets and a sealed mapping manifest.

    Parameters
    ----------
    figure_id : str
        Identifier of the figure under review (e.g. ``ml_fig3``).
    candidates : dict[str, str | Path]
        Mapping of real version keys (e.g. ``{"V0": ..., "V2": ...}``) to PNG paths.
    out_dir : str | Path
        Directory where anonymized images, pair sheets, and sealed manifest are written.
    seed : int | None
        Optional RNG seed for reproducible order randomization.
    include_swap : bool
        When True, also generate the left-right swapped mirror sheet for position-bias checks.
    """
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    if len(candidates) < 2:
        raise ValueError("Need at least 2 candidate versions for blind comparison.")

    rng = random.Random(seed if seed is not None else int(hashlib.sha256(figure_id.encode()).hexdigest()[:8], 16))
    keys = list(candidates.keys())

    # Build all unordered pairs (typically V0 vs V1, V0 vs V2, or V1 vs V2)
    pairs_meta: list[dict[str, Any]] = []
    for i in range(len(keys)):
        for j in range(i + 1, len(keys)):
            k1, k2 = keys[i], keys[j]
            pair_order = [k1, k2]
            rng.shuffle(pair_order)
            left_key, right_key = pair_order
            pair_id = f"{figure_id}_pair_{i}_{j}"

            sheet_orig = out / f"{pair_id}_blind_orig.png"
            render_blind_pair_sheet(
                candidates[left_key],
                candidates[right_key],
                sheet_orig,
                left_label="Option A (Left)",
                right_label="Option B (Right)",
            )
            entry: dict[str, Any] = {
                "pair_id": pair_id,
                "orig_sheet": str(sheet_orig),
                "orig_mapping": {"left": left_key, "right": right_key},
                "hashes": {
                    left_key: _sha256(Path(candidates[left_key])),
                    right_key: _sha256(Path(candidates[right_key])),
                },
            }
            if include_swap:
                sheet_swap = out / f"{pair_id}_blind_swap.png"
                render_blind_pair_sheet(
                    candidates[right_key],
                    candidates[left_key],
                    sheet_swap,
                    left_label="Option A (Left)",
                    right_label="Option B (Right)",
                )
                entry["swap_sheet"] = str(sheet_swap)
                entry["swap_mapping"] = {"left": right_key, "right": left_key}
            pairs_meta.append(entry)

    session = {
        "schema": "scifig.blind_review_session/3.0",
        "figure_id": figure_id,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "review_protocol": review_protocol,
        "disclosure": disclosure,
        "max_refinement_rounds": 2,
        "pairs": pairs_meta,
    }
    sealed_path = out / f"{figure_id}_sealed_session.json"
    sealed_path.write_text(json.dumps(session, ensure_ascii=False, indent=2), encoding="utf-8")
    session["sealed_path"] = str(sealed_path)
    return session


def validate_judgment(judgment: dict[str, Any]) -> list[str]:
    """Validate machine-readable blind judgment JSON against Phase 8 contract."""
    errors: list[str] = []
    for req in ("figure_id", "pair_id", "winner", "evidence", "issues", "recommended_changes"):
        if req not in judgment:
            errors.append(f"Missing required field: {req}")
    w = judgment.get("winner")
    if w not in VALID_VERDICTS:
        errors.append(f"Invalid winner '{w}'; expected one of {VALID_VERDICTS}")
    scores = judgment.get("candidate_scores", {})
    if isinstance(scores, dict):
        for side in ("left", "right"):
            side_scores = scores.get(side)
            if isinstance(side_scores, dict):
                for dim in SCORE_DIMENSIONS:
                    val = side_scores.get(dim)
                    if val is not None and not (0 <= float(val) <= 10):
                        errors.append(f"Score {side}.{dim}={val} outside [0, 10]")
    return errors


def unseal_judgment(
    session: dict[str, Any],
    orig_judgment: dict[str, Any],
    swap_judgment: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Map anonymized left/right verdicts back to true versions & check swap consistency."""
    pair_id = orig_judgment["pair_id"]
    pair = next((p for p in session["pairs"] if p["pair_id"] == pair_id), None)
    if pair is None:
        raise KeyError(f"pair_id {pair_id!r} not found in sealed session.")

    def _resolve(verdict: str, mapping: dict[str, str]) -> str:
        if verdict in ("left", "right"):
            return mapping[verdict]
        return verdict  # "tie" or "indeterminate"

    orig_winner = _resolve(orig_judgment["winner"], pair["orig_mapping"])
    swap_winner: str | None = None
    position_consistent = True
    final_winner = orig_winner

    if swap_judgment is not None and "swap_mapping" in pair:
        swap_winner = _resolve(swap_judgment["winner"], pair["swap_mapping"])
        position_consistent = (orig_winner == swap_winner)
        if not position_consistent:
            # Position flip caused contradictory choice -> downgrade honestly to tie/indeterminate
            if "indeterminate" in (orig_winner, swap_winner):
                final_winner = "indeterminate"
            else:
                final_winner = "tie"

    def _remap_scores(j: dict[str, Any], mapping: dict[str, str]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        cs = j.get("candidate_scores", {})
        if isinstance(cs, dict):
            for side in ("left", "right"):
                if side in cs and side in mapping:
                    out[mapping[side]] = cs[side]
        return out

    return {
        "figure_id": session["figure_id"],
        "pair_id": pair_id,
        "review_protocol": session.get("review_protocol", "same_family_isolated_context"),
        "disclosure": session.get("disclosure", DEFAULT_DISCLOSURE),
        "orig_winner_unsealed": orig_winner,
        "swap_winner_unsealed": swap_winner,
        "position_consistent": position_consistent,
        "final_winner": final_winner,
        "scores_orig": _remap_scores(orig_judgment, pair["orig_mapping"]),
        "scores_swap": _remap_scores(swap_judgment, pair["swap_mapping"]) if (swap_judgment and "swap_mapping" in pair) else None,
        "data_integrity_ok": bool(orig_judgment.get("data_integrity_ok", True)),
        "evidence": orig_judgment.get("evidence", ""),
        "issues": orig_judgment.get("issues", []),
        "recommended_changes": orig_judgment.get("recommended_changes", []),
    }


def summarize_blind_results(unsealed_records: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate honest summary counts across all unsealed V0 vs V3 blind comparisons."""
    counts = {
        "total_comparisons": len(unsealed_records),
        "v3_clearly_better": 0,
        "v0_better": 0,
        "tie": 0,
        "indeterminate": 0,
        "position_inconsistent": 0,
        "data_issues": 0,
        "visual_issues": 0,
    }
    for rec in unsealed_records:
        fw = str(rec.get("final_winner", "indeterminate"))
        if fw.upper().startswith(("V1", "V2", "V3")):
            counts["v3_clearly_better"] += 1
        elif fw.upper().startswith("V0"):
            counts["v0_better"] += 1
        elif fw == "tie":
            counts["tie"] += 1
        else:
            counts["indeterminate"] += 1
        if rec.get("position_consistent") is False:
            counts["position_inconsistent"] += 1
        if rec.get("data_integrity_ok") is False:
            counts["data_issues"] += 1
        if rec.get("issues"):
            counts["visual_issues"] += 1
    denom = max(counts["total_comparisons"], 1)
    counts["v3_win_rate_pct"] = round(100.0 * counts["v3_clearly_better"] / denom, 1)
    protocols = [r.get("review_protocol") for r in unsealed_records if r.get("review_protocol")]
    disclosures = [r.get("disclosure") for r in unsealed_records if r.get("disclosure")]
    counts["review_protocol"] = protocols[0] if protocols else "same_family_isolated_context"
    counts["disclosure"] = disclosures[0] if disclosures else DEFAULT_DISCLOSURE
    return counts
