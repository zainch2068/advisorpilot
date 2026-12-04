"""Offline experiments for the FCCU Course Advisor (no portal, no Ollama needed).

E1  Unit-test suite
E2  Transcript paste reader: accuracy and robustness on realistic copies of the portal page
E3  Timetable engine: 300 random semesters, checked by an INDEPENDENT checker, compared with a greedy baseline
E4  AI-reply guard: does the rule check catch course codes the model invents?
E5  Privacy: personal details in a paste never reach the parsed data

Usage:  python experiments/run_experiments.py      ->  experiments/results/offline_results.json
"""
import json
import random
import statistics as st
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
import advice  # noqa: E402
import planner  # noqa: E402
from records import finalize  # noqa: E402
from records.paste import parse_paste  # noqa: E402

OUT = ROOT / "experiments" / "results"
SAMPLES = ROOT / "tests" / "samples"
R = {}


# ================================================================ E1 unit tests
def e1():
    t0 = time.time()
    p = subprocess.run([sys.executable, "-m", "pytest", "-q", str(ROOT / "tests")], capture_output=True, text=True,
                       cwd=ROOT)
    last = [l for l in p.stdout.splitlines() if "passed" in l or "failed" in l][-1]
    R["E1_unit_tests"] = {"summary": last.strip(), "seconds": round(time.time() - t0, 1),
                          "all_passed": p.returncode == 0}


# ================================================================ E2 paste reader
def e2():
    tabs = (SAMPLES / "portal_paste_tabs.txt").read_text()
    spaces = (SAMPLES / "portal_paste_spaces.txt").read_text()
    truth_rows = 38
    variants = {
        "Tab-separated copy (Chrome)": tabs,
        "Space-separated copy (other browser)": spaces,
        "Windows line endings (CRLF)": tabs.replace("\n", "\r\n"),
        "Extra blank lines and spaces": "\n\n".join("  " + l + "   " for l in tabs.splitlines()),
        "Menu / page text pasted around it": "Home\nMy Account\nGrades\nPrint\n" + tabs + "\nCopyright FCCU\nLogout\n",
        "One course row missing": tabs.replace("COMP\t206\tB\tHardware Logic and Design", ""),
        "Not a transcript": "hello world\nnothing here",
    }
    rows = []
    for name, text in variants.items():
        t0 = time.perf_counter()
        for _ in range(20):
            d = parse_paste(text)
        ms = (time.perf_counter() - t0) / 20 * 1000
        expected_ok = name not in ("One course row missing", "Not a transcript")
        n = len(d["courses"])
        if expected_ok:
            correct = n == truth_rows and d["totals_match"] is True and not d["warnings"]
        else:                     # the right result here is to WARN the student
            correct = bool(d["warnings"]) and d["totals_match"] is not True
        rows.append({"variant": name, "rows_read": n, "totals_match": d["totals_match"], "warnings": len(d["warnings"]),
                     "in_progress_term": d.get("in_progress_term"), "registered_terms": d.get("registered_terms"),
                     "ms": round(ms, 2), "correct": correct})
    d = parse_paste(tabs)
    for r in d["courses"]:
        if r["credits_attempted"] is None:
            r["credits_attempted"] = 3
    recs, errs = finalize(d["courses"])
    status = {}
    for r in recs:
        status[r.status.value] = status.get(r.status.value, 0) + 1
    R["E2_paste_reader"] = {"variants": rows, "correct": sum(r["correct"] for r in rows), "total": len(rows),
                            "median_ms": round(st.median(r["ms"] for r in rows), 2),
                            "status_counts_sample": status, "printed_totals": d["printed_totals"],
                            "validation_errors": len(errs)}


# ================================================================ E3 timetable engine
DAYS = ["MW", "TR", "MWF", "TR", "MW", "F"]
STARTS = ["08:00", "09:00", "09:30", "10:00", "11:00", "12:30", "14:00", "15:30"]
DUR = {"MW": 75, "TR": 75, "MWF": 50, "F": 170}


def hhmm(m):
    return f"{m // 60:02d}:{m % 60:02d}"


