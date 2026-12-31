# 按最终刊印尺寸检查

[首页](../README.zh-CN.md) · [文件检查](checks.zh-CN.md) · [English](journals.md)

先确定刊物、年份、文章类型和投稿阶段，再从模板中量出**实际插图宽度**。8 磅文字缩到原宽的 75% 后只有 6 磅。先按目标宽度重画，再调字号。纯矢量线条没有像素分辨率，PDF 中的每张位图要按实际放置尺寸单独检查。

| 适用范围 | 检查内容 | 2026-12-31 核对来源 |
| --- | --- | --- |
| IEEE 期刊制图 | 常见单栏和双栏宽度为 88.9 和 182 mm。优先选择 PS、EPS 或 PDF 矢量图。彩色或灰度位图要求**高于** 300 dpi，黑白线稿位图**高于** 600 dpi。 | [IEEE 作者中心](https://journals.ieeeauthorcenter.ieee.org/create-your-ieee-journal-article/create-graphics-for-your-article/resolution-and-size/) |
| Elsevier 出版商图稿尺寸 | 按成品宽度，照片类 300 dpi、混合图 500 dpi、位图线稿 1000 dpi。[Signal Processing](https://www.sciencedirect.com/journal/signal-processing/publish/guide-for-authors) 的期刊页面未能独立核实，投稿前另查例外、字体与 AI 政策。 | [出版商尺寸表](https://www.elsevier.com/about/policies-and-standards/author/artwork-and-media-instructions/artwork-sizing) |
| Nature 终稿 | 本次未能核验动态页面。89 和 183 mm 仅用于试排，宽度、字号、面板字母和线宽须向编辑部确认。 | [Nature 终稿指南](https://www.nature.com/nature/for-authors/final-submission) |
| PLOS ONE 图稿文件 | 指南列出 300–600 dpi 和 6.68–19.05 cm 的宽度范围。另查格式、字体和文件大小，默认导出可能需要转换。 | [PLOS ONE](https://journals.plos.org/plosone/s/figures) |
| CHI 2026 录用后材料 | TAPS 源文件和 PCS 均需有意义的替代文字，描述读者应从图中了解的关系及例外。 | [CHI 2026](https://chi2026.acm.org/publication-ready-author-instructions/) |

## 试排两种栏宽

```sh
scifig-workflow gallery --case paired --out figures
scifig-workflow check figures/paired/figure.pdf --width-mm 88.9
scifig-workflow check figures/paired/figure.pdf --width-mm 182
```

比较最小字号、字体嵌入和待人工复核项。按实际尺寸打开两种排版，检查断点、裁切、图例顺序、线宽和灰度打印效果。插入文稿后再次检查导出的整篇 PDF。检查整篇文稿时省略宽度参数，以页面实际尺寸读取。另核对图注、抽样单位、样本量、不确定性和授权。

**替代文字示例**　12 人中有 10 人在第二次测量时反应更快。两条上升线对应反应变慢的参与者。本例使用合成观测。

修改 DPI 标签无法恢复缺失的细节。若期刊要求的位图分辨率高于本工具的 600 dpi 上限，请保留矢量母版并遵循出版流程。自动检查只能辅助定位问题，最终要求以期刊为准。
