---
name: scifig-robotics-control-viz
description: "Visualize robot motion, synchronized telemetry and control responses with explicit frames, timing and tolerances. 展示机器人运动和控制响应，核对坐标系、同步关系与容差。"
---

# Read a tracking response

## Workflow

1. Collect command and sensor clocks, delays, sample rates, event times, units and calibration. Identify the reference frame and direction of each transform. For poses state angle units, rotation convention and quaternion component order.
2. Compare synchronized signals over a common window. Preserve gaps and mark saturation or disturbances. For irregular sampling report elapsed time directly. If resampling is justified, retain the raw trace and document interpolation and filtering.
3. For spatial data, use equal physical scales for like units. Show a projection alongside a 3D path to reveal depth ambiguity. Label the frame origin, direction and any subsampling. For a filmstrip use the same camera pose and link frames to telemetry timestamps.
4. Return the figure, time and frame conventions, tolerance definition and any unresolved alignment uncertainty.

## Example

Save this synthetic post-step trace as `input.csv` in an empty directory. A position target changes from 0 to 1 m at time zero.

```csv
t_s,signal,position_m
0,Target,1
0.5,Target,1
1,Target,1
1.5,Target,1
2,Target,1
0,Measured,0
0.5,Measured,0.8
1,Measured,1.08
1.5,Measured,1.01
2,Measured,1
```

```sh
scifig-workflow plot input.csv --x t_s --y position_m --group signal --xlabel "Time (s)" --ylabel "Position (m)" --out step
scifig-workflow check step/figure.pdf --width-mm 150
```

## Checks and limits

The observed peak is 1.08 m at 1 s, or 8% overshoot relative to this step amplitude. Samples from 1.5 s through 2 s stay within 0.98–1.02 m. Report the short observation horizon. The sampled trace cannot establish continuous-time extrema, long-term stability or safety. Use a step artist for a discontinuous command when showing the pre-step segment.
