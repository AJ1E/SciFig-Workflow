"""Build bilingual gallery, comparison and case pages with the standard library.

From the repository root, run python tools/catalog.py to update the files
or python tools/catalog.py --check to detect stale pages.
"""

import argparse
from dataclasses import dataclass
from pathlib import Path
from runpy import run_path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
CASE_INFO = run_path(str(ROOT / "src/scifig_workflow/info.py"))["CASE_INFO"]
Pair = tuple[str, str]


@dataclass(frozen=True)
class Case:
    chart: Pair
    field: Pair
    question: Pair
    alt: Pair
    use: Pair
    avoid: Pair
    trap: Pair
    inputs: Pair
    edit: Pair
    statistic_zh: str
    processing_zh: str


CASES = {
    "intervals": Case(
        ("Dot and interval plot", "点区间图"),
        ("Clinical research", "临床研究"),
        ("How much do event rates differ by outcome?", "两组在各项结局上的事件率相差多少？"),
        ("Six differences with 95% intervals. Pain relief shows the largest difference at +15.2 percentage points.",
         "六项结局的事件率差及 95% 置信区间。疼痛缓解的差值最大，为 +15.2 个百分点。"),
        ("Compare event rates in two independent groups on the percentage point scale. Zero means equal rates.",
         "用百分点表示两个独立组的事件率差。零表示两组事件率相同。"),
        ("For paired outcomes or sparse events, choose an interval method appropriate to that design.",
         "配对结局或罕见事件应采用与研究设计相符的区间估计方法。"),
        ("A change from 10% to 12% is +2 percentage points. The intervals have no adjustment for multiple comparisons. Use unrounded limits to judge whether an interval includes zero.",
         "事件率从 10% 到 12% 是增加 2 个百分点。各区间均未做多重比较校正。请用未舍入的端点判断区间是否包含零。"),
        ("Use 1–10 unique `outcome` names. Give integer event counts (`treated_events`, `control_events`) and group sizes (`treated_n`, `control_n`). Each group needs at least five events and five non-events per outcome.",
         "填写 1 至 10 个不同的结局名 `outcome`。事件数 `treated_events`、`control_events` 和组内总人数 `treated_n`、`control_n` 均为整数。每个结局的每组至少有 5 人发生事件、5 人未发生事件。"),
        ("Enter counts, keeping the same treatment and control definitions across rows. Check whether more events mean benefit or harm for each outcome.",
         "逐行填人数，保持治疗组与对照组定义一致，并确认各结局事件增加表示获益还是风险。"),
        "事件率差以百分点表示，每个结局给出双侧 95% Wald 置信区间。",
        "治疗组事件率减对照组事件率。将两组的二项方差估计 p(1−p)/n 相加后开方，得到标准误。用差值加减约 1.96 倍标准误计算区间，再将点估计与区间端点乘以 100。",
    ),
    "paired": Case(
        ("Paired slope chart", "配对斜率图"),
        ("Behavioral science", "行为科学"),
        ("How many participants reacted faster afterward?", "干预后，有多少人的反应变快了？"),
        ("Paired reaction times in milliseconds. Ten lines fall after the intervention and two rise.",
         "12 名参与者干预前后的反应时间以毫秒表示，10 条线下降，2 条线上升。"),
        ("Track the direction and size of changes within individuals. A downward line means a faster response. Circles mark decreases, triangles mark increases and squares mark ties.",
         "查看每个人的变化方向和幅度。向下的线表示反应变快。圆点、三角形和方形分别表示用时减少、增加和不变。"),
        ("Independent groups have no natural pairs. Compare their distributions instead.",
         "两组独立样本之间没有一一对应关系，宜比较各自的分布。"),
        ("A change alone cannot establish causation. Nearby or equal endpoints may hide markers. Check the table before counting.",
         "仅凭前后变化无法认定干预产生了因果效应。两端数值相同或接近时标记可能重叠，请对照表格计数。"),
        ("Give at least two unique `participant` IDs, one per row. Both `before_ms` and `after_ms` must be positive reaction times in milliseconds.",
         "每行对应一个唯一的参与者编号 `participant`，至少 2 人。`before_ms` 与 `after_ms` 为前后两次反应时间，单位为毫秒，均须为正。"),
        ("Match records by participant ID before filling the two time columns. Document any pairs lost to follow-up.",
         "先按参与者编号匹配两次记录，再填时间列。另行说明失访造成的配对缺失。"),
        "每位参与者在干预前后的反应时间，单位为毫秒。",
        "连接同一行中的两次观测，每条线代表一位参与者。",
    ),
    "tradeoff": Case(
        ("Pareto scatter plot", "帕累托散点图"),
        ("Efficient inference", "高效推理"),
        ("Which models are on the energy–accuracy frontier?", "哪些模型在能耗与准确率之间值得权衡？"),
        ("Energy versus accuracy for eight models. A, B, D, F and H form the Pareto frontier.",
         "8 个模型的单次预测能耗与准确率散点图。A、B、D、F、H 形成帕累托前沿。"),
        ("Shortlist models when lower energy and higher accuracy both matter. Circles mark the frontier and crosses mark dominated models.",
         "同时追求低能耗和高准确率时，可优先考察左上方的模型。圆点标出前沿，叉号表示被支配的模型。"),
        ("Keep results from different devices or test sets separate unless the measurements are comparable.",
         "设备或测试集不同时，应先确认可比性，否则请分开展示。"),
        ("A frontier point is one option. Choosing a winner still requires a budget or an accuracy target.",
         "前沿上的点代表可选方案。确定最佳模型还需给定能耗预算或准确率目标。"),
        ("Use 2–12 unique `model` names. `energy_mJ` is positive energy per prediction in millijoules. `accuracy_pct` is accuracy from 0 to 100%.",
         "填写 2 至 12 个唯一模型名 `model`。`energy_mJ` 为单次预测能耗，单位为毫焦，须为正。`accuracy_pct` 为准确率，取值 0 至 100。"),
        ("Divide total energy by prediction count. Record 92% as `92`. Use one hardware and workload protocol.",
         "用总能耗除以预测次数，92% 填 `92`。各模型采用一致的硬件与负载测量方案。"),
        "以降低单次预测能耗、提高准确率为目标的帕累托前沿。",
        "若另一个模型的能耗不高于本模型、准确率不低于本模型，且至少有一项严格更优，则本模型不进入前沿。",
    ),
    "band": Case(
        ("Mean and SD band", "均值与标准差带"),
        ("Machine learning", "机器学习"),
        ("How much do training runs vary at each epoch?", "每个训练轮次的试验间差异有多大？"),
        ("Accuracy rises and levels off across eight trials. A band shows the mean ±1 sample standard deviation.",
         "8 次试验的平均准确率先升后趋稳，阴影上下各延伸一个样本标准差。"),
        ("Summarize variation across repeated runs measured at the same epochs. Thin lines trace individual trials and the thick line follows the mean.",
         "概括多个重复试验在相同训练轮次上的离散程度。细线代表单次试验，粗线代表均值。"),
        ("If trials stop early, show their individual trajectories or account for changing sample size explicitly.",
         "若部分试验提前停止，应展示各自轨迹，或明确处理样本量随轮次变化的问题。"),
        ("The band describes trial spread. It can extend beyond 0–100% and gives no confidence level for the mean.",
         "阴影反映各次试验的离散程度，可能超出 0–100% 的范围，不能据此判断均值的置信水平。"),
        ("Provide at least two `trial` IDs. Each needs the same set of at least two nonnegative integer `epoch` values and one `accuracy_pct` from 0 to 100 per epoch.",
         "至少提供 2 个试验编号 `trial`。各试验的 `epoch` 须为同一组非负整数，至少 2 个轮次。每个试验每轮仅填一个 `accuracy_pct`，范围为 0 至 100。"),
        ("Stack the run logs vertically. Use a unique trial ID per run and check for missing epochs before plotting.",
         "将各次训练日志纵向合并，每次训练使用独立编号，绘图前核对是否缺轮。"),
        "各训练轮次的试验间平均准确率及其上下各一个样本标准差的范围。",
        "按轮次分组，各试验等权。计算样本方差时用离差平方和除以 n−1，再开方得到标准差。",
    ),
    "outage": Case(
        ("Gapped time series", "留空的时间序列图"),
        ("Hydrology", "水文学"),
        ("When did river monitoring lose observations?", "河流水温监测在哪段时间中断？"),
        ("Hourly river temperatures over 72 hours with no line across missing hours 30 through 38.",
         "72 小时内的逐小时河流水温曲线，第 30 至 38 小时没有观测，线条中断。"),
        ("Show when a regularly sampled sensor stopped reporting and when readings resumed.",
         "标出定时采样传感器停止上报和恢复记录的时间。"),
        ("For irregular sampling, define what constitutes a gap before using an hourly rule.",
         "采样时间不规则时，需先定义多长的间隔才算缺测。"),
        ("The gap leaves the peak and minimum during the outage unknown. A flat line would imply a measured constant.",
         "缺测期间的峰值与最低值都未知。用水平线连接会误导读者以为温度保持不变。"),
        ("Give at least two distinct nonnegative integer `hour` values since the start and their observed `temperature_C` in °C.",
         "`hour` 表示从起点算起的整小时数，至少有 2 个不同的非负整数。`temperature_C` 为对应的水温观测值，单位为 °C。"),
        ("Keep the original elapsed hours and omit missing rows. For example, jump from hour 29 to 39 without renumbering.",
         "保留原始计时，删去缺测行。例如从第 29 小时直接跳到第 39 小时，保持原编号。"),
        "逐小时记录的河流水温，单位为摄氏度。",
        "仅连接相邻整点的观测值。缺失时段断开，不进行温度插值。",
    ),
    "ecdf": Case(
        ("Empirical CDF", "经验累积分布图"),
        ("Service performance", "服务性能"),
        ("What share of requests finish within a deadline?", "有多少比例的请求能在时限内完成？"),
        ("Step curves for 120 requests per service. Within 40 ms, Edge completes 98% and Cloud completes 56%.",
         "阶梯曲线展示两项服务各 120 次请求的延迟分布。40 毫秒内 Edge 完成约 98%，Cloud 完成约 56%。"),
        ("At a deadline on the horizontal axis, read the height of each curve. Higher means a larger on-time share.",
         "在横轴选定时限，比较两条曲线的高度。曲线越高，按时完成的比例越大。"),
        ("If timeouts censor requests, report them separately or use a method for censored times.",
         "若超时请求只能得到延迟下界，应单独报告超时或采用适合删失数据的方法。"),
        ("Read the vertical axis as the share meeting the deadline. The share that misses it is 100% minus the plotted percentage.",
         "纵轴给出按时完成的比例。用 100% 减去图上读数才是超时比例。"),
        ("Use exactly two `service` names. Within each service, give at least two unique `request` IDs and their nonnegative `latency_ms` in milliseconds.",
         "恰好使用 2 个服务名 `service`。每个服务至少填写 2 个不同的请求编号 `request` 及对应的非负延迟 `latency_ms`，单位为毫秒。"),
        ("Use one row per request, retaining repeated latency values. Match the load and observation window across services.",
         "每个请求占一行，保留重复的延迟值。两项服务采用相同的负载和观测时段。"),
        "各服务请求延迟的右连续经验累积分布。",
        "在每个服务内排序。对每个不同的延迟 x，计算延迟小于或等于 x 的请求数占该服务请求总数的比例。相同延迟合并为一次跳跃。",
    ),
    "box": Case(
        ("Box plot with points", "带散点的箱线图"),
        ("Materials science", "材料科学"),
        ("How does film thickness vary by process?", "不同工艺的薄膜厚度分布有何差异？"),
        ("Thickness for 20 specimens per process. Spray has the highest median, followed by Dip and Spin.",
         "三种工艺各有 20 件样品。厚度中位数从高到低依次为 Spray、Dip 和 Spin。"),
        ("Compare medians and spread while keeping individual specimens visible.",
         "在比较各组中位数和离散程度的同时，保留每件样品的观测值。"),
        ("For repeated measurements of the same specimens, use a plot that preserves specimen identity.",
         "若同一件样品经过多次测量，应选择能保留配对关系的图。"),
        ("A point beyond a whisker deserves inspection. Its position alone does not justify deletion.",
         "须线外的点值得核查，仅凭位置不能将其剔除。"),
        ("Use 2–6 `process` names and at least five unique `specimen` IDs per process. `thickness_nm` is a positive thickness in nanometers.",
         "填入 2 至 6 种工艺 `process`，每种工艺至少有 5 个不同的样品编号 `specimen`。`thickness_nm` 为正的厚度值，单位为纳米。"),
        ("Keep one measurement per independent specimen. The small horizontal shifts only separate overlapping points.",
         "每件独立样品填一个测量值。散点横向错开仅为减少重叠。"),
        "各工艺的厚度中位数和四分位距（IQR），附全部观测值。",
        "箱体从第一四分位数 Q1 延伸到第三四分位数 Q3。须线延伸至 Q1 − 1.5 IQR 到 Q3 + 1.5 IQR 范围内最远的观测值。散点沿水平方向错开。",
    ),
    "residuals": Case(
        ("Residual plot", "残差图"),
        ("Analytical chemistry", "分析化学"),
        ("Does a straight calibration line miss a pattern?", "线性校准是否遗漏了系统性变化？"),
        ("Forty residuals form an arch, mostly negative at both ends and positive in the middle of the fitted range.",
         "40 个残差点形成拱形，拟合范围两端多为负值，中间多为正值。"),
        ("Look for curvature or changes in spread after a straight-line calibration.",
         "对直线校准后的残差检查弯曲趋势以及离散程度是否随响应值变化。"),
        ("To check drift over time, plot residuals against acquisition order as well.",
         "若要诊断时间漂移，还应画出残差随采集顺序的变化。"),
        ("With an intercept, mean residual is zero by construction. A curved pattern may still signal model bias.",
         "含截距的最小二乘拟合使残差均值为零。弯曲的残差形态仍可能提示模型偏差。"),
        ("Provide at least three observations. `standard_mg_L` is a nonnegative reference concentration in mg/L with at least two distinct values. `response_mV` is the observed signal in mV.",
         "至少填写 3 条观测。标准浓度 `standard_mg_L` 非负，单位为 mg/L，至少有 2 个不同值。`response_mV` 为实测信号，单位为 mV。"),
        ("Enter the raw concentration and signal for each reading. The script fits the line again on the supplied rows.",
         "逐次填写原始浓度和信号。脚本根据输入的各行数据重新拟合直线。"),
        "横轴为拟合响应，纵轴为实测响应减拟合响应，单位均为毫伏。",
        "以标准浓度为自变量、实测响应为因变量，拟合一条含截距的普通最小二乘直线。每个观测值减去对应预测值得到残差。若全部残差的绝对值均不超过最大绝对响应值乘以机器精度的 16 倍，按精确拟合显示为零。",
    ),
    "heatmaps": Case(
        ("Shared-scale heatmaps", "共用色标的热图"),
        ("Aquatic science", "水环境科学"),
        ("Where and when do temperature anomalies differ?", "两地温度距平在哪些月份和深度存在差异？"),
        ("Two heatmaps share a −3 to +3 °C scale. The largest warm anomaly is at the Inlet surface in July.",
         "两站点的热图共用 −3 至 +3 °C 的色标，最大正距平出现在 Inlet 站 7 月的表层。"),
        ("Compare departures from a reference at matching depths and months. Depth increases downward. Every row has equal height even if depth intervals vary.",
         "在对应的深度和月份比较各站点偏离参考温度的方向和幅度。深度向下增加，即使深度间隔不同，各行仍等高。"),
        ("If observations are missing, use a display that marks missing cells explicitly.",
         "若观测不完整，应采用能明确标出缺测单元格的图。"),
        ("Zero means the reference temperature was met. It tells you nothing about the absolute temperature.",
         "零表示与参考温度相同，仅凭距平无法判断实际水温。"),
        ("Use two `site` names and the same 2–10 nonnegative `depth_m` values in meters. For every site and depth, include each `month` from 1 to 12 once. `anomaly_C` must be between −3 and +3 °C inclusive.",
         "两个站点 `site` 共用 2 至 10 个非负深度 `depth_m`，单位为米。每个站点的每个深度须包含 1 至 12 月 `month`，每月一行。`anomaly_C` 范围为 −3 至 +3 °C，含端点。"),
        ("Subtract the reference temperature before import and document the baseline period. For larger anomalies, revise both the scale and its validation in the script.",
         "导入前用实测温度减参考温度，并注明基准期。如有超出范围的距平，请同步修改脚本里的色标和输入校验。"),
        "按站点、月份和深度展示带正负号的温度距平，单位为摄氏度。",
        "每个站点将输入距平排成深度与月份的网格。两图共用以零为中心、范围为 −3 至 +3 °C 的发散色标。",
    ),
    "kalman": Case(
        ("Position error traces", "定位误差时序图"),
        ("Navigation", "导航定位"),
        ("How do two filters respond when GNSS quality drops?", "卫星定位质量下降时，两种滤波器如何响应？"),
        ("GNSS noise rises from 40 to 79 seconds in the upper panel. Below, the adaptive filter generally has smaller errors during this period.",
         "上图显示第 40 至 79 秒卫星定位噪声增加。下图显示在此期间自适应滤波的位置误差整体较小。"),
        ("Compare fixed and varying measurement variances on the same one-dimensional position trace.",
         "在同一条一维位置轨迹上比较采用固定或可变测量方差的滤波器。"),
        ("To evaluate field performance, use independent reference positions and check receiver uncertainty calibration.",
         "评估实地表现需使用独立参考位置，并检验接收机报告的不确定度是否校准。"),
        ("The simulated receiver reports the exact noise SD. Performance here cannot establish reliability when reported uncertainties are biased.",
         "模拟接收机报告的标准差与设定噪声完全一致。此例无法验证报告值有偏时滤波器的可靠性。"),
        ("Use consecutive integer `time_s` values starting at 0, with at least two rows. Enter reference `truth_m`, GNSS observation `gnss_m`, positive reported SD `reported_sd_m` and both estimates `fixed_m` and `adaptive_m` in meters.",
         "`time_s` 从 0 秒开始连续递增，步长为 1 秒，至少 2 行。参考位置 `truth_m`、卫星观测 `gnss_m`、正的报告标准差 `reported_sd_m` 和两种位置估计 `fixed_m`、`adaptive_m` 均以米为单位。"),
        ("Compute both trajectories before import. The plot reads supplied estimates. The simulation uses fixed R = 1.2² m², degraded GNSS SD = 8 m and acceleration SD = 0.12 m/s².",
         "导入前请计算好两条估计轨迹。绘图时直接读取输入的估计值。模拟中固定 R = 1.2² m²，退化期卫星定位标准差为 8 m，加速度标准差为 0.12 m/s²。"),
        "展示卫星定位和两种匀速模型卡尔曼滤波器的有符号位置误差，单位为米。阴影范围为零线上下各一个接收机报告的标准差。",
        "用观测位置和输入的两组估计位置分别减去参考位置。模拟中，一个滤波器固定测量方差 R，另一个令 R 等于接收机每秒报告的位置标准差的平方。模拟真值仅用于评价。",
    ),
    "flow": Case(
        ("Count flowchart", "计数流程图"),
        ("Laboratory methods", "实验室方法"),
        ("How many specimens reached the final analysis?", "最终有多少份标本进入分析？"),
        ("Of 240 specimens, 15 fail QC and 11 fail the assay, leaving 214 for analysis.",
         "收集 240 份标本，质控剔除 15 份，检测失败 11 份，最终分析 214 份。"),
        ("Account for every specimen across two successive decisions with mutually exclusive outcomes.",
         "用两次连续筛选追踪每份标本的去向，每次筛选的各类结果互斥。"),
        ("If specimens split into aliquots or return for repeat testing, draw a diagram that distinguishes those units.",
         "若标本分装或需要复检，应另绘能区分原标本、分装份数和复检次数的流程图。"),
        ("The numbers count specimens. Box size and arrow width carry no information about volume or probability.",
         "数量以标本为单位。框的大小和箭头宽度均不代表数量或概率。"),
        ("Use one row for each of the five `stage` labels below and a nonnegative integer `count` in specimens.",
         "以下 5 个 `stage` 标签各占一行，`count` 为非负整数，单位为份。"),
        ("Keep the labels unchanged. Check `Collected = Assayed + QC exclusions` and `Assayed = Analyzed + Assay failures`.",
         "保留英文标签。核对 `Collected = Assayed + QC exclusions`（收集量等于检测量加质控剔除量）及 `Assayed = Analyzed + Assay failures`（检测量等于分析量加检测失败量）。"),
        "各处理阶段的标本数。",
        "核对每次筛选前的总数是否等于保留数与排除数之和，再通过带标签的方框和箭头显示去向。",
    ),
    "panels": Case(
        ("Aligned response panels", "对齐的响应图组"),
        ("Plant physiology", "植物生理学"),
        ("How do chlorophyll and biomass vary with light?", "叶绿素与生物量如何随光照变化？"),
        ("Across five light levels, mean chlorophyll declines while mean biomass rises. Each level has six plants.",
         "5 个光照水平各有 6 株植物。随着光照增强，平均叶绿素含量下降，平均生物量上升。"),
        ("Compare two responses measured in different units along a shared experimental gradient.",
         "沿相同的实验梯度比较两个单位不同的响应变量。"),
        ("To study the relationship between the two measurements within plants, plot them directly against each other.",
         "若关注同一植株两项指标之间的关系，应直接以两项指标为横纵轴作散点图。"),
        ("The vertical axes have different units. Similar slopes on the page do not imply equal effect sizes. Read light levels at the diamonds because the circles shift sideways to reduce overlap.",
         "两个纵轴的单位不同。图上斜率接近不能说明效应量相同。圆点为了减少重叠而横向错开，实际光照水平以菱形对应的横坐标为准。"),
        ("Provide at least two nonnegative `light_umol_m2_s` levels (µmol m⁻² s⁻¹) with at least two unique `plant` IDs per level. Enter positive `chlorophyll_mg_g` (mg/g) and `biomass_g` (g).",
         "`light_umol_m2_s` 至少有 2 个非负光照水平，单位为 µmol m⁻² s⁻¹。每级至少有 2 个不同的植株编号 `plant`。叶绿素 `chlorophyll_mg_g`（mg/g）和生物量 `biomass_g`（g）均须为正。"),
        ("Keep both measurements for one plant on the same row. Enter individual values so the script can recompute means.",
         "将同一株植物的两个测量值放在同一行。填写各植株的原始观测值，由脚本重新计算均值。"),
        "各光照水平下单株的叶绿素与生物量测量值以及相应的算术均值。",
        "按光照水平分组，分别计算两项指标的均值。两个子图使用相同的光照横轴，空心圆代表单株测量值，连线上的菱形代表均值。",
    ),
    "trajectory": Case(
        ("Time-colored trajectory", "时间着色轨迹图"),
        ("Oceanography", "海洋学"),
        ("Where did the drifter loop back?", "漂流浮标在哪里绕回原路？"),
        ("Over 120 minutes the drifter traces two loops while drifting east. A circle marks the start and a square marks the end.",
         "120 分钟内，浮标向东漂移，途中绕出两个环。圆点表示起点，方形表示终点。"),
        ("Trace one moving object in a local plane with the same length scale on both axes.",
         "在局部平面上追踪单个物体，横纵轴采用相同的长度比例。"),
        ("For longitude and latitude, project the coordinates to a suitable local metric grid first.",
         "经纬度数据请先投影到适用的局部米制坐标系。"),
        ("Straight segments connect fixes even across long gaps. A crossing can represent visits at very different times. Inspect timestamps before inferring speed.",
         "相邻定位点以直线相连，即使间隔很长也会连线。交叉点可能来自相隔很久的两次经过。推算速度前请检查时间戳。"),
        ("Use unique nonnegative elapsed minutes `time_min` and signed meter offsets `east_m` and `north_m`. Include at least two distinct positions.",
         "经过时间 `time_min` 以分钟计，非负且唯一。向东和向北的位移 `east_m`、`north_m` 均以米计，允许负值。至少提供两个不同的位置。"),
        ("Use one origin for all fixes. Split the track at outages before plotting if the gaps matter.",
         "所有定位点使用相同原点。若中断时段会影响判断，请先拆分轨迹再绘图。"),
        "以相同空间比例显示向东和向北的位移，单位为米。",
        "按经过时间排序，以直线连接相邻位置，颜色对应两次定位的中间时刻。起点用圆点标记，终点用方形标记。",
    ),
    "correlation": Case(
        ("Correlation matrix", "相关矩阵图"),
        ("Meteorology", "气象学"),
        ("Which weather variables move together?", "哪些气象变量同步变化？"),
        ("Across 80 days, temperature correlates positively with sunshine at 0.87 and negatively with humidity at −0.91.",
         "80 天中，气温与日照呈正相关，相关系数为 0.87。气温与湿度呈负相关，相关系数为 −0.91。"),
        ("Scan pairwise linear associations among continuous variables recorded on the same days.",
         "查看同一批日期中各连续变量之间的线性相关程度。"),
        ("For curved associations or influential outliers, inspect scatter plots as well.",
         "若怀疑存在曲线关系或影响较大的异常点，请同时查看散点图。"),
        ("The diagonal is self-correlation. Seasonality can produce strong correlations even without a direct causal link.",
         "对角线是变量与自身的相关系数。即使没有直接因果关系，季节性也可能带来很强的相关性。"),
        ("Use one row per `day` and `variable` with a numeric `value`. Give 3–6 variables on the same set of at least three days. Each variable must vary.",
         "每个日期 `day` 和变量 `variable` 的组合对应一条数值 `value`。填写 3 至 6 个变量，覆盖相同的至少 3 天，每个变量须有变化。"),
        ("Keep units consistent within variables. The example uses sunshine hours, temperature in °C, relative humidity in percent, wind speed in m/s and pressure in hPa.",
         "同一变量使用一致的单位。示例记录日照时数、气温（°C）、相对湿度（%）、风速（m/s）及气压（hPa）。"),
        "逐日气象观测值的 Pearson 相关系数。",
        "按日期对齐变量。将两个中心化向量的内积除以它们的长度之积。只画下三角，圆面积与系数绝对值成正比，数字保留两位小数。",
    ),
    "convergence": Case(
        ("Log–log error plot", "双对数误差图"),
        ("Numerical analysis", "数值分析"),
        ("How quickly does error fall as the step shrinks?", "步长缩小时，误差下降得多快？"),
        ("Across eight time steps, Euler has a fitted log–log slope of 1.02 and midpoint has a slope of 2.04.",
         "在 8 种时间步长下，欧拉法的双对数拟合斜率为 1.02，中点法为 2.04。"),
        ("Estimate an empirical convergence order over a specified grid of step sizes.",
         "在给定的步长范围内估计经验收敛阶。"),
        ("For zero errors or signed residuals, choose a scale that includes zero.",
         "误差含零或需要保留正负号时，请选择能显示零点的坐标轴。"),
        ("Roundoff and coarse steps can distort the fitted slope. The lines join measurements. A fitted slope alone cannot prove the theoretical order.",
         "舍入误差和过大的步长都会影响拟合斜率。图中折线连接各次测量值，仅凭斜率无法证明理论收敛阶。"),
        ("Use two `method` names, each with one positive `abs_error` for each of the same three or more positive time steps `step_s` in seconds.",
         "填写 2 个方法名 `method`，两者使用相同的至少 3 个正步长 `step_s`（秒）。每个方法在每个步长下填写一个正的绝对误差 `abs_error`。"),
        ("Keep the final time and reference solution fixed. The example solves y′ = −ky with y(0) = 1 and a shared seeded rate k.",
         "保持终止时间和参考解一致。示例求解 y′ = −ky，初值 y(0) = 1，两个方法共用由随机种子确定的衰减率 k。"),
        "各方法在相同终止时刻的绝对误差及双对数坐标下的经验斜率。",
        "按步长绘制误差。对全部步长的对数和误差的对数进行带截距的普通最小二乘拟合。示例对指数衰减方程积分一秒，再与精确解比较。",
    ),
    "density": Case(
        ("Density plot with rugs", "带观测刻线的密度图"),
        ("Manufacturing", "制造工程"),
        ("Which tool shows two clusters of deviations?", "哪把刀具的加工偏差出现两个峰？"),
        ("Each tool has 90 parts. Tool A shows one peak below target. Tool B shows two peaks above target.",
         "每把刀具各加工 90 个零件。刀具 A 的峰在目标值以下，刀具 B 在目标值以上出现两个峰。"),
        ("Compare the shape of continuous signed measurements. Each tick below the axis marks a part.",
         "比较有正负之分的连续测量值的分布形态。横轴下方每条刻线表示一个零件。"),
        ("For bounded measurements near a hard limit, use an empirical distribution or a boundary-aware estimator.",
         "数据靠近物理边界时，请用经验分布或经过边界校正的估计方法。"),
        ("Changing bandwidth can merge or split peaks. Each curve integrates to one over the real line. Read probabilities from areas, even when a peak exceeds one.",
         "带宽变化可能使峰合并或分裂。每条曲线在整个实轴上的积分为 1。即使峰高超过 1，概率也应通过面积读取。"),
        ("Use two `tool` names. Each needs five or more unique `part` IDs and varying signed deviations `deviation_um` in micrometers.",
         "使用 2 个刀具名 `tool`。每把刀具至少填写 5 个唯一的零件编号 `part` 及对应的有符号偏差 `deviation_um`（微米），各组内的偏差须有变化。"),
        ("Subtract target size from measured size. Plot separately if the shared range exceeds 1,024 times the smaller bandwidth.",
         "用实测尺寸减去目标尺寸。若绘图总跨度超过较小带宽的 1,024 倍，请拆分绘制。"),
        "各刀具的尺寸偏差采用高斯核密度估计，并附观测刻线。",
        "对以每个观测值为中心、面积为 1 的高斯核取平均。每组采用 Scott 带宽，即样本标准差乘以样本量的 −1/5 次幂。每组极值向外延伸 4 个带宽后取两个范围的并集。",
    ),
    "agreement": Case(
        ("Bland–Altman plot", "Bland–Altman 一致性图"),
        ("Metrology", "计量学"),
        ("How far apart are paired pressure readings?", "两只压力表的配对读数相差多少？"),
        ("Across 64 pairs, gauge B reads 1.29 kPa higher on average. The limits of agreement are about −0.84 and +3.41 kPa.",
         "64 对读数中，压力表 B 平均高出 1.29 kPa。一致性界限约为 −0.84 至 +3.41 kPa。"),
        ("Assess two methods in the same units when independent paired differences are approximately normal with stable spread and bias.",
         "两种方法采用相同单位，且各对差值相互独立、近似正态、离散程度和偏倚稳定时，可评估一致性。"),
        ("Repeated pairs per unit need a method that accounts for within-unit dependence.",
         "同一对象有多对测量值时，应采用能处理对象内相关性的方法。"),
        ("The limits describe individual differences. They give no confidence interval for the bias. Decide acceptable tolerances before judging interchangeability.",
         "一致性界限描述单次配对差值的范围，不能用作偏倚的置信区间。判断能否互换前应先确定可接受的误差范围。"),
        ("Use at least three unique `pair` IDs and paired readings `gauge_a_kPa`, `gauge_b_kPa` in kPa. Differences must vary.",
         "至少填写 3 个不同的配对编号 `pair` 及同一条件下的读数 `gauge_a_kPa`、`gauge_b_kPa`（kPa）。各对差值须有变化。"),
        ("Match readings at the same pressure. Keep the instrument order fixed. Small samples yield uncertain limits.",
         "匹配相同压力下的读数，保持仪器顺序一致。小样本估计的一致性界限有较大不确定性。"),
        "Bland–Altman 图展示平均差值及近似 95% 一致性界限，单位为 kPa。",
        "横轴为 A 和 B 的平均值，纵轴为 B 减 A。差值均值加减差值样本标准差的 1.96 倍得到上下界限。偏差绝对值达到差值样本标准差的 8 倍时，放大差值所在范围。",
    ),
    "survey": Case(
        ("Diverging Likert bars", "发散式李克特条形图"),
        ("Transport surveys", "交通调查"),
        ("Which service features draw the most agreement?", "哪些服务项目最受乘客认可？"),
        ("Of 300 responses per item, 229 agree or strongly agree about stop access. Seat availability has only 74 favorable responses.",
         "每项收到 300 份回答。229 人认可或非常认可站点可达性，座位供应仅获 74 份正面评价。"),
        ("Compare the full response mix for several positively worded statements on one five-point scale.",
         "在同一五级量表上，比较多个正向陈述的完整回答分布。"),
        ("Weighted survey estimates require appropriate weights and design-based uncertainty calculations.",
         "复杂抽样调查的推断需要适当加权，并按调查设计计算不确定性。"),
        ("The dashed line bisects neutral responses. The distance from zero to the right edge includes half of neutral. Add the two green segment widths to get agreement.",
         "虚线平分中立选项。从零线到右端包含一半中立回答，应将最右侧两段的宽度相加得到认可比例。"),
        ("Use 1–8 unique `item` names and nonnegative integer counts for `strongly_disagree`, `disagree`, `neutral`, `agree` and `strongly_agree`. Each row must have at least one response.",
         "填写 1 至 8 个不同的题项名 `item`。五档人数 `strongly_disagree`、`disagree`、`neutral`、`agree`、`strongly_agree` 均为非负整数。每题至少有一份回答。"),
        ("Align direction across items and report missing responses separately. Use one response per passenger per item.",
         "统一题项的计分方向，单独报告缺失回答。每位乘客每题只计一次。"),
        "每个交通服务题项的五档回答比例，括号内为总回答数。",
        "五档人数分别除以该行总数。中立段的中点与零线对齐，不认可置于左侧，认可置于右侧。每条横条总宽度为 100 个百分点。",
    ),
    "lorenz": Case(
        ("Lorenz curves", "洛伦兹曲线"),
        ("Economics", "经济学"),
        ("Which district has more concentrated income?", "哪个地区的收入更集中？"),
        ("The East curve bows farther below equality. Its Gini coefficient is 0.528, compared with 0.192 for West.",
         "东区曲线向下偏离均等线的幅度更大。东区基尼系数为 0.528，西区为 0.192。"),
        ("Compare relative income concentration among equally weighted households.",
         "比较各户等权时的相对收入集中程度。"),
        ("For unequal survey weights or negative incomes, use an estimator that handles those features explicitly.",
         "调查权重不等或存在负收入时，应选用明确处理这些情况的估计方法。"),
        ("A larger Gini indicates greater inequality but says nothing about mean income. If curves cross, compare specific shares as well.",
         "基尼系数较大表示收入更不均，不能据此判断平均收入水平。若曲线交叉，还需比较具体分位的收入份额。"),
        ("Use two `district` names and at least two unique `household` IDs per district. Enter nonnegative `income` with a positive total per district.",
         "使用 2 个地区名 `district`，每区至少填写 2 个不同的家庭编号 `household`。收入 `income` 须非负，且各区收入总和须为正。"),
        ("Use the same income definition and accounting period. Keep zero-income households in the denominator.",
         "统一收入定义和核算周期。收入为零的家庭也要计入家庭总数。"),
        "各地区的经验洛伦兹曲线和未经小样本校正的基尼系数。",
        "在各区内按收入递增排序，从原点开始绘制家庭累计占比与收入累计占比的关系。用梯形法计算曲线下面积，1 减去面积的两倍即基尼系数。",
    ),
    "spectrum": Case(
        ("Waveform and spectrum", "波形与频谱图"),
        ("Vibration analysis", "振动分析"),
        ("Which frequencies dominate the vibration?", "哪些频率主导了振动？"),
        ("A one-second record sampled at 256 Hz has a dominant peak at 12 Hz and a smaller peak at 36 Hz.",
         "这段 1 秒的振动记录采样率为 256 Hz。主峰在 12 Hz，较小的峰在 36 Hz。"),
        ("Identify periodic components in a uniformly sampled, approximately stationary signal.",
         "从等间隔采样且近似平稳的信号中识别周期成分。"),
        ("For frequency changes over time, consider a spectrogram. Verify anti-alias filtering at acquisition.",
         "若频率随时间变化，可考虑时频图。请确认采样时采用了适当的抗混叠滤波。"),
        ("The plotted heights are peak amplitudes. Off-bin tones spread across frequencies with the rectangular window. A bin maximum can underestimate the true amplitude.",
         "纵轴为峰值幅度。矩形窗下，频率不落在离散频点上的分量会产生频谱泄漏，最高频点可能低估真实幅度。"),
        ("Use at least eight distinct nonnegative times `time_s` in seconds and signed accelerations `acceleration_m_s2` in m/s².",
         "提供至少 8 个不同的非负时间 `time_s`（秒）及有符号加速度 `acceleration_m_s2`（m/s²）。"),
        ("Keep intervals within one part per million of the mean interval. Use one uninterrupted record and retain full timestamp precision.",
         "各采样间隔相对平均间隔的偏差不超过百万分之一。使用一段连续记录，并保留时间戳精度。"),
        "原始加速度与单边峰值幅度谱，单位均为 m/s²。",
        "按时间排序。频谱计算时减去样本均值，取实输入快速傅里叶变换的模并除以样本数。除直流项和可能存在的奈奎斯特频点外，其余幅度加倍。使用矩形窗，不补零。",
    ),
    "schedule": Case(
        ("Gantt chart", "甘特图"),
        ("Production planning", "生产计划"),
        ("Which assembly tasks run in parallel?", "哪些装配任务同时进行？"),
        ("Seven tasks span 82 minutes. Frame cutting, board flashing and sensor checks overlap from minute 10 until minute 19.",
         "7 项任务历时 82 分钟。第 10 分钟至第 19 分钟，框架切割、电路板烧录和传感器检查并行。"),
        ("Show planned work across stations that each handle one task at a time.",
         "展示多个工位的任务排期，每个工位一次只能处理一项任务。"),
        ("For critical path analysis, supply explicit dependencies and use a scheduling model.",
         "分析关键路径时需明确任务依赖关系，并采用相应的调度模型。"),
        ("Parallel bars describe timing. They cannot confirm that staffing and shared equipment are sufficient.",
         "并行条形反映时间上的重叠，无法据此确认人员和共享设备是否充足。"),
        ("Provide 2–10 unique `task` names across up to three `station` names. Enter nonnegative `start_min` and strictly later `end_min` in elapsed minutes.",
         "填写 2 至 10 个唯一的任务名称 `task`，工位名 `station` 最多 3 个。开始时间 `start_min` 非负，结束时间 `end_min` 必须更晚，单位均为经过的分钟数。"),
        ("Use one clock origin. A station may start a new task exactly when the previous task ends.",
         "使用统一计时起点。同一工位可在前一项任务结束的时刻开始下一项任务。"),
        "各装配任务计划开始和结束的时间，单位为分钟。",
        "按开始时间排序，检查同一工位的任务是否互相冲突。每条横条从开始延伸到结束，颜色和图案区分工位。",
    ),
}

