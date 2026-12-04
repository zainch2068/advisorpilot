"""Compare a verified academic record with the student's degree-audit catalog.

Codes are normalised ("comp-102" -> "COMP 102"). A course counts for a different code ONLY through an
approved equivalency (database table course_equivalencies) — similar titles are never treated as equal.

Buckets returned:
  completed            requirement courses passed (with the requirement they fill)
  in_progress          courses being taken now (counted as done when planning ahead)
  registered           courses already selected for the next term (also counted as done when planning ahead)
  remaining_mandatory  required courses still to take (not passed, not in progress)
  remaining_choices    "one of X / Y" requirements still open
  remaining_electives  elective / free-choice slots still open (count or credits)
  failed_to_repeat     failed and never passed later; `required` tells whether the degree needs it
  unmatched            passed courses that fill no requirement (count toward total credits only)
"""
import planner
from records import normalize_code


def apply_equivalencies(courses: list[dict], mappings: list[dict]) -> list[dict]:
    """Rewrite codes through approved mappings: {'from_code': 'CSCS 101', 'to_code': 'COMP 102'}."""
    m = {normalize_code(x["from_code"]): normalize_code(x["to_code"]) for x in mappings if x.get("approved", 1)}
    out = []
    for r in courses:
        code = normalize_code(r.get("code")) or r.get("code")
        if code in m:
            r = {**r, "code": m[code], "original_code": code, "equivalent": True}
        else:
            r = {**r, "code": code}
        out.append(r)
    return out


def compare(audit: dict, transcript: dict, mappings: list[dict] | None = None) -> dict:
    courses = apply_equivalencies(transcript.get("courses", []), mappings or [])
    status = lambda r: r.get("status") or ("in_progress" if str(r.get("grade", "")).upper() == "IP" else
                                           "registered" if str(r.get("grade", "")).upper() == "REG" else
                                           "failed" if str(r.get("grade", "")).upper() in ("F", "WF", "NC", "U") else
                                           "withdrawn" if str(r.get("grade", "")).upper() == "W" else "completed")
    done_only = {"courses": [r for r in courses if status(r) == "completed"]}
    with_ip = {"courses": [r for r in courses if status(r) in ("completed", "in_progress", "registered")]}
    g_done = planner.gap(audit, done_only)
    g_plan = planner.gap(audit, with_ip)
    req_codes = {c for r in audit["requirements"] for c in r.get("courses", [])}
    group_of = {}
    for r in g_done["requirements"]:
        for c in r["done"]:
            group_of[c] = r["group"]
    passed = {r["code"] for r in done_only["courses"]}
    in_prog = [r for r in courses if status(r) == "in_progress"]
    registered = [r for r in courses if status(r) == "registered"]
    failed = {}
    for r in courses:
        if status(r) == "failed" and r["code"] not in passed and r["code"] not in {x["code"] for x in in_prog + registered}:
            failed[r["code"]] = {"code": r["code"], "title": r.get("title", ""), "grade": r.get("grade"),
                                 "term": r.get("term", ""), "required": r["code"] in req_codes}
    used = set(group_of)
    for r in g_plan["requirements"]:
        used |= set(r["done"])
    unmatched = [{"code": r["code"], "title": r.get("title", ""), "credits": r.get("credits_earned")}
                 for r in done_only["courses"] if r["code"] not in used]
    return {
        "completed": [{"code": c, "fills": group_of[c]} for c in sorted(group_of)],
        "in_progress": [{"code": r["code"], "title": r.get("title", ""), "term": r.get("term", ""),
                         "fills": next((x["group"] for x in g_plan["requirements"] if r["code"] in x["done"]), None)}
                        for r in in_prog],
        "registered": [{"code": r["code"], "title": r.get("title", ""), "term": r.get("term", ""),
                        "fills": next((x["group"] for x in g_plan["requirements"] if r["code"] in x["done"]), None)}
                       for r in registered],
        "registered_terms": sorted({r.get("term", "") for r in registered if r.get("term")}),
        "remaining_mandatory": g_plan["must_take"],
        "remaining_choices": [{"group": r["group"], "options": r["options"]} for r in g_plan["choices"]],
        "remaining_electives": [{"group": r["group"], "depts": r.get("depts", []),
                                 "count_left": r.get("count_left"), "credits_left": r.get("credits_left")}
                                for r in g_plan["slots"]],
        "failed_to_repeat": list(failed.values()),
        "unmatched": unmatched,
        "equivalencies_used": [{"from": r["original_code"], "to": r["code"]} for r in courses if r.get("equivalent")],
        "credits_earned": g_done["credits_earned"],
        "credits_with_in_progress": g_plan["credits_earned"],
    }
