# 安装 SciFig Workflow

[首页](../README.zh-CN.md) · [教程](tutorial.zh-CN.md) · [常见问题](faq.zh-CN.md) · [English](install.md)

准备好 Git 和带有 `venv`、pip 的 Python 3.11 或更高版本。下面从本地源码安装。pip 可能需要联网下载构建工具和依赖。绘图在本地运行，无需图形界面。

## 获取源码

```sh
git clone --branch v4.0.0 https://github.com/AJ1E/SciFig-Workflow.git
cd SciFig-Workflow
```

如需复现更早版本，将版本标签换成 `v0.3.0`、`v0.2.0` 或 `v0.1.0`。如果已经下载源码，直接进入含有顶层 `pyproject.toml` 的项目目录，跳过克隆步骤。

## 按终端选择安装方式

### Windows PowerShell

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install .
```

根据已安装的 Python 版本调整启动参数，例如 `-3.12`。如果 PowerShell 禁止执行激活脚本，请留在项目目录中，把安装和验证命令中的 `python` 换成 `.\.venv\Scripts\python.exe`，把 `scifig-workflow` 换成 `.\.venv\Scripts\python.exe -m scifig_workflow`。

### macOS 或 Linux

```sh
python3 --version
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
```

## 验证安装

```sh
python -m pip check
python -I -m scifig_workflow --version
scifig-workflow list
```

标签 `v4.0.0` 对应的版本号为 `4.0.0`。列表应显示 21 个图库案例、18 种通用 CSV 图型、26 类选图目录及 10 套主题（`paper`、`mono`、`talk` 与 7 套学术论文风格）。在仓库目录中可运行 `scifig-sync status` 与 `scifig-sync doctor` 核对当前源码路径、技能与工具链状态。命令找不到或版本不符时，请参考[环境诊断](faq.zh-CN.md)。新开终端后，只需重新激活环境，即可继续[用 CSV 绘图](tutorial.zh-CN.md)。

可选的 [Classic 发行包](../classic/README.zh-CN.md) 既可与主包一同安装在统一本地开发环境中（`python -m pip install -e . -e "./classic[documents,pdf,palettes,diagrams]"`），也可安装在独立虚拟环境中。主工作流和图廊均可独立运行。

## 卸载

在同一环境中执行 `python -m pip uninstall scifig-workflow`。依赖、输入文件和已生成的图片都会保留。运行 `deactivate` 退出已激活的环境。如果 `.venv` 仅用于本项目，确认其中没有需要保留的文件后，可删除该目录。
