# 线性校准是否遗漏了系统性变化？

[图廊](../gallery.zh-CN.md) · [安装](../install.zh-CN.md) · [English](residuals.md)

**残差图** · 分析化学 · `residuals`

[![40 个残差点形成拱形，拟合范围两端多为负值，中间多为正值。](../../gallery/residuals/figure.png)](../../gallery/residuals/figure.png)

[PNG](../../gallery/residuals/figure.png) · [SVG](../../gallery/residuals/figure.svg) · [转曲 SVG](../../gallery/residuals/outlined.svg) · [PDF](../../gallery/residuals/figure.pdf) · [CSV](../../gallery/residuals/data.csv) · [生成清单](../../gallery/residuals/manifest.json) · [绘图脚本](../../src/scifig_workflow/cases.py)

**示例读图**　40 个残差点形成拱形，拟合范围两端多为负值，中间多为正值。

## 何时选用

对直线校准后的残差检查弯曲趋势以及离散程度是否随响应值变化。若要诊断时间漂移，还应画出残差随采集顺序的变化。

**避免误读**　含截距的最小二乘拟合使残差均值为零。弯曲的残差形态仍可能提示模型偏差。

## 统计量与处理过程

横轴为拟合响应，纵轴为实测响应减拟合响应，单位均为毫伏。以标准浓度为自变量、实测响应为因变量，拟合一条含截距的普通最小二乘直线。每个观测值减去对应预测值得到残差。若全部残差的绝对值均不超过最大绝对响应值乘以机器精度的 16 倍，按精确拟合显示为零。

## 复现示例

示例使用随机种子 `42` 生成的合成数据。安装后运行以下命令，图片、数据和生成清单会写入 `figures/residuals/`。

```sh
scifig-workflow gallery --case residuals --out figures
```

## 换用自己的数据

将 [data.csv](../../gallery/residuals/data.csv) 以 UTF-8 编码另存为工作目录下的 `MY.csv`。保留表头，填满所有单元格，数值须为有限数且不带单位。命令不会把自备数据复制到输出目录，请保留输入文件以便复现。

至少填写 3 条观测。标准浓度 `standard_mg_L` 非负，单位为 mg/L，至少有 2 个不同值。`response_mV` 为实测信号，单位为 mV。

逐次填写原始浓度和信号。脚本根据输入的各行数据重新拟合直线。

```sh
scifig-workflow gallery --case residuals --input MY.csv --out figures-custom
```
