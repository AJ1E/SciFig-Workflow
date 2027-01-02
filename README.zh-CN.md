# SciFig 科研绘图工作流（OpenSciFig 4.0）

面向真实论文交付的科研绘图与审计工作流：从研究问题规划、信息密度控制、图表选择到 Word / LaTeX 落版实测。

[English](README.md) | **简体中文**

[画第一张图](#画第一张图) · [OpenSciFig 4.0 全流程](docs/workflow_v4.zh-CN.md) · [用自己的 CSV](docs/tutorial.zh-CN.md) · [浏览图库](docs/gallery.zh-CN.md) · [前后对比](docs/comparison.zh-CN.md) · [投稿检查](docs/journals.zh-CN.md)

[![配对反应时间、带样本标准差的学习曲线和水温季节异常。](assets/cover.png)](docs/gallery.zh-CN.md)

## OpenSciFig 4.0 核心升级

实际论文排版中，很多矢量图虽然通过了基础技术预检，却仍因单图塞入过多论点、泄露内部实验编号、缩小到 A4/分栏后字号过小或隐去失败样本而难以阅读。OpenSciFig 4.0 在保持 100% 离线可运行与 `v0.3.0` 向后兼容的基础上，面向机器学习、计算机视觉、系统评估、算法、数值计算、工程数学、控制、优化、统计与机器人等通用科研方向完成七大升级：

1. **科研叙事与绘图前规划（`plan`）**：12 字段 `FigurePlan`、主图/图注/正文/三线表/补充材料自动分流与全论文统一风格契约 `PaperStyleContract`。
2. **信息过载检测与安全重构**：40 余项画布级密度指标、8 套可配置经验阈值、13 项高密度合理分面图防误报门，以及校验逐比特数据不变性的安全重排。
3. **26 类图表选择、矢量示意图与出版三线表（`select`、`schematic`）**：18 种通用 CSV 图型（`plot --kind`）、6 类确定性矢量示意图与 booktabs 科研三线表。
4. **学术视觉体系与色觉无障碍**：7 套顶会顶刊与中文论文风格（`ml_conference`、`ieee_tech`、`math_theory`、`systems_eval`、`nature_stats`、`zh_course_paper`、`zh_thesis`），搭配纯 Python Machado CVD/灰度模拟与 WCAG 2 / APCA / Oklab 检查。
5. **Word 与 LaTeX 真实论文排版验收（`placement`、`placement-verify`）**：直读 `.docx` OOXML 版心宽度、解析 LaTeX 宽度表达式、内置中文 A4 `146.5 mm` 及 IEEE/ACM/Nature/ML 版面，并支持真实 Word COM 与 TeX Live（`shell_escape=False`）整页导出核查。
6. **科学性审计与 100 分评价体系（`science-audit`）**：`S01`–`S12` 统计与科学性审计、诚实保留 `unverified`/`manual` 边界、100 分权重体系与 7 项一票否决（`V01`–`V07`）。
7. **多方案结构候选与交换顺序独立盲审（`candidates`、`blind-review`）**：拒绝“仅换配色”的 2–3 套结构性候选方案，以及去元数据、`orig`/`swap` 顺序互换盲审数据包。

完整说明见 [OpenSciFig 4.0 科研绘图全流程指南](docs/workflow_v4.zh-CN.md)。

## 画第一张图

准备好 Python 3.11 或更高版本，进入[独立虚拟环境](docs/install.zh-CN.md)后运行

```sh
git clone --branch v4.0.0 https://github.com/AJ1E/SciFig-Workflow.git
cd SciFig-Workflow
python -m pip install .
scifig-workflow gallery --case paired --out figures
```

打开[示例成品](gallery/paired/figure.png)，或查看 `figures/paired/` 中的 PDF、可编辑及轮廓化 SVG、PNG、输入表和复现清单。绘图无需下载数据、登录账号、调用 AI 服务或安装 TeX。

## 用统一 4.0 流水线处理自己的 CSV

从[十行样表](src/scifig_workflow/sample.csv)开始，按需选择 `fast`、`standard`、`strict` 或 `submission` 模式，也可分步调用各子命令：

```sh
scifig-workflow sample example.csv
scifig-workflow plan init --question "比较不同站点的温度变化趋势" --out figure.plan.json
scifig-workflow select example.csv --purpose comparison
scifig-workflow run example.csv --x minute --y temperature_C --group site --mode standard --width-mm 146.5 --theme zh_course_paper --out out-v4
scifig-workflow placement out-v4/figure.pdf --profile chinese_a4_146_5
```

原有命令保持完全兼容（`recommend`、`diagnose`、`plot`、`verify`、`check`、`gallery`）。通用 CSV 绘图现支持 18 种图型（`line`、`scatter`、`grouped_bar`、`point_interval`、`box`、`violin`、`heatmap`、`error_band`、`confusion`、`sensitivity`、`ablation`、`tradeoff`、`multi_panel`、`cleveland_dot`、`forest`、`ecdf`、`histogram`、`time_series`）、分类横轴、ISO-8601 日期时间轴、`--facet` 多面板以及显式 `--stat sd|sem|iqr|minmax`。 [修改标签、图型、分组与区间](docs/tutorial.zh-CN.md) · [读懂检查结果](docs/checks.zh-CN.md) · [常见问题](docs/faq.zh-CN.md)

## 4.0 真实重构与 146.5 mm 论文落版实测（合成基准）

使用同一份固定种子（`seed=42`）生成的 50 次合成试算数据并在 `146.5 mm` A4 中文论文版心下对比：OpenSciFig 4.0 将过载看板拆分为聚焦主图（展示真实算出的中位数与 Q25–Q75 区间）与伴随三线表：

| 优化前（146.5 mm 版心下过载看板式配图） | 优化后（OpenSciFig 4.0 聚焦主图，146.5 mm） |
| :--- | :--- |
| [![包含内部编号、重复图例与过小字号的过载 8 求解器图](assets/v4/before_overloaded_146mm.png)](docs/workflow_v4.zh-CN.md) | [![聚焦 4 求解器、含 IQR 区间、独立 DNC 隔离带与双通道共享图例的主图](assets/v4/after_focused_146mm.png)](docs/workflow_v4.zh-CN.md) |

| Word 2024 原生 A4（146.5 mm）实测页面 | TeX Live XeLaTeX A4（146.5 mm）实测页面 |
| :--- | :--- |
| [![Word 2024 原生导出 PDF 中的纯矢量中文 A4 页面实测](assets/v4/word_a4_146mm_preview.png)](docs/workflow_v4.zh-CN.md) | [![TeX Live XeLaTeX 编译 PDF 中的 146.5 mm 落版实测](assets/v4/latex_a4_146mm_preview.png)](docs/workflow_v4.zh-CN.md) |

## 按问题找图

[21 个完整案例](docs/gallery.zh-CN.md)均使用可重复生成的合成数据。点击图片可获取数据表、绘图源码和成品。

| [8 次试验中的学习曲线](docs/cases/band.zh-CN.md) | [季节性温度异常](docs/cases/heatmaps.zh-CN.md) |
| :--- | :--- |
| [![单次曲线、均值和样本标准差](gallery/band/thumb.png)](docs/cases/band.zh-CN.md) | [![两处水域共用 −3 到 +3 °C 色标](gallery/heatmaps/thumb.png)](docs/cases/heatmaps.zh-CN.md) |

| [差异有多大？](docs/cases/intervals.zh-CN.md) | [谁的变化方向不同？](docs/cases/paired.zh-CN.md) |
| :--- | :--- |
| [![事件发生率之差与 95% 置信区间](gallery/intervals/thumb.png)](docs/cases/intervals.zh-CN.md) | [![反应时间有 10 人缩短、2 人延长](gallery/paired/thumb.png)](docs/cases/paired.zh-CN.md) |

| [定位噪声增大时](docs/cases/kalman.zh-CN.md) | [直线拟合是否合适？](docs/cases/residuals.zh-CN.md) |
| :--- | :--- |
| [![高噪声时段固定与自适应滤波误差](gallery/kalman/thumb.png)](docs/cases/kalman.zh-CN.md) | [![拱形残差提示非线性](gallery/residuals/thumb.png)](docs/cases/residuals.zh-CN.md) |

| [仪表读数一致吗？](docs/cases/agreement.zh-CN.md) | [通勤者如何评价公共交通？](docs/cases/survey.zh-CN.md) |
| :--- | :--- |
| [![两块压力表的读数差与一致性界限](gallery/agreement/thumb.png)](docs/cases/agreement.zh-CN.md) | [![以中立选项为中心的五级评价比例](gallery/survey/thumb.png)](docs/cases/survey.zh-CN.md) |

## 同一份数据能回答哪些问题？

| Matplotlib 基线 | SciFig 重绘 |
| :--- | :--- |
| [![两列反应时间观测](assets/paired-before.png)](gallery/paired/baseline.png) | [![橙色三角形标出两名反应变慢的参与者](gallery/paired/thumb.png)](gallery/paired/figure.png) |

两图在相同的坐标范围内展示全部 24 次测量，均按人连线。右图用橙色三角形标出 **12 人中有 2 人反应变慢**。[区间图案例](docs/comparison.zh-CN.md)则补上 6 组估计值与区间端点，方便精确查数。4 组受控重绘均使用合成输入，不能据此推断历史项目采用前后的效果。

| 估读点和区间 | 直接查数 |
| :--- | :--- |
| [![六组事件发生率差与区间](assets/intervals-before.png)](gallery/intervals/baseline.png) | [![每行增加估计值和两个端点，单位为百分点](gallery/intervals/thumb.png)](gallery/intervals/figure.png) |

[查看四组同数据重绘](docs/comparison.zh-CN.md) · [不同版本的单栏图例实测](docs/styles.zh-CN.md) · [论文排版前后字号](docs/placement.zh-CN.md)

## 深入使用

- 查阅 [OpenSciFig 4.0 全流程指南](docs/workflow_v4.zh-CN.md)、[统计与读图依据](docs/research.zh-CN.md)、[上游工具与许可](docs/upstream.zh-CN.md)和[120 组审图与性能实测](docs/validation.zh-CN.md)。
- 用 `scifig-workflow gallery --out figures` 重建全部案例，或运行 `python tools/benchmark_v4.py --out out-bench` 复现 12 类 4.0 基准与对照套件。
- [Classic 扩展](classic/README.zh-CN.md)提供另外 48 套模板、11 个主题、32 个矢量 SVG 图元、离线 Typst/CeTZ 示意图以及完整学术文档排版引擎（Word 原生 COM、TeX Live LaTeX、`scifig-classic placement-verify` 真实插图核验、可编辑 OMML 公式、三线表、参考文献审计、PDF 逐页审查、9 份通用文档 Profile 及仓库外私有档案覆盖）。
- 全部 [23 个统一 Agent 技能](skills/README.zh-CN.md)（15 个科研绘图 + 8 个学术文档排版）覆盖规划、选图、统计检查、视觉设计、盲审与文档排版，也可以不依赖助手独立运行。
- 使用 `scifig-sync status`、`scifig-sync doctor` 和 `scifig-sync publish-check` 执行单仓库环境自检、技能状态核对与发布前隐私扫描。
- CI 目标为 Windows 和 Linux 上的 Python 3.11 及以上版本。请勿安装 PyPI 上无关的同名项目 `scifig`。迁移前查看[发布范围](docs/scope.zh-CN.md)和[更新日志](CHANGELOG.md)。
- 自动检查无法判定样本独立性、验证实验结论、替代人工视觉审查或保证期刊接收。私人数据、学校专属模板与个人身份信息请保存在 Git 仓库之外（例如 `%LOCALAPPDATA%/SciFig/` 或 `~/.config/scifig/`）。

## 引用与贡献

使用[引用信息](CITATION.cff)并注明版本标签。[MIT 许可](LICENSE) · [第三方声明](THIRD_PARTY_NOTICES.md) · [参与贡献](CONTRIBUTING.md) · [反馈问题](https://github.com/AJ1E/SciFig-Workflow/issues/new/choose)
