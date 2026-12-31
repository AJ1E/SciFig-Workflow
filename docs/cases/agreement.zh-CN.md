# 两只压力表的配对读数相差多少？

[图廊](../gallery.zh-CN.md) · [安装](../install.zh-CN.md) · [English](agreement.md)

**Bland–Altman 一致性图** · 计量学 · `agreement`

[![64 对读数中，压力表 B 平均高出 1.29 kPa。一致性界限约为 −0.84 至 +3.41 kPa。](../../gallery/agreement/figure.png)](../../gallery/agreement/figure.png)

[PNG](../../gallery/agreement/figure.png) · [SVG](../../gallery/agreement/figure.svg) · [转曲 SVG](../../gallery/agreement/outlined.svg) · [PDF](../../gallery/agreement/figure.pdf) · [CSV](../../gallery/agreement/data.csv) · [生成清单](../../gallery/agreement/manifest.json) · [绘图脚本](../../src/scifig_workflow/cases.py)

**示例读图**　64 对读数中，压力表 B 平均高出 1.29 kPa。一致性界限约为 −0.84 至 +3.41 kPa。

## 何时选用

两种方法采用相同单位，且各对差值相互独立、近似正态、离散程度和偏倚稳定时，可评估一致性。同一对象有多对测量值时，应采用能处理对象内相关性的方法。

**避免误读**　一致性界限描述单次配对差值的范围，不能用作偏倚的置信区间。判断能否互换前应先确定可接受的误差范围。

## 统计量与处理过程

Bland–Altman 图展示平均差值及近似 95% 一致性界限，单位为 kPa。横轴为 A 和 B 的平均值，纵轴为 B 减 A。差值均值加减差值样本标准差的 1.96 倍得到上下界限。偏差绝对值达到差值样本标准差的 8 倍时，放大差值所在范围。

## 复现示例

示例使用随机种子 `42` 生成的合成数据。安装后运行以下命令，图片、数据和生成清单会写入 `figures/agreement/`。

```sh
scifig-workflow gallery --case agreement --out figures
```

## 换用自己的数据

将 [data.csv](../../gallery/agreement/data.csv) 以 UTF-8 编码另存为工作目录下的 `MY.csv`。保留表头，填满所有单元格，数值须为有限数且不带单位。命令不会把自备数据复制到输出目录，请保留输入文件以便复现。

至少填写 3 个不同的配对编号 `pair` 及同一条件下的读数 `gauge_a_kPa`、`gauge_b_kPa`（kPa）。各对差值须有变化。

匹配相同压力下的读数，保持仪器顺序一致。小样本估计的一致性界限有较大不确定性。

```sh
scifig-workflow gallery --case agreement --input MY.csv --out figures-custom
```