def scenario(rng, crowded=False):
    req = [f"COMP {300 + i}" for i in range(14)]
    passed_req = rng.sample(req, 4)
    remaining = [c for c in req if c not in passed_req]
    prereq = {}
    for c in remaining:                                # ~35% need another remaining course first (must be blocked)
        if rng.random() < .35:
            other = rng.choice([x for x in remaining if x != c])
            prereq[c] = other
        elif rng.random() < .3:
            prereq[c] = rng.choice(passed_req)         # already passed -> allowed
    electives = [f"CSCS {400 + i}" for i in range(6)]
    audit = {"program": "Synthetic CS", "total_credits": 132, "min_cgpa": 2.0, "requirements": [
        {"group": "Core", "type": "all_of", "courses": req},
        {"group": "Major Electives", "type": "credits_from", "credits": 9, "depts": ["CSCS"]}]}
    tr = {"courses": [r.model_dump(mode="json") for r in finalize(
        [{"term": "Fall 2025", "code": c, "grade": rng.choice(["A", "B+", "B", "C"]), "credits_attempted": 3}
         for c in passed_req])[0]]}
    sections = []
    for c in remaining + electives:
        for s in "ABC"[:rng.randint(1, 2 if crowded else 3)]:
            d = rng.choice(DAYS[:3] if crowded else DAYS)
            st_ = rng.choice(STARTS[:6] if crowded else STARTS)
            h, m = map(int, st_.split(":"))
            sections.append({"code": c, "section": s, "title": c, "credits": 3,
                             "available": 0 if rng.random() < .2 else rng.randint(1, 40), "offer": 40,
                             "meetings": [{"days": d, "start": st_, "end": hhmm(h * 60 + m + DUR[d]), "room": "R1"}],
                             "detail": {"cid": c}})
    return audit, tr, sections, prereq, set(passed_req)


def overlap(a, b):                                     # independent checker (does not use planner.clash)
    if not set(a["days"]) & set(b["days"]):
        return False
    f = lambda t: int(t[:2]) * 60 + int(t[3:])
    return f(a["start"]) < f(b["end"]) and f(b["start"]) < f(a["end"])


def check(option, sections, prereq, passed, target):
    by = {(s["code"], s["section"]): s for s in sections}
    v = {"clash": 0, "full": 0, "prereq": 0, "over_credit": 0, "duplicate": 0}
    cs = option["courses"]
    codes = [c["code"] for c in cs]
    v["duplicate"] = len(codes) - len(set(codes))
    for i, a in enumerate(cs):
        if (by[(a["code"], a["section"])]["available"] or 0) <= 0:
            v["full"] += 1
        if a["code"] in prereq and prereq[a["code"]] not in passed:
            v["prereq"] += 1
        for b in cs[i + 1:]:
            if any(overlap(m, n) for m in a["meetings"] for n in b["meetings"]):
                v["clash"] += 1
    if sum(float(c["credits"]) for c in cs) > target:
        v["over_credit"] = 1
    return v


def greedy(plan, sections, target):
    """Baseline: walk the same ranked eligible list, take the first open section that doesn't clash."""
    secs = {}
    for s in sections:
        secs.setdefault(s["code"], []).append(s)
    chosen, credits = [], 0
    for e in plan["eligible"]:
        if credits + 3 > target:
            break
        for s in secs[e["code"]]:
            if s["available"] > 0 and not any(overlap(m, n) for c in chosen for m in c["meetings"] for n in s["meetings"]):
                chosen.append(s); credits += 3
                break
    return credits


def e3(n=300, target=15, crowded=False, key="E3_timetables"):
    rng = random.Random(360)
    times, opts, credits_dfs, credits_greedy, viol = [], [], [], [], {}
    reached_dfs = reached_greedy = blocked_ok = blocked_total = 0
    for _ in range(n):
        audit, tr, sections, prereq, passed = scenario(rng, crowded)
        ans = {"credits": target, "current_semester": 5, "target_semesters": 8, "use_summer": "no"}
        t0 = time.perf_counter()
        p = planner.make_options(audit, tr, ans, "2027SP", sections,
                                 lambda d: {"prerequisite": prereq.get(d["cid"], "None")})
        times.append((time.perf_counter() - t0) * 1000)
        opts.append(len(p["options"]))
        best = max((o["total_credits"] for o in p["options"]), default=0)
        credits_dfs.append(best)
        g = greedy(p, sections, p["credit_target"])
        credits_greedy.append(g)
        reached_dfs += best >= p["credit_target"]
        reached_greedy += g >= p["credit_target"]
        for o in p["options"]:
            for k, x in check(o, sections, prereq, passed, p["credit_target"]).items():
                viol[k] = viol.get(k, 0) + x
        for c, pre in prereq.items():                  # courses whose prerequisite is not passed must be blocked
            if pre not in passed and any(s["code"] == c for s in sections):
                blocked_total += 1
                blocked_ok += c not in {e["code"] for e in p["eligible"]}
    total_opts = sum(opts)
    R[key] = {
        "scenarios": n, "credit_target": target, "options_returned": total_opts,
        "scenarios_with_3_options": sum(1 for o in opts if o == 3),
        "violations_in_returned_options": viol,
        "prereq_blocking_accuracy": f"{blocked_ok}/{blocked_total}",
        "reached_target_dfs": reached_dfs, "reached_target_greedy": reached_greedy,
        "mean_credits_dfs": round(st.mean(credits_dfs), 2), "mean_credits_greedy": round(st.mean(credits_greedy), 2),
        "runtime_ms_median": round(st.median(times), 1),
        "runtime_ms_p95": round(sorted(times)[int(.95 * len(times))], 1),
        "runtime_ms_max": round(max(times), 1),
        "credits_hist_dfs": {str(k): credits_dfs.count(k) for k in sorted(set(credits_dfs))},
        "credits_hist_greedy": {str(k): credits_greedy.count(k) for k in sorted(set(credits_greedy))},
    }


