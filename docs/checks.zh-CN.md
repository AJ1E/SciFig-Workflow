# 按印刷尺寸检查图片

[首页](../README.zh-CN.md) · [图廊](gallery.zh-CN.md) · [English](checks.md)

先在 Matplotlib 图对象上运行 `audit_figure`，定位需要修改的文字、坐标轴和色条。导出后，再用 `check` 按论文中的实际排版宽度检查文件。其他绘图软件导出的文件也能直接检查，无需重画。

## 上手示例

下面的图原宽 4 英寸（101.6 毫米）。缩到一半宽度时，原本 10 磅的轴标签只剩 5 磅。PDF 仍保留矢量文字，单独提高栅格图的分辨率无法放大印刷后的文字。

```python
import matplotlib as mpl
from matplotlib.figure import Figure
from scifig_workflow import audit_figure, inspect_file

fig = Figure(figsize=(4, 2), layout="constrained")
ax = fig.subplots()
ax.plot([0, 1, 2], [2, 3, 6])
ax.set_xlabel("Elapsed time (s)", fontsize=10)
ax.set_ylabel("Distance (m)", fontsize=10)
for issue in audit_figure(fig):
    print(issue["object"], issue["message"])

with mpl.rc_context({"pdf.fonttype": 42}):
    fig.savefig("distance.pdf")
report = inspect_file("distance.pdf", width_mm=50.8)
print(report["min_text_pt"], report["issues"])
```

也可以在命令行里比较同一文件的两种排版宽度。

```sh
scifig-workflow check distance.pdf --width-mm 50.8
scifig-workflow check distance.pdf --width-mm 101.6
```

## 读懂检查结果

每项结果都有规则代码 `code`、严重程度 `severity`、对象位置 `object` 和说明 `message`。`error` 表示检测到文字边界越界等具体问题，`warning` 表示需要关注的风险，`manual` 表示需要结合上下文或目视判断。即使未发现异常，导出文件仍会收到 `visual_review` 提醒。请对照原图检查最终效果，尤其是正负号、单位、标签以及颜色与数值的对应关系。

### Matplotlib 图对象

| 规则 | 检查和处理方法 |
| --- | --- |
| `text_clipped`、`text_near_edge` | Agg 测量标题、注释、刻度、轴标签、图例及画布文字。超出画布或矩形裁剪边界超过 0.5 磅时报错，留白不足 1 磅时警告。可为副标题预留空间或精简文字。 |
| `text_overlap` | 文字边界跟随旋转角度，每边向内收 0.6 磅后仍相交。根据报告定位两个标签，可减少刻度、增大间距或缩短文字。 |
| `low_contrast` | 文字与局部主要背景色的估计对比度低于 3∶1。请结合透明度、纹理和实际纸张底色判断。 |
| `empty_colorbar`、`missing_colorbar` | 空白或均匀单色的色条会报错。若有意为之，请另行复核。若标量图像或网格缺少可识别的色条，会提示人工核对。多个面板可能共用色条，也可能已在图注中解释色阶或使用了标定过的灰度图。 |
| `flat_scale`、`empty_scale`、`log_domain` | 检查色阶上下限是否相等、图层是否缺少未被遮罩的有限标量、对数轴上的折线是否包含非正坐标。调整尺度前先核对数据。 |

检查会用 Agg 按图对象当前尺寸绘制一次，可能触发 Matplotlib 布局调整。文字矩形只能近似表示字形。多行文字、自定义绘图对象、箭头、非矩形裁剪、刻意使用的单色色条及非线性色阶都需要目视核对。即使标签清晰，内嵌色条也可能遮挡数据。保存时裁边、切换渲染后端或字体替换都会影响最终边界。

### 导出文件

`width_mm` 和 `height_mm` 记录原始尺寸，`target_width_mm` 和 `target_height_mm` 记录等比例排版后的尺寸。未指定宽度时优先采用文件自带的物理尺寸。`min_text_pt` 和 `effective_ppi` 分别表示排版后可测文字的最小字号及可测栅格图的最低分辨率。`images` 和 `fonts` 记录对象明细。最小值为空可能表示图中没有这类对象，也可能表示无法测量，请结合检查提示判断。

| 格式 | 如何理解报告 |
| --- | --- |
| PDF | 逐页读取裁剪框 CropBox、旋转角度和用户单位。顶层尺寸取第一页，最小值覆盖所有页面。通过文字显示指令定位实际使用的字体，并沿子字体描述符检查字体程序流。Type 3 字形程序有单独提示。栅格图按每次放置时的变换计算，包括重复引用的 Form XObject。 |
| SVG | 绝对长度按每英寸 96 个 CSS 像素换算。结合 viewBox、内联样式、简单等比例缩放和内嵌 PNG/JPEG 尺寸进行估算。不会下载外部图片。样式表、嵌套视口（含 `<use>` 引用 `<symbol>` 时未知的缩放比例）、未支持的变换和字体替换可能影响结果。 |
| TIFF | 支持 .tif 和 .tiff。只测量首帧，存在多帧时会警告。读取方向、单位和双轴分辨率。没有物理单位时，若指定宽度，仍使用双轴比值推算像素形状。位图中的文字需目检。 |
| PNG | 读取像素尺寸和可选的分辨率元数据。缺少元数据时可直接指定排版宽度。例如，宽 1200 像素的图排成 101.6 毫米宽，对应 300 ppi。PNG 没有独立的文字对象。 |

`editable_text` 表示是否检测到 PDF 文字显示指令或 SVG 文字元素。请在目标软件中实际尝试编辑和复制。嵌入的字体子集可能缺少修改时需要的新字。转曲文字、扫描标签和栅格图内部的文字无法按文字对象测量。纯矢量图没有栅格分辨率。插值放大可以提高报告中的 ppi 数值，但无法恢复缺失的细节。

`small_text` 和 `low_ppi` 分别使用 6 磅和 300 ppi 作为通用提醒阈值，并为舍入误差留出少量余量。出版方可能对图中文字、照片和线条图分别规定不同标准，请核对最新投稿要求。文件检查只读取结构和元数据，无法判定实际裁切、对比度、科研结论或期刊合规性。请按实际尺寸查看排版后的文档，条件允许时再检查纸质样张。

## 读图时还要检查哪些遮挡

`mark_outside` 检查直角坐标轴外的标记中心。`mark_overlap` 检查散点或折线标记的中心是否落到图例或轴内注释的边界中。`line_overlap` 提示无标记实线穿过有填充的文字框或图例。数据位置以 `axes[0]` 等坐标轴编号开头，另一对象可指向 `figure.legend[0]` 等共享图例。透明区域、虚线、只遮住标记边缘、复杂裁剪或跳点绘制仍可能误报或漏报。请看[实测反例](validation.zh-CN.md)和[灰度专版](accessibility.zh-CN.md)。[论文页面示例](placement.zh-CN.md)演示了 PDF 描边、对象和页码定位。
