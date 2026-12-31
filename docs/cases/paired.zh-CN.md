# 干预后，有多少人的反应变快了？

[图廊](../gallery.zh-CN.md) · [样式对照](../comparison.zh-CN.md#paired) · [安装](../install.zh-CN.md) · [English](paired.md)

**配对斜率图** · 行为科学 · `paired`

[![12 名参与者干预前后的反应时间以毫秒表示，10 条线下降，2 条线上升。](../../gallery/paired/figure.png)](../../gallery/paired/figure.png)

[PNG](../../gallery/paired/figure.png) · [SVG](../../gallery/paired/figure.svg) · [转曲 SVG](../../gallery/paired/outlined.svg) · [PDF](../../gallery/paired/figure.pdf) · [CSV](../../gallery/paired/data.csv) · [生成清单](../../gallery/paired/manifest.json) · [绘图脚本](../../src/scifig_workflow/cases.py)

**示例读图**　12 名参与者干预前后的反应时间以毫秒表示，10 条线下降，2 条线上升。

## 何时选用

查看每个人的变化方向和幅度。向下的线表示反应变快。圆点、三角形和方形分别表示用时减少、增加和不变。两组独立样本之间没有一一对应关系，宜比较各自的分布。

**避免误读**　仅凭前后变化无法认定干预产生了因果效应。两端数值相同或接近时标记可能重叠，请对照表格计数。

## 统计量与处理过程

每位参与者在干预前后的反应时间，单位为毫秒。连接同一行中的两次观测，每条线代表一位参与者。

## 复现示例

示例使用随机种子 `42` 生成的合成数据。安装后运行以下命令，图片、数据和生成清单会写入 `figures/paired/`。

```sh
scifig-workflow gallery --case paired --out figures
```

## 换用自己的数据

将 [data.csv](../../gallery/paired/data.csv) 以 UTF-8 编码另存为工作目录下的 `MY.csv`。保留表头，填满所有单元格，数值须为有限数且不带单位。命令不会把自备数据复制到输出目录，请保留输入文件以便复现。

每行对应一个唯一的参与者编号 `participant`，至少 2 人。`before_ms` 与 `after_ms` 为前后两次反应时间，单位为毫秒，均须为正。

先按参与者编号匹配两次记录，再填时间列。另行说明失访造成的配对缺失。

```sh
scifig-workflow gallery --case paired --input MY.csv --out figures-custom
```
