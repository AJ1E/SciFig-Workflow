# SciFig Classic

[简体中文](README.zh-CN.md)

An optional standalone Python package for local scientific figures. The distribution is **scifig-workflow-classic 3.1.0.post1**, the import is **scifig** (module version 3.1.0), and the command is **scifig-classic**. Install it in a dedicated environment to avoid conflicts with other packages using the same import.

## First plot

Use Python 3.11 or later. From this directory in an activated virtual environment, run

~~~sh
python -m pip install .
scifig-classic doctor
scifig-classic list
scifig-classic list --styles
scifig-classic plot 01 --out figures/response --formats png,svg,pdf --dpi 300
~~~

Most example labels are Chinese. Install a CJK font such as Noto Sans CJK SC before rendering. Check the actual text on your system, particularly when using serif themes. Fonts are not bundled.

The last command creates three graphics and a **response.meta.json** sidecar containing dimensions, input/output hashes and diagnostics. Use a new output stem to avoid overwriting previous exports. Prefixes 01–48 and full IDs both work. All 43 example CSVs contain simulated data. Templates 36–40 are fixed illustrations. Their five editable Draw.io files and the DOT sources for 36 and 39 are separate from the Matplotlib rendering code.

## Adapting the examples

~~~sh
scifig-classic init --project demo
python demo/figures/example_plot.py
scifig-classic gallery --render
scifig-classic tokens validate
scifig-classic tokens compile --out-dir compiled
~~~

The gallery command renders 48 previews and creates **gallery/index.html**. Omit **--render** to rebuild the searchable index without regenerating images. Keep the previews directory with the HTML. The gallery shows each script and its expected input columns. To find the installed templates, run

~~~sh
python -c "import scifig; print(scifig.TEMPLATES_DIR)"
~~~

Copy the template and its CSV to a working directory for customization. Match the sample columns, units and grouping before using **--data**. For example, template 01 expects **time_s**, **response_mV** and **threshold_mV** and uses the first threshold. Check and adapt hard-coded labels, limits and assumptions. A successful render does not validate the analysis.

~~~sh
scifig-classic plot 01_single_line --data measurements.csv --style academic_default --out figures/measurement
~~~

The 11 themes use local design defaults. Venue names describe visual inspiration. Check the current submission instructions separately. For Python code, **scifig.style_context(name)** restores Matplotlib settings on exit. **use_style** and **setup_figure** change the current process's plot settings. Local overrides are read from **.scifig/** in the working directory or its parents. Use trusted projects and scripts.

The built-in categorical palettes use SciFig colors. External colormaps are requested by name at runtime. The optional tol-colors package supplies palettes such as **tol.bright**. Color-vision previews use the colorspacious implementation of Machado et al. (2009). The **colorblind_friendly** style ID is retained for compatibility and pairs colors with different line patterns. Check distinctions at the final size and in grayscale. A preview cannot certify accessibility.

## Scope and licenses

- SciFig Classic code and bundled examples are covered by the [MIT license](LICENSE). Dependencies, fonts, external tools and user assets retain their own licenses.
- Plotting and basic PDF export work offline after installation. The package performs no automatic updates. **python -m pip install ".[pdf]"** adds PyMuPDF for PDF inspection and some conversions. PyMuPDF and MuPDF use AGPL or commercial licensing. Check [Artifex licensing](https://artifex.com/licensing/) before use, distribution or network deployment. Installing this extra grants no commercial license.
- **.[palettes]** adds optional color and style libraries. Some diagram and conversion commands require separate tools such as Inkscape, D2, Graphviz, Typst or Draw.io. Supply external resources yourself. External compilers can download packages depending on the input and tool settings. No SVG library, Typst packages, paper database or document profiles are bundled.
- Optional document modules remain available to developers. **.[documents]** installs Python helpers. Setting **SCIFIG_CLASSIC_DOCUMENTS=1** exposes experimental commands. **SCIFIG_TEXLIVE_BASE** optionally points to a TeX Live root or parent of year directories. These integrations may need separate software or the PDF extra. Native Word and TeX workflows have not been validated here.
- Inspect reports and metadata before sharing. Audit reports can contain local paths. Scores and checks require human review.

## Verification

~~~sh
python -m pip install ".[test]"
python -m pytest -q -m "not render"
python -m pytest -q -m render
~~~

The first group checks installed resources, all 11 styles, tokens, project creation, gallery indexing and custom input. The second renders every template to PNG, SVG and PDF at 100 DPI and verifies the output hashes and file formats. The wheel was exercised outside the source tree on Windows with CPython 3.12.10. Other platforms, external renderers, document integrations and visual quality across every style/template combination remain unverified.
