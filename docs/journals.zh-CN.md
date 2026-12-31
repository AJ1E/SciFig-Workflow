# 按最终刊印尺寸检查图稿

[首页](../README.zh-CN.md) · [文件检查](checks.zh-CN.md) · [English](journals.md)

先从投稿模板量出**实际插图宽度**。8 磅文字缩到原宽的 75% 后只有 6 磅。用两种栏宽试排同一张图，比较缩放后的字号和线宽。

```sh
scifig-workflow gallery --case paired --out figures
scifig-workflow check figures/paired/figure.pdf --width-mm 88.9 --profile ieee --art line
scifig-workflow check figures/paired/figure.pdf --width-mm 182 --profile ieee --art line
```

投稿配置适合单独的图稿文件。多页 PDF 会把指定宽度应用于**每一页**。检查整篇文稿时，省略投稿配置和宽度参数，按页面实际尺寸读取。

## 如何解读结果

[离线配置文件](../src/scifig_workflow/profiles.json)记录适用范围、来源和核对日期。带 `profile_*` 前缀的检查项会追加在通用检查结果中。**error** 表示按指定前提，测量结果与明确要求冲突。**warning** 提醒核对建议、出版社通用目标或潜在偏差。**manual** 列出需要人工确认的事项。通用检查会保留低于 6 磅等提示，即使某刊允许更小字号。检查结果不构成合规证明。

搭配 `--profile` 使用 `--art` 声明**位图内容**。纯矢量线条没有像素分辨率。PDF 内的坐标轴可编辑、照片单独嵌入时，对照片选 `photo`。若文字或线条已与照片合成同一张位图，选 `combination`。黑白线稿选 `line`。默认 `auto` 只判断各种位图共用的最低门槛，类型会影响结论时提示人工确认。声明会用于所有测得的位图。若一张图含多种位图，需逐个对象对照各自的要求。

有效 ppi 取决于像素数和实际排版尺寸。1,200 像素宽的图铺满 4 英寸时恰好是 300 ppi。要达到 IEEE 照片要求，需要缩小排版宽度或提供更多原始像素。PNG 的分辨率元数据会取整，接近边界时请核实实际宽度。修改分辨率标签无法恢复缺失的细节。

## 适用阶段与来源

以下资料核对于 **2026-12-31**。请结合文章类型和投稿阶段复核最新要求。

### `ieee` · 期刊图稿

[IEEE 作者中心](https://journals.ieeeauthorcenter.ieee.org/create-your-ieee-journal-article/create-graphics-for-your-article/resolution-and-size/)给出常用栏宽 88.9 和 182 mm。优先使用 PS、EPS 或 PDF 矢量图。彩色或灰度位图需**高于 300 dpi**，黑白线稿位图需**高于 600 dpi**。等于门槛也不满足要求。另查具体期刊模板。

### `nature` · 印刷版终稿

编辑要求上传生产文件时，按 [Nature 终稿指南](https://www.nature.com/nature/for-authors/final-submission)核对。标准宽度为 89 和 183 mm，必要时可用 120–136 mm。整页深度为 247 mm，须给图注留空间。按最终尺寸核对 5–7 磅无衬线文字、8 磅粗体正体小写分图字母和 0.25–1 磅线宽。保留可编辑的标注、线条和叠加元素。照片在最大预期尺寸下须**至少 300 dpi**。Extended Data 另有要求。

选择 `--art line` 时，检查重点是线条是否为可编辑矢量，提高位图分辨率无法满足这项要求。声明为线稿或混合图的 PNG 和 TIFF 会报错。内嵌位图需人工确认线条是否已栅格化。PNG 和 SVG 还会提示核对印刷格式。

[期刊图示指南](https://www.nature.com/documents/Final_guide_to_authors.pdf)提供排版示例。[Nature 系列期刊通用 PDF](https://www.nature.com/documents/NRJs-guide-to-preparing-final-artwork.pdf)针对原创研究列出 88 和 180 mm。两者有差异时，本配置采用期刊终稿网页。网页链接的 Research Figure Guide 站点核对时返回 HTTP 404。

### `signal-processing` · 仅限 Elsevier 出版社通用建议

[Signal Processing 投稿指南](https://www.sciencedirect.com/journal/signal-processing/publish/guide-for-authors)核对时返回 HTTP 403。**本配置的所有数值判断均为出版社层面的提醒。** 投前请核对该刊尺寸、文件格式、例外情形和 AI 政策。

[图稿尺寸表](https://www.elsevier.com/about/policies-and-standards/author/artwork-and-media-instructions/artwork-sizing)给出 90、140 和 190 mm 栏宽，建议正文标注为 7 磅，上下标至少 6 磅。[图稿类型说明](https://www.elsevier.com/about/policies-and-standards/author/artwork-and-media-instructions/artwork-types)列出照片 300 dpi、混合位图 500 dpi、黑白位图线稿 1000 dpi，极细线稿可达 1200 dpi。请保留矢量母版，另查[接受的文件格式](https://www.elsevier.com/about/policies-and-standards/author/artwork-and-media-instructions/artwork-formats-checklist)、字体嵌入和单独提交的图注。

### `plos-one` · 获得暂定编辑接收决定后的正文图

[PLOS ONE](https://journals.plos.org/plosone/s/figures) 在这一阶段要求 **TIFF 或 EPS**。PDF、SVG 和 PNG 在这里均为中间文件，会触发格式错误。补充材料另有规则。

检查 TIFF 终稿时，请替换下方文件名和放置宽度。核对 `images[].axes_ppi` 中的两个值是否都在要求范围内。工具会标出多帧和透明通道，并对压缩、颜色模式、位深与文件大小给出提醒。图层、白边和标签须另查。EPS 请用其他工具检查。

```sh
scifig-workflow check figure.tif --width-mm 101.6 --profile plos-one
```

**扣除白边**后，图宽应为 66.8–190.5 mm，高度不超过 222.3 mm。核对 300–600 dpi、8–12 磅 Arial、Times 或 Symbol 字体，以及 RGB（每通道 8 位）或灰度模式。每图限一页，文件宜小于 10 MB。TIFF 要合并图层、去掉透明通道并使用 LZW 压缩。EPS 要嵌入字体或将文字转曲。图注放在文稿中。

### `chi-2026` · 录用后材料

[CHI 2026](https://chi2026.acm.org/publication-ready-author-instructions/) 建议尽可能使用矢量图。本配置不附加数值化的 dpi 门槛。请在 **TAPS 源文件和 PCS 两处**核对有意义的替代文字，同时确认图注位置、分图分组、文件名和 HTML5 渲染效果。

**合成数据的替代文字示例**　12 人中有 10 人在第二次测量时反应更快。两条上升线对应反应变慢的参与者。

## 检查边界

本工具对建议栏宽留出 0.5 mm 的取整余量。画布尺寸含白边，PLOS 画布超限时应量实际内容。字号和线宽只能依据测得的最小值进行判断，最小值在范围内仍可能有其他标注过大。请按实际尺寸检查裁切、图例顺序、色彩和灰度可读性。另核对图注、抽样单位、不确定性、授权和无障碍要求。

[实测单栏与双栏的 LaTeX 页面](placement.zh-CN.md)
