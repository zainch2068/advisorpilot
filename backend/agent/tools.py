"""AdvisorPilot agent tools.

Seven tools, each a plain Python function. Every call is logged as
    [Tool Called]: <name>  (inputs)  -> result summary  (time)
to the console, to logs/agent_tools.log and to the current run's log (shown in the Streamlit app).

Tools
  1. transcript_reader      completed courses, grades, CGPA          (records/paste.py + planner.cgpa)
  2. goal_extractor         interests, career goal, credit target     (local LLM, keyword rules as fallback)
  3. catalog_search         offered sections for a term / department  (live FCCU portal, throttled)
  4. eligibility_checker    offered + prerequisites met + open seats  (planner.find_eligible)
  5. timetable_builder      up to 3 clash-free timetables             (planner.timetable_options)
  6. plan_reviewer          re-checks every plan, names courses to drop
  7. file_saver             saves the final plan as Markdown + JSON
"""
import functools
import json
import re
import time
from datetime import datetime
from pathlib import Path

import gemma
import planner
from portal import PORTAL, cached_detail
from records import finalize
from records.paste import parse_paste

ROOT = Path(__file__).resolve().parents[2]
PLANS_DIR = ROOT / "outputs" / "plans"
LOG_FILE = ROOT / "logs" / "agent_tools.log"


# ================================================================ tool-call logging
class ToolLog:
    """Collects the tool calls of one agent run."""

    def __init__(self):
        self.calls = []

    def lines(self):
        return [f"[Tool Called]: {c['tool']} — {c['summary']} ({c['seconds']}s)" for c in self.calls]


_CURRENT = {"log": None}


def use_log(log: ToolLog):
    _CURRENT["log"] = log
    return log


def _short(v, n=80):
    s = v if isinstance(v, str) else json.dumps(v, default=str)
    return s if len(s) <= n else s[:n - 1] + "…"


def tool(name):
    """Decorator: log every call of a tool."""
    def wrap(fn):
        @functools.wraps(fn)
        def run(*args, **kwargs):
            shown = {k: _short(v, 40) for k, v in kwargs.items() if k in ("term", "department", "message", "username")}
            print(f"[Tool Called]: {name} {shown or ''}".rstrip(), flush=True)
            t0 = time.time()
            status = "ok"
            try:
                out = fn(*args, **kwargs)
                summary = out.get("summary", "done") if isinstance(out, dict) else "done"
                return out
            except Exception as e:
                status, summary = "error", f"ERROR {type(e).__name__}: {e}"
                raise
            finally:
                entry = {"tool": name, "inputs": shown, "status": status, "summary": summary,
                         "seconds": round(time.time() - t0, 2), "at": datetime.now().isoformat(timespec="seconds")}
                if _CURRENT["log"] is not None:
                    _CURRENT["log"].calls.append(entry)
                try:
                    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
                    with LOG_FILE.open("a", encoding="utf-8") as f:
                        f.write(f"{entry['at']} [Tool Called]: {name} {shown} -> {summary} ({entry['seconds']}s)\n")
                except OSError:
                    pass
        run.tool_name = name
        return run
    return wrap


# ================================================================ 1. Transcript Reader
@tool("Transcript Reader")
def transcript_reader(saved: dict | None = None, pasted_text: str | None = None, audit: dict | None = None):
    """Completed courses and grades from the student's saved transcript, or from pasted portal text."""
    warnings = []
    if pasted_text:
        d = parse_paste(pasted_text)
        for r in d["courses"]:
            r["credits_attempted"] = r["credits_attempted"] if r["credits_attempted"] is not None else 3
        recs, errs = finalize(d["courses"])
        transcript = {"courses": [r.model_dump(mode="json") for r in recs]}
        warnings = d["warnings"] + [f"row {e}" for e in errs]
    elif saved:
        transcript = saved
    else:
        raise ValueError("No transcript: paste your Unofficial Transcript page first.")
    rows = transcript.get("courses", [])
    by = lambda s: [r["code"] for r in rows if str(r.get("status")) == s]
    cg = planner.cgpa(transcript, audit or {"requirements": []})
    out = {"transcript": transcript, "completed": by("completed"), "in_progress": by("in_progress"),
           "registered": by("registered"), "failed": by("failed"), "cgpa": cg.get("cgpa"),
           "major_cgpa": cg.get("major_cgpa"), "warnings": warnings}
    out["summary"] = (f"{len(out['completed'])} completed, {len(out['in_progress'])} in progress, "
                      f"{len(out['registered'])} registered, CGPA {out['cgpa']}")
    return out


