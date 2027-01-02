# OpenSciFig 4.0 科研绘图全流程指南

[首页](../README.zh-CN.md) · [使用教程](tutorial.zh-CN.md) · [检查说明](checks.zh-CN.md) · [研究依据](research.zh-CN.md) · [English](workflow_v4.md)

OpenSciFig 4.0（`scifig-workflow 4.0.0` 与 `scifig-workflow-classic 4.0.0`）在原有确定性 CSV 绘图与技术预检基础上，系统升级为覆盖“科研叙事规划 → 信息过载诊断与安全重排 → 26 类图表/三线表智能选择 → 学术视觉体系与色觉无障碍 → Word/LaTeX 真实版面排版验收 → 科学性与统计正确性审计（100 分体系 + 一票否决） → 多方案结构候选与独立盲审”的完整科研绘图工作流。

所有确定性绘图与审计步骤均可在完全离线、无大模型环境下独立运行，并完整保持对 `v0.3.0` 命令行接口（`gallery`、`plot`、`recommend`、`diagnose`、`verify`、`check`、`sample`、`list`）及 manifest schema v2 的向后兼容。

## 执行模式与配置开关

统一入口 `scifig-workflow run` 提供四种生产执行模式：

| 模式 | 确定性绘图与技术预检 | 信息密度 + 科学性 + CVD + 版面测算 | 多结构候选 + 盲审数据包 | 适用场景 |
| --- | --- | --- | --- | --- |
| `fast` | 开启 | 关闭 | 关闭 | 探索期快速出图，避免额外计算开销 |
| `standard` | 开启 | 开启 | 关闭 | 日常论文配图的标准离线质量保障 |
| `strict` | 开启 | 开启 | 开启（2–3 方案 + 盲审包） | 复杂多维对比图的严格设计审查 |
| `submission` | 开启 | 开启（投稿就绪级） | 开启（2–3 方案 + 盲审包） | 终稿投稿验收与真实版面联调 |

```sh
scifig-workflow sample bench.csv
scifig-workflow run bench.csv --x minute --y temperature_C --group site --mode standard --width-mm 146.5 --theme zh_course_paper --question "比较不同站点的温度变化趋势" --out out-std
scifig-workflow run bench.csv --x minute --y temperature_C --group site --mode strict --width-mm 88.9 --theme ieee_tech --out out-strict
```

可通过 `--config workflow.json` 精细启停各项检查（`density`、`science_audit`、`cvd_previews`、`placement`、`candidates`、`blind_review`、`safe_reflow`），或覆盖 `density_profile` 与 `theme`。

> **诚实审核边界：** 离线执行绝不会把人工审图或视觉大模型盲审伪装为“已通过”。未提供真实视觉评审结果时，`visual_review_status` 保持为 `pending_visual_review`，且 `submission_eligible` 为 `false`。

## 1. 绘图前科研叙事规划（`plan`）

在真正画图前，`scifig-workflow plan` 记录完整的 12 字段 `FigurePlan`（绘图目的、核心论点、支撑证据、比较对象、自变量/因变量、实验条件、不确定性定义、目标读者、发表版面、核心结论、图注计划、数据溯源），并确定性地将信息分流到主图、图注、正文、科研三线表与补充材料。

```sh
scifig-workflow plan init --question "比较不同求解器在预测时域增长下的耗时与成功率" --out figure.plan.json
scifig-workflow plan validate figure.plan.json --readiness draft
scifig-workflow plan route figure.plan.json
```

- **一图一主问题原则：** 默认一张图服务一个核心科研论点；允许多个子图围绕同一主论点协同论证，当混入多个相互独立的论点时主动建议拆图。
- **全论文视觉契约：** `scifig_workflow.planning.PaperStyleContract` 在同一篇论文内锁定算法配色、变量符号、基线线型与指标单位，防止跨图漂移。

## 2. 信息过载检测与安全重构

`inspect_density` 在真实 Agg 渲染画布上度量 40 余项指标，涵盖子图数量、单面板曲线数、重复图例、未定义缩写、泄露的内部实验编号（如 `exp_01`、`cfg_a2`、`run_v3`）、支持中英文混排的文字占空比、过度小数位、跨指标混排、子图编号顺序以及按目标物理宽度缩放后的有效字号。

