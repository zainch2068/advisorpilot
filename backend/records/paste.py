"""Transcript text pasted from the portal's transcript page (Ctrl+A, Ctrl+C) -> course rows.

Handles both ways browsers copy the table (tab-separated cells, or spaces):
    Show/Hide 2026 Spring
    Dept Crse Sec Title Days Time Building Instr Gr Att Ern Pts GPA
    COMP 213 A Database Systems M W 10:00/11:50 SBLOCK S320 S Abbasi A 3 3 12
    COMP 301 B Operating Systems T R 01:00/02:50 SBLOCK S319 M Chaudhry START: 08/31/2026
             W 11:00/12:50 SBLOCK S215 M Butt START: 02/01/2027        <- extra meeting line: skipped
    Term Totals 15.00 15.00 60.00 4.000
Only course rows, term labels and totals are read — name, address, email, phone are ignored and never stored.

Ungraded terms (rows showing "START: date"):
    one ungraded term   -> in progress (IP)
    two or more         -> the OLDEST is in progress (IP); later ones are already registered for next term (REG)
"""
import re

from .codes import normalize_code
from .grading import get_profile

SEASONS = {"spring": 0, "summer": 1, "fall": 2, "winter": 3}
TERM_RE = re.compile(r"\b(20\d\d)\s+(Spring|Summer|Fall|Winter)\b|\b(Spring|Summer|Fall|Winter)\s+(20\d\d)\b", re.I)
ROW_RE = re.compile(r"^\s*([A-Z]{2,4})\s+(\d{3}[A-Z]?)(?:\s+([A-Z0-9]{1,2}))?\s+(.+)$")
MEET_RE = re.compile(r"\s(?:(?:[MTWRFSU]\s?){1,7})\s*\d{1,2}:\d{2}\s*/\s*\d{1,2}:\d{2}")   # " M W F 09:00/09:50"
START_RE = re.compile(r"START\s*:\s*(\d{1,2}/\d{1,2}/\d{4})", re.I)
NUM = r"(\d{1,2}(?:\.\d{1,3})?)"
TOTALS_RE = re.compile(r"term\s+totals", re.I)


def _term(text):
    m = TERM_RE.search(text)
    if not m:
        return None
    year, season = (m.group(1), m.group(2)) if m.group(1) else (m.group(4), m.group(3))
    return f"{season.title()} {year}"


def term_key(term: str):
    season, year = term.split()
    return int(year), SEASONS.get(season.lower(), 9)


def parse_paste(text: str, profile: str = "fccu") -> dict:
    prof = get_profile(profile)
    grades = sorted(prof.all_grades - {"REG", "IP"}, key=len, reverse=True)
    tail_re = re.compile(r"\s(" + "|".join(re.escape(g) for g in grades) + r")\s+" + NUM + r"(?:\s+" + NUM + r")?(?:\s+" + NUM
                         + r")?(?:\s+\d\.\d{2,3})?\s*$")
    rows, totals, warnings = [], {}, []
    term = None
    overall, want_overall = None, False
    for raw in text.replace("\r", "").split("\n"):
        line = re.sub(r"[ \t ]+", " ", raw).strip()
        if not line:
            continue
        low = line.lower()
        t = _term(line)
        if t and not ROW_RE.match(line):
            term = t                                     # "Show/Hide 2026 Spring" (may share a line with other text)
            continue
        if want_overall:
            nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", line)]
            if len(nums) >= 4:
                overall = {"attempted": nums[1], "earned": nums[2], "quality_points": nums[3]}
                want_overall = False
            continue
        if "undergraduate totals" in low and overall is None:
            want_overall = True
            continue
        if TOTALS_RE.search(line):
            nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", line)]
            if term and len(nums) >= 3:
                totals[term] = {"attempted": nums[0], "earned": nums[1], "quality_points": nums[2]}
            continue
        m = ROW_RE.match(line)
        if not m or line.lower().startswith(("dept ", "term ")):
            continue                                     # header, extra meeting line, personal info, notes
        dept, num, sec, rest = m.groups()
        code = normalize_code(f"{dept} {num}")
        rest = " " + rest
        meet = MEET_RE.search(rest)
        start = START_RE.search(rest)
        tail = None if start else tail_re.search(rest)
        cut = min(x.start() for x in (meet, start, tail) if x) if (meet or start or tail) else len(rest)
        title = rest[:cut].strip(" -|*")
        row = {"term": term or "", "code": code, "section": sec or "", "title": title, "grade": "",
               "credits_attempted": None, "credits_earned": None, "quality_points": None, "flags": [],
               "start_date": start.group(1) if start else None}
        if tail:
            g, a, e, p = tail.group(1), tail.group(2), tail.group(3), tail.group(4)
            row["grade"] = g
            row["credits_attempted"] = float(a)
            if p is not None:
                row["credits_earned"], row["quality_points"] = float(e), float(p)
            elif e is not None:
                row["quality_points"] = float(e)
        elif not start:
            row["flags"].append("grade and credits not found — please enter them")
        if not term:
            row["flags"].append("semester not found")
        rows.append(row)

    # ungraded terms: oldest = in progress, newer = already registered for next term
    open_terms = sorted({r["term"] for r in rows if r["start_date"] and r["term"]}, key=term_key)
    for r in rows:
        if r["start_date"] and r["term"]:
            if r["term"] == open_terms[0]:
                r["grade"] = "IP"
                r["flags"].append("in progress — you're taking this now")
            else:
                r["grade"] = "REG"
                r["flags"].append("registered — already selected for next term")
    # cross-checks against the totals printed on the page
    for t, tot in totals.items():
        mine = [r for r in rows if r["term"] == t and r["grade"] not in ("", "IP", "REG", "W")]
        if not mine:
            continue
        att = sum(r["credits_attempted"] or 0 for r in mine)
        qp = sum(r["quality_points"] or 0 for r in mine)
        if abs(att - tot["attempted"]) > 0.01 or abs(qp - tot["quality_points"]) > 0.11:
            warnings.append(f"{t}: rows add up to {att:g} credits / {qp:g} points but the page shows "
                            f"{tot['attempted']:g} / {tot['quality_points']:g}. A row may be missing.")
    match = None
    if overall:
        done = [r for r in rows if r["grade"] and r["grade"] not in ("IP", "REG", "W")]
        att = sum(r["credits_attempted"] or 0 for r in done)
        qp = sum(r["quality_points"] or 0 for r in done)
        match = abs(att - overall["attempted"]) < 0.01 and abs(qp - overall["quality_points"]) < 0.2
        if not match:
            warnings.append(f"Your overall totals are {overall['attempted']:g} credits / {overall['quality_points']:g} "
                            f"points, but the rows add up to {att:g} / {qp:g}. Check for a missing row.")
    if not rows:
        warnings.append("No course rows found. Copy the whole transcript page (Ctrl+A, Ctrl+C) and paste it again.")
    return {"courses": rows, "warnings": warnings, "printed_totals": overall, "totals_match": match,
            "in_progress_term": open_terms[0] if open_terms else None, "registered_terms": open_terms[1:]}
