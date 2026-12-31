# Frequently asked questions

[Home](../README.md) · [Install](install.md) · [Tutorial](tutorial.md) · [简体中文](faq.zh-CN.md)

## Why is the command missing or showing another version?

Activate the environment used for [installation](install.md). Check which Python and package are running.

```sh
python -I -c "import sys, scifig_workflow as s; print(sys.executable, s.__version__, s.__file__)"
python -m pip show scifig-workflow
python -m scifig_workflow plot --help
```

The first command uses isolated mode, ignoring the current directory, user site packages and Python environment variables. If only the normal import fails, look for a local file called `scifig_workflow.py` or a directory of the same name. If both imports fail, confirm the interpreter with `python -c "import sys; print(sys.executable)"` and rerun `python -m pip install .` from the project root in that environment. The module form works even if the launcher is missing from PATH. Redact local paths before posting diagnostics.

## Why is my CSV rejected?

- Export a comma-delimited UTF-8 CSV with one unique, nonempty header per column. A UTF-8 BOM is accepted. Quote fields containing commas and keep the same number of fields in every row.
- Match case and spaces in headers. Use a decimal point and finite numbers. For a gap, leave y empty on a plain line plot. The text `NA` fails numeric validation.
- Check for duplicate or decreasing x within each line. Use scatter for repeated x. With `--log-y`, observed y and both bounds must be positive. Keep zeros on a linear axis when they are meaningful.
- A [gallery](gallery.md) case expects its own columns and may enforce a specific design. Start with its generated `data.csv` and read the case page. For arbitrary column names use `plot`.

## How do I fix missing Chinese characters?

The default DejaVu Sans has limited script coverage. List the families Matplotlib sees.

```sh
python -c "from matplotlib import font_manager as fm; print(sorted(fm.get_font_names()))"
```

Choose one installed family covering all labels and restart Python after installing fonts. For example, if Microsoft YaHei is listed, replace the [voltage example's](tutorial.md) axis options with `--font "Microsoft YaHei" --xlabel "时间 (s)" --ylabel "电压 (mV)"`. In Python, pass `font="Microsoft YaHei"` to `plot`. Check minus signs and units as well. For SVG delivery, send `outlined.svg` if preserving shapes matters more than editing text.

## Can I increase DPI to fix tiny lettering?

Increasing DPI adds pixels at the same physical size. Set the intended width when plotting and run `check` at the manuscript width. A 10 pt label at half width prints at 5 pt. Inspect the final document for crowding, legibility and correct values. See [checks](checks.md) and [journal guidance](journals.md).

## Why did the command succeed despite findings?

For completed checks and renders, exit code `0` allows warnings and manual review items. Code `1` indicates at least one finding of severity `error`. Argument and handled input errors return `2`. Review the JSON from `check` separately from the live checks in `manifest.json`. A successful run cannot establish that the analysis is valid.

## What should I keep or share?

Keep the input CSV, code version, manifest, actual command and font details together. The manifest records a hash of the input bytes. Changing line endings can change it. Replay instructions for user input use a placeholder such as `MY.csv`. Supply your own path and a fresh output directory. Font and library changes can affect rendering.

User CSV files stay outside the generated bundle. Manifests can still contain column names, titles, axis labels and diagnostic text. Review every file before sharing, including thumbnails and editable SVG text. The default gallery writes synthetic data. If the case directory contains `data.csv`, choose a new output root before supplying your own table.

From 0.2, add `--strict` to `plot`, `gallery` or `check` to return 1 for warnings as well. Manual items still require judgment. `verify` returns 1 for input, export, code or version mismatches. See the [tutorial](tutorial.md).
