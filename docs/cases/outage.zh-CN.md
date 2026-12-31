# 河流水温监测在哪段时间中断？

[图廊](../gallery.zh-CN.md) · [安装](../install.zh-CN.md) · [English](outage.md)

**留空的时间序列图** · 水文学 · `outage`

[![72 小时内的逐小时河流水温曲线，第 30 至 38 小时没有观测，线条中断。](../../gallery/outage/figure.png)](../../gallery/outage/figure.png)

[PNG](../../gallery/outage/figure.png) · [SVG](../../gallery/outage/figure.svg) · [转曲 SVG](../../gallery/outage/outlined.svg) · [PDF](../../gallery/outage/figure.pdf) · [CSV](../../gallery/outage/data.csv) · [生成清单](../../gallery/outage/manifest.json) · [绘图脚本](../../src/scifig_workflow/cases.py)

**示例读图**　72 小时内的逐小时河流水温曲线，第 30 至 38 小时没有观测，线条中断。

## 何时选用

标出定时采样传感器停止上报和恢复记录的时间。采样时间不规则时，需先定义多长的间隔才算缺测。

**避免误读**　缺测期间的峰值与最低值都未知。用水平线连接会误导读者以为温度保持不变。

## 统计量与处理过程

逐小时记录的河流水温，单位为摄氏度。仅连接相邻整点的观测值。缺失时段断开，不进行温度插值。

## 复现示例

示例使用随机种子 `42` 生成的合成数据。安装后运行以下命令，图片、数据和生成清单会写入 `figures/outage/`。

```sh
scifig-workflow gallery --case outage --out figures
```

## 换用自己的数据

将 [data.csv](../../gallery/outage/data.csv) 以 UTF-8 编码另存为工作目录下的 `MY.csv`。保留表头，填满所有单元格，数值须为有限数且不带单位。命令不会把自备数据复制到输出目录，请保留输入文件以便复现。

`hour` 表示从起点算起的整小时数，至少有 2 个不同的非负整数。`temperature_C` 为对应的水温观测值，单位为 °C。

保留原始计时，删去缺测行。例如从第 29 小时直接跳到第 39 小时，保持原编号。

```sh
scifig-workflow gallery --case outage --input MY.csv --out figures-custom
```
