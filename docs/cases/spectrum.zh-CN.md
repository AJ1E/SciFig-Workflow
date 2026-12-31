# 哪些频率主导了振动？

[图廊](../gallery.zh-CN.md) · [安装](../install.zh-CN.md) · [English](spectrum.md)

**波形与频谱图** · 振动分析 · `spectrum`

[![这段 1 秒的振动记录采样率为 256 Hz。主峰在 12 Hz，较小的峰在 36 Hz。](../../gallery/spectrum/figure.png)](../../gallery/spectrum/figure.png)

[PNG](../../gallery/spectrum/figure.png) · [SVG](../../gallery/spectrum/figure.svg) · [转曲 SVG](../../gallery/spectrum/outlined.svg) · [PDF](../../gallery/spectrum/figure.pdf) · [CSV](../../gallery/spectrum/data.csv) · [生成清单](../../gallery/spectrum/manifest.json) · [绘图脚本](../../src/scifig_workflow/cases.py)

**示例读图**　这段 1 秒的振动记录采样率为 256 Hz。主峰在 12 Hz，较小的峰在 36 Hz。

## 何时选用

从等间隔采样且近似平稳的信号中识别周期成分。若频率随时间变化，可考虑时频图。请确认采样时采用了适当的抗混叠滤波。

**避免误读**　纵轴为峰值幅度。矩形窗下，频率不落在离散频点上的分量会产生频谱泄漏，最高频点可能低估真实幅度。

## 统计量与处理过程

原始加速度与单边峰值幅度谱，单位均为 m/s²。按时间排序。频谱计算时减去样本均值，取实输入快速傅里叶变换的模并除以样本数。除直流项和可能存在的奈奎斯特频点外，其余幅度加倍。使用矩形窗，不补零。

## 复现示例

示例使用随机种子 `42` 生成的合成数据。安装后运行以下命令，图片、数据和生成清单会写入 `figures/spectrum/`。

```sh
scifig-workflow gallery --case spectrum --out figures
```

## 换用自己的数据

将 [data.csv](../../gallery/spectrum/data.csv) 以 UTF-8 编码另存为工作目录下的 `MY.csv`。保留表头，填满所有单元格，数值须为有限数且不带单位。命令不会把自备数据复制到输出目录，请保留输入文件以便复现。

提供至少 8 个不同的非负时间 `time_s`（秒）及有符号加速度 `acceleration_m_s2`（m/s²）。

各采样间隔相对平均间隔的偏差不超过百万分之一。使用一段连续记录，并保留时间戳精度。

```sh
scifig-workflow gallery --case spectrum --input MY.csv --out figures-custom
```
