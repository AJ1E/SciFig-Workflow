# SciFig 科研绘图工作流 · 图廊

[首页](../README.zh-CN.md) · [教程](tutorial.zh-CN.md) · [样式对照](comparison.zh-CN.md) · [English](gallery.md)

点击问题或缩略图可打开案例，查看代码、数据和可下载的图片。12 个案例均使用随机种子 42 生成的合成数据。

[比较组间差异](#groups) · [追踪时间变化](#time) · [评估性能](#performance) · [解读实验](#design)

<a id="groups"></a>

## 比较组间差异

| [点区间图](cases/intervals.zh-CN.md) | [配对斜率图](cases/paired.zh-CN.md) | [带散点的箱线图](cases/box.zh-CN.md) |
| :--- | :--- | :--- |
| [![六项结局的事件率差及 95% 置信区间。疼痛缓解的差值最大，为 +15.2 个百分点。](../gallery/intervals/thumb.png)](cases/intervals.zh-CN.md) | [![12 名参与者干预前后的反应时间以毫秒表示，10 条线下降，2 条线上升。](../gallery/paired/thumb.png)](cases/paired.zh-CN.md) | [![三种工艺各有 20 件样品。厚度中位数从高到低依次为 Spray、Dip 和 Spin。](../gallery/box/thumb.png)](cases/box.zh-CN.md) |
| [两组在各项结局上的事件率相差多少？](cases/intervals.zh-CN.md)<br>临床研究 · `intervals` | [干预后，有多少人的反应变快了？](cases/paired.zh-CN.md)<br>行为科学 · `paired` | [不同工艺的薄膜厚度分布有何差异？](cases/box.zh-CN.md)<br>材料科学 · `box` |

<a id="time"></a>

## 追踪时间变化

| [均值与标准差带](cases/band.zh-CN.md) | [留空的时间序列图](cases/outage.zh-CN.md) | [定位误差时序图](cases/kalman.zh-CN.md) |
| :--- | :--- | :--- |
| [![8 次试验的平均准确率先升后趋稳，阴影上下各延伸一个样本标准差。](../gallery/band/thumb.png)](cases/band.zh-CN.md) | [![72 小时内的逐小时河流水温曲线，第 30 至 38 小时没有观测，线条中断。](../gallery/outage/thumb.png)](cases/outage.zh-CN.md) | [![上图显示第 40 至 79 秒卫星定位噪声增加。下图显示在此期间自适应滤波的位置误差整体较小。](../gallery/kalman/thumb.png)](cases/kalman.zh-CN.md) |
| [每个训练轮次的试验间差异有多大？](cases/band.zh-CN.md)<br>机器学习 · `band` | [河流水温监测在哪段时间中断？](cases/outage.zh-CN.md)<br>水文学 · `outage` | [卫星定位质量下降时，两种滤波器如何响应？](cases/kalman.zh-CN.md)<br>导航定位 · `kalman` |

<a id="performance"></a>

## 评估性能

| [帕累托散点图](cases/tradeoff.zh-CN.md) | [经验累积分布图](cases/ecdf.zh-CN.md) | [残差图](cases/residuals.zh-CN.md) |
| :--- | :--- | :--- |
| [![8 个模型的单次预测能耗与准确率散点图。A、B、D、F、H 形成帕累托前沿。](../gallery/tradeoff/thumb.png)](cases/tradeoff.zh-CN.md) | [![阶梯曲线展示两项服务各 120 次请求的延迟分布。40 毫秒内 Edge 完成约 98%，Cloud 完成约 56%。](../gallery/ecdf/thumb.png)](cases/ecdf.zh-CN.md) | [![40 个残差点形成拱形，拟合范围两端多为负值，中间多为正值。](../gallery/residuals/thumb.png)](cases/residuals.zh-CN.md) |
| [哪些模型在能耗与准确率之间值得权衡？](cases/tradeoff.zh-CN.md)<br>高效推理 · `tradeoff` | [有多少比例的请求能在时限内完成？](cases/ecdf.zh-CN.md)<br>服务性能 · `ecdf` | [线性校准是否遗漏了系统性变化？](cases/residuals.zh-CN.md)<br>分析化学 · `residuals` |

<a id="design"></a>

## 解读实验

| [共用色标的热图](cases/heatmaps.zh-CN.md) | [对齐的响应图组](cases/panels.zh-CN.md) | [计数流程图](cases/flow.zh-CN.md) |
| :--- | :--- | :--- |
| [![两站点的热图共用 −3 至 +3 °C 的色标，最大正距平出现在 Inlet 站 7 月的表层。](../gallery/heatmaps/thumb.png)](cases/heatmaps.zh-CN.md) | [![5 个光照水平各有 6 株植物。随着光照增强，平均叶绿素含量下降，平均生物量上升。](../gallery/panels/thumb.png)](cases/panels.zh-CN.md) | [![收集 240 份标本，质控剔除 15 份，检测失败 11 份，最终分析 214 份。](../gallery/flow/thumb.png)](cases/flow.zh-CN.md) |
| [两地温度距平在哪些月份和深度存在差异？](cases/heatmaps.zh-CN.md)<br>水环境科学 · `heatmaps` | [叶绿素与生物量如何随光照变化？](cases/panels.zh-CN.md)<br>植物生理学 · `panels` | [最终有多少份标本进入分析？](cases/flow.zh-CN.md)<br>实验室方法 · `flow` |

## 按领域查找

[临床研究](cases/intervals.zh-CN.md) · [分析化学](cases/residuals.zh-CN.md) · [实验室方法](cases/flow.zh-CN.md) · [导航定位](cases/kalman.zh-CN.md) · [服务性能](cases/ecdf.zh-CN.md) · [机器学习](cases/band.zh-CN.md) · [材料科学](cases/box.zh-CN.md) · [植物生理学](cases/panels.zh-CN.md) · [水文学](cases/outage.zh-CN.md) · [水环境科学](cases/heatmaps.zh-CN.md) · [行为科学](cases/paired.zh-CN.md) · [高效推理](cases/tradeoff.zh-CN.md)
