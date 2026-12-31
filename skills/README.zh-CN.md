# SciFig Workflow 绘图技能

[English](README.md)

从下表按任务选择技能。每个目录有一份可独立使用的 `SKILL.md`，含中英文触发描述、英文操作步骤和合成数据示例。可以直接照着操作，也可以要求助手用中文讲解步骤并汇报结果。请保留原始命令选项、列名和文件名。

## 在当前项目试用

1. 在仓库根目录激活已安装 `scifig-workflow` 的项目环境，运行 `scifig-workflow --version` 核对版本。命令行工具由 Python 包提供，技能文件可以直接阅读。
2. 如果助手支持在项目的 `.agents/skills/` 中查找技能，按下面的例子复制一个绘图技能。要换成其他技能，将目录名改为索引中的完整名称。目标已存在时 `copytree` 会停止，保留原文件。更新前先核对现有副本。

```sh
python -c "from pathlib import Path; from shutil import copytree; name='scifig-scientific-plotting'; copytree(Path('skills')/name, Path('.agents/skills')/name)"
```

3. 按客户端需要重新打开项目或刷新技能列表。不同客户端的查找路径、信任设置和调用语法可能不同。支持美元符号调用时，可以这样试用。

> $scifig-scientific-plotting 请在新目录运行合成传感器数据示例，用中文解释缺测位置，列出绘图命令和最终图宽。

如果列表中找不到该技能，可以直接打开 `skills/scifig-scientific-plotting/SKILL.md`，请助手按文件执行。每个示例都在新的工作目录运行，避免复用输出路径时覆盖旧图。依赖装好后，示例仅使用本地文件，无需联网。托管助手可能在远程处理文件，提供未发表数据前请核对客户端的数据设置。

移除时先检查并保存需要的修改，只删除此前复制到本项目的目录，例如 `.agents/skills/scifig-scientific-plotting/`。保留源文件和其他技能，然后刷新列表。整个过程无需修改全局技能目录。

## 技能索引

调用名与目录名相同。`scifig-` 前缀便于区分其他来源的同名技能。

| 技能 | 适用任务 |
| --- | --- |
| [scifig-research-visualization](scifig-research-visualization/SKILL.md) | 根据研究问题、数据结构和阅读任务选择图形。 |
| [scifig-scientific-plotting](scifig-scientific-plotting/SKILL.md) | 绘制分组折线、散点和给定区间，核对缺测与单位。 |
| [scifig-scientific-design-system](scifig-scientific-design-system/SKILL.md) | 统一系列图的颜色、标记、字号和成图尺寸。 |
| [scifig-figure-composer](scifig-figure-composer/SKILL.md) | 组合多面板图，检查坐标对齐、共享色标和图注引用。 |
| [scifig-scientific-schematics](scifig-scientific-schematics/SKILL.md) | 从节点、方向和分支数量绘制并核对流程图。 |
| [scifig-scientific-statistics](scifig-scientific-statistics/SKILL.md) | 核对独立样本、配对关系、区间估计与误差带含义。 |
| [scifig-federated-learning-visualization](scifig-federated-learning-visualization/SKILL.md) | 比较联邦学习的轮次、种子间波动、客户端差异与通信开销。 |
| [scifig-kalman-visualization](scifig-kalman-visualization/SKILL.md) | 绘制卡尔曼滤波误差，区分测量噪声、状态协方差和一致性检验。 |
| [scifig-robotics-control-viz](scifig-robotics-control-viz/SKILL.md) | 展示机器人运动和控制响应，核对坐标系、同步关系与容差。 |
| [scifig-figure-data-audit](scifig-figure-data-audit/SKILL.md) | 追踪原始数据、转换和图中数值，检查缺测与图注。 |
| [scifig-paper-export](scifig-paper-export/SKILL.md) | 导出可编辑、转曲与位图版本，核验插入文稿后的显示。 |
| [scifig-pdf-preflight](scifig-pdf-preflight/SKILL.md) | 检查 PDF、SVG、PNG 或 TIFF 的放置尺寸、字体证据与有效分辨率。 |
| [scifig-paper-figure-review](scifig-paper-figure-review/SKILL.md) | 结合论文主张和图注复核图件的可读性、准确性与无障碍表达。 |
| [scifig-figure-blind-review](scifig-figure-blind-review/SKILL.md) | 匿名比较两版图件，交换展示顺序，披露 AI 参与和评审限制。 |
| [scifig-visualization-maintenance](scifig-visualization-maintenance/SKILL.md) | 复现图件并定位绘图代码、样式或依赖变更引发的回归。 |

### 学术文档排版技能（可选 Classic 文档引擎）

| 技能 | 适用任务 |
| --- | --- |
| [scifig-academic-document](scifig-academic-document/SKILL.md) | 识别课程论文、实验报告、学位论文与会议稿件，路由 Word 原生 COM、TeX Live LaTeX 与 Typst 闭环。 |
| [scifig-academic-typesetting](scifig-academic-typesetting/SKILL.md) | 管理 13 类隔离格式 Profile、四级优先级合并与冲突日志，严守 null 安全纪律。 |
| [scifig-template-extractor](scifig-template-extractor/SKILL.md) | 深度解析 Word OOXML 样式继承、主题与分节，或对 PDF 做带不确定性标注的几何反推。 |
| [scifig-word-formatting](scifig-word-formatting/SKILL.md) | 通过私有隔离 Word COM 格式化副本，处理中英文字体、分节页码、目录刷新与纯矢量插图。 |
| [scifig-latex-typesetting](scifig-latex-typesetting/SKILL.md) | 基于 TeX Live 编译与诊断 LaTeX 文稿（默认关闭 shell-escape），解析日志并安全清理辅助文件。 |
| [scifig-equation-table-citation](scifig-equation-table-citation/SKILL.md) | 生成与核验可编辑 Word OMML 公式、零数据篡改三线表及 GB/T 7714/IEEE/ACM/APA 引用与域保护。 |
| [scifig-pdf-layout-review](scifig-pdf-layout-review/SKILL.md) | 逐页渲染并程序化审计 PDF 版面、字体与有效 PPI，强制亲眼看图后签字放行。 |
| [scifig-document-compliance-diff](scifig-document-compliance-diff/SKILL.md) | 输出五态合规账本、执行副本限轮自动修复，并以全维度 Diff 验证正文与数据零篡改。 |

## 校验示例

从仓库根目录运行 [verify.py](verify.py)。第一条命令仅使用 Python 标准库检查全部 23 个技能的索引链接、名称、描述和示例结构。第二条还会使用已安装的基础包，在临时目录运行全部 15 个绘图技能示例。视觉判断和人工评审仍需单独完成。

```sh
python skills/verify.py
python skills/verify.py --examples
```

15 个科研绘图技能使用 `scifig-workflow`；8 个学术文档技能使用可选的 Classic 扩展包（Python 导入名 `scifig`，命令行 `scifig-classic`），可在统一开发环境或独立虚拟环境中安装使用。
