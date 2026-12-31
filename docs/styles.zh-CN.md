# 图例怎么排，色阶怎么选

[首页](../README.zh-CN.md) · [其他对照](comparison.zh-CN.md) · [English](styles.md)

在 65 mm 宽的图上，三个 Matplotlib 方案改成单列后都能放下这三条图例。SciFig 0.2.0 对这组标签自动选择了单列。双站点热图中，CMasher 在三种受测色阶里相邻颜色的变化最均匀。下文给出两项观察所依据的样例和条件。

## 复现实测

在 **0.2.0 源码根目录**启用[独立环境](install.zh-CN.md)，保留同一份脚本和数据，只切换安装的 SciFig 版本。重复运行时请换用新输出目录。

```sh
python -m pip install -r tools/style-requirements.txt https://github.com/AJ1E/SciFig-Workflow/releases/download/v0.1.0/scifig_workflow-0.1.0-py3-none-any.whl
python tools/style_benchmark.py --out style-old
python -m pip install .
python -m pip check
python tools/style_benchmark.py --out style-current
```

[脚本](../tools/style_benchmark.py)会写出 PNG、合成折线数据 CSV 和 `results.json`。其中记录版本、测量值、绘图警告和热图输入摘要。本次环境为 Windows、Python 3.12.10、[Matplotlib](https://matplotlib.org/) 3.11.2、NumPy 2.6.0 和 Pillow 13.0.0。[测量依赖](../tools/style-requirements.txt)单独安装，不影响主包依赖。更换渲染器或字体版本可能改变边界位置。

## 单栏里的三条折线

图高统一为 68.58 mm，使用 Agg、200 dpi、DejaVu Sans 和约束布局。各图共用 15 行输入，其中一组在第 10 分钟缺测。横轴范围为 −1 至 21 分钟，纵轴为 0 至 8 mV。脚本逐条核对曲线和缺测断点。对 SciFig，脚本调用已安装的 `plot` 和 `paper` 主题，临时替换内部导出函数，在正式导出前测量并从同一缓冲区保存 PNG。

图例都在坐标轴上方。Matplotlib 示例分别手动指定三列和单列，列数由示例控制。SciFig 使用自身的间距、标记和图例逻辑。SciencePlots 组合 `science` 与 `no-latex`，tueplots 使用 `neurips2024(usetex=False)`。统一字体和图幅会覆盖这两个预设的字体选择，以及各自默认的 3.5 × 2.625 和 5.5 × 3.399 英寸图幅。直接读取缓冲区也绕过了 SciencePlots 默认的紧密裁边。

标签为 **Control**、**Treatment A** 和 **Treatment B**。越界量指图例外框超出任一画布边缘的最大距离，单位为 mm。列数和越界量按 88.9 mm、65 mm 的顺序列出。最后一列只测 65 mm 图幅中的绘图区。

| 绘图方案 | 列数 | 图例字号 pt | 88.9 越界 | 65 越界 | 绘图区宽 × 高（mm） |
| --- | ---: | ---: | ---: | ---: | ---: |
| Matplotlib | 3 | 10 | 6.96 | 18.91 | 10.43 × 46.89 |
| SciencePlots | 3 | 10 | 6.96 | 18.91 | 10.43 × 48.12 |
| tueplots | 3 | 7 | 0 | 2.98 | 34.24 × 50.75 |
| Matplotlib | 1 | 10 | 0 | 0 | 53.19 × 36.47 |
| SciencePlots | 1 | 10 | 0 | 0 | 54.42 × 37.69 |
| tueplots | 1 | 7 | 0 | 0 | 54.30 × 43.42 |
| SciFig 0.1.0 | 3 | 10 | 6.96 | 18.91 | 10.43 × 46.89 |
| SciFig 0.2.0 | 2 / 1 | 10 | 0 | 0 | 53.19 × 38.44 |

- 88.9 mm 图幅换成 A、B、C 三个短标签后，所有排法都能放下。SciFig 0.2.0 选用三列。换回长标签时，绘图区高度从 49.02 mm 降至 43.73 mm。
- 65 mm 图幅下，原生 Matplotlib、SciencePlots 和 SciFig 0.1.0 的三列图例均触发约束布局警告，文字本身越界 17.50 mm。tueplots 的 7 pt 图例文字越界 1.99 mm，未触发布局警告。手动改为单列使 tueplots 绘图区高度减少 7.33 mm。
- 越界量为零只说明图例外框在画布内。仍需按最终尺寸检查长名称、标题和刻度。另测 65 mm 双组图时，SciFig 0.2.0 能将 **Sensor with temperature compensation** 按空格换行，但无空格的 `Reference_Sensor_Control_Group_v2` 仍会触发 `text_clipped`。此时可缩短名称或加宽图幅。

## 等温差对应多大色差

在 182.88 × 111.76 mm 的双面板热图中，用[同一组 144 个数值](../gallery/heatmaps/data.csv)，只更换色阶。两幅子图和色条均使用 −3 至 +3 °C。等间隔采样 61 个值，包含零点。使用 colorspacious 1.1.2 将 sRGB 转成 CAM02-UCS，计算相邻颜色的欧氏距离。步长变异系数 CV 为 60 个距离的总体标准差除以均值。J′ 表示模型中的明度。

| 色阶 | 级数 | −3 / 0 / +3 处的 J′ | 平均步长 | 步长 CV |
| --- | ---: | ---: | ---: | ---: |
| Matplotlib `RdBu_r` | 257 | 21.44 / 97.68 / 24.25 | 2.945 | 0.2359 |
| CMasher `fusion_r` | 511 | 10.00 / 100.00 / 10.00 | 3.931 | 0.0588 |
| SciFig `anomaly` (0.1.0, 0.2.0) | 257 | 30.67 / 97.91 / 41.16 | 2.428 | 0.1369 |

在这个采样间隔下，CV 越小表示色差越均匀。这里 CMasher 的色阶级数更多，明度范围也更宽。测试包含量化影响，不能预测印刷后的可辨性或所有色觉差异下的阅读效果。接近零的浅色格子容易和白色网格混在一起，应保留带数值的色条。

## 可选工具与安装成本

许可证和依赖均按安装的 wheel 核对。字节数为各发行包记录的文件大小之和，未计入其依赖和无记录的缓存。

| 来源 | 许可 | Python 3.12 下的直接依赖 | 字节 |
| --- | --- | --- | ---: |
| [SciencePlots 2.2.2](https://github.com/garrettj403/SciencePlots) | MIT | Matplotlib | 44,069 |
| [tueplots 0.2.6](https://github.com/pnkraemer/tueplots) | MIT | Matplotlib, NumPy | 75,005 |
| [CMasher 1.9.4](https://github.com/1313e/CMasher) | BSD-3-Clause | Matplotlib ≥3.6, NumPy ≥1.23.2, [colorspacious](https://pypi.org/project/colorspacious/1.1.2/) ≥1.1.2 | 757,986 |

低于 Python 3.12 时，CMasher 还需要 typing-extensions ≥4.4。Colorspacious 1.1.2（MIT）依赖 NumPy，另占 111,677 个记录字节。另两个工具的依赖均已由主包引入。以下示例关闭了 TeX，开启它需要可用的 TeX 安装。

在自己的 Matplotlib 代码里，可以在上下文内选预设，直接传入色阶，再调用 [`audit_figure`](checks.zh-CN.md)。SciFig 的 CSV 绘图程序会设置自身样式。导入可选包时，相应样式或色阶会注册到当前 Python 进程。本项目没有打包上游色表或样式文件。

```python
import cmasher as cmr
import matplotlib as mpl
import scienceplots
from matplotlib import style
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from scifig_workflow import audit_figure
from tueplots import bundles

for tag, preset in [("science", ["science", "no-latex"]),
                    ("tue", bundles.neurips2024(usetex=False))]:
    with style.context(preset, after_reset=True), mpl.rc_context(
        {"font.family": "DejaVu Sans", "savefig.bbox": None}
    ):
        fig = Figure(figsize=(3.5, 2.7), layout="constrained")
        FigureCanvasAgg(fig)
        ax = fig.subplots()
        image = ax.imshow([[-2, -1, 0], [1, 2, 3]], cmap=cmr.fusion_r, vmin=-3, vmax=3)
        fig.colorbar(image, ax=ax, label="Anomaly (°C)")
        print(tag, audit_figure(fig))
        fig.savefig(f"{tag}.png", dpi=200)
```
