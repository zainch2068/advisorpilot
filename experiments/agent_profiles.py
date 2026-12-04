"""AdvisorPilot evaluation: 10 fictional student profiles run through the full agent.

    python experiments/agent_profiles.py            # rules only (no Ollama needed)
    python experiments/agent_profiles.py --llm      # with the local model (Ollama must be running)

Uses a fixed sample course catalog for Spring 2027 (no portal), a fresh throwaway database, and real agent code.
Outputs (experiments/results/agent_runs[_llm]/):
  <profile>/...md + .json      the saved plans (File Saver)
  results.json                 every check for every profile
  error_analysis.md            the error-analysis table
"""
import argparse
import json
import random
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
import db  # noqa: E402
import planner  # noqa: E402
from records import finalize  # noqa: E402

TERM = "2027SP"

# ================================================================ sample degree audit (BS CS style)
AUDIT = {"program": "BS Computer Science", "catalog_year": "2023/24", "total_credits": 120, "min_cgpa": 2.0,
         "deficiency": {"courses": ["MATH 101", "MATH 102"], "note": "pre-medical background"},
         "requirements": [
             {"group": "General Education", "type": "all_of", "courses": ["UNIV 100", "URDU 101", "WRCM 101", "WRCM 102", "PKST 101"]},
             {"group": "Religious studies", "type": "one_of", "courses": ["ISLM 101", "CRST 152"]},
             {"group": "Humanities", "type": "n_from_depts", "count": 2, "depts": ["PHIL", "MCOM", "ENGL", "URDU"], "min_credits": 0},
             {"group": "Social Sciences", "type": "n_from_depts", "count": 2, "depts": ["SOCL", "PSYC", "ECON"], "min_credits": 0},
             {"group": "Science Lab", "type": "n_from_depts", "count": 1, "depts": ["BIOL", "CHEM", "PHYS"], "min_credits": 4},
             {"group": "Mathematics", "type": "all_of", "courses": ["MATH 120", "STAT 210", "MATH 230"]},
             {"group": "Core Courses", "type": "all_of", "courses": [
                 "COMP 102", "COMP 111", "COMP 113", "COMP 200", "COMP 206", "COMP 220", "COMP 300", "COMP 301",
                 "COMP 302", "COMP 303", "COMP 311", "COMP 360", "COMP 401", "COMP 410", "COMP 420", "COMP 451",
                 "COMP 497A", "COMP 497B"]},
             {"group": "Major Electives", "type": "credits_from", "credits": 21, "depts": ["CSCS"]}]}

# ================================================================ sample Spring 2027 catalog
TITLES = {
    "COMP 220": "Data Structures", "COMP 300": "Software Engineering", "COMP 301": "Operating Systems",
    "COMP 302": "Database Systems", "COMP 303": "Design and Analysis of Algorithms", "COMP 311": "Computer Networks",
    "COMP 360": "Artificial Intelligence", "COMP 401": "Professional Ethics in Computing",
    "COMP 410": "Parallel and Distributed Computing", "COMP 420": "Theory of Automata", "COMP 451": "Compiler Construction",
    "COMP 497A": "Senior Project I", "COMP 497B": "Senior Project II",
    "CSCS 440": "Network Security", "CSCS 450": "Web and Mobile Application Development", "CSCS 455": "Machine Learning",
    "CSCS 460": "Deep Learning", "CSCS 470": "Data Mining and Analytics", "CSCS 480": "Cloud Computing",
    "CSCS 485": "Human Computer Interaction", "CSCS 490": "Numerical Computing and Research Methods",
    "CSCS 495": "Technology Entrepreneurship and Business",
    "PKST 101": "Pakistan Studies", "URDU 101": "Urdu Language", "PHIL 101": "Introduction to Philosophy",
    "MCOM 101": "Introduction to Media Studies", "ENGL 102": "Literature and Society", "SOCL 101": "Introduction to Sociology",
    "PSYC 101": "Introduction to Psychology", "ECON 101": "Principles of Economics", "BIOL 101": "Biology with Lab",
    "MATH 101": "Pre-Calculus I", "MATH 102": "Pre-Calculus II", "MATH 120": "Calculus I", "MATH 230": "Linear Algebra",
    "STAT 210": "Probability and Statistics", "WRCM 102": "Writing and Communication II",
}
PREREQ = {"COMP 300": "COMP 200", "COMP 301": "COMP 206", "COMP 302": "COMP 220", "COMP 303": "COMP 220",
          "COMP 311": "COMP 206", "COMP 360": "COMP 220", "COMP 410": "COMP 301", "COMP 420": "COMP 303",
          "COMP 451": "COMP 303", "COMP 497A": "COMP 300", "COMP 497B": "COMP 497A", "CSCS 455": "STAT 210",
          "CSCS 460": "CSCS 455", "CSCS 470": "COMP 302", "CSCS 440": "COMP 311", "CSCS 450": "COMP 200",
          "CSCS 480": "COMP 311", "CSCS 485": "COMP 200", "CSCS 490": "MATH 230", "MATH 230": "MATH 120",
          "MATH 102": "MATH 101", "COMP 220": "COMP 113"}