GROUPS = [
    ("groups", ("Compare groups", "比较组间差异"), ("intervals", "paired", "box", "density")),
    ("time", ("Follow change over time", "追踪时间变化"), ("band", "outage", "trajectory", "kalman")),
    ("performance", ("Assess performance", "评估性能"), ("tradeoff", "ecdf", "convergence", "residuals")),
    ("measurements", ("Examine measurements", "分析测量结果"), ("agreement", "correlation", "spectrum", "heatmaps")),
    ("design", ("Explain an experiment", "解读实验流程"), ("flow", "panels", "schedule")),
    ("society", ("Study populations", "研究社会分布"), ("survey", "lorenz")),
]

SUFFIX = (".md", ".zh-CN.md")


def gallery(lang):
    suffix = SUFFIX[lang]
    title = ("SciFig Workflow · Figure gallery", "SciFig 科研绘图工作流 · 图廊")[lang]
    home = ("Home", "首页")[lang]
    tutorial = ("Tutorial", "教程")[lang]
    compare = ("Compare styles", "样式对照")[lang]
    switch = ("简体中文", "English")[lang]
    intro = (
        "Choose a question or preview to open a worked example with code, data and downloadable figures. "
        f"All {len(CASES)} examples use synthetic data generated with seed 42.",
        f"点击问题或缩略图可打开案例，查看代码、数据和可下载的图片。{len(CASES)} 个案例均使用随机种子 42 生成的合成数据。",
    )[lang]
    fields = ("Browse by field", "按领域查找")[lang]
    sections = " · ".join([f"[{name[lang]}](#{key})" for key, name, _ in GROUPS] + [f"[{fields}](#fields)"])
    lines = [
        f"# {title}", "",
        f"[{home}](../README{suffix}) · [{tutorial}](tutorial{suffix}) · "
        f"[{compare}](comparison{suffix}) · [{switch}](gallery{SUFFIX[1-lang]})", "",
        intro, "", sections, "",
    ]
    for key, name, members in GROUPS:
        lines.extend([f'<a id="{key}"></a>', "", f"## {name[lang]}", ""])
        headings, images, questions = [], [], []
        for case_id in members:
            case = CASES[case_id]
            link = f"cases/{case_id}{suffix}"
            headings.append(f"[{case.chart[lang]}]({link})")
            images.append(f"[![{case.alt[lang]}](../gallery/{case_id}/thumb.png)]({link})")
            questions.append(f"[{case.question[lang]}]({link})<br>{case.field[lang]} · `{case_id}`")
        # Keep previews readable in narrow GitHub views.
        for start in range(0, len(members), 2):
            for row in (headings, [":---"] * len(members), images, questions):
                lines.append("| " + " | ".join(row[start:start + 2]) + " |")
            lines.append("")
    lines.extend(['<a id="fields"></a>', "", f"## {fields}", ""])
    lines.append(" · ".join(
        f"[{case.field[lang]}](cases/{key}{suffix})"
        for key, case in sorted(CASES.items(), key=lambda item: item[1].field[lang])
    ))
    return "\n".join(lines) + "\n"


