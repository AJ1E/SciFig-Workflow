# Install SciFig Workflow

[Home](../README.md) · [Tutorial](tutorial.md) · [FAQ](faq.md) · [简体中文](install.zh-CN.md)

Use Git and Python 3.11 or newer with `venv` and pip. The steps below install the local checkout. Pip may need network access for build tools and dependencies. Plotting runs locally without a display.

## Get the source

```sh
git clone --branch v4.0.0 https://github.com/AJ1E/SciFig-Workflow.git
cd SciFig-Workflow
```

To reproduce an earlier release, substitute `v0.3.0`, `v0.2.0` or `v0.1.0` for the tag. If you already downloaded the source, open the project directory containing the top-level `pyproject.toml` and skip the clone.

## Choose your shell

### Windows PowerShell

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install .
```

Use the launcher flag for your installed version, for example `-3.12`. If PowerShell blocks activation, stay in the project directory and replace `python` with `.\.venv\Scripts\python.exe` in the installation and verification commands. Replace `scifig-workflow` with `.\.venv\Scripts\python.exe -m scifig_workflow`.

### macOS or Linux

```sh
python3 --version
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
```

## Verify the installation

```sh
python -m pip check
python -I -m scifig_workflow --version
scifig-workflow list
```

Tag `v4.0.0` reports `4.0.0`. The list shows 21 gallery cases, 18 generic CSV plot kinds, 26 task-selector catalog types, and 10 themes (`paper`, `mono`, `talk`, plus 7 academic venue styles). Run `scifig-sync status` and `scifig-sync doctor` from a repository checkout to verify active paths, skills and optional toolchains. For a missing command or an unexpected version, use the [environment diagnostic](faq.md). In a new terminal, repeat just the activation step before running the [CSV tutorial](tutorial.md).

The optional [Classic distribution](../classic/README.md) can be installed in the same editable local environment (`python -m pip install -e . -e "./classic[documents,pdf,palettes,diagrams]"`) or in a separate virtual environment. The core workflow and gallery work independently of it.

## Remove the package

In the same environment, run `python -m pip uninstall scifig-workflow`. Dependencies, input files and generated figures remain. Use `deactivate` to leave an activated environment. If you created `.venv` solely for this project, you can then remove that directory after verifying it contains no work you need.
