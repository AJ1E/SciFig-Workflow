# 各版本在相同任务上表现如何？

[首页](../README.zh-CN.md) · [数据与方法](research.zh-CN.md) · [上游工具](upstream.zh-CN.md) · [English](validation.md)

**改进最明显的是发现被遮住的观测点。** 如果只有标记边缘被注释遮住，检查仍可能通过。投稿前请放大查看首尾数据点及标签覆盖的区域。

| 相同输入与任务 | 0.1.0 | 0.2.0 | 0.3.0 |
| --- | ---: | ---: | ---: |
| 原 18 张刻意构造坏图中检出 | 6/18 | 16/18 | 18/18 |
| 原 18 张对应正常图中误报 | 0/18 | 0/18 | 0/18 |
| 扩展 120 组基准（80 开发 + 40 留出） | — | — | 120/120（0 误报） |
| 88.9 mm 栏宽下三组图例越界 | 6.96 mm | 0 mm | 0 mm |
| 65 mm 栏宽下同一图例越界 | 18.91 mm | 0 mm | 0 mm |
| 每轮重建并核验的原有案例 | 12/12 | 12/12 | 12/12 |
| 重建原有 12 例的 3 轮中位耗时 | 6.596 秒 | 8.357 秒 | 5.612 秒 |

v0.3.0 修复了此前漏检的 `mark_rim`（标记边缘部分遮挡）与 `rim_clip`（标记边缘裁切），并新增 `axes_overlap`、`bar_nonzero_baseline`、无色条时的 `missing_colorbar` 警告以及 PDF 中 Word 2024 降采样特征检测（`word_svg_rasterized` / `word_png_downsampled`）。[tools/audit_benchmark.py](../tools/audit_benchmark.py) 扩展至 120 组多样化对照（80 组开发集 + 40 组独立留出集，共 240 个样本，开发集 `TP=80, FP=0`，留出集 `TP=40, FP=0`）。通过单次 Agg 渲染复用与源码/版本哈希缓存，12 例重建 3 轮中位耗时降至 `5.612 秒`（`[5.612, 5.562, 6.026] 秒`，对比本机优化前中位数 `7.711 秒`）。

**历史前后对照边界说明**：本仓库中的 4 组并列对照（`intervals`、`paired`、`band`、`heatmaps`）均为 `scifig-workflow` 直接生成的同数据合成受控重绘。此外，同作者公开 MIT 仓库 [AJ1E/Adaptive-Kalman-Filtering](https://github.com/AJ1E/Adaptive-Kalman-Filtering) 在提交 `901d31b` 与 `d0a643a` 之间包含 3 组字节一致数据上的真实科研图重绘（`fig3`、`fig5`、`fig7`），但其由该仓库自身绘图脚本生成而非直接调用 `scifig-workflow` CLI，因此按来源严格区分记录，不混算为 SciFig CLI 历史采用对照。

[样式实测](styles.zh-CN.md)比较了 Matplotlib、SciencePlots、tueplots 和 CMasher。过长且没有空格的标识符仍可能越界。[论文页面](placement.zh-CN.md)和[灰度检查](accessibility.zh-CN.md)分别验证排版后的字号与异号数值的混淆风险。

## 复现实测

在 Python 3.11 及以上版本的独立环境中运行 [tools/audit_benchmark.py](../tools/audit_benchmark.py)，每次运行指定新输出目录。

```sh
python -m pip install -e .
python -m pip check
python -B -I tools/audit_benchmark.py --out current
```

每次运行会写出 `report.json`，分别统计 16 个缺陷类别下 **80 组开发集** 与 **40 组留出测试集** 的检出率、误报率、平均耗时以及 12 例图库重建耗时。仅在系统已安装且具备许可时使用 `--font SimHei`。测试脚本不分发字体。

[对照脚本](../tools/audit_benchmark.py)为每个情境配对生成一幅有缺陷图与一幅相似正常对照图。只要出现警告或错误即记为阳性，人工复核提示不计入。

- v0.1.0 检出空色条、文字相撞、文字裁切、低对比度及对数轴非正值（6/18）。
- v0.2.0 新增标记中心遮挡、标记越界、斜注释遮点与实线穿标签（16/18）。
- v0.3.0 基于实际渲染标记半径补齐 `mark_rim` 与 `rim_clip` 两类边缘漏检，新增 `axes_overlap`、`bar_nonzero_baseline`、无色条时的 `missing_colorbar` 警告及 Word 2024 PDF 降采样特征检查（`word_svg_rasterized` / `word_png_downsampled`），原 18 组达 18/18，扩展 120 组（80 开发 + 40 留出）达 120/120（0 误报）。合成测试衡量特定失效模式，仍须配合终稿目检。

## 实测条件和开销

Windows 测试环境为 Python 3.12.10、Matplotlib 3.11.2、NumPy 2.6.0、Pillow 13.0.0 与 pypdf 7.4.2。每轮计时汇总 12 例 `gallery` 调用（种子 42、300 dpi），计入生成数据、实时审图、四格式导出与清单校验，不含进程启动与 240 张审图基准。

同机预热字体缓存后三轮耗时：v0.1.0 为 `[9.117, 6.571, 6.596]` 秒（中位数 `6.596 秒`），v0.2.0 为 `[6.728, 8.357, 9.866]` 秒（中位数 `8.357 秒`），v0.3.0 借助单次 Agg 渲染复用与源码/版本哈希缓存降至 `[5.612, 5.562, 6.026]` 秒（中位数 `5.612 秒`）。另见[数值核对](../tests/test_more_cases.py)、[v0.3 审图测试](../tests/test_audit_v3.py)和[输入输出回归测试](../tests/test_diagnostics.py)。