- **分级提示与透明标定：** 输出 `error`、`warning`、`suggestion` 三级结果，内置 8 套可配置阈值方案（`default`、`single_column`、`double_column`、`systems_dense`、`chinese_a4_146_5`、`nature`、`ieee`、`ml_conference`），全部明确标注 `calibration_status: "engineering_heuristic"`，不将经验阈值包装为官方硬规范。
- **高密度合理组合图防误报机制：** 对图例共享、编码一致、仅外缘保留坐标标签、子图编号有序且落版字号清晰的高密度 Small Multiples 矩阵（如 3×4 系统性能评估矩阵）实施 13 项一致性豁免门，避免机械误伤。
- **安全自动重排与语义变更隔离：** `apply_safe_reflow` 仅自动执行不改变数据语义的排版优化（合并完全一致的重复图例、移出遮挡数据的图例、按目标宽度重排画布），并在重排前后执行逐比特数据不变性校验；拆图、转三线表、切换图型等语义级变更一律作为需作者确认的显式建议输出。

## 3. 26 类图表智能选择、矢量示意图与科研三线表（`select`、`schematic`）

`scifig-workflow select` 基于科研任务从 26 类图型目录中排序推荐，完整覆盖实证统计图（折线、散点、分组条形、Cleveland 点图、森林图、箱线、小提琴、ECDF、直方图、误差带、置信区间、热力图、混淆矩阵、消融实验、Pareto 前沿、对数曲线、敏感性分析、时间序列、分面图）、6 类确定性矢量示意图（算法流程、网络拓扑、神经网络结构、控制系统框图、实验系统架构、数学几何示意）以及出版级科研三线表（`three_line_table`）。

```sh
scifig-workflow select bench.csv --purpose comparison
scifig-workflow select --purpose control_block
```

- 当精确查数优于图形趋势时，选择器主动建议生成符合出版规范的三线表（顶/底线 1.5 pt、栏目线 0.75 pt，同步输出 PDF/SVG/PNG + LaTeX `table.tex` + Markdown + CSV）。
- 明确拦截无意义的 3D 柱状图、装饰阴影、复杂渐变和商业看板化排版。

## 4. 学术视觉体系与色觉无障碍

内置 7 套基于顶会顶刊与官方规范提炼的学术风格（`ml_conference`、`ieee_tech`、`math_theory`、`systems_eval`、`nature_stats`、`zh_course_paper`、`zh_thesis`），统筹字体层级、线宽层级、标记样式、留白对齐与“颜色 + 线型 + 标记”多通道冗余编码，而非简单替换配色表。

- `simulate_cvd_and_grayscale` 纯 Python 实现 Machado 2009 红/绿/蓝色觉异常模拟与 BT.709 灰度印刷模拟，零新增第三方依赖。
- `audit_accessibility` 直接检测真实画布上的图形对象（而非合成占位列表），同时核查 WCAG 2 对比度、APCA Lc、Oklab 色差与无颜色时的可区分性。

## 5. Word 与 LaTeX 真实论文排版验收（`placement`、`placement-verify`）

```sh
scifig-workflow placement out-std/figure.pdf --profile chinese_a4_146_5
scifig-workflow placement out-std/figure.pdf --latex-expr "0.95\linewidth" --profile ieee_double
```

仅传入 `--latex-expr` 且目标文件不存在时只执行宽度换算、不会审计图片本体；核查落版效果请始终传入已导出的 PDF/SVG/PNG 文件路径。

- 直接从 `.docx` 的 OOXML（`w:sectPr`）读取真实页宽、页边距与分栏宽度，并解析 LaTeX `\linewidth`、`\columnwidth`、`\textwidth` 及各类 TeX 长度单位。
- 内置中文 A4 `146.5 mm` 正文版心、IEEE（`88.9 / 181.9 mm`）、ACM（`84.6 / 177.8 mm`）、Nature（`89 / 120 / 183 mm`）、NeurIPS/ICLR（`139.7 mm`）、ICML、CVPR 与 SIAM 版面参数。
- 搭配 Classic 扩展（`scifig-classic placement-verify`）时，自动将图片插入副本 `.docx`（Windows 下通过隔离的 `WordCOMSession` 原生导出 PDF）或 `.tex`（通过 TeX Live 且默认 `shell_escape=False` 编译），用 PyMuPDF 逐页渲染并核查字体嵌入、中文缺字、意外栅格化、裁切与图文跨页；本地缺少 Word COM 或 TeX Live 时如实标记 `status: "unverified"`。

| Word 2024 原生 A4（146.5 mm）实测页面 | TeX Live XeLaTeX A4（146.5 mm）实测页面 |
| :--- | :--- |
| [![Word 2024 原生导出 PDF 中的中文 A4 146.5 mm 矢量插图实测](../assets/v4/word_a4_146mm_preview.png)](../assets/v4/word_a4_146mm_preview.png) | [![XeLaTeX 编译 PDF 中的 146.5 mm 矢量插图实测](../assets/v4/latex_a4_146mm_preview.png)](../assets/v4/latex_a4_146mm_preview.png) |

