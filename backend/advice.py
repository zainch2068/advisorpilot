"""Advisor chat: the facts Gemma is given, the opening message, and the rule check on every Gemma reply.

Gemma only talks. What it may suggest is limited to the student's remaining / eligible courses, and every
course code in its reply is checked here — anything the student can't take is flagged under the reply.
"""
import re

import compare
import planner

CODE_RE = re.compile(r"\b([A-Z]{2,4})\s?-?(\d{3,4}[A-Z]?)\b")          # COMP 451, COMP-451, COMP451, ENGL 2010
LOWER_RE = re.compile(r"\b([a-zA-Z]{2,4})\s?-?(\d{3}[a-zA-Z]?)\b")     # "comp 451" — only for known departments
# FCCU department prefixes, so "need 132 credits" is never read as a course code
DEPTS = {"ACCT", "BIOL", "BIOT", "BTNY", "BUSN", "CHEM", "COMP", "CRST", "CSCS", "ECON", "EDUC", "ENGL", "ENVR",
         "FINC", "GEOG", "HIST", "ISLM", "MATH", "MCOM", "MGMT", "MKTG", "PHIL", "PHYS", "PKST", "PLSC", "PSYC",
         "SOCL", "STAT", "UNIV", "URDU", "WRCM", "ZOOL"}


def build(audit: dict, transcript: dict, answers: dict, plan: dict | None) -> dict:
    """Everything the chat needs: text for Gemma, the codes it may suggest, and a short summary."""
    cmp = compare.compare(audit, transcript)
    cg = planner.cgpa(transcript, audit)
    eligible = [e for e in (plan or {}).get("eligible", [])]
    remaining = list(cmp["remaining_mandatory"])
    choices = [c for r in cmp["remaining_choices"] for c in r["options"]]
    allowed = set(remaining) | set(choices) | {e["code"] for e in eligible}
    elective_depts = {d for r in cmp["remaining_electives"] for d in r["depts"]}
    passed_or_ip = {c["code"] for c in cmp["completed"]} | {c["code"] for c in cmp["in_progress"]}

    lines = [
        f"Program: {audit.get('program', '')} ({audit.get('catalog_year', '')}), needs {audit.get('total_credits')} credits.",
        f"CGPA: {cg.get('cgpa')}  |  major CGPA: {cg.get('major_cgpa')}  |  minimum required: {audit.get('min_cgpa') or 2.0}",
        f"Credits earned: {cmp['credits_earned']:g}; with courses in progress: {cmp['credits_with_in_progress']:g}.",
        f"Completed requirement courses: {', '.join(sorted(c['code'] for c in cmp['completed'])) or 'none'}.",
        f"In progress now: {', '.join(c['code'] for c in cmp['in_progress']) or 'none'}.",
        f"Remaining required: {', '.join(remaining) or 'none'}.",
        f"Remaining 'one of' choices: " + ("; ".join(" / ".join(r["options"]) for r in cmp["remaining_choices"]) or "none") + ".",
        "Elective areas still open: " + ("; ".join(
            f"{r['group']} ({', '.join(r['depts'])}: " + (f"{r['count_left']} course(s)" if r.get("count_left") is not None
                                                          else f"{r['credits_left']:g} credits") + ")"
            for r in cmp["remaining_electives"]) or "none") + ".",
        "Failed and must be repeated: " + (", ".join(f"{f['code']} ({f['grade']})" for f in cmp["failed_to_repeat"]
                                                     if f["required"]) or "none") + ".",
        "Low grades worth retaking: " + (", ".join(f"{r['code']} ({r['grade']})" for r in planner.retakes(transcript, cg))
                                         or "none") + ".",
        f"Career interests chosen in settings: {', '.join(answers.get('interests') or []) or 'not given'}.",
        f"Credit hours per semester chosen: {answers.get('credits') or 'not set'}; target: graduate in "
        f"{answers.get('target_semesters') or 8} semesters.",
    ]
    if eligible:
        lines.append(f"Eligible next term ({plan.get('term_name')}, offered + prerequisites met + open seats): "
                     + "; ".join(f"{e['code']} {e['title']} ({e['credits']:g} cr)" for e in eligible[:25]) + ".")
    else:
        lines.append("Eligible next term: not checked yet (the student hasn't built timetables on 'Next semester').")
    return {"context": "\n".join(lines), "allowed": allowed, "elective_depts": elective_depts,
            "taken": passed_or_ip, "cgpa": cg, "remaining_count": len(remaining), "eligible_count": len(eligible)}


def opening(ctx: dict, name: str) -> str:
    cg = ctx["cgpa"]
    msg = f"Hi {name.split()[0] if name else 'there'}! I've looked at your record"
    if cg.get("cgpa") is not None:
        msg += f": your CGPA is {cg['cgpa']}" + (f" (major {cg['major_cgpa']})" if cg.get("major_cgpa") else "")
    msg += f", and you have {ctx['remaining_count']} required course(s) left."
    if cg.get("warnings"):
        msg += " " + cg["warnings"][0]
    return msg + " What's your plan after graduation — a job (which field?), a master's, or something else?"


def check_reply(reply: str, ctx: dict) -> list[str]:
    """Course codes Gemma mentioned that the student can't take (already done, or not part of their plan)."""
    notes = []
    known = DEPTS | {c.split()[0] for c in ctx["allowed"] | ctx["taken"]} | set(ctx["elective_depts"])
    found = set(CODE_RE.findall(reply))
    found |= {(d.upper(), n.upper()) for d, n in LOWER_RE.findall(reply) if d.upper() in known}
    for dept, num in sorted(found):
        code = f"{dept} {num}"
        if code in ctx["allowed"]:
            continue
        if code in ctx["taken"]:
            notes.append(f"{code}: you've already completed it or are taking it now.")
        elif dept in ctx["elective_depts"]:
            notes.append(f"{code}: could count as an elective — check it's offered and its prerequisites on 'Next semester'.")
        else:
            notes.append(f"{code}: not in your remaining requirements — don't plan on it without checking with your advisor.")
    return notes
