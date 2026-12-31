"""SciFig v3.0 Golden Regression Benchmark Suite (22 deterministic cases)."""
from __future__ import annotations

from .cases import GOLDEN_CASES, GoldenCaseResult, build_golden_case, list_golden_case_ids

__all__ = [
    "GOLDEN_CASES",
    "GoldenCaseResult",
    "build_golden_case",
    "list_golden_case_ids",
]