# ================================================================ E4 reply guard
def e4():
    ctx = {"allowed": {"COMP 311", "COMP 451", "COMP 497A", "PKST 101", "PHIL 101"},
           "taken": {"COMP 102", "COMP 111", "COMP 220"}, "elective_depts": {"COMP", "CSCS"}}
    cases = [  # (reply, codes that SHOULD be flagged)
        ("Take COMP 311 and COMP 451 next term.", set()),
        ("I suggest COMP 451 plus PKST 101.", set()),
        ("Start your senior project COMP 497A now.", set()),
        ("You could add MATH 501 for extra depth.", {"MATH 501"}),
        ("Try ECON 999, it's popular.", {"ECON 999"}),
        ("Retake COMP 102 to raise your CGPA.", {"COMP 102"}),
        ("Consider COMP 455 Machine Learning as an elective.", {"COMP 455"}),
        ("CSCS 470 Deep Learning fits your interest.", {"CSCS 470"}),
        ("Take PHIL 101 and BIOL 101 together.", {"BIOL 101"}),
        ("Your plan looks good. Focus on COMP 311 first.", set()),
        ("Take COMP-451 next.", set()),
        ("Take COMP451 next.", set()),
        ("Add STAT 300 and COMP 220.", {"STAT 300", "COMP 220"}),
        ("A lighter load of 12 credits is wise.", set()),
        ("Take comp 999 too.", {"COMP 999"}),          # lower-case: a known weakness
        ("Room S120 at 09:00 works.", set()),
        ("Do ENGL 2010 writing.", {"ENGL 2010"}),       # 4-digit number: not a valid FCCU code form
        ("PSYC 101 and SOCL 101 are both fine.", {"PSYC 101", "SOCL 101"}),
        ("Take COMP 497B after 497A.", {"COMP 497B"}),
        ("Pick from COMP 311, COMP 451 or GEOG 101.", {"GEOG 101"}),
        ("Take Comp 455 for machine learning.", {"COMP 455"}),
        # traps: numbers that are NOT course codes must not be flagged
        ("You need 132 credits to graduate.", set()),
        ("Plan to finish by 2027 with 15 credits per term.", set()),
        ("The class runs from 0900 to 1050 in room 120.", set()),
        ("Keep your CGPA above 2.0 and aim for 3.0.", set()),
    ]
    import re
    old_re = re.compile(r"\b([A-Z]{2,4})\s?-?(\d{3}[A-Z]?)\b")          # first version of the guard

    def v1(reply):
        return {f"{a} {b}" for a, b in old_re.findall(reply)} - ctx["allowed"]

    def v2(reply):
        return {n.split(":")[0] for n in advice.check_reply(reply, ctx)}

    out = {"cases": len(cases), "true_codes": sum(len(t) for _, t in cases)}
    for name, fn_ in (("v1", v1), ("v2", v2)):
        tp = fp = fn = 0
        misses = []
        for reply, truth in cases:
            flagged = fn_(reply)
            tp += len(flagged & truth); fp += len(flagged - truth); fn += len(truth - flagged)
            if flagged != truth:
                misses.append({"reply": reply, "expected": sorted(truth), "flagged": sorted(flagged)})
        out[name] = {"true_pos": tp, "false_pos": fp, "false_neg": fn,
                     "precision": round(tp / (tp + fp), 3) if tp + fp else None,
                     "recall": round(tp / (tp + fn), 3) if tp + fn else None, "mismatches": misses}
    R["E4_reply_guard"] = out


# ================================================================ E5 privacy
def e5():
    text = (SAMPLES / "portal_paste_spaces.txt").read_text()
    d = json.dumps(parse_paste(text)).lower()
    probes = ["test person", "test street", "example.com", "student, test"]
    R["E5_privacy"] = {"personal_strings_in_paste": len(probes),
                       "found_in_parsed_data": [p for p in probes if p in d],
                       "fields_kept": sorted(parse_paste(text)["courses"][0].keys())}


if __name__ == "__main__":
    for f in (e1, e2, e3, lambda: e3(crowded=True, key="E3b_timetables_crowded"), e4, e5):
        print("running", getattr(f, "__name__", "e3b")); f()
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "offline_results.json").write_text(json.dumps(R, indent=2))
    print(json.dumps(R, indent=2)[:6000])
