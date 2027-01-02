# 如何核查科研图

[首页](../README.zh-CN.md) · [图库](gallery.zh-CN.md) · [技能](../skills/README.zh-CN.md) · [English](research.md)

**读者能找出例外吗？** [配对案例](cases/paired.zh-CN.md)中，12 人有 10 人反应变快，另有两人变慢。按“后测减前测”复算[原表](../gallery/paired/data.csv)，P03 增加了 15 毫秒，P08 增加了 21 毫秒。只看均值会漏掉两人。连线保留配对关系，三角形让读者在没有颜色时也能认出增加的观测。数据为合成示例，无法据此推断干预效果。

公开资料核对日期为 2026-12-31。站内链接指向 SciFig 已有实现或人工复核步骤，外部资料用于说明选择依据与适用范围。下文依据公开源码和论文报告，未运行其他 Agent、引入其素材或用这些基准给 SciFig 打分。

## 先明确比较对象

| 读者要回答的问题 | SciFig 的处理 | 依据与限制 |
| --- | --- | --- |
| 谁发生了变化，变化多大？ | 先核对编号再连接[配对观测](cases/paired.zh-CN.md)。独立组可用[叠加全部观察值的箱线图](cases/box.zh-CN.md)。 | [From Data to Viz](https://www.data-to-viz.com/about.html) 按输入结构筛选图形，[Wilke 第 5 章](https://clauswilke.com/dataviz/directory-of-visualizations.html)按目的归类。仅凭两列数字无法确定是否配对。 |
| 多少请求达到了阈值要求？ | 在[经验累积分布](cases/ecdf.zh-CN.md)中读取阈值处的比例。相同的值合并为一次跳跃。 | [Python Graph Gallery](https://python-graph-gallery.com/) 的[箱线图示例](https://python-graph-gallery.com/boxplot/)说明摘要会隐藏个体值。只给四分位数通常无法回答任意阈值问题。 |
| 传感器一直在工作吗？ | 在[逐小时记录](cases/outage.zh-CN.md)中为第 30 至 38 小时留出空档。先确认计划采样频率。 | [Matplotlib Gallery](https://matplotlib.org/stable/gallery/index) 演示了[删掉缺测点后连线可能跨过空档](https://matplotlib.org/3.11.2/gallery/lines_bars_and_markers/masked_demo.html)。不规则采样在该时段可能本来就没有观测计划。 |
| 各面板能否直接比较？ | [多面板图](cases/panels.zh-CN.md)共用光照轴，[热图](cases/heatmaps.zh-CN.md)共用色标。单位不同的响应量各用自己的轴。 | [Wilke 第 21 章](https://clauswilke.com/dataviz/multi-panel-figures.html)讨论对齐与共用尺度。参阅取代[旧地址](https://matplotlib.org/stable/tutorials/intermediate/constrainedlayout_guide.html)的 [Matplotlib 现行指南](https://matplotlib.org/stable/users/explain/axes/constrainedlayout_guide.html)。调用 `tight_layout` 会关闭约束布局，导出后仍须检查。 |

以上图集用于选图和查阅实现方法。Matplotlib 本身是[运行依赖](../pyproject.toml)。复用条款见[第三方声明](../THIRD_PARTY_NOTICES.md)。

## 文献支持哪些判断

- **分布。** [Weissgerber 等，PLOS Biology，2015](https://journals.plos.org/plosbiology/article?id=10.1371%2Fjournal.pbio.1002128) 的观点文章调查了 703 篇生理学论文，展示了不同样本如何得到相同的汇总结果。小样本宜呈现观测点并保留配对关系。该研究没有给出普适的样本量分界，也没有排除用条形图表示计数。
- **不确定性。** *Nature Methods* 的 [Error bars](https://www.nature.com/articles/nmeth.2659) 与 [Replication](https://www.nature.com/articles/nmeth.3091) 公开预览分别提示误差棒重叠的解释风险和重复测量的相关性。[Cumming 等的全文](https://www.ebi.ac.uk/europepmc/webservices/rest/PMC2064100/fullTextXML)区分了数据离散程度与估计误差。[带状图](cases/band.zh-CN.md)在每个训练轮次绘出八次试验的均值 ±1 个样本标准差。增加轮次不会增加独立试验数。图注应交代独立单位与区间算法，不能单凭重叠判断显著性。
- **效应量。** [Ho 等，2019](https://www.nature.com/articles/s41592-019-0470-3) 主张同时呈现差异大小与不确定性（*Nature Methods* 通信，核对了公开预览）。[区间图](cases/intervals.zh-CN.md)中，疼痛缓解的事件率差为 100 × (347/500 − 271/500) = **15.2 个百分点**。此处按独立两组分别为各结局计算 95% Wald 区间，未作多重比较校正。配对或稀少事件需重新选法。本例没有实现作者提出的完整估计图。
- **色觉与标注。** [Crameri 等，2020](https://www.nature.com/articles/s41467-020-19160-7) 在 *Nature Communications* 观点文章中说明了不均匀的色彩渐变如何扭曲视觉差异。比较有正负之分的异常值时使用以零为中心的统一色标，类别另加形状或直接标注。检查灰度和色觉缺陷模拟图，两项检查均不能证明所有读者都能辨认。[Jambor 等，2021](https://journals.plos.org/plosbiology/article?id=10.1371/journal.pbio.3001161) 在 580 篇论文中发现比例尺、插图和标注问题。这项同行评议的元研究覆盖三个领域的图像类插图，相关项目仍需[人工复核](../skills/scifig-paper-figure-review/SKILL.md)。
- **成品尺寸。** [Rougier 等，第 1、3 条](https://journals.plos.org/ploscompbiol/article?id=10.1371%2Fjournal.pcbi.1003833)提醒读者考虑受众与媒介。按[排版后的宽度检查](checks.zh-CN.md)。宽度减半时 10 pt 文字变为 5 pt，提高位图分辨率无法改变字号。
- **复现。** [Sandve 等，第 1、7 条](https://doi.org/10.1371/journal.pcbi.1003285)建议保留每项结果的生成过程和绘图数据。把原始输入、代码和[清单](../gallery/paired/manifest.json)一起保存。输入变化后重新生成，尤其注意 [Quarto 的 freeze 设置](https://quarto.org/docs/projects/code-execution.html)。[showyourwork](https://github.com/showyourwork/showyourwork) 将复现扩展到整篇论文。SciFig 不依赖这两项工具。上述两篇规则清单均为社论。文件哈希一致也无法验证实验设计。

## 四种 Agent 工作流

日期对应仓库提交，可能仅涉及文档或维护，不能据此推断某项技能的维护频率。复用前应逐项查阅许可。

| 项目与固定版本 | 源码所示能力 | SciFig 的取舍 |
| --- | --- | --- |
| [K-Dense scientific-visualization](https://github.com/K-Dense-AI/scientific-agent-skills/blob/main/skills/scientific-visualization/SKILL.md) v1.4 · [cf1d86a](https://github.com/K-Dense-AI/scientific-agent-skills/commit/cf1d86a151032053f89089b79f24642240b754cb) · 2026-12-28 · [MIT](https://github.com/K-Dense-AI/scientific-agent-skills/blob/cf1d86a151032053f89089b79f24642240b754cb/LICENSE.md) | [技能说明](https://github.com/K-Dense-AI/scientific-agent-skills/blob/cf1d86a151032053f89089b79f24642240b754cb/skills/scientific-visualization/SKILL.md)区分导出规划与检查。[配色脚本](https://github.com/K-Dense-AI/scientific-agent-skills/blob/cf1d86a151032053f89089b79f24642240b754cb/skills/scientific-visualization/scripts/palette_audit.py)检查对比度和两两灰度明度差。 | 将[文件检查](checks.zh-CN.md)和[人工设计复核](../skills/scifig-scientific-design-system/SKILL.md)结合。灰度阈值只适合初筛。 |
| [zqinglin/figure-skill](https://github.com/zqinglin/figure-skill) · [87a07fc](https://github.com/zqinglin/figure-skill/commit/87a07fcb363e1b3c3145d37785cc30bc35476c6a) · 2026-12-30 · [自定义 MITNC-1.0](https://github.com/zqinglin/figure-skill/blob/87a07fcb363e1b3c3145d37785cc30bc35476c6a/LICENSE) | 提供[样式模块](https://github.com/zqinglin/figure-skill/blob/87a07fcb363e1b3c3145d37785cc30bc35476c6a/figure_style.py)，[选图规则](https://github.com/zqinglin/figure-skill/blob/87a07fcb363e1b3c3145d37785cc30bc35476c6a/SKILL.md)禁止仅含两点的折线。许可排除特定主体，并附带下游约束。 | 时间序列保留中间观测。若每人仅有两次测量，仍可用[配对连线](cases/paired.zh-CN.md)表示同一人。规格以[目标刊物要求](journals.zh-CN.md)为准。 |
| [figures4papers](https://github.com/ChenLiu-1996/figures4papers) · [daa2833](https://github.com/ChenLiu-1996/figures4papers/commit/daa2833f03878454cb9b6ad3f9ecb68acad36ade) · 2026-11-22 · [CC BY-NC 4.0](https://github.com/ChenLiu-1996/figures4papers/blob/daa2833f03878454cb9b6ad3f9ecb68acad36ade/LICENSE) | [技能入口](https://github.com/ChenLiu-1996/figures4papers/blob/daa2833f03878454cb9b6ad3f9ecb68acad36ade/scientific-figure-making/SKILL.md)按 Matplotlib 出版任务引导读者查阅专题资料和项目示例，范围不含交互仪表盘。 | 在[案例页](cases/box.zh-CN.md)串联问题、表格字段和可运行示例。图库采用原创合成数据。 |
| [PaperBanana](https://github.com/dwzhu-pku/PaperBanana/blob/a167e5bbca68b48d3d4778917e49b676d86b04ef/README.md) · [a167e5b](https://github.com/dwzhu-pku/PaperBanana/commit/a167e5bbca68b48d3d4778917e49b676d86b04ef) · 2026-12-24 · [Apache-2.0](https://github.com/dwzhu-pku/PaperBanana/blob/a167e5bbca68b48d3d4778917e49b676d86b04ef/LICENSE) | [绘图模块](https://github.com/dwzhu-pku/PaperBanana/blob/a167e5bbca68b48d3d4778917e49b676d86b04ef/agents/visualizer_agent.py)可执行生成的绘图代码，[评审模块](https://github.com/dwzhu-pku/PaperBanana/blob/a167e5bbca68b48d3d4778917e49b676d86b04ef/agents/critic_agent.py)复核结果。README 另有专利申请提示，此处未评估其法律范围。 | 分开[绘图](../src/scifig_workflow/cases.py)与[数据核查](../skills/scifig-figure-data-audit/SKILL.md)。本项目图库可在本地运行，无需模型。 |

## 外观之外还要评什么

前五项均收录于同行评议会议。前两项用会议官网核对收录情况，用所链论文版本核对方法和结果。各研究任务与计分方式不同，分数不能直接比较。

| 研究 | 结果或盲点 | 可执行的检查 |
| --- | --- | --- |
| [ChartMimic](https://arxiv.org/abs/2406.09961) · [ICLR 2025](https://iclr.cc/virtual/2025/poster/28138) | [第 2 版](https://arxiv.org/html/2406.09961v2)使用 4,800 组图形、指令和代码。模型评审结合文字、布局、类型和颜色评分，仍可能漏掉标记细节。 | 用相同数据比较[原图和重绘图](comparison.zh-CN.md)，另查标记含义与数量。 |
| PaperBanana · [ICML 2026](https://icml.cc/virtual/2026/poster/65206) | [第 2 版附录 A](https://arxiv.org/html/2601.23265v2)报告了图像模型在密集图中虚构数值、重复元素的情况。人对方法示意图的偏好无法证明数值准确。 | 从 CSV 复算结果。在[流程图](cases/flow.zh-CN.md)中逐个核对分支计数。 |
| [ClimateViz · EMNLP 2025](https://aclanthology.org/2025.emnlp-main.1196/) | 气候图表中的陈述可能得到支持、被反驳或证据不足。研究发现模型在统计推理上仍有困难。 | 问[配对数据](cases/paired.zh-CN.md)能否证明因果关系。答案是证据不足。 |
| [Chart2Code · ACL 2026](https://aclanthology.org/2026.acl-long.616/) | 2,186 项任务分为复刻、编辑、长表生成。提示语均为英语。 | 分开测试重建示例和[换用新表](tutorial.zh-CN.md)，再以印刷尺寸检查翻译后的标签。 |
| [MisVisAgentBench · Findings of EMNLP 2026](https://aclanthology.org/2026.findings-emnlp.1993/) | 换成有误导性的仪表盘后，网页 Agent 的平均任务成功率下降超过 34 个百分点。实验没有测试阅读静态论文的人。 | 保持数据一致，每次只换一种编码，同时记录误判和偏好。 |
| [matplotgym](https://arxiv.org/abs/2612.08586) · **预印本**，2026-12-05 | [第 1 版](https://arxiv.org/html/2612.08586v1)报告 265 篇论文的 668 项任务，选错数据占**总失分**的 43%。参考图只是多种合理方案之一。 | 先查选行、排除规则与聚合，再评布局。尚未核实同行评议版本。 |

**试做一次盲评。** 隐去版本名，以相同宽度展示[两张配对图](comparison.zh-CN.md)。先问有多少人变慢，记录答案与用时，再询问偏好。下一位读者反向观看。用 CSV 和[数值测试](../tests/test_recompute.py)核对答案。[盲评流程](../skills/scifig-figure-blind-review/SKILL.md)是建议的验证方法，尚无证据表明某一版本能让读者回答得更好。

## OpenSciFig 4.0 顶会案例与规则分层说明

OpenSciFig 4.0 的版面、密度与科学性审计规则源自对 2025–2026 年公开可访问顶会/顶刊 PDF 页面的直接视觉检查——包括 CVPR 2025 [VGGT](https://arxiv.org/pdf/2503.11651) Fig. 2（清晰的空间分组架构图）、JMLR 2025 [Sucker 等](https://www.jmlr.org/papers/volume26/24-0486/24-0486.pdf) 第 20 页 Fig. 3（共享纵轴与双通道编码，以及重复图例反例）和 USENIX NSDI 2026 [Fang 等](https://www.usenix.org/system/files/nsdi26-fang.pdf) Fig. 22、[Luo 等](https://www.usenix.org/system/files/nsdi26-luo.pdf) Figs. 12/14/16（跨栏 3×4 合理高密度矩阵、单栏拥挤上限与显式 `×` 失败标注）——并结合官方出版指南制定。公开仓库不复制任何未经授权的论文原图。

OpenSciFig 4.0 明确区分三类规则来源，避免将工程建议误作官方硬性标准：

1. **已公开的出版商/会议规范**：版宽与技术要求核验自 [IEEE Author Center](https://journals.ieeeauthorcenter.ieee.org/create-your-ieee-journal-article/create-graphics-for-your-article/)（`3.5 / 7.16 in`、300/600 DPI、8–10 pt）、[ACM TAPS](https://authors.acm.org/proceedings/production-information/taps-production-workflow)（`3.33 / 7.0 in`、推荐矢量与替代文本）及 [Nature Portfolio](https://www.nature.com/nature/for-authors/final-submission)（`89 / 120–136 / 183 mm`、5–7 pt 无衬线字体、8 pt 粗体小写子图编号、0.25–1.0 pt 线宽）。而 `chinese_a4_146_5`（A4 `210 mm − 2 × 31.75 mm = 146.5 mm`）属于常见 A4 模板版心约定，可通过 `read_docx_layout` 按实际 `.docx` 模板自动覆盖，并非通用强制国标。
2. **实测论文中的常见范式与缺陷**：共享顶部无边框图例与外缘坐标标签的跨栏多面板矩阵可保持清晰，而在单栏内硬塞 3 列以上数值图常使有效刻度字号跌至 `4–5 pt`；高频缺陷包括多子图重复图例、缺失误差带、灰度下不可分的纯色曲线、隐去 OOM/不收敛失败样本，以及图内文字与图注数值不一致。
3. **可配置工程建议**：[density.py](../src/scifig_workflow/density.py) 中的复杂度阈值、[science_audit.py](../src/scifig_workflow/science_audit.py) 中的 100 分内部评分标准及限轮视觉精修建议均明确标注为工程启发式配置，而非官方会议硬规则。详见 [workflow_v4.zh-CN.md](workflow_v4.zh-CN.md)。
