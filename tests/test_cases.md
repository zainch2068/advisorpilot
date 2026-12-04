# Test cases — AdvisorPilot (AIRI Task 2)

Run: `experiments/results/agent_runs` · local model: **none — rules only (run with --llm for the local model)** · 10 fictional students on a fixed Spring 2027 sample catalog.
Re-create: `python experiments/agent_profiles.py --llm` then `python experiments/make_test_cases.py`.

| # | Input prompt | Tools used | Final output | Saved file | Useful? |
|---|---|---|---|---|---|
| 1 | I want to become a machine learning engineer and finish by 8th semester with 15 credits. Suggest my courses for next semester. | Interest & Goal Extractor, Transcript Reader, Course Catalog Search, Eligibility Checker, Timetable Builder, Plan Reviewer, File Saver | Plan 15/15 cr, 3 option(s): COMP 303-A, COMP 300-A, COMP 301-A, COMP 401-A, COMP 302-B | `experiments/results/agent_runs/p01_on_track_ai/20261204-120748_2027SP.md` | Yes |
| 2 | I'm interested in web and mobile app development. Please make me a timetable with 18 credits. | Interest & Goal Extractor, Transcript Reader, Course Catalog Search, Eligibility Checker, Timetable Builder, Plan Reviewer, File Saver | Plan 18/18 cr, 3 option(s): COMP 497A-A, COMP 301-A, COMP 401-A, COMP 420-A, COMP 451-B, CSCS 480-A | `experiments/results/agent_runs/p02_web_18_credits/20261204-120749_2027SP.md` | Yes |
| 3 | Plan my next semester, I want to graduate on time by 8th semester with 12 credits. | Interest & Goal Extractor, Transcript Reader, Course Catalog Search, Eligibility Checker | At 12 credit hours you cannot finish in 8 semesters (75 credits left, room for 24). You can: add 5 semester(s) and finish in semester 13. Tell me which you pref… | `— (no plan: asked a question / needed a choice)` | Yes |
| 4 | I failed a course last term. Which courses should I take next semester? I like cybersecurity. | Interest & Goal Extractor, Transcript Reader, Course Catalog Search, Eligibility Checker, Timetable Builder, Plan Reviewer, File Saver | Plan 15/17 cr, 3 option(s): COMP 220-A, COMP 300-A, COMP 301-A, COMP 401-A, COMP 311-C | `experiments/results/agent_runs/p04_failed_course_security/20261204-120749_2027SP.md` | Yes |
| 5 | I came from a pre-medical background. Suggest my courses for next semester, 18 credits. | Interest & Goal Extractor, Transcript Reader, Course Catalog Search, Eligibility Checker, Timetable Builder, Plan Reviewer, File Saver | Plan 18/18 cr, 3 option(s): COMP 401-A, MATH 101-A, MATH 120-A, STAT 210-A, URDU 101-B, WRCM 102-A | `experiments/results/agent_runs/p05_medical_background/20261204-120749_2027SP.md` | Yes |
| 6 | Suggest courses for next semester. I'm into research and theory, maybe a PhD later. | Interest & Goal Extractor, Transcript Reader, Course Catalog Search, Eligibility Checker, Timetable Builder, Plan Reviewer, File Saver | Plan 15/17 cr, 3 option(s): COMP 303-A, COMP 300-A, COMP 301-A, COMP 401-A, COMP 302-B | `experiments/results/agent_runs/p06_urdu_exempt_research/20261204-120749_2027SP.md` | Yes |
| 7 | I want to work in cloud computing and I can study in summer. Plan my next semester with 15 credits. | Interest & Goal Extractor, Transcript Reader, Course Catalog Search, Eligibility Checker, Timetable Builder, Plan Reviewer, File Saver | Plan 15/15 cr, 3 option(s): COMP 497A-A, COMP 301-A, COMP 401-A, COMP 420-A, COMP 451-B | `experiments/results/agent_runs/p07_cloud_with_summer/20261204-120750_2027SP.md` | Yes |
| 8 | This is my last semester. What courses do I need to take to graduate? | Interest & Goal Extractor, Transcript Reader, Course Catalog Search, Eligibility Checker, Timetable Builder, Plan Reviewer, File Saver | Plan 12/14 cr, 3 option(s): COMP 497B-A, CSCS 480-B, CSCS 460-A, CSCS 470-A | `experiments/results/agent_runs/p08_final_semester/20261204-120750_2027SP.md` | Yes |
| 9 | Is a CGPA of 3.2 good enough for a master's abroad? | Interest & Goal Extractor | (The AI model isn't answering: RuntimeError.) Hi p09_chat_only! I've looked at your record: your CGPA is 3.39 (major 3.47), and you have 13 required course(s) l… | `— (no plan: asked a question / needed a choice)` | Yes |
| 10 | I want to start my own business after graduation; give me a light schedule of 9 credits next semester. | Interest & Goal Extractor, Transcript Reader, Course Catalog Search, Eligibility Checker | At 9 credit hours you cannot finish in 8 semesters (29 credits left, room for 18). You can: take 15 credit hours per semester; or add 2 semester(s) and finish i… | `— (no plan: asked a question / needed a choice)` | Yes |

