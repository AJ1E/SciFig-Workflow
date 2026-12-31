# 哪些服务项目最受乘客认可？

[图廊](../gallery.zh-CN.md) · [安装](../install.zh-CN.md) · [English](survey.md)

**发散式李克特条形图** · 交通调查 · `survey`

[![每项收到 300 份回答。229 人认可或非常认可站点可达性，座位供应仅获 74 份正面评价。](../../gallery/survey/figure.png)](../../gallery/survey/figure.png)

[PNG](../../gallery/survey/figure.png) · [SVG](../../gallery/survey/figure.svg) · [转曲 SVG](../../gallery/survey/outlined.svg) · [PDF](../../gallery/survey/figure.pdf) · [CSV](../../gallery/survey/data.csv) · [生成清单](../../gallery/survey/manifest.json) · [绘图脚本](../../src/scifig_workflow/cases.py)

**示例读图**　每项收到 300 份回答。229 人认可或非常认可站点可达性，座位供应仅获 74 份正面评价。

## 何时选用

在同一五级量表上，比较多个正向陈述的完整回答分布。复杂抽样调查的推断需要适当加权，并按调查设计计算不确定性。

**避免误读**　虚线平分中立选项。从零线到右端包含一半中立回答，应将最右侧两段的宽度相加得到认可比例。

## 统计量与处理过程

每个交通服务题项的五档回答比例，括号内为总回答数。五档人数分别除以该行总数。中立段的中点与零线对齐，不认可置于左侧，认可置于右侧。每条横条总宽度为 100 个百分点。

## 复现示例

示例使用随机种子 `42` 生成的合成数据。安装后运行以下命令，图片、数据和生成清单会写入 `figures/survey/`。

```sh
scifig-workflow gallery --case survey --out figures
```

## 换用自己的数据

将 [data.csv](../../gallery/survey/data.csv) 以 UTF-8 编码另存为工作目录下的 `MY.csv`。保留表头，填满所有单元格，数值须为有限数且不带单位。命令不会把自备数据复制到输出目录，请保留输入文件以便复现。

填写 1 至 8 个不同的题项名 `item`。五档人数 `strongly_disagree`、`disagree`、`neutral`、`agree`、`strongly_agree` 均为非负整数。每题至少有一份回答。

统一题项的计分方向，单独报告缺失回答。每位乘客每题只计一次。

```sh
scifig-workflow gallery --case survey --input MY.csv --out figures-custom
```
