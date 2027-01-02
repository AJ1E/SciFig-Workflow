# SciFig 实际调用了哪些工具？

[首页](../README.zh-CN.md) · [样式对照](styles.zh-CN.md) · [Classic](../classic/README.zh-CN.md) · [English](upstream.md)

从 CSV 作图只需安装 [Workflow](../pyproject.toml)，下表列出它的四个直接运行依赖。画波特图或编辑结构图时，参见单独安装的 [Classic 包](../classic/pyproject.toml)。复现样式对照时，请使用[测量环境](../tools/style-requirements.txt)。三者的依赖清单各不相同。

[Workflow](#core) · [实测对照](#styles) · [Classic](#classic) · [外部程序](#diagrams) · [设计参考](#references) · [其他选择](#alternatives) · [验证](#verification)

**核对日期为 2026-12-31。** 日期取自 PyPI 文件上传或正式发布记录。↑ 表示核对时仓库最近推送的日期，旁边链接固定到源码快照，推送可能来自其他分支。这些记录只能说明有公开活动，不能保证后续维护。链接版本用于查证，实际运行版本以清单或测量记录为准。请分别检查所用发行包、字体和素材的许可。

<a id="core"></a>

## CSV 绘图与文件检查

[热图清单](../gallery/heatmaps/manifest.json)记录了下列四个版本。[检查说明](checks.zh-CN.md)列出了仍需人工判断的问题。

| 来源与日期 | 许可 | SciFig 中的证据 | 适用场景与限制 |
| --- | --- | --- | --- |
| [Matplotlib 3.11.2](https://pypi.org/project/matplotlib/3.11.2/) · 2026-09-11 | Matplotlib，基于 PSF | **必需** [workflow.py](../src/scifig_workflow/workflow.py) → [audit.py](../src/scifig_workflow/audit.py) | Agg 在绘制后测量图例边界。约束布局仍可能让不可断行的长标识符超出页面。 |
| [NumPy 2.6.0](https://pypi.org/project/numpy/2.6.0/) · 2026-12-28 | BSD-3-Clause, 0BSD, MIT, CC0-1.0 | **必需** [cases.py](../src/scifig_workflow/cases.py) · [test_recompute.py](../tests/test_recompute.py) | 数组和固定随机种子便于复核图上的数值。解释阴影带前还要确认采样单位。 |
| [Pillow 13.0.0](https://pypi.org/project/pillow/13.0.0/) · 2026-10-16 | MIT-CMU | **必需** [audit.py](../src/scifig_workflow/audit.py) · `_png` | 读取像素尺寸和分辨率元数据。修改 DPI 标签无法找回缺失的细节。 |
| [pypdf 7.4.2](https://pypi.org/project/pypdf/7.4.2/) · 2026-12-19 | BSD-3-Clause | **必需** [audit.py](../src/scifig_workflow/audit.py) · `_pdf_content` | 读取 PDF 对象和变换矩阵，检查字体与置入图像。页面渲染效果还需另看。 |

<a id="styles"></a>

## 哪些差异有实测依据？

**实测**表示对照脚本实际调用，**外部调用**表示代码可启动相应命令，此处没有运行验证。[对照脚本](../tools/style_benchmark.py)使用相同的图例文字和同一组 144 个热图单元格。[复现说明](styles.zh-CN.md)给出输入、命令及限制。下表另列 Classic 的调用点，本次测量没有测试 Classic 的样式叠加效果。

| 来源与日期 | 许可 | SciFig 中的证据 | 适用场景与限制 |
| --- | --- | --- | --- |
| [SciencePlots 2.2.2](https://pypi.org/project/SciencePlots/2.2.2/) · 2026-06-23 | MIT | **实测 + Classic 可选** [style_benchmark.py](../tools/style_benchmark.py) · [styles.py](../classic/src/scifig/styles.py) | 叠加 `science` 和 `no-latex` 可免用 TeX。Classic 的 `scienceplots_base=True` 先加载两者，再应用本地设置。图例列数仍由调用者选择。 |
| [tueplots 0.2.6](https://pypi.org/project/tueplots/0.2.6/) · 2026-11-02 | MIT | **实测** [style_benchmark.py](../tools/style_benchmark.py) · `neurips2024(usetex=False)` | 适合按会议版面设置图幅。对照固定字体族和尺寸，保留了 7 pt 图例，需另查当年字号要求。 |
| [CMasher 1.9.4](https://pypi.org/project/cmasher/1.9.4/) · 2026-10-09 | BSD-3-Clause | **实测** [style_benchmark.py](../tools/style_benchmark.py) · `fusion_r` | 发散色图的中心较亮，白色网格可能掩盖近零值。Workflow 仍使用自身的 `anomaly` 色图。 |
| [colorspacious 1.1.2](https://pypi.org/project/colorspacious/1.1.2/) · 2018-04-08 | MIT | **实测 + Classic 必需** [style_benchmark.py](../tools/style_benchmark.py) · [colors.py](../classic/src/scifig/colors.py) | `cspace_convert` 测量 CAM02-UCS 色阶。Classic 调用 `machado_et_al_2009_matrix` 模拟色觉。版本较早，升级环境时要复测。模拟结果不能证明所有读者都能辨认。 |

**图例是否放得下。** 图宽 65 mm、固定三列时，Matplotlib 和 SciencePlots 均越界 18.91 mm，tueplots 越界 2.98 mm。手动改成一列后三者都能放下。Workflow 0.2.0 按[实测文字宽度](../src/scifig_workflow/workflow.py)自动选一列，0.1.0 使用三列并越界 18.91 mm。垂直堆叠会占用高度。这里的列数并非由第三方预设自动决定。

**色阶是否均匀。** 在 −3 至 +3 °C 之间取 60 个等宽区间，相邻颜色感知距离的变异系数为 `fusion_r` 0.0588、`anomaly` 0.1369、`RdBu_r` 0.2359。数值越低，表示此次采样下色阶越均匀。色图级数和亮度跨度各异，这项测量无法判断印刷可读性。

<a id="classic"></a>

## Classic 绘图与分析

编号直达模板源码。必需表示即使不用该模板，[Classic 安装程序](../classic/pyproject.toml)也会请求该包。可选色板需安装 `palettes` 扩展或单独安装。下表聚焦绘图取舍，未逐项列出打包辅助库。

| 来源与日期 | 许可 | SciFig 中的证据 | 适用场景与限制 |
| --- | --- | --- | --- |
| [cmcrameri 2.0.2](https://pypi.org/project/cmcrameri/2.0.2/) · 2026-12-01 | [MIT](https://github.com/callumrollo/cmcrameri/blob/5e4853d6ea536810965d900d512598aa4c706307/LICENSE.txt) | **必需** [34](../classic/src/scifig/resources/templates/federated_learning/34_fl_non_iid_heatmap/template.py) · [colors.py](../classic/src/scifig/colors.py) | 客户端计数图用 `cmc.batlow` 和统一色限。导入失败会改用 `viridis`，成图本身不能证明用了哪套颜色。该包许可同时列出色图和脚本。 |
| [colorcet 3.2.1](https://pypi.org/project/colorcet/3.2.1/) · 2026-04-28 | [CC BY 4.0](https://github.com/holoviz/colorcet/blob/076eb84bf86c222cdac830073990f1a08c99778b/LICENSE.txt) | **可选** [colors.py](../classic/src/scifig/colors.py) · [colors.yaml](../classic/src/scifig/resources/config/colors.yaml) | 解析器会为配置中的 `cet_*` 连续色图查找 `cc.cm`。随包配置未启用此类条目。请核实返回对象与署名要求。 |
| [tol-colors 2.2.0](https://pypi.org/project/tol-colors/2.2.0/) · 2026-01-12 | BSD-3-Clause | **可选** [colors.py](../classic/src/scifig/colors.py) · `get_tol_palette` | 运行时可按 `tol.bright` 为不同组取色。缺包或色板类型不符可能报错。建议再用点形区分组别。 |
| [adjustText 1.4.0](https://pypi.org/project/adjustText/1.4.0/) · 2026-06-08 | MIT | **必需** [23](../classic/src/scifig/resources/templates/machine_learning/23_perf_vs_compute/template.py) · `adjust_text` | 在延迟与准确率图中推开模型标签。模板固定随机种子，失败时改用固定偏移。改尺寸后仍要检查标签。 |
| [python-control · control 0.10.2](https://pypi.org/project/control/0.10.2/) · 2025-07-05 | BSD-3-Clause | **必需** [44](../classic/src/scifig/resources/templates/control/44_bode_nyquist_control/template.py) → [control_viz.py](../classic/src/scifig/domains/control_viz.py) · [45](../classic/src/scifig/resources/templates/control/45_state_space_phase/template.py) | 波特图和奈奎斯特图调用 `frequency_response` 与 `margin`。模板 44 从 CSV 取频率网格，系统模型在代码中构建。研究其他对象时要换模型。 |
| [SciPy 1.18.1](https://pypi.org/project/scipy/1.18.1/) · 2026-08-21 | BSD-3-Clause 及随包声明 | **必需** [10](../classic/src/scifig/resources/templates/statistics/10_raincloud_summary/template.py) · [kalman.py](../classic/src/scifig/domains/kalman.py) | 雨云图用核密度估计，要核对带宽。滤波一致性界限用卡方分位数，要确认自由度。 |
| [pandas 3.1.2](https://pypi.org/project/pandas/3.1.2/) · 2026-11-30 | BSD-3-Clause | **必需** [24](../classic/src/scifig/resources/templates/machine_learning/24_multi_seed_rliable/template.py) · `pivot_table` | 构造随机种子 × 任务矩阵。同一单元格的重复评分会在重采样前取均值，先核查重复记录。 |
| [seaborn 0.13.2](https://pypi.org/project/seaborn/0.13.2/) · 2024-01-25 | BSD-3-Clause | **必需** [09](../classic/src/scifig/resources/templates/statistics/09_violin/template.py) · `sns.violinplot` | 小提琴图便于比较分布形状。小样本的平滑密度可能让人误读出结构，请对照原始点。 |

<a id="diagrams"></a>

## 外部渲染与 PDF 检查

Classic 的[图示入口](../classic/src/scifig/backends/diagram.py)按扩展名选择编译器。DOT、Draw.io 和 D2 都先输出 SVG，再交给依赖 Inkscape 的 `compile_svg`。Typst 单独经 PDF 处理。[结构图示例](../classic/src/scifig/resources/templates/architecture/)由 Matplotlib 绘制，修改配套源文件后须手动同步绘图代码。

| 来源与日期 | 许可 | SciFig 中的证据 | 适用场景与限制 |
| --- | --- | --- | --- |
| [Graphviz 16.1.3](https://gitlab.com/graphviz/graphviz/-/releases/16.1.3) · 2026-12-06 | [EPL-2.0](https://graphviz.org/license/) | **外部调用** [diagram.py](../classic/src/scifig/backends/diagram.py) · [36](../classic/src/scifig/resources/templates/architecture/36_algorithm_flowchart/template.py) · [39](../classic/src/scifig/resources/templates/architecture/39_kalman_predict_update/template.py) | 调用 `dot` 对有向图自动布局。两例均有可编辑的 DOT 源文件。更换引擎或字体后请检查走线。 |
| [Draw.io Desktop 33.0.9](https://github.com/jgraph/drawio-desktop/releases/tag/v33.0.9) · 2026-12-24 | [GPLv3](https://github.com/jgraph/drawio-desktop/blob/v33.0.9/LICENSE) | **外部调用** [diagram.py](../classic/src/scifig/backends/diagram.py) · `_compile_drawio` | 模板 36–40 各附一份 XML 文件，可用桌面程序的命令行导出修改结果。所列许可对应桌面项目，导入图形另查。 |
| [D2 0.12.2](https://github.com/d2lang/d2/releases/tag/v0.12.2) · 2026-12-30 | MPL-2.0 | **外部调用** [d2_backend.py](../classic/src/scifig/backends/d2_backend.py) → [svg_backend.py](../classic/src/scifig/backends/svg_backend.py) | 可用 ELK 或 Dagre 编排自备系统图。SVG 规范化可能改变文字所占空间，需按最终尺寸检查连线。 |
| [Inkscape 1.4.4](https://inkscape.org/release/inkscape-1.4.4/) · 2026-05-06 | [GPLv2](https://inkscape.org/about/license/) | **外部调用** [svg_backend.py](../classic/src/scifig/backends/svg_backend.py) · [export.py](../classic/src/scifig/export.py) | 可把 SVG 转为 PDF 或将文字转曲。转曲前保留含可编辑文字的版本。普通绘图的可选导出在元数据中以 `inkscape_pdf` 记录实际使用情况。 |
| [Typst 0.15.1](https://github.com/typst/typst/releases/tag/v0.15.1) · 2026-07-17 | Apache-2.0 | **外部调用** [typst_backend.py](../classic/src/scifig/backends/typst_backend.py) · `compile_typst` | 可编译自备的数学图示 `.typ` 文件，用 PyMuPDF 读取 PDF。离线运行前先备好字体与导入包。 |
| [CeTZ 0.5.3](https://typst.app/universe/package/cetz/0.5.3/) · 2026-10-21 | LGPL-3.0-or-later | **缓存探测** [typst_backend.py](../classic/src/scifig/backends/typst_backend.py) · `probe_typst_packages` | 适合在 Typst 中按坐标绘图。探测函数查找 0.5.3，使用时须在源文件中导入并确保包可用。此处未附带 CeTZ 库。 |
| [PyMuPDF 2.3](https://pypi.org/project/pymupdf/2.3/) · 2026-12-18 | [AGPLv3 或商业许可](https://artifex.com/licensing/) | **可选** [pdf_preflight.py](../classic/src/scifig/preflight/pdf_preflight.py) · [typst_backend.py](../classic/src/scifig/backends/typst_backend.py) | Classic 的 `pdf` 扩展支持页面和图像检查。分发或网络部署前核对许可。Workflow 检查 PDF 用的是 pypdf。 |
| [Poppler 26.12.0](https://gitlab.freedesktop.org/poppler/poppler/-/tree/poppler-26.12.0) · 2026-12-03 | [GPLv2](https://gitlab.freedesktop.org/poppler/poppler/-/raw/poppler-26.12.0/COPYING) | **外部调用** [pdf_preflight.py](../classic/src/scifig/preflight/pdf_preflight.py) · [pdf_review.py](../classic/src/scifig/documents/pdf_review.py) | 若存在，`pdffonts` 和 `pdfimages -list` 可交叉核对 PDF 内容。页面渲染失败时可尝试 `pdftoppm`。缺少程序会减少可执行的检查。 |
| [poppler-windows 26.09.0-0](https://github.com/oschwartz10612/poppler-windows/releases/tag/v26.09.0-0) · 2026-09-15 | 打包代码 MIT | **程序探测** [pdf_preflight.py](../classic/src/scifig/preflight/pdf_preflight.py) · `find_poppler_tool` | Classic 先查 PATH，再查与 `oschwartz10612.Poppler*` 匹配的 WinGet 目录。代码未指定具体版本。打包仓库的许可不能覆盖所有二进制文件。 |
| [TeX Live 2026](https://www.tug.org/texlive/) · 2026-03-01 | [按组件](https://www.tug.org/texlive/copying.html) | **外部调用** [latex_engine.py](../classic/src/scifig/documents/latex_engine.py) · `compile_latex` | 实验性文档构建可调用 `latexmk` 或分次运行引擎。需另备可用的 TeX 环境、字体和宏包。 |
| [MiKTeX 26.5](https://github.com/MiKTeX/miktex/releases/tag/26.5) · 2026-05-14 | [按组件](https://miktex.org/copying) | **仅列为选项** [latex_engine.py](../classic/src/scifig/documents/latex_engine.py) · `resolve_tex_tool` | 同类引擎的另一种发行版。可从 PATH 找到同名命令，但 TeX Live 的根目录探测不能证明兼容 MiKTeX。 |

<a id="references"></a>

## 阅读参考与独立实现

证据列链接到 SciFig 中最接近的功能。阅读上游项目便于对照，行为相似本身无法证明代码来源。模板 24 在源码中明确说明设计参考了 rliable。

| 来源与日期 | 许可 | SciFig 中的证据 | 适用场景与限制 |
| --- | --- | --- | --- |
| [rliable 3ccd9f4d](https://github.com/google-research/rliable/tree/3ccd9f4dea577a04d3d2b557f259aac08badbd81) · ↑ 2024-08-12 · 已归档 | Apache-2.0 | **独立实现** [24](../classic/src/scifig/resources/templates/machine_learning/24_multi_seed_rliable/template.py) · `stratified_bootstrap_ci` | 跨任务和种子比较时，模板先重采样任务，再对抽到的各任务重采样种子，自行计算截尾均值和百分位区间。需判断是否应重采样任务。没有与 rliable 的等价性测试。 |
| [Scientific Visualization Book 62fa569f](https://github.com/rougier/scientific-visualization-book/tree/62fa569f30333c817c13e4dc757877c1192fd15a) · ↑ 2026-01-04 | [正文 CC BY-NC-SA 4.0，代码 BSD-2-Clause](https://github.com/rougier/scientific-visualization-book/blob/62fa569f30333c817c13e4dc757877c1192fd15a/LICENSE.txt) | **阅读参考** [cases.py](../src/scifig_workflow/cases.py) · `_intervals` | 适合学习直接标注与分面编排。可对照独立的[区间图示例](comparison.zh-CN.md#intervals)。长标签需要更多横向空间。 |
| [K-Dense Scientific Agent Skills cf1d86a1](https://github.com/K-Dense-AI/scientific-agent-skills/tree/cf1d86a151032053f89089b79f24642240b754cb) · ↑ 2026-12-28 | MIT | **阅读参考** [skills](../skills/README.zh-CN.md) · [评述](research.zh-CN.md) | 可比较如何按任务划分指引。本仓指引使用 SciFig 入口，没有据此接入 K-Dense 运行环境或服务。 |
| [PlotNeuralNet e96bc852](https://github.com/HarisIqbal88/PlotNeuralNet/tree/e96bc852189c2089dd500527a0a01a5a36e8977e) · ↑ 2023-08-21 | MIT | **阅读参考** [37](../classic/src/scifig/resources/templates/architecture/37_neural_network_arch/template.py) | TikZ 适合分层卷积网络示意图，需 TeX 工具链，仓库近期活动较少。模板 37 自行绘制固定示意图。 |
| [NN-SVG d72cf124](https://github.com/alexlenail/NN-SVG/tree/d72cf1248e15a4c48b3715cd53535153285be306) · ↑ 2026-06-02 | MIT | **阅读参考** [37](../classic/src/scifig/resources/templates/architecture/37_neural_network_arch/template.py) | 浏览器控件便于试排网络结构并导出 SVG。模板 37 没有交互式结构编辑器或模型导入功能。 |
| [FigureFirst ddd8bed5](https://github.com/FlyRanch/figurefirst/tree/ddd8bed51dd13b3562e7a9cc6a1d793a6b4f6ef3) · ↑ 2026-02-02 | MIT · [PyPI 0.0.6 BSD](https://pypi.org/project/figurefirst/0.0.6/) | **阅读参考** [cases.py](../src/scifig_workflow/cases.py) · [svg_backend.py](../classic/src/scifig/backends/svg_backend.py) | 设计师先确定面板几何时，可从 SVG 布局开始。SciFig 转换 SVG 时不会把命名区域绑定为 Matplotlib 坐标轴。2019 年 PyPI 条目与所链源码快照的许可标注不同。 |
| [Pylustrator b0341ee9](https://github.com/rgerum/pylustrator/tree/b0341ee96cd3d11aab62e444ad6bf8b0abb83ce2) · ↑ 2026-09-01 | GPLv3 | **阅读参考** [workflow.py](../src/scifig_workflow/workflow.py) · `canvas` | 适合交互调整面板并记录为 Python 代码。无界面运行前应复查生成的改动。Workflow 通过脚本排版，没有图形界面编辑流程。 |
| [showyourwork 6fd0ac58](https://github.com/showyourwork/showyourwork/tree/6fd0ac58ad8ff3f13aeb396e81303b5249044333) · ↑ 2026-12-28 | MIT | **阅读参考** [provenance.py](../src/scifig_workflow/provenance.py) · `verify` | 可用依赖关系图管理从数据到 LaTeX 稿件的整个构建过程。SciFig 核对单图清单，整篇文章仍由作者组织构建。 |
| [Quarto CLI aef94689](https://github.com/quarto-dev/quarto-cli/tree/aef946894558c82f83992fd814426b7b83e94b8b) · ↑ 2026-12-31 | [MIT ≥1.4](https://quarto.org/license.html) | **阅读参考** [provenance.py](../src/scifig_workflow/provenance.py) · [workflow.py](../src/scifig_workflow/workflow.py) | Quarto 的[执行与冻结设置](https://quarto.org/docs/projects/code-execution.html)适合笔记本报告。外部数据变化时要刷新缓存。SciFig 不负责执行笔记本。 |

<a id="alternatives"></a>

## 其他可选工具

仅列为选项表示在两个包的依赖声明、绘图路径和测试中未找到直接集成。下列工具分别适合不同任务，没有与 SciFig 对照的实测性能数据。

| 来源与日期 | 许可 | SciFig 中的证据 | 适用场景与限制 |
| --- | --- | --- | --- |
| [Mermaid 13.0.0](https://github.com/mermaid-js/mermaid/releases/tag/mermaid%4013.0.0) · 2026-12-16 | MIT | **仅列为选项** [diagram.py](../classic/src/scifig/backends/diagram.py) | 适合在支持它的 Markdown 阅读器中嵌入时序图。图示入口没有 `.mmd` 编译器，需先另行导出 SVG。 |
| [pytest-mpl 0.19.0](https://pypi.org/project/pytest-mpl/0.19.0/) · 2026-03-25 | BSD-2-Clause | **仅列为选项** [test_classic.py](../classic/tests/test_classic.py) · [test_recompute.py](../tests/test_recompute.py) | 固定字体和渲染环境后，基准图比较可发现视觉变化。现有检查关注数值、几何和文件完整性，可能漏掉纯视觉回归。 |
| [CairoSVG 2.9.1](https://pypi.org/project/CairoSVG/2.9.1/) · 2026-09-07 | LGPL-3.0-or-later | **仅列为选项** [svg_backend.py](../classic/src/scifig/backends/svg_backend.py) | Python 转换 SVG 需本机 Cairo。若自行替换 Inkscape 路径，应先核对字体处理。 |
| [pycairo 1.29.2](https://pypi.org/project/pycairo/1.29.2/) · 2026-10-04 | LGPL-2.1-only OR MPL-1.1 | **仅列为选项** [svg_backend.py](../classic/src/scifig/backends/svg_backend.py) | Cairo 绘图原语适合自定义绘图表面。该绑定需要本机 Cairo，两个 SciFig 渲染流程均未选用。 |
| [Plotly 7.3.0](https://pypi.org/project/plotly/7.3.0/) · 2026-12-23 | MIT | **仅列为选项** [workflow.py](../src/scifig_workflow/workflow.py) | 悬停与缩放便于探索密集序列。静态导出会丢失仅在悬停时出现的文字，单位要直接写在图上。 |
| [Kaleido 1.5.2](https://pypi.org/project/kaleido/1.5.2/) · 2026-11-18 | MIT | **仅列为选项** [workflow.py](../src/scifig_workflow/workflow.py) · `save` | 可将 Plotly 图表导出为静态文件。此版本依赖兼容的 Chrome。Workflow 使用 Matplotlib 写文件。 |
| [Bokeh 3.10.2](https://pypi.org/project/bokeh/3.10.2/) · 2026-11-05 | BSD-3-Clause | **仅列为选项** [workflow.py](../src/scifig_workflow/workflow.py) | 联动选择适合浏览器仪表板。Python 回调可能需要服务器。CSV 命令输出静态文件。 |
| [Altair 6.4.0](https://pypi.org/project/altair/6.4.0/) · 2026-12-07 | BSD-3-Clause | **仅列为选项** [cases.py](../src/scifig_workflow/cases.py) | Vega-Lite 规范适合声明式视觉编码。SciFig 示例直接绘制 Matplotlib 图元，无法直接读取这类规范。 |
| [plotnine 0.15.9](https://pypi.org/project/plotnine/0.15.9/) · 2026-11-03 | MIT | **仅列为选项** [cases.py](../src/scifig_workflow/cases.py) | 基于 Matplotlib 的分层静态绘图语法。迁移现有示例需要重新映射图层和主题。 |

## OpenSciFig 4.0 依赖与许可证核查记录（2027-01-02 核对）

在 OpenSciFig 4.0 升级过程中，候选绘图、配色与图表质检库均核验了上游 `LICENSE` 文件，同时严控核心包 `scifig-workflow` 仍仅依赖 4 个轻量运行库（`matplotlib`、`numpy`、`pillow`、`pypdf`）：

- **零新增核心依赖**：Machado 2009 色觉/灰度模拟、Oklab 色差与 APCA 对比度计算、OOXML `.docx` 版心读取及 LaTeX 宽度解析均在 `scifig_workflow` 内部以纯 Python + NumPy/Pillow 实现。
- **清理冗余测试依赖**：移除 `classic/pyproject.toml` `test` 扩展中未实际调用的 `pytest-mpl`。SciFig 通过画布几何测量、数据一致性与文件哈希校验质量，而非依赖易受字体版本影响的像素哈希。
- **许可证风险隔离**：严格排除强传染性协议或缺少 `LICENSE` 文件的外部项目（例如 `pypalettes` 在 PyPI 标称 MIT 但源码 `LICENSE.note` 为 GPL-3、`patchworklib` GPL-3.0、`Tavotto` AGPL-3.0 等），不引入存在许可隐患的依赖；MIT 许可的 `coloraide` 作为 Classic 色彩空间工具的后续可选参考保留。

<a id="verification"></a>

## 如何复核

1. 按[安装说明](install.zh-CN.md)和[测量步骤](styles.zh-CN.md)复现图例与色阶对照。把 `results.json` 和 PNG 放在一起检查。
2. 查阅[数值复算](../tests/test_recompute.py)、[文件检查](../tests/test_audit.py)和[清单测试](../tests/test_diagnostics.py)。摘要一致说明所记录的文件字节相符，模型是否适用还要另查。
3. 在单独环境中按 [Classic 说明](../classic/README.zh-CN.md)运行测试。[模板测试](../classic/tests/test_classic.py)以 100 dpi 渲染 48 个示例，对照本次运行的元数据核对摘要，并检查 PNG、SVG、PDF 结构。这些检查无法证明每个可选组件均已执行、两次渲染观感相同或外部编译器可用。
