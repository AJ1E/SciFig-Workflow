# 四组同数据绘图对照

[首页](../README.zh-CN.md) · [图廊](gallery.zh-CN.md) · [安装](install.zh-CN.md) · [English](comparison.md)

每组使用相同的合成记录（随机种子 `42`）、统计口径、单位和坐标范围。脚本在同一次运行中生成 Matplotlib 基准图和样式调整图。所有图片均为本次生成，未使用历史图片。点击图片可放大查看。

安装后运行各组下方的命令，在 `figures/<case>/` 中对照 `baseline.png` 和 `figure.png`。以下数量均来自对应示例。

<a id="intervals"></a>

## 读出点估计和区间端点

| Matplotlib 基准图 | SciFig Workflow |
| :---: | :---: |
| [![六个事件率差和各自的 95% 置信区间，虚线标出零点。](../gallery/intervals/baseline.png)](../gallery/intervals/baseline.png) | [![六个菱形点及其区间，右侧六行数字列出估计值和上下限。](../gallery/intervals/figure.png)](../gallery/intervals/figure.png) |

两图展示相同的 6 个事件率差及 95% Wald 置信区间。右图新增 6 行标注，每行 3 个数字。疼痛缓解率差为 +15.2 个百分点，区间下限和上限分别为 9.3 与 21.1 个百分点。

**成图检查**  数字列会挤占横向空间。按最终印刷宽度检查最长的结局名称与区间两端的数字。

[点区间图](cases/intervals.zh-CN.md) · [输入数据 CSV](../gallery/intervals/data.csv) · [绘图代码 · `_intervals`](../src/scifig_workflow/cases.py)

```sh
scifig-workflow gallery --case intervals --out figures
```

<a id="paired"></a>

## 找出反应变慢的参与者

| Matplotlib 基准图 | SciFig Workflow |
| :---: | :---: |
| [![12 对反应时间使用同一种线条颜色和标记。](../gallery/paired/baseline.png)](../gallery/paired/baseline.png) | [![10 条青绿色下降线使用圆点，2 条橙色上升线使用三角形。](../gallery/paired/figure.png)](../gallery/paired/figure.png) |

两图连接同样的 12 对反应时间，单位为毫秒。这组数据在右图中用 2 种形状和 2 种颜色表示变化方向。三角形标出 2 人用时增加，圆点标出 10 人用时减少。

**成图检查**  部分线条交叉。若读者需要追踪具体参与者，请标出相关编号或提供编号对照表。

[配对斜率图](cases/paired.zh-CN.md) · [输入数据 CSV](../gallery/paired/data.csv) · [绘图代码 · `_paired`](../src/scifig_workflow/cases.py)

```sh
scifig-workflow gallery --case paired --out figures
```

<a id="band"></a>

## 检查各次试验的差异

| Matplotlib 基准图 | SciFig Workflow |
| :---: | :---: |
| [![一条平均学习曲线及表示样本标准差的阴影带。](../gallery/band/baseline.png)](../gallery/band/baseline.png) | [![相同的均值曲线和样本标准差带上叠加了 8 条试验细线。](../gallery/band/figure.png)](../gallery/band/figure.png) |

两图均基于 8 次试验、51 个轮次的 408 条记录，展示均值及其上下各 1 个样本标准差。右图叠加 8 条试验细线，曲线总数从 1 条增至 9 条。

**成图检查**  收敛后细线会相互重叠。若需比较训练后期的单次表现，可另画最后几个轮次的局部图。

[均值与标准差带](cases/band.zh-CN.md) · [输入数据 CSV](../gallery/band/data.csv) · [绘图代码 · `_band`](../src/scifig_workflow/cases.py)

```sh
scifig-workflow gallery --case band --out figures
```

<a id="heatmaps"></a>

## 按月份和深度对照两个站点

| Matplotlib 基准图 | SciFig Workflow |
| :---: | :---: |
| [![两站点的温度距平网格共用一个色标，相邻单元格之间没有分隔线。](../gallery/heatmaps/baseline.png)](../gallery/heatmaps/baseline.png) | [![两个去除外框的面板中，白线分隔同样的 144 个温度距平单元格。](../gallery/heatmaps/figure.png)](../gallery/heatmaps/figure.png) |

两图均覆盖 2 个站点、6 个深度和 12 个月，共用 −3 至 +3 °C 的色标。右图给 144 个单元格加上 0.55 磅的白色分隔线，去掉两个面板的外框，并调整发散配色。

**成图检查**  接近零的浅色单元格可能与白线混在一起。报告微小差异或判断缺测前，请核对 CSV。

[共用色标的热图](cases/heatmaps.zh-CN.md) · [输入数据 CSV](../gallery/heatmaps/data.csv) · [绘图代码 · `_heatmaps`](../src/scifig_workflow/cases.py)

```sh
scifig-workflow gallery --case heatmaps --out figures
```