# ================================================================ 2. Interest & Goal Extractor
GOAL_PROMPT = """You read a university student's message and pull out their study goals.
Allowed interests (use these exact names only): {interests}.
Return JSON only:
{{"interests": [..], "career_goal": "short phrase or empty", "credits_per_semester": number or null,
  "target_semesters": number or null, "use_summer": true/false/null, "wants_plan": true/false}}
"wants_plan" is true when they ask for courses, a schedule, a timetable or a plan for next semester.
Use null when the message does not say. Do not guess numbers."""

# regex patterns (word start, so "cybersecurity" and "networking" match); a bare "engineer" says nothing
# about the field, so it is not a Software Engineering keyword (v1 mistake: "machine learning engineer").
KEYWORDS = {
    "AI & Data Science": [r"\bai\b", r"artificial intelligence", r"machine learning", r"\bml\b", r"\bdata\b",
                          r"data scien", r"deep learning", r"\bnlp\b", r"computer vision", r"analytic"],
    "Software Engineering": [r"\bsoftware", r"\bprogramm", r"\bbackend\b", r"\bback-end\b", r"\bcoding\b"],
    "Cybersecurity & Networks": [r"\bcyber", r"\bsecurity\b", r"\bnetwork", r"\bhack", r"\bpenetration"],
    "Web & Mobile": [r"\bweb\b", r"\bmobile\b", r"\bapps?\b", r"\bfront-?end\b", r"\bandroid\b", r"\bios\b"],
    "Systems & Cloud": [r"\bcloud\b", r"\bdevops\b", r"operating system", r"\bdistributed\b", r"\bembedded\b"],
    "Theory & Research": [r"\bresearch", r"\btheor", r"\bph\.?d\b"],
    "Business & Entrepreneurship": [r"\bbusiness", r"\bstartup", r"\bstart-up", r"\bentrepreneur",
                                    r"\bmanagement\b", r"\bmarketing\b"],
}
PLAN_WORDS = ["plan", "schedule", "timetable", "courses", "subjects", "register", "next semester", "suggest", "which course"]
NUM_WORDS = {"sixth": 6, "seventh": 7, "eighth": 8, "ninth": 9, "tenth": 10, "six": 6, "seven": 7, "eight": 8,
             "nine": 9, "ten": 10}


def _rules_goal(message: str) -> dict:
    m = " " + message.lower() + " "
    interests = [k for k, pats in KEYWORDS.items() if any(re.search(p, m) for p in pats)]
    cr = re.search(r"(\d{1,2})\s*(?:credit|cr\b|credit hours)", m)
    sem = re.search(r"(?:by|in|within|before)\s+(?:the\s+)?(\d{1,2})(?:st|nd|rd|th)?\s+semester", m) or \
        re.search(r"(\d{1,2})(?:st|nd|rd|th)\s+semester", m)
    sem_word = next((v for w, v in NUM_WORDS.items() if re.search(rf"\b{w}\s+semester", m)), None)
    goal = re.search(r"(?:become|be|work as|career in|go into|job in)\s+(?:an?\s+)?([a-z &/-]{3,40}?)(?:[.,!]| and | so |$)", m)
    summer = True if "summer" in m and not re.search(r"(no|not|without|skip)\s+summer", m) else (
        False if re.search(r"(no|not|without|skip)\s+summer", m) else None)
    return {"interests": interests, "career_goal": goal.group(1).strip() if goal else "",
            "credits_per_semester": int(cr.group(1)) if cr else None,
            "target_semesters": int(sem.group(1)) if sem else sem_word,
            "use_summer": summer, "wants_plan": any(w in m for w in PLAN_WORDS)}


def _clean_goal(g: dict) -> dict:
    allowed = set(planner.INTERESTS)
    out = {"interests": [i for i in (g.get("interests") or []) if i in allowed],
           "career_goal": str(g.get("career_goal") or "")[:80],
           "credits_per_semester": None, "target_semesters": None,
           "use_summer": g.get("use_summer") if isinstance(g.get("use_summer"), bool) else None,
           "wants_plan": bool(g.get("wants_plan"))}
    try:
        c = int(g.get("credits_per_semester"))
        out["credits_per_semester"] = c if 9 <= c <= planner.OVERLOAD_MAX else None
    except (TypeError, ValueError):
        pass
    try:
        t = int(g.get("target_semesters"))
        out["target_semesters"] = t if 6 <= t <= 12 else None
    except (TypeError, ValueError):
        pass
    return out


