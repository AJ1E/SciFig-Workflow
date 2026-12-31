# 两组在各项结局上的事件率相差多少？

[图廊](../gallery.zh-CN.md) · [样式对照](../comparison.zh-CN.md#intervals) · [安装](../install.zh-CN.md) · [English](intervals.md)

**点区间图** · 临床研究 · `intervals`

[![六项结局的事件率差及 95% 置信区间。疼痛缓解的差值最大，为 +15.2 个百分点。](../../gallery/intervals/figure.png)](../../gallery/intervals/figure.png)

[PNG](../../gallery/intervals/figure.png) · [SVG](../../gallery/intervals/figure.svg) · [转曲 SVG](../../gallery/intervals/outlined.svg) · [PDF](../../gallery/intervals/figure.pdf) · [CSV](../../gallery/intervals/data.csv) · [生成清单](../../gallery/intervals/manifest.json) · [绘图脚本](../../src/scifig_workflow/cases.py)

**示例读图**　六项结局的事件率差及 95% 置信区间。疼痛缓解的差值最大，为 +15.2 个百分点。

## 何时选用

用百分点表示两个独立组的事件率差。零表示两组事件率相同。配对结局或罕见事件应采用与研究设计相符的区间估计方法。

**避免误读**　事件率从 10% 到 12% 是增加 2 个百分点。各区间均未做多重比较校正。请用未舍入的端点判断区间是否包含零。

## 统计量与处理过程

事件率差以百分点表示，每个结局给出双侧 95% Wald 置信区间。治疗组事件率减对照组事件率。将两组的二项方差估计 p(1−p)/n 相加后开方，得到标准误。用差值加减约 1.96 倍标准误计算区间，再将点估计与区间端点乘以 100。

## 复现示例

示例使用随机种子 `42` 生成的合成数据。安装后运行以下命令，图片、数据和生成清单会写入 `figures/intervals/`。

```sh
scifig-workflow gallery --case intervals --out figures
```

## 换用自己的数据

将 [data.csv](../../gallery/intervals/data.csv) 以 UTF-8 编码另存为工作目录下的 `MY.csv`。保留表头，填满所有单元格，数值须为有限数且不带单位。命令不会把自备数据复制到输出目录，请保留输入文件以便复现。

填写 1 至 10 个不同的结局名 `outcome`。事件数 `treated_events`、`control_events` 和组内总人数 `treated_n`、`control_n` 均为整数。每个结局的每组至少有 5 人发生事件、5 人未发生事件。

逐行填人数，保持治疗组与对照组定义一致，并确认各结局事件增加表示获益还是风险。

```sh
scifig-workflow gallery --case intervals --input MY.csv --out figures-custom
```
