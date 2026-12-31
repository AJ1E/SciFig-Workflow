# SciFig Classic

[English](README.md)

可选的 Python 科研绘图与学术文档排版扩展包。发行包名为 **scifig-workflow-classic 3.2.0**，导入名为 **scifig**（模块版本 3.2.0），命令为 **scifig-classic**。既可与 `scifig-workflow` 安装在同一本地统一虚拟环境中，也可安装在独立虚拟环境中（请避免安装 PyPI 上无关的同名包 `scifig`）。

## 生成第一张图

使用 Python 3.11 或更高版本。在已激活的虚拟环境中，进入本目录运行

~~~sh
python -m pip install .
scifig-classic doctor
scifig-classic list
scifig-classic list --styles
scifig-classic plot 01 --out figures/response --formats png,svg,pdf --dpi 300
~~~

多数示例含中文标签，请先安装 Noto Sans CJK SC 等中文字体。使用衬线主题时尤其要检查字形。发行包不含字体。

最后一条命令会输出三种格式的图片和 **response.meta.json**，其中记录尺寸、输入输出哈希和诊断结果。重复使用相同文件名会覆盖先前的导出结果。模板可按 01–48 两位编号或完整 ID 调用。43 份示例 CSV 均为模拟数据。36–40 是固定结构示意图，另附 5 份可编辑 Draw.io 文件，36 和 39 还附有 DOT 文件。这些源文件与 Matplotlib 绘图脚本分别维护。

## 修改示例

~~~sh
scifig-classic init --project demo
python demo/figures/example_plot.py
scifig-classic gallery --render
scifig-classic tokens validate
scifig-classic tokens compile --out-dir compiled
~~~

图库命令会生成 48 张预览图和 **gallery/index.html**。省略 **--render** 可以只重建索引。移动图库时请保留预览图目录。图库中可以查看脚本与输入列。运行下列命令可定位已安装的模板

~~~sh
python -c "import scifig; print(scifig.TEMPLATES_DIR)"
~~~

可将模板和 CSV 复制到工作目录后再修改。传入 **--data** 前，核对列名、单位和分组。例如模板 01 使用 **time_s**、**response_mV**、**threshold_mV** 三列，阈值取自首行。脚本内的固定标注、坐标范围和统计假设需结合实际数据复核。绘制成功只说明程序可以运行。

~~~sh
scifig-classic plot 01_single_line --data measurements.csv --style academic_default --out figures/measurement
~~~

11 个主题均使用本地设计参数。期刊名称仅指风格参考，投稿前需另查最新要求。Python 中可用 **scifig.style_context(name)** 临时切换样式并自动还原。**use_style** 和 **setup_figure** 会改变当前进程的绘图设置。程序会读取工作目录或上级目录中的 **.scifig/** 覆盖配置。请仅使用可信项目与脚本。

内置分类色表采用 SciFig 自有配色。外部色带按名称从已安装的库中读取，例如 **tol.bright** 由可选库 tol-colors 提供。色觉模拟预览采用 colorspacious 中的 Machado 等人（2009）模型。为兼容旧代码保留 **colorblind_friendly** 样式名，以颜色和多种线型区分曲线。请按最终尺寸检查各组在彩色和灰度下是否可辨，模拟预览无法保证无障碍效果。

## 适用范围和许可

- SciFig Classic 代码和随附示例遵循 [MIT 许可](LICENSE)。依赖库、字体、外部工具及自行提供的素材各自遵循对应许可。
- 安装后可离线绘图及导出 PDF，程序不会自动更新。执行 **python -m pip install ".[pdf]"** 可选装 PyMuPDF，用于 PDF 检查和部分格式转换。PyMuPDF 和 MuPDF 采用 AGPL 或商业许可。使用、分发或部署网络服务前，请核对 [Artifex 许可条款](https://artifex.com/licensing/)。安装扩展不授予商业许可。
- **.[palettes]** 提供可选配色与样式库，**.[diagrams]** 提供可选的 `graphviz`、`networkx` 与 `brokenaxes`。包内资源随包分发 48 套模板、11 套主题、9 份通用公开文档 Profile（`en_ieee_paper`、`en_acm_paper`、`en_ml_conference`、`tech_report`、`zh_academic_paper`、`zh_experiment_report`、`zh_grad_course_paper`、`zh_master_thesis_generic`、`zh_proposal_midterm`）、`config/ai_policies.yaml`、32 个纯 SVG 矢量图元、离线 Typst/CeTZ 宏库及 11 个 LaTeX 冒烟源文件。Inkscape、D2、Graphviz、Typst、Draw.io、TeX Live 与 Microsoft Word 仍由系统独立安装。
- 学术文档子命令（`document`、`template`、`latex`、`equation`、`table`、`citation`、`pdf`）默认按需懒加载注册（如需禁用可设 **SCIFIG_CLASSIC_DOCUMENTS=0**）。**.[documents]** 安装 `python-docx`、`lxml`、`latex2mathml`、`bibtexparser>=2.0`、`openpyxl` 与 `pywin32`（Windows）。私人或学校专属文档 Profile 存放在 Git 仓库之外：`%LOCALAPPDATA%/SciFig/profiles`（Windows）、`~/.config/scifig/profiles`（POSIX）、`$SCIFIG_LOCAL_DIR/profiles` 或项目级 `.scifig/profiles/`。**SCIFIG_TEXLIVE_BASE** 可选指定 TeX Live 根目录。Word 2024 原生 COM（私有 `DispatchEx` + 文件锁）与 TeX Live 2026 LaTeX 链路已在本机 Windows 实测通过；CI 在无 Word/TeX 的 Linux 环境中验证 Classic 安装、资源完整性和核心单元测试。
- 分享前请检查报告和元数据，审查报告可能含有本地路径。自动评分与检查结果需由人工复核。

## 验证

~~~sh
python -m pip install ".[test]"
python -m pytest -q -m "not render"
python -m pytest -q -m render
~~~

第一组测试检查资源、11 个样式、设计参数、项目初始化、图库索引和外部 CSV。第二组以 100 DPI 设置逐个导出全部模板的 PNG、SVG 和 PDF，校验文件格式和输出哈希。已在 Windows、CPython 3.12.10 的独立环境中安装 wheel 并脱离源码目录运行（Word 2024 COM 与 TeX Live 2026 已在本机实测验证）。未验证其他平台、外部渲染器或全部主题与模板组合的视觉效果。
