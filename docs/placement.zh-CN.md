# 在论文页面上检查字号和线宽

[首页](../README.zh-CN.md) · [投稿配置](journals.zh-CN.md) · [文件检查](checks.zh-CN.md) · [English](placement.md)

同样放在 **88.9 mm** 宽的栏里，直接缩放宽版 PDF 会把文字缩至 **4.88 磅**。按单栏宽度重新绘制，文字仍为 **10 磅**。两图中蓝色传感器在第 10 分钟都保留了缺测断点。

[![从 LaTeX 同一页面截取的两幅图。左图缩小后字很小，右图重排后刻度更少、字号更大。](../assets/column-proof.png)](../assets/column-proof.png)

左右两图从渲染后的同一页一起截取，使用[相同的十条合成记录](../src/scifig_workflow/sample.csv)，坐标范围和观测顺序相同。右图占用更多高度，刻度更少，纸面线条更粗。长宽比改变也会影响斜率观感，请按坐标读数。

## 复现排版

安装本项目后，在源码根目录运行[排版脚本](../tools/placement.py)，输出指定到新目录。此示例需要 `pdflatex`、`geometry` 和 `graphicx`。日常绘图无需安装 TeX。

```sh
python tools/placement.py --out proof
scifig-workflow check proof/wide/figure.pdf --width-mm 88.9
scifig-workflow check proof/narrow/figure.pdf --width-mm 88.9
scifig-workflow check proof/proof.pdf
```

打开 `proof/proof.pdf` 和 `proof/measurements.json`。脚本在一页 A4 纸上放置两次宽版矢量 PDF 和一次窄版 PDF。检查整份论文时保留页面原尺寸。若对整页指定 `--width-mm 88.9`，测量的就会是整页缩到单栏后的结果。

| 放置方式 | 最小可测字号 | 最小描边宽度 |
| --- | ---: | ---: |
| 宽版 PDF 原宽 182 mm | 10 磅 | 0.60 磅 |
| 宽版缩至 88.9 mm | 4.8846 磅 | 0.2931 磅 |
| 按 88.9 mm 重绘 | 10 磅 | 0.60 磅 |
| 编译后整页的实测最小值 | 4.8846 磅 | 0.2931 磅 |

本次 Windows 实测中，最小文字位于 `page[1]/Im1@18/F1@37`，整页检查给出 `small_text` 提醒。按放置位置统计的六条记录对应五个独立字体资源，均已嵌入。宽图复用了两次。对象编号随导出器变化。[PDF 检查代码](../src/scifig_workflow/audit.py)会追踪 Form XObject 和页面变换。非等比变换下报告描边宽度的下界。低于 0.25 磅会触发通用细线提醒。转曲字、图片内的字和裁剪对象仍需目视确认。

请继续查看最终稿的图注及其他编辑器插入的图。本例验证了 LaTeX 排版，未测试 Word 自动化、具体刊物文档类或纸质打印。TeX 日志可能含本机路径，请留在本地。
