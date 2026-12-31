# 哪个地区的收入更集中？

[图廊](../gallery.zh-CN.md) · [安装](../install.zh-CN.md) · [English](lorenz.md)

**洛伦兹曲线** · 经济学 · `lorenz`

[![东区曲线向下偏离均等线的幅度更大。东区基尼系数为 0.528，西区为 0.192。](../../gallery/lorenz/figure.png)](../../gallery/lorenz/figure.png)

[PNG](../../gallery/lorenz/figure.png) · [SVG](../../gallery/lorenz/figure.svg) · [转曲 SVG](../../gallery/lorenz/outlined.svg) · [PDF](../../gallery/lorenz/figure.pdf) · [CSV](../../gallery/lorenz/data.csv) · [生成清单](../../gallery/lorenz/manifest.json) · [绘图脚本](../../src/scifig_workflow/cases.py)

**示例读图**　东区曲线向下偏离均等线的幅度更大。东区基尼系数为 0.528，西区为 0.192。

## 何时选用

比较各户等权时的相对收入集中程度。调查权重不等或存在负收入时，应选用明确处理这些情况的估计方法。

**避免误读**　基尼系数较大表示收入更不均，不能据此判断平均收入水平。若曲线交叉，还需比较具体分位的收入份额。

## 统计量与处理过程

各地区的经验洛伦兹曲线和未经小样本校正的基尼系数。在各区内按收入递增排序，从原点开始绘制家庭累计占比与收入累计占比的关系。用梯形法计算曲线下面积，1 减去面积的两倍即基尼系数。

## 复现示例

示例使用随机种子 `42` 生成的合成数据。安装后运行以下命令，图片、数据和生成清单会写入 `figures/lorenz/`。

```sh
scifig-workflow gallery --case lorenz --out figures
```

## 换用自己的数据

将 [data.csv](../../gallery/lorenz/data.csv) 以 UTF-8 编码另存为工作目录下的 `MY.csv`。保留表头，填满所有单元格，数值须为有限数且不带单位。命令不会把自备数据复制到输出目录，请保留输入文件以便复现。

使用 2 个地区名 `district`，每区至少填写 2 个不同的家庭编号 `household`。收入 `income` 须非负，且各区收入总和须为正。

统一收入定义和核算周期。收入为零的家庭也要计入家庭总数。

```sh
scifig-workflow gallery --case lorenz --input MY.csv --out figures-custom
```