**Useful?** Yes = every check passed · Partly = plan valid but something in the goal was misread · No = wrong or missing result. Review these by hand and change the column if you judge differently.

## Details

### 1. P01_on_track_ai
- **Input:** I want to become a machine learning engineer and finish by 8th semester with 15 credits. Suggest my courses for next semester.
- **Goal read:** {'interests': ['AI & Data Science'], 'credits_per_semester': 15, 'target_semesters': 8, 'use_summer': None, 'wants_plan': True, 'source': 'rules'}
- **Agent steps:** load_memory → understand_goal → read_transcript → search_catalog → check_eligibility → build_timetable → review → explain:rules → save_plan → save_memory
- **Checks:** goal_interests ✅, goal_credits ✅, goal_target ✅, route ✅, needs_choice ✅, plan_valid ✅, has_plan ✅, credit_target ✅, interest_course_in_some_option ✅
- **Time:** 0.22 s
- **Explanation:** This 15-credit plan for Spring 2027 has no time clashes and only courses you are eligible for. COMP 303, COMP 300, COMP 301, COMP 401, COMP 302 are required for graduation. COMP 302 matches your interest in AI & Data Science. You can finish in 8 semesters at 15 credit hours per semester.

### 2. P02_web_18_credits
- **Input:** I'm interested in web and mobile app development. Please make me a timetable with 18 credits.
- **Goal read:** {'interests': ['Web & Mobile'], 'credits_per_semester': 18, 'target_semesters': None, 'use_summer': None, 'wants_plan': True, 'source': 'rules'}
- **Agent steps:** load_memory → understand_goal → read_transcript → search_catalog → check_eligibility → build_timetable → review → explain:rules → save_plan → save_memory
- **Checks:** goal_interests ✅, goal_credits ✅, route ✅, needs_choice ✅, plan_valid ✅, has_plan ✅, credit_target ✅, interest_course_in_some_option ✅
- **Time:** 0.42 s
- **Explanation:** This 18-credit plan for Spring 2027 has no time clashes and only courses you are eligible for. COMP 497A, COMP 301, COMP 401, COMP 420, COMP 451 are required for graduation. CSCS 480 matches your interest in Web & Mobile. You can finish in 8 semesters at 18 credit hours per semester.

### 3. P03_behind_schedule
- **Input:** Plan my next semester, I want to graduate on time by 8th semester with 12 credits.
- **Goal read:** {'interests': [], 'credits_per_semester': 12, 'target_semesters': 8, 'use_summer': None, 'wants_plan': True, 'source': 'rules'}
- **Agent steps:** load_memory → understand_goal → read_transcript → search_catalog → check_eligibility → save_memory
- **Checks:** goal_interests ✅, goal_credits ✅, goal_target ✅, route ✅, needs_choice ✅
- **Time:** 0.04 s

### 4. P04_failed_course_security
- **Input:** I failed a course last term. Which courses should I take next semester? I like cybersecurity.
- **Goal read:** {'interests': ['Cybersecurity & Networks'], 'credits_per_semester': None, 'target_semesters': None, 'use_summer': None, 'wants_plan': True, 'source': 'rules'}
- **Agent steps:** load_memory → understand_goal → read_transcript → search_catalog → check_eligibility → build_timetable → review → explain:rules → save_plan → save_memory
- **Checks:** goal_interests ✅, route ✅, needs_choice ✅, plan_valid ✅, has_plan ✅, credit_target ✅, includes_COMP 220 ✅, interest_course_in_some_option ✅
- **Time:** 0.17 s
- **Explanation:** This 15-credit plan for Spring 2027 has no time clashes and only courses you are eligible for. COMP 220, COMP 300, COMP 301, COMP 401, COMP 311 are required for graduation. COMP 311 matches your interest in Cybersecurity & Networks. You can finish in 8 semesters at 17 credit hours per semester.