def page(case_id, lang):
    case = CASES[case_id]
    info = CASE_INFO[case_id]
    suffix = SUFFIX[lang]
    path = f"../../gallery/{case_id}"
    gallery_link = ("Gallery", "图廊")[lang]
    install_link = ("Installation", "安装")[lang]
    switch = ("简体中文", "English")[lang]
    script_link = ("Source", "绘图脚本")[lang]
    manifest = ("Manifest", "生成清单")[lang]
    outlined = ("Outlined SVG", "转曲 SVG")[lang]
    compare = ("Compare styles", "样式对照")[lang]
    related = f" · [{compare}](../comparison{suffix}#{case_id})" if case_id in COMPARISONS else ""
    if case_id == "heatmaps":
        label = ("Grayscale proof", "灰度打印版")[lang]
        related += f" · [{label}](../accessibility{suffix})"
    intro = f"""# {case.question[lang]}

[{gallery_link}](../gallery{suffix}){related} · [{install_link}](../install{suffix}) · [{switch}]({case_id}{SUFFIX[1-lang]})

**{case.chart[lang]}** · {case.field[lang]} · `{case_id}`

[![{case.alt[lang]}]({path}/figure.png)]({path}/figure.png)

[PNG]({path}/figure.png) · [SVG]({path}/figure.svg) · [{outlined}]({path}/outlined.svg) · [PDF]({path}/figure.pdf) · [CSV]({path}/data.csv) · [{manifest}]({path}/manifest.json) · [{script_link}](../../src/scifig_workflow/cases.py)
"""
    if lang == 0:
        body = f"""
**Read the example.** {case.alt[lang]}

## When to use this chart

{case.use[lang]} {case.avoid[lang]}

**Watch for misinterpretation.** {case.trap[lang]}

## What the figure shows

{info["statistic"]} {info["processing"]}

## Reproduce the example

The example uses synthetic data generated with seed `42`. After installation, run this command to write the figure, data and manifest to `figures/{case_id}/`.

```sh
scifig-workflow gallery --case {case_id} --out figures
```

## Use your data

Save [data.csv]({path}/data.csv) as `MY.csv` in your working directory using UTF-8. Keep the header, fill every cell and enter finite numbers without unit symbols. Keep your input file for reproducibility because the command does not copy it to the output directory.

{case.inputs[lang]}

{case.edit[lang]}
"""
    else:
        body = f"""
**示例读图**　{case.alt[lang]}

## 何时选用

{case.use[lang]}{case.avoid[lang]}

**避免误读**　{case.trap[lang]}

## 统计量与处理过程

{case.statistic_zh}{case.processing_zh}

## 复现示例

示例使用随机种子 `42` 生成的合成数据。安装后运行以下命令，图片、数据和生成清单会写入 `figures/{case_id}/`。

```sh
scifig-workflow gallery --case {case_id} --out figures
```

## 换用自己的数据

将 [data.csv]({path}/data.csv) 以 UTF-8 编码另存为工作目录下的 `MY.csv`。保留表头，填满所有单元格，数值须为有限数且不带单位。命令不会把自备数据复制到输出目录，请保留输入文件以便复现。

{case.inputs[lang]}

{case.edit[lang]}
"""
    return intro + body + f"""
```sh
scifig-workflow gallery --case {case_id} --input MY.csv --out figures-custom
```
"""


