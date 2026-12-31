# SciFig 科研绘图工作流

把 CSV 变成可编辑的科研图，再按读者看到的尺寸检查成品。

[English](README.md) | **简体中文**

[画第一张图](#画第一张图) · [用自己的 CSV](docs/tutorial.zh-CN.md) · [浏览图库](docs/gallery.zh-CN.md) · [前后对比](docs/comparison.zh-CN.md) · [投稿检查](docs/journals.zh-CN.md)

[![配对反应时间、带样本标准差的学习曲线和水温季节异常。](assets/cover.png)](docs/gallery.zh-CN.md)

## 画第一张图

准备好 Python 3.11 或更高版本，进入[独立虚拟环境](docs/install.zh-CN.md)后运行

```sh
git clone --branch v0.2.0 https://github.com/AJ1E/SciFig-Workflow.git
cd SciFig-Workflow
python -m pip install .
scifig-workflow gallery --case paired --out figures
```

打开[示例成品](gallery/paired/figure.png)，或查看 `figures/paired/` 中的 PDF、可编辑及轮廓化 SVG、PNG、输入表和复现清单。绘图无需下载数据、登录账号、调用 AI 服务或安装 TeX。

## 换成自己的表

从[十行样表](src/scifig_workflow/sample.csv)开始，按表头指定列名。第 10 分钟缺测的那组会保留断点。

```sh
scifig-workflow sample example.csv
scifig-workflow diagnose example.csv --x minute --y temperature_C --group site
scifig-workflow plot example.csv --x minute --y temperature_C --group site --xlabel "Time (min)" --ylabel "Temperature (°C)" --width-mm 88.9 --out out
scifig-workflow verify out --input example.csv
scifig-workflow check out/figure.pdf --width-mm 88.9 --profile ieee
```

[修改标签、单位、分组与区间](docs/tutorial.zh-CN.md) · [读懂检查结果](docs/checks.zh-CN.md) · [常见问题](docs/faq.zh-CN.md)

## 按问题找图

[21 个完整案例](docs/gallery.zh-CN.md)均使用可重复生成的合成数据。点击图片可获取数据表、绘图源码和成品。

| [8 次试验中的学习曲线](docs/cases/band.zh-CN.md) | [季节性温度异常](docs/cases/heatmaps.zh-CN.md) |
| :--- | :--- |
| [![单次曲线、均值和样本标准差](gallery/band/thumb.png)](docs/cases/band.zh-CN.md) | [![两处水域共用 −3 到 +3 °C 色标](gallery/heatmaps/thumb.png)](docs/cases/heatmaps.zh-CN.md) |

| [差异有多大？](docs/cases/intervals.zh-CN.md) | [谁的变化方向不同？](docs/cases/paired.zh-CN.md) |
| :--- | :--- |
| [![事件发生率之差与 95% 置信区间](gallery/intervals/thumb.png)](docs/cases/intervals.zh-CN.md) | [![反应时间有 10 人缩短、2 人延长](gallery/paired/thumb.png)](docs/cases/paired.zh-CN.md) |

| [定位噪声增大时](docs/cases/kalman.zh-CN.md) | [直线拟合是否合适？](docs/cases/residuals.zh-CN.md) |
| :--- | :--- |
| [![高噪声时段固定与自适应滤波误差](gallery/kalman/thumb.png)](docs/cases/kalman.zh-CN.md) | [![拱形残差提示非线性](gallery/residuals/thumb.png)](docs/cases/residuals.zh-CN.md) |

| [仪表读数一致吗？](docs/cases/agreement.zh-CN.md) | [通勤者如何评价公共交通？](docs/cases/survey.zh-CN.md) |
| :--- | :--- |
| [![两块压力表的读数差与一致性界限](gallery/agreement/thumb.png)](docs/cases/agreement.zh-CN.md) | [![以中立选项为中心的五级评价比例](gallery/survey/thumb.png)](docs/cases/survey.zh-CN.md) |

## 同一份数据能回答哪些问题？

| Matplotlib 基线 | SciFig 重绘 |
| :--- | :--- |
| [![两列反应时间观测](assets/paired-before.png)](gallery/paired/baseline.png) | [![橙色三角形标出两名反应变慢的参与者](gallery/paired/thumb.png)](gallery/paired/figure.png) |

两图在相同的坐标范围内展示全部 24 次测量，均按人连线。右图用橙色三角形标出 **12 人中有 2 人反应变慢**。[区间图案例](docs/comparison.zh-CN.md)则补上 6 组估计值与区间端点，方便精确查数。4 组受控重绘均使用合成输入，不能据此推断历史项目采用前后的效果。

| 估读点和区间 | 直接查数 |
| :--- | :--- |
| [![六组事件发生率差与区间](assets/intervals-before.png)](gallery/intervals/baseline.png) | [![每行增加估计值和两个端点，单位为百分点](gallery/intervals/thumb.png)](gallery/intervals/figure.png) |

[查看四组同数据重绘](docs/comparison.zh-CN.md) · [不同版本的单栏图例实测](docs/styles.zh-CN.md) · [论文排版前后字号](docs/placement.zh-CN.md)

## 深入使用

- 查阅[统计与读图依据](docs/research.zh-CN.md)、[上游工具与许可](docs/upstream.zh-CN.md)和[测试边界](docs/validation.zh-CN.md)。

- 用 `scifig-workflow gallery --out figures` 重建全部案例。[Python 接口](docs/tutorial.zh-CN.md)与命令行共用绘图实现。
- [Classic 扩展](classic/README.zh-CN.md)提供另外 48 套模板、11 个主题和领域模块。请单独安装。很多模板使用中文标签，需要兼容字体。
- [项目级 Agent 技能](skills/README.zh-CN.md)可辅助选图、统计检查、设计和评审。也可以独立完成绘图。
- CI 目标为 Windows 和 Linux 上的 Python 3.11 及以上版本。请使用新环境，避开 PyPI 上无关的同名项目 `scifig`。迁移前查看[发布范围](docs/scope.zh-CN.md)。
- 自动检查无法判定样本独立性、验证实验结论或保证期刊接收。共享文件前请清除私人数据和身份信息。

## 引用与贡献

使用[引用信息](CITATION.cff)并注明版本标签。[MIT 许可](LICENSE) · [第三方声明](THIRD_PARTY_NOTICES.md) · [参与贡献](CONTRIBUTING.md) · [反馈问题](https://github.com/AJ1E/SciFig-Workflow/issues/new/choose)
