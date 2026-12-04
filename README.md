# AdvisorPilot — Local Agentic AI Course Advisor (FCCU)

A local AI agent that helps a university student choose next semester's courses. It reads the student's
transcript and degree audit, checks what is still required, looks up what the university offers this term, and
builds **clash-free timetables of eligible courses at the right credit load** — then explains, reviews and saves
the plan. Everything runs on the student's laptop: **Ollama (Qwen3.5 2B) + LangGraph + SQLite**.

*COMP360 Semester Project — Milestone 2 (AI-Based University Course Advisor) · AIRI Team PITB AI Internship, Task 2
(Option E — custom agent). Team: Syed Daniyal Zaidi (271113646), Muhammad Uzair (281136557).*

## What the agent does

```
Student message ──► load memory ──► understand goal ──► (plan request?) ──► read transcript ──► search catalog
                                          │                                                        │
                                          └─► chat reply (rule-checked)                     check eligibility
                                                                                                   │
       save memory ◄── save plan (.md/.json) ◄── explain ◄── review ◄──(problem: drop & rebuild)── build timetable
```

| # | Tool | What it does |
|---|---|---|
| 1 | **Transcript Reader** | completed / in-progress / registered courses, grades, CGPA (from the pasted portal transcript) |
| 2 | **Interest & Goal Extractor** | the chat message → interests, career goal, credits per semester, target semester, plan or chat (LLM, keyword rules as fallback) |
| 3 | **Course Catalog Search** | offered sections for the term and department from the live FCCU portal (requests spaced 0.5 s, cached) |
| 4 | **Eligibility Checker** | remaining courses that are offered, have their prerequisites met and open seats — ranked; blocked ones with the reason |
| 5 | **Timetable Builder** | up to 3 clash-free timetables (recommended + backups) by depth-first search |
| 6 | **Plan Reviewer** | re-checks every option independently (clashes, full sections, prerequisites, credits, duplicates); names courses to drop → rebuild |
| 7 | **File Saver** (mandatory) | saves the final plan as Markdown + JSON in `outputs/plans/<username>/` |

Every call is printed as `[Tool Called]: <name>` (terminal, `logs/agent_tools.log`, and the app's “Agent steps and tool calls” panel).
**Memory:** SQLite keeps the student profile, plan settings, transcript, previous plans and the conversation.

## Run

Use **Python 3.12** (3.15 is too new for some packages).

```powershell
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
ollama pull qwen3.5:2b
```

| Demo | Command | Where |
|---|---|---|
| **Web app** (main demo) | `python run.py` | http://localhost:8000 → Setup → **Advisor chat** |
| **Terminal demo** | `python demo.py` | asks for account, term, department and goal |
| One-line agent run | `python agent_cli.py --user NAME --term 2027SP --message "15 credits, AI, suggest my courses"` | |

First time: sign up in the web app and finish **Setup** (paste the portal's Unofficial Transcript page, confirm your
department's degree audit). Keep the **Ollama app** open.

## Tests and evaluation

```powershell
python -m pytest -q                              # 39 automated tests
python experiments/agent_profiles.py --llm       # 10 student profiles through the agent (local model)
python experiments/make_test_cases.py            # -> tests/test_cases.md + tests/error_analysis.md
python experiments/run_experiments.py            # COMP360 experiments (transcript, 600 timetables, guard, privacy)
python experiments/bench_llm.py                  # model speed and grounding
python experiments/check_explain.py              # quick check that Ollama + the model answer the app
```

## Required structure (AIRI Task 2) → where it is

| Required | In this project |
|---|---|
| `app/main.py` | `run.py` → `backend/server.py` (web app + `/api/agent`) |
| `app/agent.py` | `backend/agent/graph.py` (LangGraph workflow) |
| `app/tools.py` | `backend/agent/tools.py` (7 tools + `[Tool Called]` logging) |
| `app/memory.py` | `backend/db.py` + `database/schema.sql` (SQLite memory) |
| `app/prompts.py` | `backend/gemma.py` (CHAT_RULES, EXPLAIN_PROMPT, FUTURE_PROMPT) + `GOAL_PROMPT` in `backend/agent/tools.py` |
| `outputs/` | `outputs/plans/<username>/*.md, *.json` (saved plans) · test outputs in `experiments/results/agent_runs*/` |
| `tests/test_cases.md` | `tests/test_cases.md` (+ `tests/error_analysis.md`, pytest suite in `tests/`) |
| `screenshots/` | `screenshots/ollama_running.png`, `demo_output.png`, `saved_file_output.png` |
| `report/final_report.pdf` | `report/final_report.pdf` (AIRI) · COMP360 PDFs in `docs/` |
| `demo.py` | `demo.py` |

## Folders

```
├── run.py · demo.py · agent_cli.py      start the web app / terminal demo / one-line agent run
├── backend/
│   ├── agent/        graph.py (LangGraph) · tools.py (7 tools)
│   ├── server.py     web server + /api endpoints     portal.py   live FCCU course catalog
│   ├── audit_site.py degree-audit PDFs (pdfplumber)  records/    transcript paste reader, grading, validation
│   ├── compare.py    audit − transcript              planner.py  eligibility, timetables, feasibility
│   ├── advice.py     facts for the LLM + reply check gemma.py    Ollama calls and prompts
│   └── db.py         SQLite memory
├── frontend/         login · setup · remaining · next semester · advisor chat · live catalog
├── database/         schema.sql (course_advisor.db is created on first run — delete it to reset)
├── tests/            pytest suite · test_cases.md · error_analysis.md
├── experiments/      evaluation scripts and results
├── outputs/plans/    saved plans (real students' plans are not uploaded — see .gitignore)
├── screenshots/ · report/ · docs/
```

## Privacy

Only academic data is kept (term, course, title, grade, credits, status). Name, student ID, address and e-mail on the
transcript page are ignored, the pasted text is not stored, passwords are salted PBKDF2 hashes, and the model runs
locally — nothing leaves the laptop. Test data is fictional.

## Assumptions to confirm with FCCU

Highest overload 21 credits (`OVERLOAD_MAX`); D is the lowest pass and the better attempt of a repeated course counts;
the science-lab subject list is not printed on the audit sheet (shown with a “please check” note).
