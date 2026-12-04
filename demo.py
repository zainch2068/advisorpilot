"""AdvisorPilot — terminal demo (AIRI Task 2, CLI demo).

    python demo.py

Asks for your account, the term and department, and your goal, then runs the LangGraph agent and shows
every tool it calls, the recommended plan with backups, the review and the saved file.
Your transcript and degree audit must be saved first in the web app (python run.py -> Setup).
"""
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "backend"))
import db  # noqa: E402
import gemma  # noqa: E402
from agent.graph import run_agent  # noqa: E402
from portal import PORTAL  # noqa: E402

DAYS = {"M": "Mon", "T": "Tue", "W": "Wed", "R": "Thu", "F": "Fri", "S": "Sat"}
LINE = "─" * 78


def ask(prompt, default=""):
    v = input(f"{prompt}{f' [{default}]' if default else ''}: ").strip()
    return v or default


def choose(title, options, default=0):
    print(f"\n{title}")
    for i, (_, name) in enumerate(options, 1):
        print(f"  {i}. {name}")
    while True:
        v = ask("Choose a number", str(default + 1))
        if v.isdigit() and 1 <= int(v) <= len(options):
            return options[int(v) - 1][0]
        print("  Please type one of the numbers above.")


def when(c):
    ms = [m for m in c["meetings"] if m.get("start") and "TBD" not in str(m["start"])]
    return "; ".join(f"{' '.join(DAYS.get(d, d) for d in m['days'])} {m['start']}-{m['end']}" for m in ms) or "TBA"


def show_plan(out):
    p = out["plan"]
    print(f"\n{LINE}\nPLAN FOR {p['term_name'].upper()}")
    if (p.get("feasibility") or {}).get("message"):
        print(p["feasibility"]["message"])
    for i, o in enumerate(p["options"]):
        print(f"\n{'Recommended' if i == 0 else f'Backup {i}'} — {o['total_credits']:g} credit hours")
        for c in o["courses"]:
            print(f"  {c['code']:<10} {c['title'][:34]:<34} sec {c['section']:<2} {when(c):<22} seats {c.get('available')}")
            if c.get("reasons"):
                print(f"  {'':<10} why: {'; '.join(c['reasons'])}")
    r = out.get("review") or {}
    print("\nReview:", "all options passed the rule check" if r.get("ok") else "; ".join(r.get("problems", [])))
    for n in r.get("notes", []):
        print("  -", n)
    if out.get("explanation"):
        print(f"\nExplanation:\n{out['explanation']}")


def main():
    print(f"{LINE}\nAdvisorPilot — local AI course advisor agent (Ollama · {gemma.MODEL} · LangGraph)\n{LINE}")
    st = gemma.ollama_status()
    print("AI model:", "ready" if st.get("running") and st.get("has_model") else
          "NOT available — rules still work, AI text falls back to rule summaries")
    try:
        token = db.login(ask("Username"), getpass.getpass("Password: "))
    except ValueError as e:
        sys.exit(str(e))
    user = db.user_for(token)
    s = db.setup_status(user["user_id"])
    if not (s["transcript"] and s["catalog"]):
        sys.exit("Save your transcript and confirm your degree audit first: python run.py -> Setup.")
    try:
        terms = PORTAL.page()["selects"].get("empower_global_term_id", [])
        term = choose("Term to plan:", terms[:6])
        depts = [["", "All departments"]] + [d for d in PORTAL.page(term)["selects"].get("empower_global_dept_id", [])
                                             if d[0].upper() != "TEST"]
        dept = choose("Department to list:", depts)
    except Exception as e:  # noqa: BLE001 — portal offline
        print(f"(Portal unavailable: {e})")
        term, dept = ask("Term code, e.g. 2027SP"), ask("Department code (blank = all)")
    print("\nTell the advisor your goal (interests, credits, when you want to graduate).")
    print('Example: "I want to go into AI and finish by 8th semester with 15 credits. Suggest my courses."')
    while True:
        msg = ask("\nYou (blank to quit)")
        if not msg:
            break
        print("\nWorking… (the AI can take up to a minute on a laptop)\n")
        out = run_agent(user["user_id"], user["username"], msg, term=term, department=dept)
        print(f"{LINE}\nAgent steps: {' -> '.join(out.get('steps', []))}")
        for line in out.get("tool_log", []):
            print(line)
        print(LINE)
        if out.get("error"):
            print(out["error"])
            continue
        if out.get("needs_choice"):
            print(out["reply"])
            c = choose("How do you want to catch up?", [["increase", "More credits per semester"],
                                                         ["overload", "Overload (needs advisor approval)"],
                                                         ["extra", "Add semester(s)"]])
            db.save_answers(user["user_id"], {**db.load_answers(user["user_id"]), "danger_choice": c})
            out = run_agent(user["user_id"], user["username"], "Build my plan with that choice.", term=term,
                            department=dept, plan=True)
            for line in out.get("tool_log", []):
                print(line)
        if out.get("plan") and not out.get("needs_choice"):
            show_plan(out)
            if out.get("files"):
                print(f"\nSaved file: {out['files']['markdown']}\n            {out['files']['json']}")
        else:
            print("\nAdvisor:", out.get("reply", ""))
    print("Goodbye!")


if __name__ == "__main__":
    main()
