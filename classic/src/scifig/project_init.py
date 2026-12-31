"""Create a project-local plot example and configuration."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .paths import PROJECT_ROOT

FIGURE_TEMPLATE_MD = """# Figure checklist

- Record the question, input files, units, transformations and experimental units.
- Include uncertainty definitions and independent sample counts.
- Inspect labels, contrast, legends and clipping at the intended physical size.
- Review source data, exported graphics and provenance together.
"""

EXAMPLE = '''"""Synthetic measurement example."""
from pathlib import Path
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from scifig import export_figure, setup_figure
from scifig.paths import get_project_settings


def main():
    stem = Path(__file__).resolve().with_suffix("")
    _, config, _ = get_project_settings(stem.parent)
    style = config["default_style"]
    x = np.linspace(0, 8, 41)
    y = 1 - np.exp(-x)
    data = stem.with_name("example_plot_data.csv")
    pd.DataFrame({"time_s": x, "response": y}).to_csv(data, index=False)
    fig, ax = setup_figure(width_mm=140, height_mm=84, style=style)
    ax.plot(x, y)
    ax.set(xlabel="Time (s)", ylabel="Response", title="Synthetic step response")
    export_figure(fig, stem, formats=["png", "svg", "pdf"], dpi=300,
                  script_path=__file__, data_files=data, style_name=style,
                  extra_meta={"synthetic_data": True})
    plt.close(fig)


if __name__ == "__main__":
    main()
'''


def init_project(
    project_dir: str | Path,
    project_name: str | None = None,
    default_style: str = "chinese_academic",
    journal: str = "chinese_academic",
    force: bool = False,
) -> dict[str, Any]:
    """Safely initialize a research project directory for SciFig Classic.

    Creates only project-local configuration and starter files (never copies
    the SciFig Classic repository):

    - ``<project_dir>/.scifig/config.yaml``
    - ``<project_dir>/.scifig/colors.yaml``
    - ``<project_dir>/figures/FIGURE_TEMPLATE.md``
    - ``<project_dir>/figures/example_plot.py``

    Existing files are skipped unless ``force=True``.

    Returns
    -------
    dict
        ``{"project_dir", "project_name", "default_style", "journal",
        "scifig_root", "created": [...], "skipped": [...], "files": {...}}``
    """
    target = Path(project_dir).expanduser()
    if target.exists() and not target.is_dir():
        raise ValueError(f"Project path exists and is not a directory: {target}")
    target = target.resolve()
    target.mkdir(parents=True, exist_ok=True)

    name = project_name or target.name
    created: list[str] = []
    skipped: list[str] = []
    files: dict[str, dict[str, str]] = {}

    def _write(rel_path: str, content: str) -> None:
        path = target / rel_path
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists() and not force:
            skipped.append(str(path))
            files[rel_path] = {"path": str(path), "status": "skipped"}
            return
        path.write_text(content, encoding="utf-8", newline="\n")
        created.append(str(path))
        files[rel_path] = {"path": str(path), "status": "created"}

    import yaml

    config = {"project_name": name, "default_style": default_style, "default_journal": journal}
    _write(".scifig/config.yaml", yaml.safe_dump(config, allow_unicode=True))
    _write(".scifig/colors.yaml", "semantic_defaults: {}\n")
    _write("figures/FIGURE_TEMPLATE.md", FIGURE_TEMPLATE_MD)
    _write("figures/example_plot.py", EXAMPLE)

    return {
        "project_dir": str(target),
        "project_name": name,
        "default_style": default_style,
        "journal": journal,
        "scifig_root": str(PROJECT_ROOT),
        "force": bool(force),
        "created": created,
        "skipped": skipped,
        "files": files,
    }


__all__ = ["init_project", "FIGURE_TEMPLATE_MD"]
