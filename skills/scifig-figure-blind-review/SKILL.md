---
name: scifig-figure-blind-review
description: "Conduct a masked A/B figure comparison, swap presentation order and disclose AI involvement and limitations. 匿名比较两版图件，交换展示顺序，披露 AI 参与和评审限制。"
---

# Compare two figure variants in both orders

## Workflow

1. Agree on one reader task and a correct answer before inspection. Confirm the same data, units, scope, caption context and placement size. Document any substantive differences between variants.
2. Have a coordinator prepare equal-sized local copies without revealing filenames, author labels, version history or file metadata. Keep scientific legends and units intact. Randomly assign the two originals to X and Y and keep the identity key away from the reviewer. If identities are already known, label the exercise an open comparison.
3. Present X then Y. In a fresh assessment present Y then X. Use only position labels “first” and “second” and the same prompt. Keep the first response hidden through the second pass. Record each pass before revealing the key. Prefer separate reviewers when feasible. Repeated judgments from one reviewer can share memory.
4. For each pass, ask for the task answer, a visual cue supporting it, any misreading, and a preference of first, second, tie or unable to judge. Compare against the answer key. A wrong reading deserves investigation even if the variant was preferred.
5. Decode only after both responses are recorded. If both passes prefer the first position, flag possible order sensitivity. If the same original wins twice, describe the agreement in this comparison. Preserve ties and disagreements. Return the raw responses, decoded result and limitations.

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
