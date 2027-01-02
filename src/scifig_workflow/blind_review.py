"""Honest independent visual blind review harness (Core Upgrade 7).

Separates coordinator ground truth (``coordinator/sealed_key.json``) from
anonymized reviewer materials (``reviewer/Option_*.png``, equal-scale
``pair_*_orig.png`` / ``pair_*_swap.png``, and ``reviewer_prompt.json`` with
zero generator, model, candidate-ID, or prior-score leakage).

Honesty guarantees:
- Strips PNG text metadata when writing anonymized reviewer copies.
- Never fabricates reading-time metrics or synthetic reviewer scores.
- Returns ``visual_review_status="pending_visual_review"`` and ``passed=False``
  when no real vision model or human response has been submitted.
- Strictly rejects any response with ``image_inspected != True``.
- Explicitly audits original-vs-swapped presentation consistency to detect
  left/right position bias rather than hiding it.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timezone
import itertools
import json
from pathlib import Path
import random
import string
from typing import Any, Sequence

from PIL import Image, ImageDraw, ImageFont

from .provenance import digest

__all__ = [
    "DEFAULT_COMPREHENSION_TASKS",
    "prepare_blind_review",
    "summarize_blind_review",
]

DEFAULT_COMPREHENSION_TASKS: tuple[dict[str, str], ...] = (
    {
        "id": "research_question",
        "prompt": "What scientific question or central claim does the figure appear to answer?",
    },
    {
        "id": "main_comparisons",
        "prompt": "What are the primary methods, groups, or experimental conditions being compared?",
    },
    {
        "id": "best_method_and_conditions",
        "prompt": "Which method or condition performs best, and under what specific regime or conditions?",
    },
    {
        "id": "failures_and_exceptions",
        "prompt": "Where does the leading method fail, narrow its margin, or show exceptions/tradeoffs?",
    },
    {
        "id": "axes_and_uncertainty",
        "prompt": "What do the axes, units, and error bars/bands represent (e.g., SD, SEM, CI, IQR, or unspecified)?",
    },
    {
        "id": "denominator_and_scope",
        "prompt": "Are there any denominator, sample-size (n), missing-value, or scope ambiguities?",
    },
    {
        "id": "print_size_legibility",
        "prompt": "Are all labels, tick values, annotations, and lines legible at final print size without zooming?",
    },
    {
        "id": "legend_lookup_burden",
        "prompt": "How easy or difficult is it to match visual encodings (color, linestyle, marker, panels) to labels?",
    },
    {
        "id": "removable_visual_clutter",
        "prompt": "What visual clutter, redundant text, or non-data ink should be removed or moved to caption/table?",
    },
)


def _normalize_candidates(candidates: Any) -> list[dict[str, Any]]:
    if isinstance(candidates, dict) and isinstance(candidates.get("candidates"), list):
        items = candidates["candidates"]
    elif isinstance(candidates, dict) and all(isinstance(v, (str, Path)) for v in candidates.values()):
        items = [{"candidate_id": str(k), "preview_path": str(v)} for k, v in candidates.items()]
    elif isinstance(candidates, Sequence) and not isinstance(candidates, (str, bytes)):
        items = list(candidates)
    else:
        raise ValueError("candidates must be a sequence of candidate dicts, an {id: path} mapping, or generate_candidates() output.")

    if len(items) < 2:
        raise ValueError("Blind review requires at least 2 candidate figures.")

    normalized: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for idx, item in enumerate(items, 1):
        if not isinstance(item, dict):
            raise ValueError(f"Candidate at index {idx - 1} must be a dict.")
        cid = str(item.get("candidate_id") or item.get("id") or f"candidate_{idx:02d}").strip()
        if not cid or cid in seen_ids:
            raise ValueError(f"Duplicate or empty candidate_id: {cid!r}")
        seen_ids.add(cid)

        img_raw = item.get("image_path") or item.get("preview_path")
        if not img_raw and isinstance(item.get("artifacts"), dict):
            img_raw = item["artifacts"].get("composite_png") or item["artifacts"].get("figure_png")
        if not img_raw:
            raise ValueError(f"Candidate {cid!r} has no image_path or preview_path.")
        img_path = Path(img_raw).resolve()
        if not img_path.is_file():
            raise FileNotFoundError(f"Candidate {cid!r} image not found: {img_path}")

        # Keep generator metadata strictly inside coordinator/sealed_key.json.
        gen_meta = {
            k: item[k]
            for k in (
                "design_name",
                "rationale",
                "generator",
                "model",
                "structural_fingerprint",
                "spec",
                "live_audit_issue_count",
                "scores",
            )
            if k in item
        }
        normalized.append({
            "candidate_id": cid,
            "image_path": img_path,
            "generator_metadata": gen_meta,
        })
    return normalized


def _strip_png_and_save(src: Path, dst: Path) -> tuple[tuple[int, int], str]:
    """Write a clean white-flattened RGB PNG with all PNG text/metadata chunks stripped."""
    with Image.open(src) as im:
        if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
            rgba = im.convert("RGBA")
            bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
            rgb = Image.alpha_composite(bg, rgba).convert("RGB")
        else:
            rgb = im.convert("RGB")
        # Recreating from raw pixel buffer guarantees zero inherited info/text chunks.
        clean = Image.frombytes("RGB", rgb.size, rgb.tobytes())
        clean.save(dst, format="PNG", compress_level=1)
        size = clean.size
    return size, digest(dst.read_bytes())


def _load_neutral_font(size_px: int) -> ImageFont.ImageFont | ImageFont.FreeTypeFont:
    for name in ("DejaVuSans-Bold.ttf", "DejaVuSans.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(name, size_px)
        except OSError:
            continue
    return ImageFont.load_default()


def _make_equal_scale_pair(
    left_path: Path,
    right_path: Path,
    left_label: str,
    right_label: str,
    out_path: Path,
) -> Path:
    """Compose two anonymized PNGs side-by-side at EQUAL physical display width on white."""
    with Image.open(left_path) as l_im, Image.open(right_path) as r_im:
        left_rgb = l_im.convert("RGB")
        right_rgb = r_im.convert("RGB")

        # Match panel width so neither candidate receives an unfair visual scale advantage.
        panel_w = max(left_rgb.width, right_rgb.width)
        if left_rgb.width != panel_w:
            new_h = max(1, round(left_rgb.height * panel_w / left_rgb.width))
            left_rgb = left_rgb.resize((panel_w, new_h), Image.Resampling.LANCZOS)
        if right_rgb.width != panel_w:
            new_h = max(1, round(right_rgb.height * panel_w / right_rgb.width))
            right_rgb = right_rgb.resize((panel_w, new_h), Image.Resampling.LANCZOS)

        panel_h = max(left_rgb.height, right_rgb.height)
        pad = max(24, panel_w // 28)
        gutter = max(28, panel_w // 22)
        header_h = max(44, panel_w // 18)

        total_w = pad * 2 + panel_w * 2 + gutter
        total_h = pad * 2 + header_h + panel_h
        canvas = Image.new("RGB", (total_w, total_h), (255, 255, 255))
        draw = ImageDraw.Draw(canvas)
        font = _load_neutral_font(max(18, header_h // 2))

        left_x = pad
        right_x = pad + panel_w + gutter
        body_y = pad + header_h

        for x0, lbl in ((left_x, left_label), (right_x, right_label)):
            bbox = draw.textbbox((0, 0), lbl, font=font)
            tw = bbox[2] - bbox[0]
            th = bbox[3] - bbox[1]
            draw.text(
                (x0 + (panel_w - tw) // 2, pad + max(0, (header_h - th) // 2 - 2)),
                lbl,
                fill=(17, 24, 39),
                font=font,
            )

        canvas.paste(left_rgb, (left_x, body_y))
        canvas.paste(right_rgb, (right_x, body_y))

        # Subtle neutral divider line separating the two panels.
        div_x = pad + panel_w + gutter // 2
        draw.line([(div_x, pad), (div_x, total_h - pad)], fill=(203, 213, 225), width=2)

        clean = Image.frombytes("RGB", canvas.size, canvas.tobytes())
        clean.save(out_path, format="PNG", compress_level=1)
    return out_path


def _option_letters(n: int) -> list[str]:
    if n <= 26:
        return list(string.ascii_uppercase[:n])
    return [f"{string.ascii_uppercase[i // 26 - 1] if i >= 26 else ''}{string.ascii_uppercase[i % 26]}" for i in range(n)]


def prepare_blind_review(
    candidates: Any,
    *,
    out_dir: str | Path,
    figure_id: str = "figure",
    tasks: Sequence[dict[str, str]] | None = None,
    seed: int = 42,
    include_swap: bool = True,
) -> dict[str, Any]:
    """Build strictly isolated coordinator and anonymized reviewer blind-review folders.

    - ``coordinator/sealed_key.json`` stores the ground-truth candidate mapping,
      source hashes, generator metadata, and pair orderings.
    - ``reviewer/`` contains ONLY anonymized ``Option_A.png``, ``Option_B.png``, ...,
      equal-scale side-by-side ``pair_*_orig.png`` and ``pair_*_swap.png`` images
      (with all PNG text metadata stripped), and ``reviewer_prompt.json`` with zero
      candidate-ID, generator, model, or score leakage.
    """
    norm = _normalize_candidates(candidates)
    out = Path(out_dir).resolve()
    coordinator_dir = out / "coordinator"
    reviewer_dir = out / "reviewer"
    coordinator_dir.mkdir(parents=True, exist_ok=True)
    reviewer_dir.mkdir(parents=True, exist_ok=True)

    rng = random.Random(seed)
    shuffled = list(norm)
    rng.shuffle(shuffled)

    letters = _option_letters(len(shuffled))
    option_to_candidate: dict[str, dict[str, Any]] = {}
    option_files_rel: dict[str, str] = {}
    option_files_abs: dict[str, str] = {}

    for letter, cand in zip(letters, shuffled, strict=True):
        opt_label = f"Option {letter}"
        filename = f"Option_{letter}.png"
        dst = reviewer_dir / filename
        size_px, anon_sha = _strip_png_and_save(cand["image_path"], dst)
        src_sha = digest(cand["image_path"].read_bytes())

        option_to_candidate[opt_label] = {
            "option_letter": letter,
            "candidate_id": cand["candidate_id"],
            "source_image_path": str(cand["image_path"]),
            "source_sha256": src_sha,
            "anonymized_file": filename,
            "anonymized_sha256": anon_sha,
            "pixel_size": list(size_px),
            "generator_metadata": cand["generator_metadata"],
        }
        option_files_rel[opt_label] = filename
        option_files_abs[opt_label] = str(dst)

    sealed_pairs: list[dict[str, Any]] = []
    reviewer_pairs: list[dict[str, Any]] = []
    pair_files_abs: list[str] = []

    for letter_a, letter_b in itertools.combinations(letters, 2):
        opt_a = f"Option {letter_a}"
        opt_b = f"Option {letter_b}"
        pair_id = f"pair_{letter_a}_vs_{letter_b}"

        orig_name = f"{pair_id}_orig.png"
        orig_path = reviewer_dir / orig_name
        _make_equal_scale_pair(
            reviewer_dir / option_files_rel[opt_a],
            reviewer_dir / option_files_rel[opt_b],
            opt_a,
            opt_b,
            orig_path,
        )
        pair_files_abs.append(str(orig_path))

        swap_name: str | None = None
        if include_swap:
            swap_name = f"{pair_id}_swap.png"
            swap_path = reviewer_dir / swap_name
            _make_equal_scale_pair(
                reviewer_dir / option_files_rel[opt_b],
                reviewer_dir / option_files_rel[opt_a],
                opt_b,
                opt_a,
                swap_path,
            )
            pair_files_abs.append(str(swap_path))

        pair_record = {
            "pair_id": pair_id,
            "options": [opt_a, opt_b],
            "orig_image": orig_name,
            "orig_left": opt_a,
            "orig_right": opt_b,
            "swap_image": swap_name,
            "swap_left": opt_b if include_swap else None,
            "swap_right": opt_a if include_swap else None,
        }
        reviewer_pairs.append(pair_record)
        sealed_pairs.append({
            **pair_record,
            "orig_left_candidate_id": option_to_candidate[opt_a]["candidate_id"],
            "orig_right_candidate_id": option_to_candidate[opt_b]["candidate_id"],
        })

    task_list = list(tasks) if tasks is not None else [dict(t) for t in DEFAULT_COMPREHENSION_TASKS]

    sealed_key = {
        "schema": "scifig.blind_review_sealed_key/4.0",
        "figure_id": figure_id,
        "seed": seed,
        "include_swap": bool(include_swap),
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "option_to_candidate": option_to_candidate,
        "pairs": sealed_pairs,
    }
    sealed_key_path = coordinator_dir / "sealed_key.json"
    sealed_key_path.write_text(
        json.dumps(sealed_key, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    reviewer_prompt = {
        "schema": "scifig.blind_review_prompt/4.0",
        "figure_id": figure_id,
        "instructions": [
            "Inspect the anonymized PNG files directly with a vision-capable model or human eyes.",
            "Set image_inspected=true ONLY after visually viewing the rendered images.",
            "Do not guess design origins or fabricate reading-time metrics.",
            "Answer all comprehension tasks with concrete visual evidence and list specific deductions.",
            "Evaluate both original and swapped side-by-side presentations when provided.",
        ],
        "options": list(option_files_rel.keys()),
        "option_files": option_files_rel,
        "pairs": reviewer_pairs,
        "comprehension_tasks": task_list,
        "allowed_preferences": list(option_files_rel.keys()) + ["tie", "indeterminate"],
        "response_schema": {
            "reviewer_model": "Actual model identifier or human role (e.g. 'human:domain_expert')",
            "image_inspected": "boolean (MUST be true)",
            "pair_id": "optional pair identifier (e.g. 'pair_A_vs_B')",
            "presentation": "optional 'orig' | 'swap' | 'single'",
            "comprehension_answers": "dict mapping task id -> answer grounded in visible pixels",
            "rubric_scores": "optional dict mapping option -> numeric score or rubric dimension -> score",
            "preference": "one of allowed_preferences",
            "swap_preference": "optional preference recorded on the swapped presentation",
            "evidence": "non-empty list of concrete visual observations supporting the preference",
            "deductions": "list of concrete visual defects or deductions observed",
        },
    }
    reviewer_prompt_path = reviewer_dir / "reviewer_prompt.json"
    reviewer_prompt_path.write_text(
        json.dumps(reviewer_prompt, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    return {
        "figure_id": figure_id,
        "coordinator_dir": str(coordinator_dir),
        "reviewer_dir": str(reviewer_dir),
        "sealed_key_path": str(sealed_key_path),
        "reviewer_prompt_path": str(reviewer_prompt_path),
        "option_count": len(option_files_abs),
        "option_files": option_files_abs,
        "pair_files": pair_files_abs,
        "include_swap": bool(include_swap),
    }


def _validate_preference(value: Any, valid_options: set[str], field_name: str = "preference") -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Missing or invalid {field_name}: must be one of {sorted(valid_options | {'tie', 'indeterminate'})}.")
    cleaned = value.strip()
    allowed = valid_options | {"tie", "indeterminate"}
    if cleaned not in allowed:
        raise ValueError(f"Invalid {field_name} {cleaned!r}; choose from {sorted(allowed)}.")
    return cleaned


def _validate_response(resp: Any, valid_options: set[str], index: int) -> dict[str, Any]:
    if not isinstance(resp, dict):
        raise ValueError(f"Response[{index}] must be a dict.")

    reviewer_model = resp.get("reviewer_model")
    if not isinstance(reviewer_model, str) or not reviewer_model.strip():
        raise ValueError(f"Response[{index}] rejected: non-empty 'reviewer_model' is required.")

    if resp.get("image_inspected") is not True:
        raise ValueError(
            f"Response[{index}] from {reviewer_model!r} rejected: 'image_inspected' must be strictly True "
            "(blind review cannot accept uninspected or text-only judgments)."
        )

    answers = resp.get("comprehension_answers")
    if not isinstance(answers, dict) or not answers or not any(
        isinstance(v, str) and v.strip() for v in answers.values()
    ):
        raise ValueError(
            f"Response[{index}] from {reviewer_model!r} rejected: non-empty 'comprehension_answers' dict is required."
        )

    preference = _validate_preference(resp.get("preference"), valid_options, "preference")

    swap_pref_raw = resp.get("swap_preference")
    swap_pref = (
        _validate_preference(swap_pref_raw, valid_options, "swap_preference")
        if swap_pref_raw is not None
        else None
    )

    evidence_raw = resp.get("evidence")
    if isinstance(evidence_raw, str) and evidence_raw.strip():
        evidence = [evidence_raw.strip()]
    elif isinstance(evidence_raw, list) and any(isinstance(e, str) and e.strip() for e in evidence_raw):
        evidence = [str(e).strip() for e in evidence_raw if isinstance(e, str) and e.strip()]
    else:
        raise ValueError(
            f"Response[{index}] from {reviewer_model!r} rejected: non-empty 'evidence' is required."
        )

    if "deductions" not in resp or not isinstance(resp["deductions"], (list, dict)):
        raise ValueError(
            f"Response[{index}] from {reviewer_model!r} rejected: 'deductions' (list or dict) is required."
        )
    deductions = resp["deductions"]

    rubric_scores = resp.get("rubric_scores")
    if rubric_scores is not None and not isinstance(rubric_scores, dict):
        raise ValueError(
            f"Response[{index}] from {reviewer_model!r} rejected: 'rubric_scores' must be a dict when supplied."
        )

    presentation = str(resp.get("presentation") or "single").strip().lower()
    if presentation not in ("orig", "swap", "single"):
        raise ValueError(
            f"Response[{index}] from {reviewer_model!r} rejected: presentation must be 'orig', 'swap', or 'single'."
        )

    reviewer_id = str(resp.get("reviewer_id") or reviewer_model).strip()
    pair_id = str(resp.get("pair_id") or "default_pair").strip()

    return {
        "index": index,
        "reviewer_id": reviewer_id,
        "reviewer_model": reviewer_model.strip(),
        "capability_disclosure": resp.get("capability_disclosure"),
        "image_inspected": True,
        "pair_id": pair_id,
        "presentation": presentation,
        "comprehension_answers": dict(answers),
        "rubric_scores": rubric_scores,
        "preference": preference,
        "swap_preference": swap_pref,
        "evidence": evidence,
        "deductions": deductions,
    }


def _unseal_choice(choice: str, opt_map: dict[str, dict[str, Any]]) -> str:
    if choice in ("tie", "indeterminate"):
        return choice
    return opt_map[choice]["candidate_id"]


def summarize_blind_review(
    sealed_key_path: str | Path,
    responses: Sequence[dict[str, Any]] | None,
    *,
    reviewer_disclosures: Sequence[dict[str, Any] | str] | None = None,
    strict: bool = True,
) -> dict[str, Any]:
    """Unseal, audit swap consistency, and honestly aggregate independent blind reviews.

    - If ``responses`` is empty, returns ``visual_review_status="pending_visual_review"``,
      ``passed=False``, and ``winner=None`` (never fabricates a pass or scores).
    - Rejects any response with ``image_inspected != True`` (raises ``ValueError``
      when ``strict=True``, or quarantines into ``rejected_responses`` when ``strict=False``).
    - Detects original-vs-swapped left/right position bias and downgrades inconsistent
      pairs instead of counting biased votes.
    """
    key_path = Path(sealed_key_path).resolve()
    if not key_path.is_file():
        raise FileNotFoundError(f"Sealed key not found: {key_path}")
    sealed = json.loads(key_path.read_text(encoding="utf-8"))
    opt_map: dict[str, dict[str, Any]] = sealed.get("option_to_candidate", {})
    if not opt_map:
        raise ValueError(f"Sealed key {key_path} contains no option_to_candidate mapping.")
    valid_options = set(opt_map.keys())
    candidate_ids = [v["candidate_id"] for v in opt_map.values()]
    cand_to_opt = {v["candidate_id"]: opt for opt, v in opt_map.items()}

    disclosures: list[Any] = list(reviewer_disclosures or [])

    if not responses:
        return {
            "schema": "scifig.blind_review_summary/4.0",
            "figure_id": sealed.get("figure_id"),
            "sealed_key_path": str(key_path),
            "visual_review_status": "pending_visual_review",
            "passed": False,
            "winner": None,
            "winner_option": None,
            "message": (
                "Pending independent visual review: no vision-capable model or human reviewer "
                "has visually inspected the anonymized figures yet."
            ),
            "reviewer_count": 0,
            "valid_response_count": 0,
            "rejected_responses": [],
            "candidate_tally": {cid: 0 for cid in candidate_ids},
            "tie_count": 0,
            "indeterminate_count": 0,
            "swap_consistency": {
                "checked_pairs": 0,
                "consistent_pairs": 0,
                "inconsistent_pairs": 0,
                "consistency_rate": None,
                "position_bias_detected": False,
                "details": [],
            },
            "consensus": None,
            "disagreements": [],
            "unsealed_responses": [],
            "reviewer_disclosures": disclosures,
        }

    valid: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    for idx, raw_resp in enumerate(responses):
        try:
            valid.append(_validate_response(raw_resp, valid_options, idx))
        except ValueError as exc:
            if strict:
                raise
            rejected.append({
                "index": idx,
                "reason": str(exc),
                "reviewer_model": raw_resp.get("reviewer_model") if isinstance(raw_resp, dict) else None,
            })

    if not valid:
        return {
            "schema": "scifig.blind_review_summary/4.0",
            "figure_id": sealed.get("figure_id"),
            "sealed_key_path": str(key_path),
            "visual_review_status": "pending_visual_review",
            "passed": False,
            "winner": None,
            "winner_option": None,
            "message": "All submitted responses were rejected; valid visual inspection is still required.",
            "reviewer_count": 0,
            "valid_response_count": 0,
            "rejected_responses": rejected,
            "candidate_tally": {cid: 0 for cid in candidate_ids},
            "tie_count": 0,
            "indeterminate_count": 0,
            "swap_consistency": {
                "checked_pairs": 0,
                "consistent_pairs": 0,
                "inconsistent_pairs": 0,
                "consistency_rate": None,
                "position_bias_detected": False,
                "details": [],
            },
            "consensus": None,
            "disagreements": [],
            "unsealed_responses": [],
            "reviewer_disclosures": disclosures,
        }

    # Unseal every valid response.
    unsealed_responses: list[dict[str, Any]] = []
    for r in valid:
        unsealed_pref = _unseal_choice(r["preference"], opt_map)
        unsealed_swap = _unseal_choice(r["swap_preference"], opt_map) if r["swap_preference"] else None
        unsealed_responses.append({
            **r,
            "unsealed_preference": unsealed_pref,
            "unsealed_swap_preference": unsealed_swap,
        })

    # Detect original-vs-swap consistency across both paired records and inline swap_preference.
    swap_details: list[dict[str, Any]] = []
    paired_groups: dict[tuple[str, str], dict[str, dict[str, Any]]] = defaultdict(dict)
    consumed_indices: set[int] = set()
    effective_votes: list[dict[str, Any]] = []

    for rec in unsealed_responses:
        if rec["unsealed_swap_preference"] is not None:
            consistent = rec["unsealed_preference"] == rec["unsealed_swap_preference"]
            swap_details.append({
                "reviewer_id": rec["reviewer_id"],
                "reviewer_model": rec["reviewer_model"],
                "pair_id": rec["pair_id"],
                "orig_choice": rec["unsealed_preference"],
                "swap_choice": rec["unsealed_swap_preference"],
                "consistent": consistent,
            })
            effective_votes.append({
                "reviewer_id": rec["reviewer_id"],
                "reviewer_model": rec["reviewer_model"],
                "pair_id": rec["pair_id"],
                "choice": rec["unsealed_preference"] if consistent else "indeterminate",
                "swap_consistent": consistent,
            })
            consumed_indices.add(rec["index"])
        elif rec["presentation"] in ("orig", "swap"):
            paired_groups[(rec["reviewer_id"], rec["pair_id"])][rec["presentation"]] = rec

    for (rev_id, pair_id), pres_map in paired_groups.items():
        if "orig" in pres_map and "swap" in pres_map:
            r_orig = pres_map["orig"]
            r_swap = pres_map["swap"]
            consistent = r_orig["unsealed_preference"] == r_swap["unsealed_preference"]
            swap_details.append({
                "reviewer_id": rev_id,
                "reviewer_model": r_orig["reviewer_model"],
                "pair_id": pair_id,
                "orig_choice": r_orig["unsealed_preference"],
                "swap_choice": r_swap["unsealed_preference"],
                "consistent": consistent,
            })
            effective_votes.append({
                "reviewer_id": rev_id,
                "reviewer_model": r_orig["reviewer_model"],
                "pair_id": pair_id,
                "choice": r_orig["unsealed_preference"] if consistent else "indeterminate",
                "swap_consistent": consistent,
            })
            consumed_indices.add(r_orig["index"])
            consumed_indices.add(r_swap["index"])

    for rec in unsealed_responses:
        if rec["index"] not in consumed_indices:
            effective_votes.append({
                "reviewer_id": rec["reviewer_id"],
                "reviewer_model": rec["reviewer_model"],
                "pair_id": rec["pair_id"],
                "choice": rec["unsealed_preference"],
                "swap_consistent": None,
            })

    checked_pairs = len(swap_details)
    consistent_pairs = sum(1 for d in swap_details if d["consistent"])
    inconsistent_pairs = checked_pairs - consistent_pairs
    position_bias_detected = inconsistent_pairs > 0

    tally: dict[str, int] = {cid: 0 for cid in candidate_ids}
    tie_count = 0
    indeterminate_count = 0
    for vote in effective_votes:
        ch = vote["choice"]
        if ch == "tie":
            tie_count += 1
        elif ch == "indeterminate":
            indeterminate_count += 1
        else:
            tally[ch] = tally.get(ch, 0) + 1

    # Determine winner honestly without breaking ties arbitrarily.
    ranked = sorted(tally.items(), key=lambda kv: (-kv[1], kv[0]))
    top_votes = ranked[0][1] if ranked else 0
    top_candidates = [cid for cid, count in ranked if count == top_votes and count > 0]
    winner = top_candidates[0] if len(top_candidates) == 1 else None
    winner_option = cand_to_opt.get(winner) if winner else None

    decisive_votes = [v["choice"] for v in effective_votes if v["choice"] not in ("tie", "indeterminate")]
    unique_decisive = set(decisive_votes)
    total_votes = len(effective_votes)
    if not decisive_votes:
        consensus = "indeterminate"
    elif len(unique_decisive) == 1 and len(decisive_votes) == total_votes:
        consensus = "unanimous"
    elif winner is not None and tally[winner] > total_votes / 2.0:
        consensus = "majority"
    else:
        consensus = "split"

    disagreements: list[dict[str, Any]] = []
    if len(unique_decisive) > 1 or (decisive_votes and (tie_count > 0 or indeterminate_count > 0)):
        vote_summary = Counter(v["choice"] for v in effective_votes)
        disagreements.append({
            "type": "preference_disagreement",
            "vote_distribution": dict(vote_summary),
            "reviewers": [
                {"reviewer_id": v["reviewer_id"], "reviewer_model": v["reviewer_model"], "choice": v["choice"]}
                for v in effective_votes
            ],
        })
    for d in swap_details:
        if not d["consistent"]:
            disagreements.append({
                "type": "swap_position_bias",
                "reviewer_id": d["reviewer_id"],
                "reviewer_model": d["reviewer_model"],
                "pair_id": d["pair_id"],
                "orig_choice": d["orig_choice"],
                "swap_choice": d["swap_choice"],
            })

    # Collect truthful model & capability disclosures for every reviewer.
    recorded_disclosures = list(disclosures)
    seen_models: set[tuple[str, str]] = set()
    for rec in unsealed_responses:
        pair_key = (rec["reviewer_id"], rec["reviewer_model"])
        if pair_key not in seen_models:
            seen_models.add(pair_key)
            recorded_disclosures.append({
                "reviewer_id": rec["reviewer_id"],
                "reviewer_model": rec["reviewer_model"],
                "image_inspected": True,
                "capability_disclosure": rec["capability_disclosure"] or "visual_inspection_confirmed",
            })

    if checked_pairs > 0 and consistent_pairs == 0:
        status = "position_bias_invalidated"
        passed = False
    elif position_bias_detected:
        status = "completed_with_position_bias"
        passed = winner is not None
    elif winner is None and tie_count > 0:
        status = "inconclusive_tie"
        passed = False
    elif winner is None:
        status = "indeterminate"
        passed = False
    else:
        status = "completed"
        passed = True

    return {
        "schema": "scifig.blind_review_summary/4.0",
        "figure_id": sealed.get("figure_id"),
        "sealed_key_path": str(key_path),
        "visual_review_status": status,
        "passed": passed,
        "winner": winner,
        "winner_option": winner_option,
        "reviewer_count": len({r["reviewer_id"] for r in unsealed_responses}),
        "valid_response_count": len(unsealed_responses),
        "rejected_responses": rejected,
        "candidate_tally": tally,
        "tie_count": tie_count,
        "indeterminate_count": indeterminate_count,
        "swap_consistency": {
            "checked_pairs": checked_pairs,
            "consistent_pairs": consistent_pairs,
            "inconsistent_pairs": inconsistent_pairs,
            "consistency_rate": round(consistent_pairs / checked_pairs, 4) if checked_pairs else None,
            "position_bias_detected": position_bias_detected,
            "details": swap_details,
        },
        "consensus": consensus,
        "disagreements": disagreements,
        "effective_votes": effective_votes,
        "unsealed_responses": unsealed_responses,
        "reviewer_disclosures": recorded_disclosures,
    }
