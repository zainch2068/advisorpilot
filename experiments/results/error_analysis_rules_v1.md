# AdvisorPilot — 10-profile evaluation (rules only, no model)

| Profile | Last step | Goal read | Plan valid | Credits (opt 1 / target) | Required course | Time | Result |
|---|---|---|---|---|---|---|---|
| P01_on_track_ai | save_plan | ❌ | ✅ | 15.0 / 15 | ✅ | 0.2s | FAIL |
| P02_web_18_credits | save_plan | ✅ | ✅ | 18.0 / 18 | ✅ | 0.3s | PASS |
| P03_behind_schedule | check_eligibility | ✅ | — | — | ✅ | 0.0s | PASS |
| P04_failed_course_security | save_plan | ❌ | ✅ | 15.0 / 17 | ✅ | 0.2s | FAIL |
| P05_medical_background | save_plan | ✅ | ✅ | 18.0 / 18 | ✅ | 0.2s | PASS |
| P06_urdu_exempt_research | save_plan | ✅ | ✅ | 15.0 / 17 | ✅ | 0.2s | PASS |
| P07_cloud_with_summer | save_plan | ✅ | ✅ | 15.0 / 15 | ✅ | 0.4s | PASS |
| P08_final_semester | save_plan | ✅ | ✅ | 12.0 / 14 | ✅ | 0.2s | PASS |
| P09_chat_only | chat | ✅ | — | — | ✅ | 0.0s | PASS |
| P10_business_light_load | check_eligibility | ✅ | — | — | ✅ | 0.0s | PASS |

## Error analysis

| Profile | Error | Category | Likely cause |
|---|---|---|---|
| P01_on_track_ai | interests: expected ['AI & Data Science'], got ['AI & Data Science', 'Software Engineering'] | Goal extraction | keyword list / model missed or over-read an interest |
| P04_failed_course_security | interests: expected ['Cybersecurity & Networks'], got [] | Goal extraction | keyword list / model missed or over-read an interest |

**Checks passed: 65/67. Profiles fully correct: 8/10.** Saved plan files: 7 (Markdown + JSON each).
