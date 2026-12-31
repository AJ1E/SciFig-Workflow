# 两版在相同任务上表现如何？

[首页](../README.zh-CN.md) · [数据与方法](research.zh-CN.md) · [上游工具](upstream.zh-CN.md) · [English](validation.md)

**改进最明显的是发现被遮住的观测点。** 如果只有标记边缘被注释遮住，检查仍可能通过。投稿前请放大查看首尾数据点及标签覆盖的区域。

| 相同输入与任务 | 0.1.0 | 0.2.0 |
| --- | ---: | ---: |
| 18 张刻意构造的坏图中检出 | 6 | 16 |
| 18 张对应正常图中误报 | 0 | 0 |
| 88.9 mm 栏宽下三组图例越界 | 6.96 mm | 0 mm |
| 65 mm 栏宽下同一图例越界 | 18.91 mm | 0 mm |
| 每轮重建并核验的原有案例 | 12/12 | 12/12 |
| 重建原有 12 例的耗时中位数 | 6.596 秒 | 8.357 秒 |

[样式实测](styles.zh-CN.md)比较了 Matplotlib、SciencePlots、tueplots 和 CMasher。过长且没有空格的标识符仍可能越界。[论文页面](placement.zh-CN.md)和[灰度检查](accessibility.zh-CN.md)分别验证排版后的字号与异号数值的混淆风险。

## 复现实测

在 0.2.0 源码根目录使用 Python 3.12 和单独的虚拟环境。保留[同一份脚本](../tools/audit_benchmark.py)，先后安装两个版本。重复运行时另选新目录。

```sh
python -m pip install https://github.com/AJ1E/SciFig-Workflow/releases/download/v0.1.0/scifig_workflow-0.1.0-py3-none-any.whl
python -B -I tools/audit_benchmark.py --out first
python -m pip install -e .
python -m pip check
python -B -I tools/audit_benchmark.py --out current
```

每轮生成 `report.json` 和图片。若本机已安装 SimHei 且许可允许，可加 `--font SimHei`。本地两个版本都在 SVG 和 PDF 中保留了预期的四处中文文字，PDF 文字可提取，所用 Type 0 字体已嵌入。本测试不分发字体。

[对照脚本](../tools/audit_benchmark.py)为每个情境各做一幅有缺陷的图和一幅相似正常图。每图只要出现警告或错误就记为一次阳性，不限问题代码，人工提醒不计入。另行查看了提示和成图。两个版本生成的 36 张对照 PNG 哈希逐一相同。

- 两版都能发现空色条、文字相撞、文字超出页面或坐标区、对比度偏低，以及对数轴上的非正观测。
- 新版还检出了散点与折线标记被挡、标记中心越界、斜注释盖住数据点、有底色的文字框挡住实线等问题。斜注释与点错开、文字落在虚线空隙的正常对照没有误报。
- 两版都漏掉 `mark_rim` 中**部分圆点被挡**和 `rim_clip` 中**圆点边缘被裁**。当前检查依据标记中心，边缘仍需目检。这组构造样例参与了改进过程，无法据此估计真实投稿场景的准确率。

## 实测条件和开销

Windows 环境为 Python 3.12.10、Matplotlib 3.11.2、NumPy 2.6.0、Pillow 13.0.0 和 pypdf 7.4.2。首版使用 wheel，新版以可编辑方式安装。每轮累加 12 次 `gallery` 调用的耗时，种子 42、300 dpi，计入合成数据、图对象检查、导出和生成清单。不计进程启动、36 张对照图、后续校验和中文测试。

三轮顺序为旧新、新旧、旧新。首版分别耗时 9.117、6.571、6.596 秒，新版分别耗时 6.728、8.357、9.866 秒。耗时范围重叠，结果只代表一台字体缓存已预热的机器。

原有 12 例的 CSV 哈希跨版本一致。4 幅 PNG 有变化，配对图增加了方向图例，温度、厚度和流程图改用更通用的文字。每轮核验了清单以外的 76 个文件。[新增的 9 例](gallery.zh-CN.md)不计入耗时比较。另见[数值核对](../tests/test_more_cases.py)和[输入输出回归测试](../tests/test_diagnostics.py)。
