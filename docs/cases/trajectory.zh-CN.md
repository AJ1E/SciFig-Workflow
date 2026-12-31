# 漂流浮标在哪里绕回原路？

[图廊](../gallery.zh-CN.md) · [安装](../install.zh-CN.md) · [English](trajectory.md)

**时间着色轨迹图** · 海洋学 · `trajectory`

[![120 分钟内，浮标向东漂移，途中绕出两个环。圆点表示起点，方形表示终点。](../../gallery/trajectory/figure.png)](../../gallery/trajectory/figure.png)

[PNG](../../gallery/trajectory/figure.png) · [SVG](../../gallery/trajectory/figure.svg) · [转曲 SVG](../../gallery/trajectory/outlined.svg) · [PDF](../../gallery/trajectory/figure.pdf) · [CSV](../../gallery/trajectory/data.csv) · [生成清单](../../gallery/trajectory/manifest.json) · [绘图脚本](../../src/scifig_workflow/cases.py)

**示例读图**　120 分钟内，浮标向东漂移，途中绕出两个环。圆点表示起点，方形表示终点。

## 何时选用

在局部平面上追踪单个物体，横纵轴采用相同的长度比例。经纬度数据请先投影到适用的局部米制坐标系。

**避免误读**　相邻定位点以直线相连，即使间隔很长也会连线。交叉点可能来自相隔很久的两次经过。推算速度前请检查时间戳。

## 统计量与处理过程

以相同空间比例显示向东和向北的位移，单位为米。按经过时间排序，以直线连接相邻位置，颜色对应两次定位的中间时刻。起点用圆点标记，终点用方形标记。

## 复现示例

示例使用随机种子 `42` 生成的合成数据。安装后运行以下命令，图片、数据和生成清单会写入 `figures/trajectory/`。

```sh
scifig-workflow gallery --case trajectory --out figures
```

## 换用自己的数据

将 [data.csv](../../gallery/trajectory/data.csv) 以 UTF-8 编码另存为工作目录下的 `MY.csv`。保留表头，填满所有单元格，数值须为有限数且不带单位。命令不会把自备数据复制到输出目录，请保留输入文件以便复现。

经过时间 `time_min` 以分钟计，非负且唯一。向东和向北的位移 `east_m`、`north_m` 均以米计，允许负值。至少提供两个不同的位置。

所有定位点使用相同原点。若中断时段会影响判断，请先拆分轨迹再绘图。

```sh
scifig-workflow gallery --case trajectory --input MY.csv --out figures-custom
```