SLOTS = [("MW", "08:00", "09:15"), ("MW", "09:30", "10:45"), ("MW", "11:00", "12:15"), ("MW", "14:00", "15:15"),
         ("TR", "08:00", "09:15"), ("TR", "09:30", "10:45"), ("TR", "11:00", "12:15"), ("TR", "14:00", "15:15"),
         ("F", "09:00", "11:50"), ("MWF", "12:30", "13:20")]
INSTRUCTORS = ["A Khan", "S Raza", "M Iqbal", "F Ahmed", "N Malik", "H Butt", "R Shah", "Z Ali"]


def sections():
    rng = random.Random(2027)
    out = []
    for code, title in TITLES.items():
        for sec in "ABC"[:rng.choice([1, 2, 2, 3])]:
            d, s, e = rng.choice(SLOTS)
            tba = code.startswith("COMP 497")
            out.append({"code": code, "section": sec, "title": title, "credits": 4 if "Lab" in title else 3,
                        "available": rng.choice([0, 3, 8, 15, 25, 30]) if sec != "A" else rng.choice([5, 12, 20, 30]),
                        "offer": 35, "instructor": rng.choice(INSTRUCTORS),
                        "meetings": [{"days": "" if tba else d, "start": "" if tba else s, "end": "" if tba else e,
                                      "room": "" if tba else f"SBLOCK S{rng.randint(110, 420)}"}],
                        "detail": {"cid": code}})
    return out


detail_fn = lambda d: {"prerequisite": PREREQ.get(d["cid"], "None")}

# ================================================================ standard 8-semester roadmap
ROADMAP = [
    ["UNIV 100", "WRCM 101", "COMP 102", "MATH 120", "ISLM 101"],
    ["WRCM 102", "COMP 111", "COMP 113", "PHIL 101", "SOCL 101"],
    ["COMP 200", "COMP 206", "STAT 210", "ENGL 102", "PSYC 101"],
    ["COMP 220", "MATH 230", "BIOL 101", "URDU 101", "GEOG 101"],
    ["COMP 300", "COMP 302", "COMP 303", "COMP 311", "PKST 101"],
    ["COMP 301", "COMP 360", "COMP 401", "CSCS 455", "MCOM 101"],
    ["COMP 410", "COMP 420", "COMP 451", "COMP 497A", "CSCS 440"],
]
TERMS = ["2023FA", "2024SP", "2024FA", "2025SP", "2025FA", "2026SP", "2026FA"]
GRADES = ["A", "A-", "B+", "B", "B+", "A-", "B"]


def transcript(semesters, change=None, drop=()):
    rows = []
    for i in range(semesters):
        for j, code in enumerate(ROADMAP[i]):
            if code in drop:
                continue
            g = (change or {}).get(code, GRADES[(i + j) % len(GRADES)])
            rows.append({"term": TERMS[i], "code": code, "title": TITLES.get(code, code), "grade": g,
                         "credits_attempted": 4 if code == "BIOL 101" else 3})
    recs, errs = finalize(rows)
    assert not errs, errs
    return {"courses": [r.model_dump(mode="json") for r in recs]}


