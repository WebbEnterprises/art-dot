# Changelog

Dates are UTC. Hosted releases and source-only packages are distinguished from private experiment results.

## 2026-12-25 — R8 + UI2

- Move the Inspect lesson answers control directly above the Just now activity list so it is visible beside the progress rail.
- Restore normal responsive height for the compact lesson progress bars, while preserving the full count and unobstructed progress strip.
- Synthetic layout and keyboard regression passed. No training logic, weight settings, sharing rules, or queue behavior changed.

## 2026-12-25 — R8 + UI1

### Changed
- Move the lesson-answer inspection control out of the compact progress strip and into the sidebar below the answer panel.
- Keep a compact close control below the opened answer list, 44-pixel touch target, and restore keyboard focus to the original control.
- Synchronize these two sanitized frontend changes with the hosted ART Dot research preview.

### Verification
- JavaScript syntax and synthetic UI layout/keyboard regression checks; no change to training, model weights, sharing rules, queue, or other trainers in this UI-only change.
- Local fixture checks are not proofs of active-run outcomes.

## 2026-12-25 — R8 research preview

- Isolated ART Dot trainer/admin and owner-controlled read-only Watch integration; native singleton exam decoding with teaching hooks disabled, separate serial cold verification and gated model publication.
- Compatible-host preview deployed on The Crow. Guest Watch is empty until an owner shares a specific lesson. The stripped public source overlay is not itself a standalone service.
- Separate private compact CPU experiment: initial fresh panel 10/12, repair and retention 78/78, final independent fresh panel 12/12; final native and cold reload 90/90 exact answers with natural stops, 2,490 net BF16 coordinates across eight matrices. This was an exact-answer synthetic two-concept test, not a full-sized curriculum or semantic long-answer benchmark. No speed comparison or general model qualification. Private experiment files, raw outputs and model weights are not distributed.
- Redistribution rights confirmed; source released under Apache-2.0 with Duet attribution.
