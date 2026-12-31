# 哪些模型在能耗与准确率之间值得权衡？

[图廊](../gallery.zh-CN.md) · [安装](../install.zh-CN.md) · [English](tradeoff.md)

**帕累托散点图** · 高效推理 · `tradeoff`

[![8 个模型的单次预测能耗与准确率散点图。A、B、D、F、H 形成帕累托前沿。](../../gallery/tradeoff/figure.png)](../../gallery/tradeoff/figure.png)

[PNG](../../gallery/tradeoff/figure.png) · [SVG](../../gallery/tradeoff/figure.svg) · [转曲 SVG](../../gallery/tradeoff/outlined.svg) · [PDF](../../gallery/tradeoff/figure.pdf) · [CSV](../../gallery/tradeoff/data.csv) · [生成清单](../../gallery/tradeoff/manifest.json) · [绘图脚本](../../src/scifig_workflow/cases.py)

**示例读图**　8 个模型的单次预测能耗与准确率散点图。A、B、D、F、H 形成帕累托前沿。

## 何时选用

同时追求低能耗和高准确率时，可优先考察左上方的模型。圆点标出前沿，叉号表示被支配的模型。设备或测试集不同时，应先确认可比性，否则请分开展示。

**避免误读**　前沿上的点代表可选方案。确定最佳模型还需给定能耗预算或准确率目标。

## 统计量与处理过程

以降低单次预测能耗、提高准确率为目标的帕累托前沿。若另一个模型的能耗不高于本模型、准确率不低于本模型，且至少有一项严格更优，则本模型不进入前沿。

## 复现示例

示例使用随机种子 `42` 生成的合成数据。安装后运行以下命令，图片、数据和生成清单会写入 `figures/tradeoff/`。

```sh
scifig-workflow gallery --case tradeoff --out figures
```

## 换用自己的数据

将 [data.csv](../../gallery/tradeoff/data.csv) 以 UTF-8 编码另存为工作目录下的 `MY.csv`。保留表头，填满所有单元格，数值须为有限数且不带单位。命令不会把自备数据复制到输出目录，请保留输入文件以便复现。

填写 2 至 12 个唯一模型名 `model`。`energy_mJ` 为单次预测能耗，单位为毫焦，须为正。`accuracy_pct` 为准确率，取值 0 至 100。

用总能耗除以预测次数，92% 填 `92`。各模型采用一致的硬件与负载测量方案。

```sh
scifig-workflow gallery --case tradeoff --input MY.csv --out figures-custom
```