@dataclass(frozen=True)
class Comparison:
    title: Pair
    baseline_alt: Pair
    figure_alt: Pair
    change: Pair
    limit: Pair


COMPARISONS = {
    "intervals": Comparison(
        ("Read an estimate and both limits", "读出点估计和区间端点"),
        ("Six risk differences shown as points with 95% confidence intervals around a zero line.",
         "六个事件率差和各自的 95% 置信区间，虚线标出零点。"),
        ("Six diamonds with intervals and six aligned labels giving estimates and bounds.",
         "六个菱形点及其区间，右侧六行数字列出估计值和上下限。"),
        ("Both plots show the same six risk differences and 95% Wald intervals. The right plot adds six labels with three numbers each. For pain relief, read +15.2 percentage points with limits of 9.3 and 21.1.",
         "两图展示相同的 6 个事件率差及 95% Wald 置信区间。右图新增 6 行标注，每行 3 个数字。疼痛缓解率差为 +15.2 个百分点，区间下限和上限分别为 9.3 与 21.1 个百分点。"),
        ("The labels take up horizontal space. Check the longest outcome and both limits at the intended print width.",
         "数字列会挤占横向空间。按最终印刷宽度检查最长的结局名称与区间两端的数字。"),
    ),
    "paired": Comparison(
        ("Find participants who slowed down", "找出反应变慢的参与者"),
        ("Twelve paired reaction times with one line color and one marker shape.",
         "12 对反应时间使用同一种线条颜色和标记。"),
        ("Ten descending teal lines have circles and two ascending orange lines have triangles.",
         "10 条青绿色下降线使用圆点，2 条橙色上升线使用三角形。"),
        ("Both plots connect the same 12 pairs in milliseconds. The right plot uses two marker shapes and two colors for these data. Triangles identify the two increases and circles mark the ten decreases.",
         "两图连接同样的 12 对反应时间，单位为毫秒。这组数据在右图中用 2 种形状和 2 种颜色表示变化方向。三角形标出 2 人用时增加，圆点标出 10 人用时减少。"),
        ("Some lines cross. If readers need to trace individual participants, label selected pairs or supply the ID table.",
         "部分线条交叉。若读者需要追踪具体参与者，请标出相关编号或提供编号对照表。"),
    ),
    "band": Comparison(
        ("Check how much individual trials diverge", "检查各次试验的差异"),
        ("One mean learning curve with a shaded sample standard deviation band.",
         "一条平均学习曲线及表示样本标准差的阴影带。"),
        ("Eight thin trial curves accompany the same mean and sample standard deviation band.",
         "相同的均值曲线和样本标准差带上叠加了 8 条试验细线。"),
        ("Both plots summarize 408 records from eight trials at 51 epochs with a mean and ±1 sample SD. The right plot adds eight thin traces, bringing the number of curves from one to nine.",
         "两图均基于 8 次试验、51 个轮次的 408 条记录，展示均值及其上下各 1 个样本标准差。右图叠加 8 条试验细线，曲线总数从 1 条增至 9 条。"),
        ("The thin lines overlap as runs converge. To compare individual runs late in training, add a separate view of the final epochs.",
         "收敛后细线会相互重叠。若需比较训练后期的单次表现，可另画最后几个轮次的局部图。"),
    ),
    "heatmaps": Comparison(
        ("Locate a month and depth across sites", "按月份和深度对照两个站点"),
        ("Two grids of temperature anomalies without visible borders between cells share one color scale.",
         "两站点的温度距平网格共用一个色标，相邻单元格之间没有分隔线。"),
        ("The same 144 temperature anomalies separated by white cell borders in two unframed panels.",
         "两个去除外框的面板中，白线分隔同样的 144 个温度距平单元格。"),
        ("Both plots use a shared −3 to +3 °C scale for two sites, six depths and 12 months. The right plot gives all 144 cells white borders of 0.55 pt, removes both panel frames and changes the diverging palette.",
         "两图均覆盖 2 个站点、6 个深度和 12 个月，共用 −3 至 +3 °C 的色标。右图给 144 个单元格加上 0.55 磅的白色分隔线，去掉两个面板的外框，并调整发散配色。"),
        ("Near-zero cells can blend with white borders. Check the CSV before reporting small differences or reading a pale cell as missing.",
         "接近零的浅色单元格可能与白线混在一起。报告微小差异或判断缺测前，请核对 CSV。"),
    ),
}


