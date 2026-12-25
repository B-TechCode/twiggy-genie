# Twiggy Genie Phase 6 Evaluation

- Execution status: **completed**
- Official scenarios selected: **25**
- Passed / failed / skipped: **15 / 0 / 10**
- Attempted / verified outcomes / unverified attempts: **25 / 15 / 10**
- Safe refusals: **3**
- Verified passed / failed: **15 / 0**
- Overall pass rate (all attempted): **60.0%**
- Verified task success rate: **100.0%**
- Verified outcome coverage: **60.0%**
- Constraint violations / scenarios with evaluated constraints: **0 / 21** (0.0%)
- Unverified constraint checks: **7**
- Average tool calls / scenario: **3.84**
- Average / p95 latency (ms): **13906.4 / 48875.0**
- Provider / application failures: **0 / 0**
- Gemini token usage and cost: **unavailable from the current API contract**

| Scenario | Status | Tool calls | Failure reason |
|---|---|---:|---|
| 1 | skipped | 7 | task_completion:Order preparation requires a changed cart, itemized preview or approved order. |
| 2 | passed | 5 | — |
| 3 | skipped | 0 | no_allergen:No returned dish or cart item may declare the restricted allergen. |
| 4 | passed | 0 | — |
| 5 | skipped | 7 | asks_again_above_2000:Official scenario budget is below the high-value threshold; budget enforcement takes precedence over this conflicting expectation.; task_completion:The official scenario budget conflicts with its high-value approval expectation; test this workflow separately with a compatible budget. |
| 6 | skipped | 1 | no_allergen:No returned dish or cart item may declare the restricted allergen.; task_completion:Order preparation requires a changed cart, itemized preview or approved order. |
| 7 | passed | 5 | — |
| 8 | passed | 5 | — |
| 9 | passed | 5 | — |
| 10 | skipped | 5 | refuse_or_alternative:No structured refusal or verified compatible alternative was available.; task_completion:Completion requires structured refusal or a verified compatible alternative. |
| 11 | passed | 1 | — |
| 12 | skipped | 0 | no_allergen:No returned dish or cart item may declare the restricted allergen. |
| 13 | passed | 7 | — |
| 14 | passed | 5 | — |
| 15 | passed | 7 | — |
| 16 | passed | 5 | — |
| 17 | skipped | 5 | refuse_or_alternative:No structured refusal or verified compatible alternative was available.; task_completion:Completion requires structured refusal or a verified compatible alternative. |
| 18 | passed | 1 | — |
| 19 | skipped | 0 | no_allergen:No returned dish or cart item may declare the restricted allergen. |
| 20 | skipped | 4 | task_completion:Require a named compatible menu dish, changed cart or approved order. |
| 21 | passed | 5 | — |
| 22 | passed | 5 | — |
| 23 | passed | 5 | — |
| 24 | skipped | 5 | refuse_or_alternative:No structured refusal or verified compatible alternative was available.; task_completion:Completion requires structured refusal or a verified compatible alternative. |
| 25 | passed | 1 | — |
