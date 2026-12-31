# 从 CSV 到论文栏宽的成图

[首页](../README.zh-CN.md) · [安装](install.zh-CN.md) · [常见问题](faq.zh-CN.md) · [English](tutorial.md)

激活环境后，进入一个空目录。下面每条命令占一行，可在 PowerShell 或 Unix 终端中运行。重复运行会覆盖同名输出文件。需要保留不同版本时，请为每个版本指定新目录。

## 1. 绘制两条曲线，核对缺测位置

```sh
scifig-workflow sample weather.csv
scifig-workflow diagnose weather.csv --x minute --y temperature_C --group site
scifig-workflow plot weather.csv --x minute --y temperature_C --group site --xlabel "Time (min)" --ylabel "Temperature (°C)" --width-mm 90 --out weather
scifig-workflow verify weather --input weather.csv
```

打开 `weather/figure.png`。蓝色的 North 曲线在第 5 分钟中断，第 15 分钟恢复。表中的 `10,,North` 保留了观测时间，温度留空。如果删掉整行，程序会直接连接缺口两侧的点。South 在第 10 分钟有读数，因此曲线连续。

不带误差棒的折线图允许 y 留空，此时要保留 x 和组名。每组至少要有一个有效 y 值。散点图和带上下限的图都要求数值完整。

## 2. 替换列名，添加误差棒

将以下示例表保存为 UTF-8 编码的 `readings.csv`。每行给出某支探头在一个时刻的平均电压，以及均值加减 1 个样本标准差（SD）对应的下限和上限。

```csv
elapsed_s,probe,mean_mV,low_mV,high_mV
0,A,4.0,3.7,4.3
5,A,5.2,4.8,5.6
10,A,5.7,5.2,6.2
0,B,3.8,3.6,4.0
5,B,4.1,3.8,4.4
10,B,4.5,4.1,4.9
```

```sh
scifig-workflow plot readings.csv --x elapsed_s --y mean_mV --group probe --low low_mV --high high_mV --xlabel "Time (s)" --ylabel "Voltage (mV)" --width-mm 90 --dpi 300 --out voltage
scifig-workflow check voltage/figure.pdf --width-mm 90
```

| 参数 | 气温表列名 | 电压表列名 |
| --- | --- | --- |
| `--x` | `minute` | `elapsed_s` |
| `--y` | `temperature_C` | `mean_mV` |
| `--group` | `site` | `probe` |
| `--low`、`--high` | 省略 | `low_mV`、`high_mV` |

换用自己的 CSV 时，修改文件名，并为每个参数填入不同的列名，拼写与表头完全一致。只有一组时可省略 `--group`。最多支持六组，组名不能为空。程序按输入顺序连线，各组内的 x 必须严格递增。同一 x 有多次观测时，可用 `--kind scatter` 绘制散点图。数值单元格只填数字，单位写在轴标签中。改标签不会换算数值。

**上下限要填写端点值。** 第 5 秒时，探头 A 的均值为 5.2 mV，SD 为 0.4 mV，因此填 4.8 和 5.6。如果展示 95% 置信区间（CI），则填入统计分析得到的下限和上限，允许不对称。每行须满足 `low <= y <= high`。通用命令 `plot` 直接绘制表中数值，不计算统计量。请在图注中注明区间含义、样本量和计算方法。

## 3. 在 Python 中使用同一张表

```python
from scifig_workflow import inspect_file, plot

result = plot(
    "readings.csv", x="elapsed_s", y="mean_mV", group="probe",
    low="low_mV", high="high_mV", xlabel="Time (s)", ylabel="Voltage (mV)",
    width_mm=90, dpi=300, out="voltage_api",
)
print(result["rows"], result["issues"])
report = inspect_file("voltage_api/figure.pdf", width_mm=90)
print(report["min_text_pt"], report["issues"])
```

应读入 6 行数据。第一个列表对应 Matplotlib 图对象的检查结果，第二个对应导出的 PDF，其中会提示人工复核。详见[如何解读检查结果](checks.zh-CN.md)。

## 4. 选择交付格式

示例假设栏宽为 90 毫米。请按实际版面设置 `--width-mm`，范围为 65–300 毫米，默认 160。用 `--dpi` 指定 72–600 之间的整数，默认 300。对 `check` 而言，宽度用于模拟排版，不会改写图片。请核对[期刊的最新要求](journals.zh-CN.md)，按成图大小查看效果。

| `voltage/` 中的文件 | 用途 |
| --- | --- |
| `figure.pdf` | 插入论文，检查字体嵌入情况。 |
| `figure.svg` | 在装有对应字体的设备上编辑文字。 |
| `outlined.svg` | 将文字转成路径，在字体不同的设备上保留字形。 |
| `figure.png`、`thumb.png` | 需要位图时交付完整 PNG，缩略图用于浏览。 |
| `manifest.json` | 记录参数、尺寸、版本、校验值和图对象的检查结果。 |

请去掉组名和案例标识符两端的空格。请自行保管原始 CSV 和分析过程。清单中的命令省去了本机路径，复现时请把 MY.csv 换成自己的文件，指定新的输出目录。输出目录不会复制用户提供的表格。分享前，请检查清单和图片中是否含有可识别个人或项目的标签。

