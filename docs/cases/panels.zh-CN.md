# 叶绿素与生物量如何随光照变化？

[图廊](../gallery.zh-CN.md) · [安装](../install.zh-CN.md) · [English](panels.md)

**对齐的响应图组** · 植物生理学 · `panels`

[![5 个光照水平各有 6 株植物。随着光照增强，平均叶绿素含量下降，平均生物量上升。](../../gallery/panels/figure.png)](../../gallery/panels/figure.png)

[PNG](../../gallery/panels/figure.png) · [SVG](../../gallery/panels/figure.svg) · [转曲 SVG](../../gallery/panels/outlined.svg) · [PDF](../../gallery/panels/figure.pdf) · [CSV](../../gallery/panels/data.csv) · [生成清单](../../gallery/panels/manifest.json) · [绘图脚本](../../src/scifig_workflow/cases.py)

**示例读图**　5 个光照水平各有 6 株植物。随着光照增强，平均叶绿素含量下降，平均生物量上升。

## 何时选用

沿相同的实验梯度比较两个单位不同的响应变量。若关注同一植株两项指标之间的关系，应直接以两项指标为横纵轴作散点图。

**避免误读**　两个纵轴的单位不同。图上斜率接近不能说明效应量相同。圆点为了减少重叠而横向错开，实际光照水平以菱形对应的横坐标为准。

## 统计量与处理过程

各光照水平下单株的叶绿素与生物量测量值以及相应的算术均值。按光照水平分组，分别计算两项指标的均值。两个子图使用相同的光照横轴，空心圆代表单株测量值，连线上的菱形代表均值。

## 复现示例

示例使用随机种子 `42` 生成的合成数据。安装后运行以下命令，图片、数据和生成清单会写入 `figures/panels/`。

```sh
scifig-workflow gallery --case panels --out figures
```

## 换用自己的数据

将 [data.csv](../../gallery/panels/data.csv) 以 UTF-8 编码另存为工作目录下的 `MY.csv`。保留表头，填满所有单元格，数值须为有限数且不带单位。命令不会把自备数据复制到输出目录，请保留输入文件以便复现。

`light_umol_m2_s` 至少有 2 个非负光照水平，单位为 µmol m⁻² s⁻¹。每级至少有 2 个不同的植株编号 `plant`。叶绿素 `chlorophyll_mg_g`（mg/g）和生物量 `biomass_g`（g）均须为正。

将同一株植物的两个测量值放在同一行。填写各植株的原始观测值，由脚本重新计算均值。

```sh
scifig-workflow gallery --case panels --input MY.csv --out figures-custom
```
