"""English descriptions shared by the figure manifests and the case pages."""

CASE_INFO = {
    "intervals": {
        "statistic": "Risk difference in percentage points with a two-sided 95% Wald confidence interval for each outcome.",
        "processing": "Subtract the control event proportion from the treated proportion. Add the two independent binomial variance estimates p(1−p)/n and take the square root. The interval extends about 1.96 standard errors each way. Multiply estimates and limits by 100.",
    },
    "paired": {
        "statistic": "Individual reaction times before and after the intervention, in milliseconds.",
        "processing": "Connect the two observations in each participant's row. Each line represents one participant.",
    },
    "tradeoff": {
        "statistic": "Pareto frontier for lower energy per prediction and higher accuracy.",
        "processing": "Keep a model on the frontier unless another uses at most as much energy and achieves at least as much accuracy, with a strict improvement on at least one measure.",
    },
    "band": {
        "statistic": "Mean accuracy across trials and a band of ±1 sample standard deviation at each epoch.",
        "processing": "Group observations by epoch. Give each trial equal weight and divide the sum of squared deviations by n−1 when computing the variance.",
    },
    "outage": {
        "statistic": "Observed river temperature in degrees Celsius at each available hour.",
        "processing": "Connect consecutive hourly observations. Leave a gap across missing hours and do not interpolate temperatures.",
    },
    "ecdf": {
        "statistic": "Right-continuous empirical cumulative distribution of request latency for each service.",
        "processing": "Sort latencies within each service. At each distinct x, divide the number of requests with latency ≤ x by the total for that service. Ties form a single step.",
    },
    "box": {
        "statistic": "Median and interquartile range (IQR) of thickness by process, with every observation shown.",
        "processing": "Draw each box from Q1 to Q3. Extend whiskers to the most extreme observations within Q1 − 1.5 IQR and Q3 + 1.5 IQR. Offset points horizontally for legibility.",
    },
    "residuals": {
        "statistic": "Observed response minus fitted response, plotted against fitted response in millivolts.",
        "processing": "Fit one ordinary least squares line with an intercept to response versus standard concentration. Subtract each prediction from the corresponding observation.",
    },
    "heatmaps": {
        "statistic": "Signed temperature anomalies in degrees Celsius by site, month and depth.",
        "processing": "Arrange the supplied anomalies as one depth-by-month grid per site. Use a common diverging color scale centered at zero, from −3 to +3 °C.",
    },
    "kalman": {
        "statistic": "Signed position errors in meters for GNSS and two constant-velocity Kalman filters. The band spans ±1 reported standard deviation around zero.",
        "processing": "Subtract the reference position from each observation and each supplied estimate. The simulation compares a fixed measurement variance R with a time-varying R equal to the square of the receiver's reported position standard deviation. Only evaluation uses the simulated truth.",
    },
    "flow": {
        "statistic": "Specimen counts at each processing stage.",
        "processing": "Check that the count entering each decision equals the sum of the retained and excluded counts. Place counts in labeled boxes linked by arrows.",
    },
    "panels": {
        "statistic": "Individual chlorophyll and biomass measurements and their arithmetic means at each light level.",
        "processing": "Group plants by light level and calculate each response mean separately. Open circles show individual measurements and connected diamonds show means on two panels with the same light axis.",
    },
}