@tool("Interest & Goal Extractor")
def goal_extractor(message: str, use_llm: bool = True):
    """The student's chat message -> interests, career goal, credit target, target semester, wants a plan?"""
    rules = _clean_goal(_rules_goal(message))
    goal, source = rules, "rules"
    if use_llm:
        try:
            got = _clean_goal(gemma._ask(GOAL_PROMPT.format(interests=", ".join(planner.INTERESTS)),
                                         "Message: " + message, max_tokens=160))
            # the model may miss what plain keywords catch; keep the union and the explicit numbers
            goal = {**got, "interests": sorted(set(got["interests"]) | set(rules["interests"])),
                    "credits_per_semester": got["credits_per_semester"] or rules["credits_per_semester"],
                    "target_semesters": got["target_semesters"] or rules["target_semesters"],
                    "wants_plan": got["wants_plan"] or rules["wants_plan"],
                    "career_goal": got["career_goal"] or rules["career_goal"]}
            source = "llm"
        except Exception as e:  # noqa: BLE001 — model off or bad JSON: keyword rules still work
            source = f"rules (model unavailable: {type(e).__name__})"
    goal["source"] = source
    goal["summary"] = (f"interests={goal['interests'] or '-'}, credits={goal['credits_per_semester']}, "
                       f"target={goal['target_semesters']}, wants_plan={goal['wants_plan']} [{source}]")
    return goal


# ================================================================ 3. Course Catalog Search
@tool("Course Catalog Search")
def catalog_search(term: str, department: str = "", fetch=None):
    """Offered sections for `term`. Planning uses every department (gen-eds, electives); `department`
    narrows the list the student sees. fetch(term) defaults to the live portal (requests spaced 0.5 s)."""
    sections = (fetch or (lambda t: PORTAL.sections(t)))(term)
    dept = (department or "").upper().strip()
    shown = [s for s in sections if not dept or s["code"].split()[0] == dept]
    out = {"term": term, "department": dept, "sections": sections, "department_sections": shown,
           "courses": len({s["code"] for s in shown})}
    out["summary"] = f"{len(sections)} sections offered in {term}; {out['courses']} courses in {dept or 'all departments'}"
    return out


# ================================================================ 4. Eligibility Checker
@tool("Eligibility Checker")
def eligibility_checker(audit: dict, transcript: dict, answers: dict, term: str, sections: list, detail_fn=None):
    """Remaining courses that are offered, have their prerequisites met and open seats (ranked), plus blocked ones."""
    st = planner.find_eligible(audit, transcript, answers, term, sections, detail_fn or cached_detail)
    st["summary"] = (f"{len(st['ranked'])} eligible, {len(st['blocked'])} blocked, "
                     f"credit target {st['target']}, "
                     + ("on track" if not st["feasibility"].get("danger") else "behind schedule"))
    return st


# ================================================================ 5. Timetable Builder
@tool("Timetable Builder")
def timetable_builder(state: dict, exclude: list | tuple = ()):
    """Up to 3 clash-free timetables at the credit target, best courses first."""
    plan = planner.timetable_options(state, exclude)
    plan["summary"] = (f"{len(plan['options'])} option(s): "
                       + ", ".join(f"{o['total_credits']:g} cr" for o in plan["options"])
                       + (f"; without {', '.join(exclude)}" if exclude else ""))
    return plan


# ================================================================ 6. Plan Reviewer
def _overlap(a, b):
    if not a.get("start") or not b.get("start") or not set(a.get("days", "")) & set(b.get("days", "")):
        return False
    f = lambda t: int(t[:2]) * 60 + int(t[3:5])
    try:
        return f(a["start"]) < f(b["end"]) and f(b["start"]) < f(a["end"])
    except (ValueError, KeyError):
        return False


@tool("Plan Reviewer")
def plan_reviewer(plan: dict, sections: list, goal: dict | None = None):
    """Re-checks every option on its own (not trusting the builder): clashes, full sections (with the latest
    seats), missing prerequisites, credit limit, duplicates. Names the courses to drop when something is wrong,
    and notes how well the plan matches the student's goal."""
    seats = {(s["code"], s["section"]): s.get("available") or 0 for s in sections}
    passed = set(plan["gap"]["passed"])
    prereqs = plan["context"]["prereqs"]
    problems, drop, notes = [], set(), []
    for i, o in enumerate(plan["options"], 1):
        cs = o["courses"]
        codes = [c["code"] for c in cs]
        for c in set(x for x in codes if codes.count(x) > 1):
            problems.append(f"Option {i}: {c} appears twice"); drop.add(c)
        for k, a in enumerate(cs):
            if seats.get((a["code"], a["section"]), 1) <= 0:
                problems.append(f"Option {i}: {a['code']} section {a['section']} is now full"); drop.add(a["code"])
            tree = planner.with_sequence(a["code"], prereqs.get(a["code"], {"op": "NONE"}))
            if not planner.met(tree, passed):
                problems.append(f"Option {i}: {a['code']} is missing a prerequisite"); drop.add(a["code"])
            for b in cs[k + 1:]:
                if any(_overlap(m, n) for m in a["meetings"] for n in b["meetings"]):
                    problems.append(f"Option {i}: {a['code']} clashes with {b['code']}"); drop.add(b["code"])
        if o["total_credits"] > plan["credit_target"]:
            problems.append(f"Option {i}: {o['total_credits']:g} credits is above the limit {plan['credit_target']}")
        if o["total_credits"] < plan["credit_target"] - 3:
            notes.append(f"Option {i} has {o['total_credits']:g} credits — below the target {plan['credit_target']} "
                         "(not enough eligible courses fit without clashes).")
    if not plan["options"]:
        notes.append(plan.get("message") or "No timetable could be built.")
    interests = (goal or {}).get("interests") or []
    if interests and plan["options"]:
        hits = [c["code"] for c in plan["options"][0]["courses"]
                if planner.interest_match(c.get("title"), interests)]
        notes.append(f"Option 1 has {len(hits)} course(s) matching {', '.join(interests)}"
                     + (f": {', '.join(hits)}." if hits else " (required courses come first)."))
    out = {"ok": not problems, "problems": problems, "drop": sorted(drop), "notes": notes}
    out["summary"] = "all options pass" if not problems else f"{len(problems)} problem(s); drop {', '.join(out['drop'])}"
    return out