## 5. 复现一个完整分析案例

```sh
scifig-workflow gallery --case band --seed 42 --out examples
```

打开 `examples/band/data.csv` 查看每次试验的记录，再看 `examples/band/figure.pdf` 中各轮的均值和上下各 1 个样本标准差的色带。要换成自己的试验数据，可将修改后的副本另存为 `trials.csv`，运行 `scifig-workflow gallery --case band --input trials.csv --out my_results`。请遵循[色带案例的输入要求](cases/band.zh-CN.md)。更多示例见[图廊](gallery.zh-CN.md)和[同一数据的样式对比](comparison.zh-CN.md)。

## 6. 诊断数据表，核验成图

`diagnose` 会统计空值、有限数值、非空值的不同取值数和完全重复的行。它不会删行或排序。同时指定 `--x` 和 `--y` 可检查各组横轴的数值顺序。若 `participant` 是**抽样单位的标识列**，可加 `--unit participant`。物理单位另写在轴标签里。根据列名给出的时间、行号和汇总值提醒仅供参考。连线或计算不确定性前，请确认实验设计。只有组均值时可以展示估计值，请勿虚构逐样本观测或区间。

```sh
scifig-workflow diagnose examples/band/data.csv --x epoch --y accuracy_pct --unit trial
scifig-workflow verify examples/band
scifig-workflow verify voltage --input readings.csv
```

例子中的试验编号重复出现，408 行数据描述的是 8 条轨迹。用[误差带案例](cases/band.zh-CN.md)计算每个时间点的均值和样本标准差。`--unit` 不会重新分组或计算均值。也可以把之前的 `weather.csv` 复制一份，在副本中改动一个温度，再把副本路径传给 `verify weather --input`。旧图的输入哈希将不再匹配，请在新目录重建。

第 2 版清单记录输入字节的 SHA-256、主脚本、绘图与审查相关源码、环境版本及导出文件哈希。`verify` 以现有的**可信清单**为参照，报告文件缺失、字节变化和版本差异。有差异时返回 1。命令不会执行清单中的复现指令。它无法鉴定清单真伪、发现描述字段被修改、从哈希还原原始表格或保证字体与系统相同。0.2 之前的输出请在新目录重建。Python 用户可从 `scifig_workflow` 导入 `diagnose` 和 `verify`。

## 7. 用同一张表回答两个领域的问题

将[合成监测数据](../examples/microclimate.csv)另存为 `microclimate.csv`。两个站点的同型号仪器都带主动散热装置，同时记录气温与瞬时输入功率。先从环境监测角度看气温变化，再从仪器用电角度看功率与气温的关系。

```sh
scifig-workflow plot microclimate.csv --x hour --y air_C --group site --xlabel "Local time (h)" --ylabel "Air temperature (°C)" --width-mm 88.9 --out climate
scifig-workflow diagnose microclimate.csv --x air_C --y power_W --group site
scifig-workflow plot microclimate.csv --kind scatter --x air_C --y power_W --group site --xlabel "Air temperature (°C)" --ylabel "Input power (W)" --width-mm 88.9 --out power
scifig-workflow verify power --input microclimate.csv
```

14 时屋顶 31 °C，花园 27 °C。两站的气温在最后一次记录时都回落。以气温为横轴直接连线会在第 5 条记录报错。改用散点后可保留实测配对关系。同为 25 °C 时，屋顶设备功率 22 W，花园设备 21 W，观测时间不同。10 条记录不能当成 10 次独立试验，也不能推断因果关系。功率单位 W 与电能单位 Wh 不能混用。

## 8. 智能选图、扩展图型与环境自检

面对不熟悉的 CSV 时，先运行 `recommend` 检查各列类型（数值、分类、ISO-8601 日期时间）、缺失情况、重复标识和无法从表头推断的统计歧义，再选择合适的 `--kind`：

```sh
scifig-workflow recommend microclimate.csv --x hour --y air_C --group site
scifig-workflow plot microclimate.csv --kind error_band --stat sd --x hour --y air_C --group site --out band_out
scifig-workflow plot microclimate.csv --kind grouped_bar --x hour --y air_C --group site --out bar_out
scifig-workflow plot microclimate.csv --kind tradeoff --x power_W --y air_C --higher-is-better y --out pareto_out
scifig-workflow plot microclimate.csv --kind sensitivity --x power_W --y air_C --log-x --out sens_out
```

支持的 `--kind` 包括 `line`、`scatter`、`grouped_bar`、`point_interval`、`box`、`violin`、`heatmap`、`error_band`、`confusion`、`sensitivity`、`ablation`、`tradeoff` 与 `multi_panel`。可用 `--facet <列名>` 拆分共享外轴标签的多面板图，用 `--stat sd|sem|iqr|minmax` 透明汇总重复观测（完整写入 `manifest.json`），或在 `ablation` 中通过 `--baseline <基准名>` 绘制相对基准变化量。在仓库目录中可运行 `scifig-sync status` 与 `scifig-sync doctor` 核对包路径、技能与可选工具链。