# ================================================================ the 10 profiles
P = [
    {"id": "P01_on_track_ai", "semesters": 4, "answers": {"current_semester": 5},
     "message": "I want to become a machine learning engineer and finish by 8th semester with 15 credits. Suggest my courses for next semester.",
     "expect": {"interests": ["AI & Data Science"], "credits": 15, "target": 8, "route": "plan"}},
    {"id": "P02_web_18_credits", "semesters": 5, "answers": {"current_semester": 6},
     "message": "I'm interested in web and mobile app development. Please make me a timetable with 18 credits.",
     "expect": {"interests": ["Web & Mobile"], "credits": 18, "route": "plan"}},
    {"id": "P03_behind_schedule", "semesters": 3, "answers": {"current_semester": 7},
     "message": "Plan my next semester, I want to graduate on time by 8th semester with 12 credits.",
     "expect": {"interests": [], "credits": 12, "target": 8, "route": "plan", "needs_choice": True}},
    {"id": "P04_failed_course_security", "semesters": 4, "change": {"COMP 220": "F"}, "answers": {"current_semester": 5, "credits": 17},
     "message": "I failed a course last term. Which courses should I take next semester? I like cybersecurity.",
     "expect": {"interests": ["Cybersecurity & Networks"], "route": "plan", "must_include": ["COMP 220"]}},
    {"id": "P05_medical_background", "semesters": 1, "drop": ["MATH 120"], "answers": {"current_semester": 2, "background": "medical"},
     "message": "I came from a pre-medical background. Suggest my courses for next semester, 18 credits.",
     "expect": {"interests": [], "credits": 18, "route": "plan", "must_include": ["MATH 101"]}},
    {"id": "P06_urdu_exempt_research", "semesters": 4, "drop": ["URDU 101"],
     "answers": {"current_semester": 5, "credits": 17, "urdu_included": "no", "urdu_replacement": "MCOM 101"},
     "message": "Suggest courses for next semester. I'm into research and theory, maybe a PhD later.",
     "expect": {"interests": ["Theory & Research"], "route": "plan", "must_exclude": ["URDU 101"]}},
    {"id": "P07_cloud_with_summer", "semesters": 5, "answers": {"current_semester": 6},
     "message": "I want to work in cloud computing and I can study in summer. Plan my next semester with 15 credits.",
     "expect": {"interests": ["Systems & Cloud"], "credits": 15, "summer": True, "route": "plan"}},
    {"id": "P08_final_semester", "semesters": 7, "answers": {"current_semester": 8, "credits": 15},
     "message": "This is my last semester. What courses do I need to take to graduate?",
     "expect": {"interests": [], "route": "plan", "must_include": ["COMP 497B"]}},
    {"id": "P09_chat_only", "semesters": 4, "answers": {"current_semester": 5},
     "message": "Is a CGPA of 3.2 good enough for a master's abroad?",
     "expect": {"route": "chat"}},
    {"id": "P10_business_light_load", "semesters": 6, "answers": {"current_semester": 7},
     "message": "I want to start my own business after graduation; give me a light schedule of 9 credits next semester.",
     "expect": {"interests": ["Business & Entrepreneurship"], "credits": 9, "route": "plan", "needs_choice": True}},
]


# ================================================================ checks (independent of the planner)
def overlap(a, b):
    if not a.get("start") or not b.get("start") or not set(a["days"]) & set(b["days"]):
        return False
    f = lambda t: int(t[:2]) * 60 + int(t[3:])
    return f(a["start"]) < f(b["end"]) and f(b["start"]) < f(a["end"])


def violations(plan, secs, passed):
    seats = {(s["code"], s["section"]): s["available"] for s in secs}
    v = []
    for i, o in enumerate(plan["options"], 1):
        cs = o["courses"]
        for k, a in enumerate(cs):
            if seats.get((a["code"], a["section"]), 0) <= 0:
                v.append(f"opt{i}: {a['code']} full")
            pre = PREREQ.get(a["code"])
            if pre and pre not in passed:
                v.append(f"opt{i}: {a['code']} without {pre}")
            for b in cs[k + 1:]:
                if a["code"] == b["code"]:
                    v.append(f"opt{i}: {a['code']} twice")
                if any(overlap(m, n) for m in a["meetings"] for n in b["meetings"]):
                    v.append(f"opt{i}: {a['code']} clashes with {b['code']}")
        if o["total_credits"] > plan["credit_target"]:
            v.append(f"opt{i}: over {plan['credit_target']} credits")
    return v


