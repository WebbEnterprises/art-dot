# Changelog

Dates are UTC. Hosted releases and source-only packages are distinguished from private experiment results.

## 2026-12-25 — Native telemetry R8

- Observe the first different token of an installed singleton native guard answer only when the actual prompt and preceding winning tokens match the reference. Record native winner, reference ID/rank, strongest competitor and gap; deterministic lower-ID tie-break. Do not supply reference tokens to generation or change logits. An early actual stop may differ; an unproven reference stop is omitted. Unchanged, misaligned or incomplete packets do not produce a rank event.
- Owner-only Decisions journal separates native observations from teacher-forced candidate screens, working checkpoint coordinate counts and actual grading. Different wording is not necessarily wrong. New raw token evidence and question identity are not exported by the public Watch projection. No cache, joint optimizer, solver, review policy or certification change is included.
- On a bounded, separate pinned CPU checkpoint experiment with no model edits, 90/90 retained strict guards held. Across two baseline and two instrumented ABBA runs plus separate cold verification, 106 answers and 353/353 token decisions including stops matched. Each instrumented pass observed the same 16 controlled differences. Mean native generation times were 148.49 seconds baseline and 147.06 instrumented, within observed run variation; this is not a speed improvement claim.
- A separately generated independent short panel scored 10/12. Four long answers stopped naturally (4/4), but none met all independent lexical requirements (0/4); semantic correctness was not established. No claim of quality improvement, new learning, long-answer qualification or full chapter completion.
- Compatible-host review: 56 synthetic test invocations, Node owner UI fixtures and isolated 240-route ASGI/auth fixture passed. These checks are distinct from the bounded native experiment. No private proof, diagnostic panel, raw responses, model weights or checkpoints are distributed.

## 2026-12-25 — R8 + UI2 + Observatory + Guard fallback R5 + Resume R6 with status reasons

- Allow a stopped, clearly incomplete weekday guard to enter the repair loop after restoring a saved state. Keep its actual failed tokens separate from the proposed complete-list target; a proposal is not a verified answer and cannot pass final guard certification.
- Recheck the installed native answer even when a solver screen is positive, recheck the remaining guard roster after acceptance, and retain the preceding recovery checkpoint outside normal pruning. Incomplete generation or unclear prose remains paused or subject to review.
- Owner dashboard distinguishes restoration and saved-guard checks, displays a specific pause reason, and prefers current reported retention counts over earlier chapter aggregates. Distinct generic pause reasons distinguish missing natural stop, packet mismatch, rejected prior target, unavailable reviewers, exhausted helper budget and unusable decision. The public Watch continues to expose only its previously approved structural projection.
- The compatible-host isolated review recorded 47 distinct synthetic tests (an independent rerun discovered 53 invocations including repeated imported cases, all passing), a Node owner-UI check and a 240-route ASGI/auth fixture. Model, solver and helper calls were mocked. No actual live resume cause, completion, real model repair, native cold qualification, full-curriculum score or speed is established by these tests.

## 2026-12-25 — R8 + UI2 + Observatory + Guard fallback R5

- Strengthen the built-in weekday-list guard: a complete stopped list is accepted; incomplete pure lists and bare ranges no longer pass, while unfamiliar prose or abbreviations need whole-answer review.
- Review changed installed native guard packets with the assigned grader and then a distinct configured reviewer when necessary, within the shared budget. Bind decisions to the exact prompt, answer, tokens, stop, revision and reader policy. Unknown results pause rather than pretending a guard passed. Reviewed variants re-seat existing guard targets and invalidate affected cache state; the per-guard generation bound does not manufacture EOS.
- Scope is changed guard review, not a general semantic grading redesign. Historical non-weekday fixed-question admission still uses the inherited hit criterion, and unchanged legacy non-weekday rows may retain token evidence without a retroactive semantic verdict. Strict local fixture certification remains distinct.
- The compatible-host review recorded 36 synthetic checks using mock/native doubles and a separate isolated ASGI/auth fixture. These did not run real model inference, tensor re-seating, actual provider review or native cold qualification. No full-curriculum or speed qualification is implied. The public source omits private qualification, actual training and assessment data, logs, outputs and model files.

## 2026-12-25 — R8 + UI2 + Observatory

- Replace the guest Watch dashboard with an interactive, responsive Observatory: anonymous lesson status map, keyboard navigation, filters, detail history, recorded collateral links, measured block/candidate/checkpoint fields, freshness, elapsed activity, exam and verification distinctions. Illustrative geometry is not a neural activation map; recorded links do not establish causality.
- Rich telemetry is available only after explicit fresh version-2 owner consent. Existing basic links remain aggregate/minimal; issuing a replacement link rotates the prior capability. Revocation and reconnect clear displayed data on the next successful access check, subject to network and browser scheduling; no push revocation or automatic expiry.
- The hosted compatible-host Observatory preview is live. Signed-out landing and unavailable-without-capability view, owner login and legacy Watch were checked; a real rich shared run was not exercised in this check.
- No training logic, model weights, queue, host patch or publication qualification rule changed. The source overlay omits both server and browser practice-text allowlists. Integrated-host synthetic tests exercised access, privacy projection, owner controls, responsive layout and visibility handling; local public fixtures cover structural policy only. No new full-curriculum or speed claim.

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
