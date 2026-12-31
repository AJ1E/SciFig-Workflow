# 哪把刀具的加工偏差出现两个峰？

[图廊](../gallery.zh-CN.md) · [安装](../install.zh-CN.md) · [English](density.md)

**带观测刻线的密度图** · 制造工程 · `density`

[![每把刀具各加工 90 个零件。刀具 A 的峰在目标值以下，刀具 B 在目标值以上出现两个峰。](../../gallery/density/figure.png)](../../gallery/density/figure.png)

[PNG](../../gallery/density/figure.png) · [SVG](../../gallery/density/figure.svg) · [转曲 SVG](../../gallery/density/outlined.svg) · [PDF](../../gallery/density/figure.pdf) · [CSV](../../gallery/density/data.csv) · [生成清单](../../gallery/density/manifest.json) · [绘图脚本](../../src/scifig_workflow/cases.py)

**示例读图**　每把刀具各加工 90 个零件。刀具 A 的峰在目标值以下，刀具 B 在目标值以上出现两个峰。

## 何时选用

比较有正负之分的连续测量值的分布形态。横轴下方每条刻线表示一个零件。数据靠近物理边界时，请用经验分布或经过边界校正的估计方法。

**避免误读**　带宽变化可能使峰合并或分裂。每条曲线在整个实轴上的积分为 1。即使峰高超过 1，概率也应通过面积读取。

## 统计量与处理过程

各刀具的尺寸偏差采用高斯核密度估计，并附观测刻线。对以每个观测值为中心、面积为 1 的高斯核取平均。每组采用 Scott 带宽，即样本标准差乘以样本量的 −1/5 次幂。每组极值向外延伸 4 个带宽后取两个范围的并集。

## 复现示例

示例使用随机种子 `42` 生成的合成数据。安装后运行以下命令，图片、数据和生成清单会写入 `figures/density/`。

```sh
scifig-workflow gallery --case density --out figures
```

## 换用自己的数据

将 [data.csv](../../gallery/density/data.csv) 以 UTF-8 编码另存为工作目录下的 `MY.csv`。保留表头，填满所有单元格，数值须为有限数且不带单位。命令不会把自备数据复制到输出目录，请保留输入文件以便复现。

使用 2 个刀具名 `tool`。每把刀具至少填写 5 个唯一的零件编号 `part` 及对应的有符号偏差 `deviation_um`（微米），各组内的偏差须有变化。

用实测尺寸减去目标尺寸。若绘图总跨度超过较小带宽的 1,024 倍，请拆分绘制。

```sh
scifig-workflow gallery --case density --input MY.csv --out figures-custom
```