# ================================================================ 7. File Saver
def _md(username, record):
    p = record["plan"]
    lines = [f"# AdvisorPilot plan — {p['term_name']}", "",
             f"*Saved {record['saved_at']} for user `{username}`. Checked by the university rules; "
             "the AI only explained it.*", ""]
    g = record.get("goal") or {}
    if g:
        lines += ["## Your goal", f"- Interests: {', '.join(g.get('interests') or []) or '—'}",
                  f"- Career goal: {g.get('career_goal') or '—'}",
                  f"- Credits per semester: {record['answers'].get('credits')}",
                  f"- Graduate by semester: {record['answers'].get('target_semesters') or 8}", ""]
    f = p.get("feasibility") or {}
    if f.get("message"):
        lines += [f"**Graduation check:** {f['message']}", ""]
    if record.get("explanation"):
        lines += ["## Why this plan", record["explanation"], ""]
    for i, o in enumerate(p["options"], 1):
        lines += [f"## {'Recommended plan' if i == 1 else f'Backup plan {i - 1}'} — {o['total_credits']:g} credit hours",
                  "", "| Course | Title | Sec | Cr | Days & time | Room | Instructor | Why |",
                  "|---|---|---|---|---|---|---|---|"]
        for c in o["courses"]:
            when = "; ".join(f"{m.get('days', '')} {m.get('start', '')}–{m.get('end', '')}".strip()
                             for m in c["meetings"] if m.get("start")) or "to be announced"
            room = ", ".join(sorted({m.get("room") for m in c["meetings"] if m.get("room")})) or "—"
            lines.append(f"| {c['code']} | {c['title']} | {c['section']} | {c['credits']:g} | {when} | {room} | "
                         f"{c.get('instructor') or '—'} | {'; '.join(c.get('reasons') or [])} |")
        lines.append("")
    if p.get("blocked"):
        lines += ["## Offered but not possible now", ""] + [f"- {b['code']} {b['title']}: {b['why']}" for b in p["blocked"]] + [""]
    r = record.get("review") or {}
    lines += ["## Review", "- " + ("All options passed the rule check." if r.get("ok") else "; ".join(r.get("problems", [])))]
    lines += [f"- {n}" for n in r.get("notes", [])] + ["", "## Tool calls", ""] + [f"- {x}" for x in record.get("tool_log", [])]
    return "\n".join(lines) + "\n"


@tool("File Saver")
def file_saver(username: str, plan: dict, answers: dict, goal: dict | None = None, review: dict | None = None,
               explanation: str = "", tool_log: list | None = None, out_dir: Path | None = None):
    """Saves the final plan as Markdown (to read) and JSON (for other programs). Academic data only."""
    safe_user = re.sub(r"[^A-Za-z0-9_.-]", "_", username)[:40] or "student"
    folder = (out_dir or PLANS_DIR) / safe_user
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    base = folder / f"{stamp}_{plan['term']}"
    public = {k: v for k, v in plan.items() if k not in ("context", "summary")}
    record = {"saved_at": datetime.now().isoformat(timespec="seconds"), "term": plan["term"],
              "answers": {k: answers.get(k) for k in ("credits", "current_semester", "target_semesters", "use_summer",
                                                       "interests", "term")},
              "goal": {k: v for k, v in (goal or {}).items() if k != "summary"}, "plan": public,
              "review": {k: v for k, v in (review or {}).items() if k != "summary"}, "explanation": explanation,
              "tool_log": tool_log or []}
    base.with_suffix(".json").write_text(json.dumps(record, indent=2, default=str), encoding="utf-8")
    base.with_suffix(".md").write_text(_md(safe_user, record), encoding="utf-8")
    out = {"markdown": str(base.with_suffix(".md")), "json": str(base.with_suffix(".json"))}
    out["summary"] = f"saved {base.name}.md and .json"
    return out
