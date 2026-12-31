# 哪些气象变量同步变化？

[图廊](../gallery.zh-CN.md) · [安装](../install.zh-CN.md) · [English](correlation.md)

**相关矩阵图** · 气象学 · `correlation`

[![80 天中，气温与日照呈正相关，相关系数为 0.87。气温与湿度呈负相关，相关系数为 −0.91。](../../gallery/correlation/figure.png)](../../gallery/correlation/figure.png)

[PNG](../../gallery/correlation/figure.png) · [SVG](../../gallery/correlation/figure.svg) · [转曲 SVG](../../gallery/correlation/outlined.svg) · [PDF](../../gallery/correlation/figure.pdf) · [CSV](../../gallery/correlation/data.csv) · [生成清单](../../gallery/correlation/manifest.json) · [绘图脚本](../../src/scifig_workflow/cases.py)

**示例读图**　80 天中，气温与日照呈正相关，相关系数为 0.87。气温与湿度呈负相关，相关系数为 −0.91。

## 何时选用

查看同一批日期中各连续变量之间的线性相关程度。若怀疑存在曲线关系或影响较大的异常点，请同时查看散点图。

**避免误读**　对角线是变量与自身的相关系数。即使没有直接因果关系，季节性也可能带来很强的相关性。

## 统计量与处理过程

逐日气象观测值的 Pearson 相关系数。按日期对齐变量。将两个中心化向量的内积除以它们的长度之积。只画下三角，圆面积与系数绝对值成正比，数字保留两位小数。

## 复现示例

示例使用随机种子 `42` 生成的合成数据。安装后运行以下命令，图片、数据和生成清单会写入 `figures/correlation/`。

```sh
scifig-workflow gallery --case correlation --out figures
```

## 换用自己的数据

将 [data.csv](../../gallery/correlation/data.csv) 以 UTF-8 编码另存为工作目录下的 `MY.csv`。保留表头，填满所有单元格，数值须为有限数且不带单位。命令不会把自备数据复制到输出目录，请保留输入文件以便复现。

每个日期 `day` 和变量 `variable` 的组合对应一条数值 `value`。填写 3 至 6 个变量，覆盖相同的至少 3 天，每个变量须有变化。

同一变量使用一致的单位。示例记录日照时数、气温（°C）、相对湿度（%）、风速（m/s）及气压（hPa）。

```sh
scifig-workflow gallery --case correlation --input MY.csv --out figures-custom
```
