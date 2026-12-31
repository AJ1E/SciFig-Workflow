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
        "以标准浓度为自变量、实测响应为因变量，拟合一条含截距的普通最小二乘直线。每个观测值减去对应预测值得到残差。",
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
}

GROUPS = [
    ("groups", ("Compare groups", "比较组间差异"), ("intervals", "paired", "box")),
    ("time", ("Follow change over time", "追踪时间变化"), ("band", "outage", "kalman")),
    ("performance", ("Assess performance", "评估性能"), ("tradeoff", "ecdf", "residuals")),
    ("design", ("Explain an experiment", "解读实验"), ("heatmaps", "panels", "flow")),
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
        "All 12 examples use synthetic data generated with seed 42.",
        "点击问题或缩略图可打开案例，查看代码、数据和可下载的图片。12 个案例均使用随机种子 42 生成的合成数据。",
    )[lang]
    sections = " · ".join(f"[{name[lang]}](#{key})" for key, name, _ in GROUPS)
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
        for row in (headings, [":---"] * len(members), images, questions):
            lines.append("| " + " | ".join(row) + " |")
        lines.append("")
    lines.extend([("## Browse by field", "## 按领域查找")[lang], ""])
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
