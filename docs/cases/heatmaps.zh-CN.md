# 两地温度距平在哪些月份和深度存在差异？

[图廊](../gallery.zh-CN.md) · [样式对照](../comparison.zh-CN.md#heatmaps) · [灰度打印版](../accessibility.zh-CN.md) · [安装](../install.zh-CN.md) · [English](heatmaps.md)

**共用色标的热图** · 水环境科学 · `heatmaps`

[![两站点的热图共用 −3 至 +3 °C 的色标，最大正距平出现在 Inlet 站 7 月的表层。](../../gallery/heatmaps/figure.png)](../../gallery/heatmaps/figure.png)

[PNG](../../gallery/heatmaps/figure.png) · [SVG](../../gallery/heatmaps/figure.svg) · [转曲 SVG](../../gallery/heatmaps/outlined.svg) · [PDF](../../gallery/heatmaps/figure.pdf) · [CSV](../../gallery/heatmaps/data.csv) · [生成清单](../../gallery/heatmaps/manifest.json) · [绘图脚本](../../src/scifig_workflow/cases.py)

**示例读图**　两站点的热图共用 −3 至 +3 °C 的色标，最大正距平出现在 Inlet 站 7 月的表层。

## 何时选用

在对应的深度和月份比较各站点偏离参考温度的方向和幅度。深度向下增加，即使深度间隔不同，各行仍等高。若观测不完整，应采用能明确标出缺测单元格的图。

**避免误读**　零表示与参考温度相同，仅凭距平无法判断实际水温。

## 统计量与处理过程

按站点、月份和深度展示带正负号的温度距平，单位为摄氏度。每个站点将输入距平排成深度与月份的网格。两图共用以零为中心、范围为 −3 至 +3 °C 的发散色标。

## 复现示例

示例使用随机种子 `42` 生成的合成数据。安装后运行以下命令，图片、数据和生成清单会写入 `figures/heatmaps/`。

```sh
scifig-workflow gallery --case heatmaps --out figures
```

## 换用自己的数据

将 [data.csv](../../gallery/heatmaps/data.csv) 以 UTF-8 编码另存为工作目录下的 `MY.csv`。保留表头，填满所有单元格，数值须为有限数且不带单位。命令不会把自备数据复制到输出目录，请保留输入文件以便复现。

两个站点 `site` 共用 2 至 10 个非负深度 `depth_m`，单位为米。每个站点的每个深度须包含 1 至 12 月 `month`，每月一行。`anomaly_C` 范围为 −3 至 +3 °C，含端点。

导入前用实测温度减参考温度，并注明基准期。如有超出范围的距平，请同步修改脚本里的色标和输入校验。

```sh
scifig-workflow gallery --case heatmaps --input MY.csv --out figures-custom
```
