# 步长缩小时，误差下降得多快？

[图廊](../gallery.zh-CN.md) · [安装](../install.zh-CN.md) · [English](convergence.md)

**双对数误差图** · 数值分析 · `convergence`

[![在 8 种时间步长下，欧拉法的双对数拟合斜率为 1.02，中点法为 2.04。](../../gallery/convergence/figure.png)](../../gallery/convergence/figure.png)

[PNG](../../gallery/convergence/figure.png) · [SVG](../../gallery/convergence/figure.svg) · [转曲 SVG](../../gallery/convergence/outlined.svg) · [PDF](../../gallery/convergence/figure.pdf) · [CSV](../../gallery/convergence/data.csv) · [生成清单](../../gallery/convergence/manifest.json) · [绘图脚本](../../src/scifig_workflow/cases.py)

**示例读图**　在 8 种时间步长下，欧拉法的双对数拟合斜率为 1.02，中点法为 2.04。

## 何时选用

在给定的步长范围内估计经验收敛阶。误差含零或需要保留正负号时，请选择能显示零点的坐标轴。

**避免误读**　舍入误差和过大的步长都会影响拟合斜率。图中折线连接各次测量值，仅凭斜率无法证明理论收敛阶。

## 统计量与处理过程

各方法在相同终止时刻的绝对误差及双对数坐标下的经验斜率。按步长绘制误差。对全部步长的对数和误差的对数进行带截距的普通最小二乘拟合。示例对指数衰减方程积分一秒，再与精确解比较。

## 复现示例

示例使用随机种子 `42` 生成的合成数据。安装后运行以下命令，图片、数据和生成清单会写入 `figures/convergence/`。

```sh
scifig-workflow gallery --case convergence --out figures
```

## 换用自己的数据

将 [data.csv](../../gallery/convergence/data.csv) 以 UTF-8 编码另存为工作目录下的 `MY.csv`。保留表头，填满所有单元格，数值须为有限数且不带单位。命令不会把自备数据复制到输出目录，请保留输入文件以便复现。

填写 2 个方法名 `method`，两者使用相同的至少 3 个正步长 `step_s`（秒）。每个方法在每个步长下填写一个正的绝对误差 `abs_error`。

保持终止时间和参考解一致。示例求解 y′ = −ky，初值 y(0) = 1，两个方法共用由随机种子确定的衰减率 k。

```sh
scifig-workflow gallery --case convergence --input MY.csv --out figures-custom
```