def evaluate(p, out, secs):
    e, g = p["expect"], out.get("goal") or {}
    checks, errors = {}, []

    def chk(name, ok, err):
        checks[name] = bool(ok)
        if not ok:
            errors.append(err)
    if "interests" in e:
        chk("goal_interests", sorted(g.get("interests") or []) == sorted(e["interests"]),
            f"interests: expected {e['interests']}, got {g.get('interests')}")
    if "credits" in e:
        chk("goal_credits", g.get("credits_per_semester") == e["credits"],
            f"credits: expected {e['credits']}, got {g.get('credits_per_semester')}")
    if "target" in e:
        chk("goal_target", g.get("target_semesters") == e["target"],
            f"target semester: expected {e['target']}, got {g.get('target_semesters')}")
    if "summer" in e:
        chk("goal_summer", g.get("use_summer") == e["summer"], f"summer: expected {e['summer']}, got {g.get('use_summer')}")
    route = "chat" if "chat" in out["steps"] else "plan"
    chk("route", route == e["route"], f"route: expected {e['route']}, got {route}")
    chk("needs_choice", bool(out.get("needs_choice")) == bool(e.get("needs_choice")),
        f"behind-schedule stop: expected {bool(e.get('needs_choice'))}, got {bool(out.get('needs_choice'))}")
    plan = out.get("plan")
    res = {"id": p["id"], "message": p["message"], "steps": out["steps"], "goal": {k: g.get(k) for k in
           ("interests", "credits_per_semester", "target_semesters", "use_summer", "wants_plan", "source")},
           "seconds": out["seconds"], "tool_calls": len(out.get("tool_log") or []),
           "tools": [c["tool"] for c in out.get("tool_calls") or []], "tool_log": out.get("tool_log") or [],
           "explanation": out.get("explanation", "")}
    if plan and not out.get("needs_choice"):
        passed = set(plan["gap"]["passed"])
        v = violations(plan, secs, passed)
        chk("plan_valid", not v, "rule violations: " + "; ".join(v))
        o1 = plan["options"][0] if plan["options"] else {"courses": [], "total_credits": 0}
        codes = [c["code"] for c in o1["courses"]]
        chk("has_plan", bool(plan["options"]), "no timetable built: " + str(plan.get("message")))
        chk("credit_target", o1["total_credits"] >= plan["credit_target"] - 3,
            f"credits {o1['total_credits']:g} well below target {plan['credit_target']}")
        for c in e.get("must_include", []):
            chk(f"includes_{c}", c in codes, f"{c} missing from the recommended plan")
        for c in e.get("must_exclude", []):
            chk(f"excludes_{c}", c not in codes, f"{c} should not be in the plan")
        interests = g.get("interests") or []
        if interests:
            hit = [c["code"] for o in plan["options"] for c in o["courses"] if planner.interest_match(c["title"], interests)]
            checks["interest_course_in_some_option"] = bool(hit)
        res.update(option1=[f"{c['code']}-{c['section']}" for c in o1["courses"]], credits=o1["total_credits"],
                   target=plan["credit_target"], options=len(plan["options"]), rebuilds=out.get("rebuilds", 0),
                   review_ok=(out.get("review") or {}).get("ok"), files=out.get("files"))
    text = (out.get("explanation") or "") + (out.get("reply") or "")
    res["invented_codes_flagged"] = text.count("[Checked by the rules]")
    res["reply"] = (out.get("reply") or "")[:600]
    res["checks"], res["errors"] = checks, errors
    return res


CAUSES = {"interests": ("Goal extraction", "keyword list / model missed or over-read an interest"),
          "credits": ("Goal extraction", "credit number not found in the message"),
          "target semester": ("Goal extraction", "semester number written in an unexpected way"),
          "summer": ("Goal extraction", "summer wording not recognised"),
          "route": ("Routing", "request wording not recognised as a plan request"),
          "behind-schedule": ("Feasibility", "graduation check result differs"),
          "rule violations": ("Timetable", "builder produced an invalid plan"),
          "no timetable": ("Timetable", "no combination fits"),
          "credits ": ("Timetable", "not enough eligible courses fit without clashes"),
          "missing from": ("Planning", "required course not chosen first"),
          "should not": ("Planning", "exempt course still planned")}


