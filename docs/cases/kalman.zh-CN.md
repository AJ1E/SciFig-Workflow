# 卫星定位质量下降时，两种滤波器如何响应？

[图廊](../gallery.zh-CN.md) · [安装](../install.zh-CN.md) · [English](kalman.md)

**定位误差时序图** · 导航定位 · `kalman`

[![上图显示第 40 至 79 秒卫星定位噪声增加。下图显示在此期间自适应滤波的位置误差整体较小。](../../gallery/kalman/figure.png)](../../gallery/kalman/figure.png)

[PNG](../../gallery/kalman/figure.png) · [SVG](../../gallery/kalman/figure.svg) · [转曲 SVG](../../gallery/kalman/outlined.svg) · [PDF](../../gallery/kalman/figure.pdf) · [CSV](../../gallery/kalman/data.csv) · [生成清单](../../gallery/kalman/manifest.json) · [绘图脚本](../../src/scifig_workflow/cases.py)

**示例读图**　上图显示第 40 至 79 秒卫星定位噪声增加。下图显示在此期间自适应滤波的位置误差整体较小。

## 何时选用

在同一条一维位置轨迹上比较采用固定或可变测量方差的滤波器。评估实地表现需使用独立参考位置，并检验接收机报告的不确定度是否校准。

**避免误读**　模拟接收机报告的标准差与设定噪声完全一致。此例无法验证报告值有偏时滤波器的可靠性。

## 统计量与处理过程

展示卫星定位和两种匀速模型卡尔曼滤波器的有符号位置误差，单位为米。阴影范围为零线上下各一个接收机报告的标准差。用观测位置和输入的两组估计位置分别减去参考位置。模拟中，一个滤波器固定测量方差 R，另一个令 R 等于接收机每秒报告的位置标准差的平方。模拟真值仅用于评价。

## 复现示例

示例使用随机种子 `42` 生成的合成数据。安装后运行以下命令，图片、数据和生成清单会写入 `figures/kalman/`。

```sh
scifig-workflow gallery --case kalman --out figures
```

## 换用自己的数据

将 [data.csv](../../gallery/kalman/data.csv) 以 UTF-8 编码另存为工作目录下的 `MY.csv`。保留表头，填满所有单元格，数值须为有限数且不带单位。命令不会把自备数据复制到输出目录，请保留输入文件以便复现。

`time_s` 从 0 秒开始连续递增，步长为 1 秒，至少 2 行。参考位置 `truth_m`、卫星观测 `gnss_m`、正的报告标准差 `reported_sd_m` 和两种位置估计 `fixed_m`、`adaptive_m` 均以米为单位。

导入前请计算好两条估计轨迹。绘图时直接读取输入的估计值。模拟中固定 R = 1.2² m²，退化期卫星定位标准差为 8 m，加速度标准差为 0.12 m/s²。

```sh
scifig-workflow gallery --case kalman --input MY.csv --out figures-custom
```