## 6. 科学性审计、100 分评分体系与一票否决（`science-audit`）

`audit_science` 执行 12 项可核验科学性检查（`S01`–`S12`）：原始与绘图数值一致性、样本量与独立单位、统计分母一致性、估计量披露、误差带/不确定性定义、配对完整性、失败样本遗漏、计时口径可比性、百分比与百分点区分、坐标轴/基线/对数/归一化合理性、因果推断边界，以及图-注-正文一致性。

无法仅凭现有输入证实的项目始终保持 `unverified` 或 `manual`，绝不默认放行。

### 内部 100 分评价标准与科学性一票否决

| 评价维度 | 满分 | 分档阈值 |
| --- | :---: | :--- |
| 数据与科学正确性 | 20 | **95–100 分**：卓越示范 |
| 科研表达与论证 | 15 | **90–94 分**：优秀 |
| 信息密度与认知负担 | 15 | **85–89 分**：良好，继续精修 |
| 图表类型合理性 | 10 | **80–84 分**：合格，需要明显优化 |
| 视觉层次与学术审美 | 10 | **< 80 分**：重新设计 |
| 最终排版可读性 | 10 | |
| 字体与数学规范 | 5 | **科学性一票否决项（`V01`–`V07`）**： |
| 配色与无障碍 | 5 | 数据错误、统计误导、错误结论、遗漏重要失败样本、 |
| 图注与上下文 | 5 | 关键文字不可读（< 5 pt）、图文矛盾或未授权素材。 |
| 可复现性与工程质量 | 5 | |

任何一票否决项触发时，即使美观度极高，`submission_eligible` 也强制为 `false`。

## 7. 多方案结构设计与交换顺序独立盲审（`candidates`、`blind-review`）

```sh
scifig-workflow candidates bench.csv --x minute --y temperature_C --group site --out cand-out
```

- `generate_candidates` 基于同一只读 CSV 生成 2–3 套结构性差异方案（如直接叠加、分面小图、焦点摘要图 + 伴随三线表），并通过忽略配色的 `structural_fingerprint` 拦截“仅换配色”的伪多方案。
- `prepare_blind_review` 清除 PNG 元数据、生成同物理宽度 `orig` 与 `swap` 左右互换对照图、物理隔离 `coordinator/sealed_key.json` 与 `reviewer/` 目录，并附带 9 项真实读者理解测试（不虚构“几秒读懂”计时）。
- `summarize_blind_review` 拒绝未真正审图的记录（`image_inspected != true`）、自动检出左右位置偏好、将平局标记为 `inconclusive_tie`（`passed: false`），并完整记录审稿模型身份与能力边界。

## Before / After 合成基准对照（146.5 mm 中文论文版心）

全部示例基于 [benchmark_v4.py](../tools/benchmark_v4.py) 的确定性合成数据（含固定种子 `seed=42` 导出并逐行计算的 50 次合成试算记录，所有中位数、Q25–Q75 分位数与收敛率均直接由试算表算出），涵盖 12 类科研图基准、9 类典型失效陷阱、1 组高密度 3×4 正面对照（`0` 误报），以及 146.5 mm 版心前后对照：

| 优化前（信息过载的 8 算法看板式配图） | 优化后（OpenSciFig 4.0 聚焦主图，146.5 mm 实测） |
| :--- | :--- |
| [![包含内部实验编号、重复图例、线性挤压与过小字号的过载配图](../assets/v4/before_overloaded_146mm.png)](../assets/v4/before_overloaded_146mm.png) | [![聚焦 4 类代表求解器、含 IQR 误差带、独立 DNC 非收敛隔离带与双通道共享图例的主图](../assets/v4/after_focused_146mm.png)](../assets/v4/after_focused_146mm.png) |

全部 8 种求解器的精确数值分流至伴随三线表，灰度模拟确认无颜色时仍清晰可辨：

| 伴随三线表（完整 8 求解器精确数值） | 灰度印刷可读性检查 |
| :--- | :--- |
| [![收录全部 8 种求解器及 N=50/60 DNC 状态的出版级三线表](../assets/v4/after_companion_table_146mm.png)](../assets/v4/after_companion_table_146mm.png) | [![验证线型与标记在灰度打印下完全可区分的模拟图](../assets/v4/after_grayscale_check.png)](../assets/v4/after_grayscale_check.png) |
