---
name: scifig-figure-blind-review
description: "Conduct a masked A/B figure comparison, swap presentation order and disclose AI involvement and limitations. 匿名比较两版图件，交换展示顺序，披露 AI 参与和评审限制。"
---

# Compare two figure variants in both orders

## Workflow

1. Agree on one reader task and a correct answer before inspection. Confirm the same data, units, scope, caption context and placement size. Document any substantive differences between variants.
2. Have a coordinator generate 2–3 structurally distinct candidates (`scifig-workflow candidates <data.csv> --x <x> --y <y> --out <dir>`) and prepare an anonymized blind-review packet (`scifig-workflow blind-review prepare <manifest.json> --out <packet_dir>`), which strips PNG metadata, renders equal-physical-width `orig` and `swap` paired sheets, and keeps `coordinator/sealed_key.json` separate from `reviewer/`. Do not compare mere recolorings. If identities are already known, label the exercise an open comparison.
3. Present the `orig` sheet then the `swap` sheet to an independent vision-capable reviewer (never the sole generator). Use only position labels “left/right” or “first/second” and the same comprehension prompt without fabricating reading-time seconds. Keep prior responses hidden across passes. Prefer separate cross-family reviewers when feasible.
4. For each pass, ask for the task answer, a visual cue supporting it, any misreading, and a preference of left, right, tie or unable to judge (`image_inspected: true`). Compare against the answer key. A wrong reading deserves investigation even if the variant was preferred.
5. Decode only after responses are recorded using `scifig-workflow blind-review summarize <sealed_key.json> <resp1.json> [resp2.json]`. If both passes prefer the same side across `orig` and `swap`, flag position bias. Preserve `inconclusive_tie` (`passed: false`) and `pending_visual_review` honestly when no vision model ran. Return the raw responses, decoded result and limitations.

## Example

In a fresh folder the coordinator can create two renderings of the same synthetic pairs.

```sh
scifig-workflow gallery --case paired --seed 42 --out review
scifig-workflow check review/paired/figure.png --width-mm 160
scifig-workflow check review/paired/baseline.png --width-mm 160
```

Give reviewers only the masked images and this task. “How many participants took longer afterward? Identify the cue you used.” The coordinator should count rows with `after_ms > before_ms` in `data.csv` and withhold that count until decoding. A reviewer who read the preparation instructions may recognize the variants.

## Checks and limits

Include an explicit disclosure in every report. For example, “AI assisted with image assessment in both passes. The same model produced both responses. No human review was conducted.” Adapt this to the actual model or reviewer, access to prior responses, masking, image access and any human checks. State when no AI was used. Keep data local unless sharing is authorized. Two passes do not establish population preference or independent replication.
