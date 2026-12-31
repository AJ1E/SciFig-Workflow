# SciFig 科研绘图工作流 · 图廊

[首页](../README.zh-CN.md) · [教程](tutorial.zh-CN.md) · [样式对照](comparison.zh-CN.md) · [English](gallery.md)

点击问题或缩略图可打开案例，查看代码、数据和可下载的图片。21 个案例均使用随机种子 42 生成的合成数据。

[比较组间差异](#groups) · [追踪时间变化](#time) · [评估性能](#performance) · [分析测量结果](#measurements) · [解读实验流程](#design) · [研究社会分布](#society) · [按领域查找](#fields)

<a id="groups"></a>

## 比较组间差异

| [点区间图](cases/intervals.zh-CN.md) | [配对斜率图](cases/paired.zh-CN.md) |
| :--- | :--- |
| [![六项结局的事件率差及 95% 置信区间。疼痛缓解的差值最大，为 +15.2 个百分点。](../gallery/intervals/thumb.png)](cases/intervals.zh-CN.md) | [![12 名参与者干预前后的反应时间以毫秒表示，10 条线下降，2 条线上升。](../gallery/paired/thumb.png)](cases/paired.zh-CN.md) |
| [两组在各项结局上的事件率相差多少？](cases/intervals.zh-CN.md)<br>临床研究 · `intervals` | [干预后，有多少人的反应变快了？](cases/paired.zh-CN.md)<br>行为科学 · `paired` |

| [带散点的箱线图](cases/box.zh-CN.md) | [带观测刻线的密度图](cases/density.zh-CN.md) |
| :--- | :--- |
| [![三种工艺各有 20 件样品。厚度中位数从高到低依次为 Spray、Dip 和 Spin。](../gallery/box/thumb.png)](cases/box.zh-CN.md) | [![每把刀具各加工 90 个零件。刀具 A 的峰在目标值以下，刀具 B 在目标值以上出现两个峰。](../gallery/density/thumb.png)](cases/density.zh-CN.md) |
| [不同工艺的薄膜厚度分布有何差异？](cases/box.zh-CN.md)<br>材料科学 · `box` | [哪把刀具的加工偏差出现两个峰？](cases/density.zh-CN.md)<br>制造工程 · `density` |

<a id="time"></a>

## 追踪时间变化

| [均值与标准差带](cases/band.zh-CN.md) | [留空的时间序列图](cases/outage.zh-CN.md) |
| :--- | :--- |
| [![8 次试验的平均准确率先升后趋稳，阴影上下各延伸一个样本标准差。](../gallery/band/thumb.png)](cases/band.zh-CN.md) | [![72 小时内的逐小时河流水温曲线，第 30 至 38 小时没有观测，线条中断。](../gallery/outage/thumb.png)](cases/outage.zh-CN.md) |
| [每个训练轮次的试验间差异有多大？](cases/band.zh-CN.md)<br>机器学习 · `band` | [河流水温监测在哪段时间中断？](cases/outage.zh-CN.md)<br>水文学 · `outage` |

| [时间着色轨迹图](cases/trajectory.zh-CN.md) | [定位误差时序图](cases/kalman.zh-CN.md) |
| :--- | :--- |
| [![120 分钟内，浮标向东漂移，途中绕出两个环。圆点表示起点，方形表示终点。](../gallery/trajectory/thumb.png)](cases/trajectory.zh-CN.md) | [![上图显示第 40 至 79 秒卫星定位噪声增加。下图显示在此期间自适应滤波的位置误差整体较小。](../gallery/kalman/thumb.png)](cases/kalman.zh-CN.md) |
| [漂流浮标在哪里绕回原路？](cases/trajectory.zh-CN.md)<br>海洋学 · `trajectory` | [卫星定位质量下降时，两种滤波器如何响应？](cases/kalman.zh-CN.md)<br>导航定位 · `kalman` |

<a id="performance"></a>

## 评估性能

| [帕累托散点图](cases/tradeoff.zh-CN.md) | [经验累积分布图](cases/ecdf.zh-CN.md) |
| :--- | :--- |
| [![8 个模型的单次预测能耗与准确率散点图。A、B、D、F、H 形成帕累托前沿。](../gallery/tradeoff/thumb.png)](cases/tradeoff.zh-CN.md) | [![阶梯曲线展示两项服务各 120 次请求的延迟分布。40 毫秒内 Edge 完成约 98%，Cloud 完成约 56%。](../gallery/ecdf/thumb.png)](cases/ecdf.zh-CN.md) |
| [哪些模型在能耗与准确率之间值得权衡？](cases/tradeoff.zh-CN.md)<br>高效推理 · `tradeoff` | [有多少比例的请求能在时限内完成？](cases/ecdf.zh-CN.md)<br>服务性能 · `ecdf` |

| [双对数误差图](cases/convergence.zh-CN.md) | [残差图](cases/residuals.zh-CN.md) |
| :--- | :--- |
| [![在 8 种时间步长下，欧拉法的双对数拟合斜率为 1.02，中点法为 2.04。](../gallery/convergence/thumb.png)](cases/convergence.zh-CN.md) | [![40 个残差点形成拱形，拟合范围两端多为负值，中间多为正值。](../gallery/residuals/thumb.png)](cases/residuals.zh-CN.md) |
| [步长缩小时，误差下降得多快？](cases/convergence.zh-CN.md)<br>数值分析 · `convergence` | [线性校准是否遗漏了系统性变化？](cases/residuals.zh-CN.md)<br>分析化学 · `residuals` |

<a id="measurements"></a>

## 分析测量结果

| [Bland–Altman 一致性图](cases/agreement.zh-CN.md) | [相关矩阵图](cases/correlation.zh-CN.md) |
| :--- | :--- |
| [![64 对读数中，压力表 B 平均高出 1.29 kPa。一致性界限约为 −0.84 至 +3.41 kPa。](../gallery/agreement/thumb.png)](cases/agreement.zh-CN.md) | [![80 天中，气温与日照呈正相关，相关系数为 0.87。气温与湿度呈负相关，相关系数为 −0.91。](../gallery/correlation/thumb.png)](cases/correlation.zh-CN.md) |
| [两只压力表的配对读数相差多少？](cases/agreement.zh-CN.md)<br>计量学 · `agreement` | [哪些气象变量同步变化？](cases/correlation.zh-CN.md)<br>气象学 · `correlation` |

| [波形与频谱图](cases/spectrum.zh-CN.md) | [共用色标的热图](cases/heatmaps.zh-CN.md) |
| :--- | :--- |
| [![这段 1 秒的振动记录采样率为 256 Hz。主峰在 12 Hz，较小的峰在 36 Hz。](../gallery/spectrum/thumb.png)](cases/spectrum.zh-CN.md) | [![两站点的热图共用 −3 至 +3 °C 的色标，最大正距平出现在 Inlet 站 7 月的表层。](../gallery/heatmaps/thumb.png)](cases/heatmaps.zh-CN.md) |
| [哪些频率主导了振动？](cases/spectrum.zh-CN.md)<br>振动分析 · `spectrum` | [两地温度距平在哪些月份和深度存在差异？](cases/heatmaps.zh-CN.md)<br>水环境科学 · `heatmaps` |

<a id="design"></a>

## 解读实验流程

| [计数流程图](cases/flow.zh-CN.md) | [对齐的响应图组](cases/panels.zh-CN.md) |
| :--- | :--- |
| [![收集 240 份标本，质控剔除 15 份，检测失败 11 份，最终分析 214 份。](../gallery/flow/thumb.png)](cases/flow.zh-CN.md) | [![5 个光照水平各有 6 株植物。随着光照增强，平均叶绿素含量下降，平均生物量上升。](../gallery/panels/thumb.png)](cases/panels.zh-CN.md) |
| [最终有多少份标本进入分析？](cases/flow.zh-CN.md)<br>实验室方法 · `flow` | [叶绿素与生物量如何随光照变化？](cases/panels.zh-CN.md)<br>植物生理学 · `panels` |

| [甘特图](cases/schedule.zh-CN.md) |
| :--- |
| [![7 项任务历时 82 分钟。第 10 分钟至第 19 分钟，框架切割、电路板烧录和传感器检查并行。](../gallery/schedule/thumb.png)](cases/schedule.zh-CN.md) |
| [哪些装配任务同时进行？](cases/schedule.zh-CN.md)<br>生产计划 · `schedule` |

<a id="society"></a>

## 研究社会分布

| [发散式李克特条形图](cases/survey.zh-CN.md) | [洛伦兹曲线](cases/lorenz.zh-CN.md) |
| :--- | :--- |
| [![每项收到 300 份回答。229 人认可或非常认可站点可达性，座位供应仅获 74 份正面评价。](../gallery/survey/thumb.png)](cases/survey.zh-CN.md) | [![东区曲线向下偏离均等线的幅度更大。东区基尼系数为 0.528，西区为 0.192。](../gallery/lorenz/thumb.png)](cases/lorenz.zh-CN.md) |
| [哪些服务项目最受乘客认可？](cases/survey.zh-CN.md)<br>交通调查 · `survey` | [哪个地区的收入更集中？](cases/lorenz.zh-CN.md)<br>经济学 · `lorenz` |

<a id="fields"></a>

## 按领域查找

[临床研究](cases/intervals.zh-CN.md) · [交通调查](cases/survey.zh-CN.md) · [分析化学](cases/residuals.zh-CN.md) · [制造工程](cases/density.zh-CN.md) · [实验室方法](cases/flow.zh-CN.md) · [导航定位](cases/kalman.zh-CN.md) · [振动分析](cases/spectrum.zh-CN.md) · [数值分析](cases/convergence.zh-CN.md) · [服务性能](cases/ecdf.zh-CN.md) · [机器学习](cases/band.zh-CN.md) · [材料科学](cases/box.zh-CN.md) · [植物生理学](cases/panels.zh-CN.md) · [气象学](cases/correlation.zh-CN.md) · [水文学](cases/outage.zh-CN.md) · [水环境科学](cases/heatmaps.zh-CN.md) · [海洋学](cases/trajectory.zh-CN.md) · [生产计划](cases/schedule.zh-CN.md) · [经济学](cases/lorenz.zh-CN.md) · [行为科学](cases/paired.zh-CN.md) · [计量学](cases/agreement.zh-CN.md) · [高效推理](cases/tradeoff.zh-CN.md)
