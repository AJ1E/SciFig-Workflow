# 每个训练轮次的试验间差异有多大？

[图廊](../gallery.zh-CN.md) · [样式对照](../comparison.zh-CN.md#band) · [安装](../install.zh-CN.md) · [English](band.md)

**均值与标准差带** · 机器学习 · `band`

[![8 次试验的平均准确率先升后趋稳，阴影上下各延伸一个样本标准差。](../../gallery/band/figure.png)](../../gallery/band/figure.png)

[PNG](../../gallery/band/figure.png) · [SVG](../../gallery/band/figure.svg) · [转曲 SVG](../../gallery/band/outlined.svg) · [PDF](../../gallery/band/figure.pdf) · [CSV](../../gallery/band/data.csv) · [生成清单](../../gallery/band/manifest.json) · [绘图脚本](../../src/scifig_workflow/cases.py)

**示例读图**　8 次试验的平均准确率先升后趋稳，阴影上下各延伸一个样本标准差。

## 何时选用

概括多个重复试验在相同训练轮次上的离散程度。细线代表单次试验，粗线代表均值。若部分试验提前停止，应展示各自轨迹，或明确处理样本量随轮次变化的问题。

**避免误读**　阴影反映各次试验的离散程度，可能超出 0–100% 的范围，不能据此判断均值的置信水平。

## 统计量与处理过程

各训练轮次的试验间平均准确率及其上下各一个样本标准差的范围。按轮次分组，各试验等权。计算样本方差时用离差平方和除以 n−1，再开方得到标准差。

## 复现示例

示例使用随机种子 `42` 生成的合成数据。安装后运行以下命令，图片、数据和生成清单会写入 `figures/band/`。

```sh
scifig-workflow gallery --case band --out figures
```

## 换用自己的数据

将 [data.csv](../../gallery/band/data.csv) 以 UTF-8 编码另存为工作目录下的 `MY.csv`。保留表头，填满所有单元格，数值须为有限数且不带单位。命令不会把自备数据复制到输出目录，请保留输入文件以便复现。

至少提供 2 个试验编号 `trial`。各试验的 `epoch` 须为同一组非负整数，至少 2 个轮次。每个试验每轮仅填一个 `accuracy_pct`，范围为 0 至 100。

将各次训练日志纵向合并，每次训练使用独立编号，绘图前核对是否缺轮。

```sh
scifig-workflow gallery --case band --input MY.csv --out figures-custom
```
