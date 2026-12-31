"""Domain-specific scientific visualization modules for SciFig Classic.

Provides lightweight, publication-grade visualization primitives and statistical
consistency helpers across five research domains without bloating the core
Python environment with heavy 3D engines:

- :mod:`scifig.domains.kalman` — NEES/NIS exact chi-square consistency tests,
  innovation whiteness ACF, 2D error ellipses, 3D error ellipsoids, and
  explicit separation of model covariance vs. Monte Carlo empirical spread.
- :mod:`scifig.domains.federated` — Multi-seed FL convergence with client
  participation rate, worst-10% fairness & Jain index, Dirichlet Non-IID
  matrices, and uplink MB communication-cost vs. accuracy curves.
- :mod:`scifig.domains.timeseries` — Multi-track shared-x anomaly timelines,
  rolling causal window & data-visibility boundary shading, score/threshold
  distributions, and event-aligned error profiles.
- :mod:`scifig.domains.control_viz` — ``python-control`` wrappers styled with
  SciFig design tokens for Bode magnitude/phase with margins, Nyquist plots,
  state-space phase portraits, and multi-controller step comparisons.
- :mod:`scifig.domains.robotics` — Native Matplotlib 3D SE(3) pose triads,
  3D trajectories with 2D shadow projections, depth-colored point clouds +
  planned/executed path overlays, embodied AI action filmstrips synced with
  telemetry curves, and optional external PyVista/Open3D/Rerun/Blender hooks.
"""

from __future__ import annotations

from . import control_viz, federated, kalman, robotics, timeseries
from .control_viz import (
    compute_bode_nyquist,
    plot_bode,
    plot_nyquist,
    plot_phase_portrait,
    plot_step_responses,
)
from .federated import (
    compute_jains_fairness,
    plot_comm_cost_accuracy,
    plot_dirichlet_non_iid,
    plot_fl_convergence_with_fairness,
    summarize_fl_seeds,
    worst_k_percent_mean,
)
from .kalman import (
    chi2_consistency_bounds,
    compute_nees,
    compute_nis,
    innovation_acf,
    plot_3d_shadow_projection,
    plot_covariance_vs_empirical_spread,
    plot_error_ellipse,
    plot_error_ellipsoid,
    plot_innovation_acf,
    plot_nees_nis,
)
from .robotics import (
    euler_zyx_to_rotmat,
    list_optional_3d_backends,
    plot_3d_trajectory_with_shadow,
    plot_action_filmstrip_with_telemetry,
    plot_pointcloud_path,
    plot_se3_frame,
    rodrigues_to_rotmat,
    se3_matrix,
    style_axes_3d,
)
from .timeseries import (
    detect_contiguous_spans,
    plot_event_aligned_profile,
    plot_multitrack_anomaly_timeline,
    plot_score_distribution_threshold,
)

__all__ = [
    # submodules
    "kalman",
    "federated",
    "timeseries",
    "control_viz",
    "robotics",
    # kalman
    "chi2_consistency_bounds",
    "compute_nees",
    "compute_nis",
    "innovation_acf",
    "plot_nees_nis",
    "plot_innovation_acf",
    "plot_error_ellipse",
    "plot_error_ellipsoid",
    "plot_3d_shadow_projection",
    "plot_covariance_vs_empirical_spread",
    # federated
    "compute_jains_fairness",
    "worst_k_percent_mean",
    "summarize_fl_seeds",
    "plot_fl_convergence_with_fairness",
    "plot_dirichlet_non_iid",
    "plot_comm_cost_accuracy",
    # timeseries
    "detect_contiguous_spans",
    "plot_multitrack_anomaly_timeline",
    "plot_score_distribution_threshold",
    "plot_event_aligned_profile",
    # control_viz
    "compute_bode_nyquist",
    "plot_bode",
    "plot_nyquist",
    "plot_phase_portrait",
    "plot_step_responses",
    # robotics
    "rodrigues_to_rotmat",
    "euler_zyx_to_rotmat",
    "se3_matrix",
    "style_axes_3d",
    "plot_se3_frame",
    "plot_3d_trajectory_with_shadow",
    "plot_pointcloud_path",
    "plot_action_filmstrip_with_telemetry",
    "list_optional_3d_backends",
]
