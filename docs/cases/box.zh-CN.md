# 不同工艺的薄膜厚度分布有何差异？

[图廊](../gallery.zh-CN.md) · [安装](../install.zh-CN.md) · [English](box.md)

**带散点的箱线图** · 材料科学 · `box`

[![三种工艺各有 20 件样品。厚度中位数从高到低依次为 Spray、Dip 和 Spin。](../../gallery/box/figure.png)](../../gallery/box/figure.png)

[PNG](../../gallery/box/figure.png) · [SVG](../../gallery/box/figure.svg) · [转曲 SVG](../../gallery/box/outlined.svg) · [PDF](../../gallery/box/figure.pdf) · [CSV](../../gallery/box/data.csv) · [生成清单](../../gallery/box/manifest.json) · [绘图脚本](../../src/scifig_workflow/cases.py)

**示例读图**　三种工艺各有 20 件样品。厚度中位数从高到低依次为 Spray、Dip 和 Spin。

## 何时选用

在比较各组中位数和离散程度的同时，保留每件样品的观测值。若同一件样品经过多次测量，应选择能保留配对关系的图。

**避免误读**　须线外的点值得核查，仅凭位置不能将其剔除。

## 统计量与处理过程

各工艺的厚度中位数和四分位距（IQR），附全部观测值。箱体从第一四分位数 Q1 延伸到第三四分位数 Q3。须线延伸至 Q1 − 1.5 IQR 到 Q3 + 1.5 IQR 范围内最远的观测值。散点沿水平方向错开。

## 复现示例

示例使用随机种子 `42` 生成的合成数据。安装后运行以下命令，图片、数据和生成清单会写入 `figures/box/`。

```sh
scifig-workflow gallery --case box --out figures
```

## 换用自己的数据

将 [data.csv](../../gallery/box/data.csv) 以 UTF-8 编码另存为工作目录下的 `MY.csv`。保留表头，填满所有单元格，数值须为有限数且不带单位。命令不会把自备数据复制到输出目录，请保留输入文件以便复现。

填入 2 至 6 种工艺 `process`，每种工艺至少有 5 个不同的样品编号 `specimen`。`thickness_nm` 为正的厚度值，单位为纳米。

每件独立样品填一个测量值。散点横向错开仅为减少重叠。

```sh
scifig-workflow gallery --case box --input MY.csv --out figures-custom
```