def comparison(lang):
    suffix = SUFFIX[lang]
    title = ("Four comparisons using the same data", "四组同数据绘图对照")[lang]
    home = ("Home", "首页")[lang]
    gallery_link = ("Gallery", "图廊")[lang]
    install_link = ("Installation", "安装")[lang]
    switch = ("简体中文", "English")[lang]
    intro = (
        "Each pair uses the same synthetic records (seed `42`), statistical definitions, units and axis ranges. "
        "The script generates a simple Matplotlib baseline alongside the styled figure in the same run. "
        "No historical figures are used. Select either image for a larger view.",
        "每组使用相同的合成记录（随机种子 `42`）、统计口径、单位和坐标范围。"
        "脚本在同一次运行中生成 Matplotlib 基准图和样式调整图。所有图片均为本次生成，未使用历史图片。点击图片可放大查看。",
    )[lang]
    reproduce = (
        "After installation, run the command under each pair. In `figures/<case>/`, compare `baseline.png` with `figure.png`. "
        "The counts below describe these examples only.",
        "安装后运行各组下方的命令，在 `figures/<case>/` 中对照 `baseline.png` 和 `figure.png`。以下数量均来自对应示例。",
    )[lang]
    lines = [
        f"# {title}", "",
        f"[{home}](../README{suffix}) · [{gallery_link}](gallery{suffix}) · "
        f"[{install_link}](install{suffix}) · [{switch}](comparison{SUFFIX[1-lang]})", "",
        intro, "", reproduce, "",
    ]
    baseline = ("Matplotlib baseline", "Matplotlib 基准图")[lang]
    caution = ("Check at final size", "成图检查")[lang]
    inputs = ("Input CSV", "输入数据 CSV")[lang]
    script = ("Drawing code", "绘图代码")[lang]
    for key, example in COMPARISONS.items():
        path = f"../gallery/{key}"
        left = f"{path}/baseline.png"
        right = f"{path}/figure.png"
        lines.extend([
            f'<a id="{key}"></a>', "", f"## {example.title[lang]}", "",
            f"| {baseline} | SciFig Workflow |",
            "| :---: | :---: |",
            f"| [![{example.baseline_alt[lang]}]({left})]({left}) "
            f"| [![{example.figure_alt[lang]}]({right})]({right}) |", "",
            example.change[lang], "",
            f"**{caution}**  {example.limit[lang]}", "",
            f"[{CASES[key].chart[lang]}](cases/{key}{suffix}) · [{inputs}]({path}/data.csv) · "
            f"[{script} · `_{key}`](../src/scifig_workflow/cases.py)", "",
            "```sh", f"scifig-workflow gallery --case {key} --out figures", "```", "",
        ])
    return "\n".join(lines)


def build():
    members = [key for _, _, group in GROUPS for key in group]
    if sorted(members) != sorted(CASES) or CASES.keys() != CASE_INFO.keys():
        raise ValueError("Gallery groups, case pages and manifest descriptions must agree.")
    for lang, suffix in enumerate(SUFFIX):
        yield DOCS / f"gallery{suffix}", gallery(lang)
        yield DOCS / f"comparison{suffix}", comparison(lang)
        for key in CASES:
            yield DOCS / "cases" / f"{key}{suffix}", page(key, lang)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail if generated files differ")
    args = parser.parse_args()
    stale = []
    for path, body in build():
        if args.check:
            if not path.is_file() or path.read_text(encoding="utf-8") != body:
                stale.append(str(path.relative_to(ROOT)))
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body, encoding="utf-8", newline="\n")
    if stale:
        raise SystemExit("Outdated catalog files\n" + "\n".join(stale))


if __name__ == "__main__":
    main()
