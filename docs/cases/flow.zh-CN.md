# 最终有多少份标本进入分析？

[图廊](../gallery.zh-CN.md) · [安装](../install.zh-CN.md) · [English](flow.md)

**计数流程图** · 实验室方法 · `flow`

[![收集 240 份标本，质控剔除 15 份，检测失败 11 份，最终分析 214 份。](../../gallery/flow/figure.png)](../../gallery/flow/figure.png)

[PNG](../../gallery/flow/figure.png) · [SVG](../../gallery/flow/figure.svg) · [转曲 SVG](../../gallery/flow/outlined.svg) · [PDF](../../gallery/flow/figure.pdf) · [CSV](../../gallery/flow/data.csv) · [生成清单](../../gallery/flow/manifest.json) · [绘图脚本](../../src/scifig_workflow/cases.py)

**示例读图**　收集 240 份标本，质控剔除 15 份，检测失败 11 份，最终分析 214 份。

## 何时选用

用两次连续筛选追踪每份标本的去向，每次筛选的各类结果互斥。若标本分装或需要复检，应另绘能区分原标本、分装份数和复检次数的流程图。

**避免误读**　数量以标本为单位。框的大小和箭头宽度均不代表数量或概率。

## 统计量与处理过程

各处理阶段的标本数。核对每次筛选前的总数是否等于保留数与排除数之和，再通过带标签的方框和箭头显示去向。

## 复现示例

示例使用随机种子 `42` 生成的合成数据。安装后运行以下命令，图片、数据和生成清单会写入 `figures/flow/`。

```sh
scifig-workflow gallery --case flow --out figures
```

## 换用自己的数据

将 [data.csv](../../gallery/flow/data.csv) 以 UTF-8 编码另存为工作目录下的 `MY.csv`。保留表头，填满所有单元格，数值须为有限数且不带单位。命令不会把自备数据复制到输出目录，请保留输入文件以便复现。

以下 5 个 `stage` 标签各占一行，`count` 为非负整数，单位为份。

保留英文标签。核对 `Collected = Assayed + QC exclusions`（收集量等于检测量加质控剔除量）及 `Assayed = Analyzed + Assay failures`（检测量等于分析量加检测失败量）。

```sh
scifig-workflow gallery --case flow --input MY.csv --out figures-custom
```