### 5. P05_medical_background
- **Input:** I came from a pre-medical background. Suggest my courses for next semester, 18 credits.
- **Goal read:** {'interests': [], 'credits_per_semester': 18, 'target_semesters': None, 'use_summer': None, 'wants_plan': True, 'source': 'rules'}
- **Agent steps:** load_memory → understand_goal → read_transcript → search_catalog → check_eligibility → build_timetable → review → explain:rules → save_plan → save_memory
- **Checks:** goal_interests ✅, goal_credits ✅, route ✅, needs_choice ✅, plan_valid ✅, has_plan ✅, credit_target ✅, includes_MATH 101 ✅
- **Time:** 0.17 s
- **Explanation:** This 18-credit plan for Spring 2027 has no time clashes and only courses you are eligible for. COMP 401, MATH 101, MATH 120, STAT 210, URDU 101, WRCM 102 are required for graduation. You can finish in 8 semesters at 18 credit hours per semester.

### 6. P06_urdu_exempt_research
- **Input:** Suggest courses for next semester. I'm into research and theory, maybe a PhD later.
- **Goal read:** {'interests': ['Theory & Research'], 'credits_per_semester': None, 'target_semesters': None, 'use_summer': None, 'wants_plan': True, 'source': 'rules'}
- **Agent steps:** load_memory → understand_goal → read_transcript → search_catalog → check_eligibility → build_timetable → review → explain:rules → save_plan → save_memory
- **Checks:** goal_interests ✅, route ✅, needs_choice ✅, plan_valid ✅, has_plan ✅, credit_target ✅, excludes_URDU 101 ✅, interest_course_in_some_option ✅
- **Time:** 0.28 s
- **Explanation:** This 15-credit plan for Spring 2027 has no time clashes and only courses you are eligible for. COMP 303, COMP 300, COMP 301, COMP 401, COMP 302 are required for graduation. COMP 303 matches your interest in Theory & Research. You can finish in 8 semesters at 17 credit hours per semester.

### 7. P07_cloud_with_summer
- **Input:** I want to work in cloud computing and I can study in summer. Plan my next semester with 15 credits.
- **Goal read:** {'interests': ['Systems & Cloud'], 'credits_per_semester': 15, 'target_semesters': None, 'use_summer': True, 'wants_plan': True, 'source': 'rules'}
- **Agent steps:** load_memory → understand_goal → read_transcript → search_catalog → check_eligibility → build_timetable → review → explain:rules → save_plan → save_memory
- **Checks:** goal_interests ✅, goal_credits ✅, goal_summer ✅, route ✅, needs_choice ✅, plan_valid ✅, has_plan ✅, credit_target ✅, interest_course_in_some_option ✅
- **Time:** 0.47 s
- **Explanation:** This 15-credit plan for Spring 2027 has no time clashes and only courses you are eligible for. COMP 497A, COMP 301, COMP 401, COMP 420, COMP 451 are required for graduation. COMP 301 matches your interest in Systems & Cloud. You can finish in 8 semesters at 15 credit hours per semester plus 6 in summers.

### 8. P08_final_semester
- **Input:** This is my last semester. What courses do I need to take to graduate?
- **Goal read:** {'interests': [], 'credits_per_semester': None, 'target_semesters': None, 'use_summer': None, 'wants_plan': True, 'source': 'rules'}
- **Agent steps:** load_memory → understand_goal → read_transcript → search_catalog → check_eligibility → build_timetable → review → explain:rules → save_plan → save_memory
- **Checks:** goal_interests ✅, route ✅, needs_choice ✅, plan_valid ✅, has_plan ✅, credit_target ✅, includes_COMP 497B ✅
- **Time:** 0.15 s
- **Explanation:** This 12-credit plan for Spring 2027 has no time clashes and only courses you are eligible for. COMP 497B is required for graduation. You can finish in 8 semesters at 15 credit hours per semester.

### 9. P09_chat_only
- **Input:** Is a CGPA of 3.2 good enough for a master's abroad?
- **Goal read:** {'interests': [], 'credits_per_semester': None, 'target_semesters': None, 'use_summer': None, 'wants_plan': False, 'source': 'rules'}
- **Agent steps:** load_memory → understand_goal → chat → save_memory
- **Checks:** route ✅, needs_choice ✅
- **Time:** 0.03 s

### 10. P10_business_light_load
- **Input:** I want to start my own business after graduation; give me a light schedule of 9 credits next semester.
- **Goal read:** {'interests': ['Business & Entrepreneurship'], 'credits_per_semester': 9, 'target_semesters': None, 'use_summer': None, 'wants_plan': True, 'source': 'rules'}
- **Agent steps:** load_memory → understand_goal → read_transcript → search_catalog → check_eligibility → save_memory
- **Checks:** goal_interests ✅, goal_credits ✅, route ✅, needs_choice ✅
- **Time:** 0.03 s
