# 哪些装配任务同时进行？

[图廊](../gallery.zh-CN.md) · [安装](../install.zh-CN.md) · [English](schedule.md)

**甘特图** · 生产计划 · `schedule`

[![7 项任务历时 82 分钟。第 10 分钟至第 19 分钟，框架切割、电路板烧录和传感器检查并行。](../../gallery/schedule/figure.png)](../../gallery/schedule/figure.png)

[PNG](../../gallery/schedule/figure.png) · [SVG](../../gallery/schedule/figure.svg) · [转曲 SVG](../../gallery/schedule/outlined.svg) · [PDF](../../gallery/schedule/figure.pdf) · [CSV](../../gallery/schedule/data.csv) · [生成清单](../../gallery/schedule/manifest.json) · [绘图脚本](../../src/scifig_workflow/cases.py)

**示例读图**　7 项任务历时 82 分钟。第 10 分钟至第 19 分钟，框架切割、电路板烧录和传感器检查并行。

## 何时选用

展示多个工位的任务排期，每个工位一次只能处理一项任务。分析关键路径时需明确任务依赖关系，并采用相应的调度模型。

**避免误读**　并行条形反映时间上的重叠，无法据此确认人员和共享设备是否充足。

## 统计量与处理过程

各装配任务计划开始和结束的时间，单位为分钟。按开始时间排序，检查同一工位的任务是否互相冲突。每条横条从开始延伸到结束，颜色和图案区分工位。

## 复现示例

示例使用随机种子 `42` 生成的合成数据。安装后运行以下命令，图片、数据和生成清单会写入 `figures/schedule/`。

```sh
scifig-workflow gallery --case schedule --out figures
```

## 换用自己的数据

将 [data.csv](../../gallery/schedule/data.csv) 以 UTF-8 编码另存为工作目录下的 `MY.csv`。保留表头，填满所有单元格，数值须为有限数且不带单位。命令不会把自备数据复制到输出目录，请保留输入文件以便复现。

填写 2 至 10 个唯一的任务名称 `task`，工位名 `station` 最多 3 个。开始时间 `start_min` 非负，结束时间 `end_min` 必须更晚，单位均为经过的分钟数。

使用统一计时起点。同一工位可在前一项任务结束的时刻开始下一项任务。

```sh
scifig-workflow gallery --case schedule --input MY.csv --out figures-custom
```
