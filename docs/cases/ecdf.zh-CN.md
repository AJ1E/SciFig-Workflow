# 有多少比例的请求能在时限内完成？

[图廊](../gallery.zh-CN.md) · [安装](../install.zh-CN.md) · [English](ecdf.md)

**经验累积分布图** · 服务性能 · `ecdf`

[![阶梯曲线展示两项服务各 120 次请求的延迟分布。40 毫秒内 Edge 完成约 98%，Cloud 完成约 56%。](../../gallery/ecdf/figure.png)](../../gallery/ecdf/figure.png)

[PNG](../../gallery/ecdf/figure.png) · [SVG](../../gallery/ecdf/figure.svg) · [转曲 SVG](../../gallery/ecdf/outlined.svg) · [PDF](../../gallery/ecdf/figure.pdf) · [CSV](../../gallery/ecdf/data.csv) · [生成清单](../../gallery/ecdf/manifest.json) · [绘图脚本](../../src/scifig_workflow/cases.py)

**示例读图**　阶梯曲线展示两项服务各 120 次请求的延迟分布。40 毫秒内 Edge 完成约 98%，Cloud 完成约 56%。

## 何时选用

在横轴选定时限，比较两条曲线的高度。曲线越高，按时完成的比例越大。若超时请求只能得到延迟下界，应单独报告超时或采用适合删失数据的方法。

**避免误读**　纵轴给出按时完成的比例。用 100% 减去图上读数才是超时比例。

## 统计量与处理过程

各服务请求延迟的右连续经验累积分布。在每个服务内排序。对每个不同的延迟 x，计算延迟小于或等于 x 的请求数占该服务请求总数的比例。相同延迟合并为一次跳跃。

## 复现示例

示例使用随机种子 `42` 生成的合成数据。安装后运行以下命令，图片、数据和生成清单会写入 `figures/ecdf/`。

```sh
scifig-workflow gallery --case ecdf --out figures
```

## 换用自己的数据

将 [data.csv](../../gallery/ecdf/data.csv) 以 UTF-8 编码另存为工作目录下的 `MY.csv`。保留表头，填满所有单元格，数值须为有限数且不带单位。命令不会把自备数据复制到输出目录，请保留输入文件以便复现。

恰好使用 2 个服务名 `service`。每个服务至少填写 2 个不同的请求编号 `request` 及对应的非负延迟 `latency_ms`，单位为毫秒。

每个请求占一行，保留重复的延迟值。两项服务采用相同的负载和观测时段。

```sh
scifig-workflow gallery --case ecdf --input MY.csv --out figures-custom
```