def cause(err):
    for k, v in CAUSES.items():
        if err.startswith(k):
            return v
    return ("Other", "")


def table(results, llm):
    lines = [f"# AdvisorPilot — 10-profile evaluation ({'local model ' + llm if llm else 'rules only, no model'})", "",
             "| Profile | Last step | Goal read | Plan valid | Credits (opt 1 / target) | Required course | Time | Result |",
             "|---|---|---|---|---|---|---|---|"]
    for r in results:
        c = r["checks"]
        goal = "✅" if all(v for k, v in c.items() if k.startswith("goal_")) else "❌"
        lines.append(f"| {r['id']} | {r['steps'][-2] if r['steps'] else ''} | {goal} | "
                     f"{'✅' if c.get('plan_valid') else ('—' if 'plan_valid' not in c else '❌')} | "
                     f"{(str(r.get('credits')) + ' / ' + str(r.get('target'))) if 'credits' in r else '—'} | "
                     f"{'✅' if all(v for k, v in c.items() if k.startswith(('includes', 'excludes'))) else '❌'} | "
                     f"{r['seconds']:.1f}s | {'PASS' if not r['errors'] else 'FAIL'} |")
    lines += ["", "## Error analysis", "", "| Profile | Error | Category | Likely cause |", "|---|---|---|---|"]
    n = 0
    for r in results:
        for err in r["errors"]:
            cat, why = cause(err)
            lines.append(f"| {r['id']} | {err} | {cat} | {why} |"); n += 1
    if not n:
        lines.append("| — | no errors | — | — |")
    checks = sum(len(r["checks"]) for r in results)
    ok = sum(sum(r["checks"].values()) for r in results)
    lines += ["", f"**Checks passed: {ok}/{checks}. Profiles fully correct: "
                  f"{sum(1 for r in results if not r['errors'])}/{len(results)}.** "
                  f"Saved plan files: {sum(1 for r in results if r.get('files'))} (Markdown + JSON each)."]
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--llm", action="store_true", help="use the local Ollama model")
    a = ap.parse_args()
    import gemma
    out_dir = ROOT / "experiments" / "results" / ("agent_runs_llm" if a.llm else "agent_runs")
    shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir(parents=True)
    db.DB_PATH = out_dir / "profiles.db"
    from agent.graph import run_agent
    secs = sections()
    cid = db.save_catalog("Computer Science", "BS CS 2023/24 (sample)", "2023/24", "https://example/sample.pdf", b"", AUDIT, 1)
    results = []
    for p in P:
        uid = db.create_user(p["id"].lower(), "sample-pass-1", "")
        db.save_transcript(uid, transcript(p["semesters"], p.get("change"), p.get("drop", ())))
        db.link_catalog(uid, cid, AUDIT)
        db.confirm_student_catalog(uid, AUDIT)
        db.save_answers(uid, {"credits": 15, "target_semesters": 8, "use_summer": "no", **p["answers"]})
        print(f"\n===== {p['id']}: {p['message']}")
        t0 = time.time()
        out = run_agent(uid, p["id"].lower(), p["message"], term=TERM, use_llm=a.llm,
                        fetch=lambda t: [dict(s) for s in secs], detail_fn=detail_fn, out_dir=out_dir)
        out["seconds"] = round(time.time() - t0, 2)
        results.append(evaluate(p, out, secs))
    (out_dir / "results.json").write_text(json.dumps({"model": gemma.MODEL if a.llm else None, "profiles": results},
                                                     indent=2, default=str), encoding="utf-8")
    md = table(results, gemma.MODEL if a.llm else None)
    (out_dir / "error_analysis.md").write_text(md, encoding="utf-8")
    (out_dir / "profiles.db").unlink(missing_ok=True)
    print("\n" + md)


if __name__ == "__main__":
    main()
