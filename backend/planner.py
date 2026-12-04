"""The rules engine. Plain Python decides everything here; Gemma only suggests the future order (checked here).
  1. remaining     = audit courses - transcript courses (+ deficiency courses when they apply)
  2. feasibility   = can the student finish in the target semesters with the credit hours they chose?
                     if not ("in danger"): credit overload OR an extra semester
  3. eligibility   = offered this term, prerequisites met (live from the portal's Detail), seats open
  4. 3 options     = clash-free timetables for next semester at the chosen credit hours
  5. future plan   = subjects only for every later semester (no timings; those are not published yet)
"""
import math
import re

# ---- settings to confirm with FCCU (ASSUMED) ----
MAX_LOAD = 19
OVERLOAD_MAX = 21          # ASSUMED highest overload offered; confirm with FCCU
NOT_PASSED = {"F", "W", "WF", "NC", "U", "AB"}
IN_PROGRESS_GRADES = {"IP", "I", "INC", "REG"}  # counted as done when planning ahead, not as earned
SEQUENCED = [("COMP 497A", "COMP 497B")]              # first must be passed before second
DIFFICULTY_TARGET = {"easy": 0.30, "balanced": 0.50, "challenging": 0.75}
HARD_PER_TERM = {"easy": 1, "balanced": 2, "challenging": 4}
HARD_AT = 0.62
LOW_CGPA = 2.3

CODE_RE = re.compile(r"\b([A-Z]{2,4})\s*-?\s*(\d{3}[A-Z]?)\b")


def norm(code):
    m = CODE_RE.search(str(code or "").upper())
    return f"{m.group(1)} {m.group(2)}" if m else None


def dept(code):
    return code.split()[0]


def level(code):
    m = re.search(r"\s(\d)\d\d", code)
    return int(m.group(1)) * 100 if m else 0


def to_min(t):
    if not t:
        return None
    h, m = str(t).split(":")[:2]
    return int(h) * 60 + int(m)


# ====================================================== 1. WHAT IS LEFT
def passed_courses(transcript):
    """Best passing attempt per course."""
    best = {}
    for r in transcript.get("courses", []):
        code, grade = norm(r.get("code")), str(r.get("grade") or "").upper()
        if not code or grade in NOT_PASSED:
            continue
        if code not in best or (r.get("grade_points") or 0) >= (best[code].get("grade_points") or 0):
            best[code] = {**r, "code": code}
    return best


def _earned(row):
    for k in ("credits_earned", "credits_attempted"):
        try:
            if row.get(k) not in (None, ""):
                return float(row[k])
        except (TypeError, ValueError):
            pass
    return 0.0


def major_depts(audit):
    """Departments of the first required-course list + elective pools (e.g. COMP, CSCS)."""
    out = set()
    for r in audit["requirements"]:
        if r["type"] == "all_of" and r.get("courses") and not out:
            out |= {dept(c) for c in r["courses"]}
        if r["type"] == "credits_from":
            out |= set(r.get("depts", []))
    return out


def cgpa(transcript, audit):
    tot_p = tot_c = maj_p = maj_c = 0.0
    majors = major_depts(audit)
    for r in transcript.get("courses", []):
        code, gp = norm(r.get("code")), r.get("grade_points")
        att = r.get("credits_attempted") or r.get("credits_earned")
        if not code or gp in (None, "") or not att or str(r.get("grade", "")).upper() in {"W", "I", "P"}:
            continue
        gp, att = float(gp), float(att)
        tot_p += gp * att; tot_c += att
        if dept(code) in majors and not code.endswith(" 100"):
            maj_p += gp * att; maj_c += att
    calc = round(tot_p / tot_c, 2) if tot_c else None
    printed = transcript.get("cgpa")
    out = {"cgpa": float(printed) if printed not in (None, "") else calc, "cgpa_calculated": calc,
           "major_cgpa": round(maj_p / maj_c, 2) if maj_c else None, "warnings": []}
    for label, val, need in (("CGPA", out["cgpa"], audit.get("min_cgpa") or 2.0),
                             ("Major CGPA", out["major_cgpa"], audit.get("min_major_cgpa") or 2.0)):
        if val is not None and val < need:
            out["warnings"].append(f"{label} {val} is below the required {need}.")
        elif val is not None and val < LOW_CGPA:
            out["warnings"].append(f"{label} {val} is close to the {need} minimum.")
    return out


def gap(audit, transcript):
    done = passed_courses(transcript)
    used, reqs = set(), []
    order = {"all_of": 0, "one_of": 1, "n_from_depts": 2, "credits_from": 3}
    for i, r in sorted(enumerate(audit["requirements"]), key=lambda x: order.get(x[1]["type"], 9)):
        item = {"id": f"r{i}", "group": r.get("group") or f"Requirement {i + 1}", "type": r["type"],
                "note": r.get("note") or "", "done": []}
        if r["type"] == "all_of":
            for c in r.get("courses", []):
                if c in done and c not in used:
                    item["done"].append(c); used.add(c)
            item["missing"] = [c for c in r.get("courses", []) if c not in item["done"]]
            item["complete"] = not item["missing"]
        elif r["type"] == "one_of":
            hit = next((c for c in r.get("courses", []) if c in done and c not in used), None)
            if hit:
                item["done"].append(hit); used.add(hit)
            item["options"] = [] if hit else list(r.get("courses", []))
            item["complete"] = bool(hit)
        elif r["type"] == "n_from_depts":
            depts, need, min_cr = set(r.get("depts", [])), int(r.get("count") or 1), float(r.get("min_credits") or 0)
            for c, row in done.items():
                if len(item["done"]) >= need:
                    break
                if dept(c) in depts and c not in used and _earned(row) >= min_cr:
                    item["done"].append(c); used.add(c)
            item.update(depts=sorted(depts), count_left=need - len(item["done"]), min_credits=min_cr)
            item["complete"] = item["count_left"] <= 0
        elif r["type"] == "credits_from":
            depts, need, got = set(r.get("depts", [])), float(r.get("credits") or 0), 0.0
            for c, row in done.items():
                if got >= need:
                    break
                if dept(c) in depts and c not in used:
                    item["done"].append(c); used.add(c); got += _earned(row)
            item.update(depts=sorted(depts), credits_left=max(0.0, need - got))
            item["complete"] = item["credits_left"] <= 0
        reqs.append(item)
    earned = sum(_earned(r) for r in done.values())
    upper = sum(1 for c in done if level(c) >= 300)
    return {"requirements": reqs,
            "must_take": [c for r in reqs if r["type"] == "all_of" for c in r["missing"]],
            "choices": [r for r in reqs if r["type"] == "one_of" and not r["complete"]],
            "slots": [r for r in reqs if r["type"] in ("n_from_depts", "credits_from") and not r["complete"]],
            "passed": sorted(done), "credits_earned": earned,
            "credits_left": max(0.0, float(audit.get("total_credits") or 0) - earned),
            "upper_done": upper,
            "upper_left": max(0, int(audit.get("min_upper_level_courses") or 0) - upper)}


def retakes(transcript, cg):
    passed = set(passed_courses(transcript))
    low = any(v is not None and v < LOW_CGPA for v in (cg["cgpa"], cg["major_cgpa"]))
    out = []
    for r in transcript.get("courses", []):
        code, g = norm(r.get("code")), str(r.get("grade") or "").upper()
        if code and g == "F" and code not in passed:
            out.append({"code": code, "grade": g, "why": "failed — retake if it is required"})
        elif code and low and g.startswith("D"):
            out.append({"code": code, "grade": g, "why": "low grade; a retake would raise your CGPA (check FCCU retake policy)"})
    return out


# ====================================================== prerequisites
def parse_prereq(text):
    """'COMP 102 and (COMP 111 or MATH 101)' -> AND/OR tree. 'None' -> no prerequisite."""
    text = (text or "").strip()
    approval = bool(re.search(r"equivalent|consent|permission|approval|instructor", text, re.I))
    tokens, s, i = [], text.upper(), 0
    while i < len(s):
        m = CODE_RE.match(s, i)
        if m:
            tokens.append(f"{m.group(1)} {m.group(2)}"); i = m.end(); continue
        w = re.match(r"[A-Z]+", s[i:])
        if w and (i == 0 or not s[i - 1].isalpha()):
            if w.group(0) in ("AND", "OR"):
                tokens.append(w.group(0))
            i += len(w.group(0)); continue
        if s[i] in "(),&/;":
            tokens.append({"(": "(", ")": ")", ",": "AND", "&": "AND", ";": "AND", "/": "OR"}[s[i]])
        i += 1
    clean = []
    for t in tokens:
        if t in ("AND", "OR") and (not clean or clean[-1] in ("AND", "OR", "(")):
            continue
        clean.append(t)
    while clean and clean[-1] in ("AND", "OR"):
        clean.pop()
    pos = 0

    def p_or():
        nonlocal pos
        args = [p_and()]
        while pos < len(clean) and clean[pos] == "OR":
            pos += 1; args.append(p_and())
        return args[0] if len(args) == 1 else {"op": "OR", "args": args}

    def p_and():
        nonlocal pos
        args = [p_atom()]
        while pos < len(clean) and clean[pos] == "AND":
            pos += 1; args.append(p_atom())
        return args[0] if len(args) == 1 else {"op": "AND", "args": args}

    def p_atom():
        nonlocal pos
        if pos >= len(clean):
            return {"op": "NONE"}
        t = clean[pos]; pos += 1
        if t == "(":
            node = p_or()
            if pos < len(clean) and clean[pos] == ")":
                pos += 1
            return node
        return {"op": "NONE"} if t == ")" else {"course": t}

    return {"tree": p_or() if clean else {"op": "NONE"}, "approval": approval}


def met(tree, passed):
    if not tree or tree.get("op") == "NONE":
        return True
    if "course" in tree:
        return tree["course"] in passed
    res = [met(a, passed) for a in tree["args"]]
    return all(res) if tree["op"] == "AND" else any(res)


def codes_in(tree):
    if not tree or tree.get("op") == "NONE":
        return set()
    if "course" in tree:
        return {tree["course"]}
    return set().union(*(codes_in(a) for a in tree["args"]))


def missing_for(tree, passed):
    if met(tree, passed):
        return set()
    if "course" in tree:
        return {tree["course"]}
    if tree["op"] == "AND":
        return set().union(*(missing_for(a, passed) for a in tree["args"]))
    return min((missing_for(a, passed) for a in tree["args"]), key=len)


def with_sequence(code, tree):
    for first, second in SEQUENCED:
        if code == second:
            return {"course": first} if tree.get("op") == "NONE" else {"op": "AND", "args": [tree, {"course": first}]}
    return tree


def chain_depth(code, trees, passed, seen=frozenset()):
    if code in seen:
        return 0
    need = missing_for(trees.get(code, {"op": "NONE"}), passed)
    return 0 if not need else 1 + max(chain_depth(p, trees, passed, seen | {code}) for p in need)


# ====================================================== 2. PACE
def next_term(term, summer):
    y, s = int(term[:4]), term[4:]
    order = ["SP", "SU", "FA"] if summer else ["SP", "FA"]
    if s not in order:
        s = "SP"
    i = order.index(s)
    return f"{y + 1}{order[0]}" if i == len(order) - 1 else f"{y}{order[i + 1]}"


def term_name(t):
    return {"SP": "Spring", "SU": "Summer", "FA": "Fall"}.get(t[4:], t[4:]) + " " + t[:4] if len(t) == 6 else t


# ====================================================== 3. ELIGIBILITY + RANKING
def catalog_from_sections(sections):
    cat = {}
    for s in sections:
        c = cat.setdefault(s["code"], {"code": s["code"], "title": s["title"], "credits": s["credits"] or 0,
                                        "sections": [], "detail": s.get("detail")})
        cat[s["code"]]["sections"].append(s)
    return cat


def candidates(g, catalog):
    """Offered courses that fill a remaining requirement: required / choice / slot."""
    must = set(g["must_take"])
    choice_of = {c: r["id"] for r in g["choices"] for c in r["options"]}
    out = []
    for code, c in catalog.items():
        if code in g["passed"]:
            continue
        if code in must:
            kind = "required"
            fills = next(r["group"] for r in g["requirements"] if code in r.get("missing", []))
        elif code in choice_of:
            kind, fills = "choice", next(r["group"] for r in g["choices"] if r["id"] == choice_of[code])
        else:
            slot = next((s for s in g["slots"] if dept(code) in s.get("depts", [])
                         and float(c["credits"] or 0) >= float(s.get("min_credits") or 0)), None)
            if not slot:
                continue
            kind, fills = "slot", slot["group"]
        out.append({**c, "kind": kind, "fills": fills})
    return out


def difficulty(c, grade_points, prereq_tree):
    lvl = {100: .1, 200: .35, 300: .6, 400: .85}.get(level(c["code"]), .5)
    has_lab = any(len(s["meetings"]) > 1 for s in c["sections"])
    base = 0.6 * lvl + 0.2 * has_lab + 0.2 * (float(c["credits"] or 0) >= 4)
    pre = [grade_points[p] for p in codes_in(prereq_tree) if p in grade_points]
    ready = sum(pre) / len(pre) / 4 if pre else None
    personal = min(1, max(0, base - 0.15 * (((ready if ready is not None else .75) - .75) / .25)))
    return round(personal, 3), ready


# career interests -> words looked for in course titles (only used to order ELECTIVE / free-choice courses)
INTERESTS = {
    "AI & Data Science": ["artificial intelligence", "machine learning", "data", "neural", "deep learning", "vision",
                          "language processing", "mining", "statistic", "analytics", "intelligent"],
    "Software Engineering": ["software", "engineering", "design", "testing", "project", "object", "development"],
    "Cybersecurity & Networks": ["security", "network", "cryptograph", "forensic", "wireless", "distributed"],
    "Web & Mobile": ["web", "mobile", "internet", "app", "interaction", "user interface", "cloud"],
    "Systems & Cloud": ["operating", "system", "cloud", "parallel", "distributed", "architecture", "embedded"],
    "Theory & Research": ["theory", "algorithm", "automata", "computation", "complexity", "numerical", "research"],
    "Business & Entrepreneurship": ["business", "management", "entrepreneur", "marketing", "economics", "finance"],
}


def interest_match(title, interests):
    t = (title or "").lower()
    return [i for i in interests or [] if any(k in t for k in INTERESTS.get(i, []))]


def rank(cands, g, prefs, grade_points, prereqs):
    target = DIFFICULTY_TARGET.get(prefs.get("difficulty") or "balanced", .5)
    remaining_trees = {c: with_sequence(c, prereqs.get(c, {"op": "NONE"})) for c in g["must_take"]}
    out = []
    for c in cands:
        unlocks = [x for x, t in remaining_trees.items() if c["code"] in codes_in(t)]
        tree = with_sequence(c["code"], prereqs.get(c["code"], {"op": "NONE"}))
        diff, ready = difficulty(c, grade_points, tree)
        urgency = (1.0 if c["kind"] in ("required", "choice") else 0.4) + 0.15 * min(len(unlocks), 3)
        reasons = ["required for graduation" if c["kind"] == "required" else
                   f"fills: {c['fills']}" if c["kind"] == "choice" else f"counts toward: {c['fills']}"]
        if unlocks:
            reasons.append("unlocks " + ", ".join(sorted(unlocks)))
        if ready is not None and ready >= .85:
            reasons.append("you did well in its prerequisites")
        elif ready is not None and ready < .6:
            reasons.append("its prerequisites were tough for you — plan extra study time")
        score = .5 * urgency + .2 * (ready if ready is not None else .75) + .3 * (1 - abs(diff - target))
        if c["code"] in (prefs.get("electives") or []):
            score += .5
            reasons.append("one of your chosen electives")
        liked = interest_match(c.get("title"), prefs.get("interests"))
        if liked and c["kind"] == "slot":
            score += .25
            reasons.append("fits your interest: " + ", ".join(liked))
        out.append({**c, "score": round(score, 4), "difficulty": diff, "hard": diff >= HARD_AT, "reasons": reasons})
    return sorted(out, key=lambda x: x["score"], reverse=True)


# ====================================================== 4. TIMETABLE
def clash(a, b):
    if not a.get("start") or not b.get("start") or not set(a["days"]) & set(b["days"]):
        return False
    return to_min(a["start"]) < to_min(b["end"]) and to_min(b["start"]) < to_min(a["end"])


def fits_prefs(section, prefs):
    nb, na, off = to_min(prefs.get("no_before")), to_min(prefs.get("no_after")), set(prefs.get("days_off") or [])
    for m in section["meetings"]:
        if not m.get("start"):
            continue
        if off & set(m["days"]) or (nb is not None and to_min(m["start"]) < nb) or (na is not None and to_min(m["end"]) > na):
            return False
    return True


def build_timetables(ranked, g, credits_target, prefs, k=3, max_nodes=60000):
    hard_cap = HARD_PER_TERM.get(prefs.get("difficulty") or "balanced", 2)
    lo, hi = max(1, credits_target - 3), credits_target
    caps = {}
    for r in g["requirements"]:
        if r["type"] == "n_from_depts":
            caps[r["group"]] = ("count", r["count_left"])
        elif r["type"] == "credits_from":
            caps[r["group"]] = ("credits", r["credits_left"])
        elif r["type"] == "one_of":
            caps[r["group"]] = ("count", 0 if r["complete"] else 1)
    pool = []
    for c in ranked[:16]:
        secs = [s for s in c["sections"] if (s.get("available") or 0) > 0 and fits_prefs(s, prefs)]
        if secs:
            pool.append({**c, "sections": secs})
    found, best_partial, nodes = [], (0, 0, []), 0

    def cap_ok(c, chosen):
        if c["kind"] == "required":
            return True
        kind, cap = caps.get(c["fills"], ("count", 99))
        same = [x for x in chosen if x[0]["fills"] == c["fills"]]
        return len(same) < cap if kind == "count" else sum(float(x[0]["credits"]) for x in same) < cap

    def dfs(i, chosen, credits, score, hard):
        nonlocal nodes, best_partial
        nodes += 1
        if nodes > max_nodes:
            return
        if lo <= credits <= hi:
            found.append((credits, score, list(chosen)))
        if (credits, score) > best_partial[:2]:
            best_partial = (credits, score, list(chosen))
        if i >= len(pool) or credits >= hi:
            return
        c = pool[i]
        cr = float(c["credits"] or 0)
        if credits + cr <= hi and cap_ok(c, chosen) and hard + c["hard"] <= hard_cap:
            taken = [m for _, s in chosen for m in s["meetings"]]
            for s in c["sections"]:
                if not any(clash(m, n) for m in s["meetings"] for n in taken):
                    chosen.append((c, s))
                    dfs(i + 1, chosen, credits + cr, score + c["score"], hard + c["hard"])
                    chosen.pop()
        dfs(i + 1, chosen, credits, score, hard)

    dfs(0, [], 0.0, 0.0, 0)
    found.sort(key=lambda x: (x[0], x[1]), reverse=True)
    plans, seen = [], set()
    for _cr, score, chosen in found:
        key = frozenset(c["code"] for c, _ in chosen)
        if key not in seen:
            seen.add(key); plans.append(_fmt(chosen))
        if len(plans) == k:
            break
    out = {"plans": plans, "range": [lo, hi]}
    if not plans:
        out["partial"] = _fmt(best_partial[2])
        out["message"] = (f"Couldn't reach {lo}–{hi} credits with open, clash-free sections "
                          f"(best found: {best_partial[0]:.0f} credits).")
    return out


def _fmt(chosen):
    courses = [{"code": c["code"], "title": c["title"], "credits": c["credits"], "section": s["section"],
                "instructor": s.get("instructor"), "available": s.get("available"), "meetings": s["meetings"],
                "kind": c["kind"], "fills": c["fills"], "hard": c["hard"], "reasons": c["reasons"]} for c, s in chosen]
    return {"courses": courses, "total_credits": sum(float(c["credits"]) for c in courses),
            "hard_count": sum(c["hard"] for c in courses)}


def validate(plan, catalog, passed, prereqs, max_load=MAX_LOAD):
    issues = []
    cs = plan["courses"]
    for c in cs:
        cat = catalog.get(c["code"])
        sec = next((s for s in (cat or {}).get("sections", []) if s["section"] == c["section"]), None)
        if not sec:
            issues.append(f"{c['code']} {c['section']} is not offered")
        elif (sec.get("available") or 0) <= 0:
            issues.append(f"{c['code']} {c['section']} is full")
        if not met(with_sequence(c["code"], prereqs.get(c["code"], {"op": "NONE"})), passed):
            issues.append(f"{c['code']}: prerequisite not met")
    for i, a in enumerate(cs):
        for b in cs[i + 1:]:
            if any(clash(m, n) for m in a["meetings"] for n in b["meetings"]):
                issues.append(f"time clash: {a['code']} and {b['code']}")
    if plan["total_credits"] > max_load:
        issues.append(f"{plan['total_credits']:.0f} credits is above your {max_load} credit hours")
    warnings = [f"{c['code']} {c['section']} has only {c['available']} seat(s) left — register early"
                for c in cs if c.get("available") is not None and c["available"] <= 2]
    return {"ok": not issues, "issues": issues, "warnings": warnings}


def remaining_items(g, chosen):
    """What is still left after the chosen next-semester option: real codes + generic slots."""
    planned = {c["code"] for c in chosen["courses"]}
    items = [{"code": c, "kind": "required"} for c in g["must_take"] if c not in planned]
    for r in g["choices"]:
        if not any(c["fills"] == r["group"] for c in chosen["courses"]):
            items.append({"code": "one of " + " / ".join(r["options"]), "kind": "choice", "options": r["options"]})
    for s in g["slots"]:
        taken = [c for c in chosen["courses"] if c["fills"] == s["group"]]
        if s["type"] == "n_from_depts":
            n = max(0, s["count_left"] - len(taken))
            items += [{"code": f"{s['group']} course ({', '.join(s['depts'][:5])})", "kind": "slot",
                       "credits": max(3, s["min_credits"] or 0)} for _ in range(n)]
        else:
            left = s["credits_left"] - sum(float(c["credits"]) for c in taken)
            while left > 0:
                items.append({"code": f"{s['group']} ({', '.join(s['depts'])})", "kind": "slot", "credits": 3}); left -= 3
    return items


def check_future(semesters, items, passed, prereqs, credits_of, caps):
    """Rules check for a future plan (from Gemma or the rules): known items only, each once, prerequisites
    taken in an EARLIER semester, credits within that semester's limit. Returns list of problems."""
    avail = {}
    for i in items:
        avail[i["code"]] = avail.get(i["code"], 0) + 1
    used, have, issues = {}, set(passed), []
    for k, sem in enumerate(semesters):
        cr = 0.0
        for code in sem["courses"]:
            if code not in avail:
                issues.append(f"{code} is not a remaining requirement"); continue
            used[code] = used.get(code, 0) + 1
            if used[code] > avail[code]:
                issues.append(f"{code} listed too many times"); continue
            if not code.startswith("one of") and code in prereqs and not met(with_sequence(code, prereqs[code]), have):
                issues.append(f"{code} placed before its prerequisite")
            cr += credits_of(code)
        if cr > caps[k]:
            issues.append(f"{sem['name']}: {cr:.0f} credits is above {caps[k]}")
        have |= set(sem["courses"])
    return issues


def rules_future(items, passed, prereqs, credits_of, terms, caps):
    """Fallback / baseline future plan: earliest semester whose prerequisites are met, within the credit cap."""
    todo, have, out = [i["code"] for i in items], set(passed), []
    for t, cap in zip(terms, caps):
        sem, cr = [], 0.0
        for code in list(todo):
            ok = code.startswith("one of") or code not in prereqs or met(with_sequence(code, prereqs[code]), have)
            if ok and cr + credits_of(code) <= cap:
                sem.append(code); cr += credits_of(code); todo.remove(code)
        have |= set(sem)
        out.append({"term": t, "name": term_name(t), "courses": sem, "credits": cr})
    return out, todo


def analyse(audit, transcript):
    g = gap(audit, transcript)
    cg = cgpa(transcript, audit)
    return {"gap": g, "cgpa": cg, "retakes": retakes(transcript, cg)}


# ====================================================== student questions (MCQ) → feasibility
def deficiency_status(audit, transcript, answer=None):
    """'detected' if the transcript shows MATH 101/102, else the student's answer ('yes'/'no'), else 'ask'."""
    d = audit.get("deficiency") or {}
    courses = d.get("courses") or []
    if not courses:
        return {"applies": False, "status": "none", "courses": []}
    taken = {norm(r.get("code")) for r in transcript.get("courses", [])}
    if taken & set(courses):
        return {"applies": True, "status": "detected", "courses": courses, "total_credits": d.get("total_credits"),
                "note": d.get("note", ""), "found": sorted(taken & set(courses))}
    if answer in ("yes", "no"):
        return {"applies": answer == "yes", "status": "answered", "courses": courses,
                "total_credits": d.get("total_credits"), "note": d.get("note", "")}
    return {"applies": None, "status": "ask", "courses": courses, "total_credits": d.get("total_credits"),
            "note": d.get("note", "")}


def effective_audit(audit, transcript, answers):
    """Audit with the deficiency courses (MATH 101, MATH 102) added when they apply (medical / pre-medical
    background). The degree total does NOT change: it stays the catalog total unless the student set their own."""
    answers = answers or {}
    bg = answers.get("background")
    ds = deficiency_status(audit, transcript, {"medical": "yes", "computer": "no"}.get(bg, answers.get("deficiency")))
    if answers.get("total_credits"):
        audit = {**audit, "total_credits": int(answers["total_credits"])}
    if answers.get("urdu_included") == "no":          # Urdu exempt: drop it, add the student's replacement course
        reqs = [{**r, "courses": [c for c in r.get("courses", []) if not c.startswith("URDU ")]}
                if r.get("type") in ("all_of", "one_of") else r for r in audit["requirements"]]
        reqs = [r for r in reqs if r.get("type") not in ("all_of", "one_of") or r["courses"]]
        if answers.get("urdu_replacement"):
            reqs.append({"group": "Urdu replacement (humanities)", "type": "all_of",
                         "courses": [answers["urdu_replacement"]], "note": "Urdu exempt"})
        audit = {**audit, "requirements": reqs}
    if not ds["applies"]:
        return audit, ds
    a = {**audit, "requirements": list(audit["requirements"]) +
         [{"group": "Deficiency courses", "type": "all_of", "courses": ds["courses"], "note": ds.get("note", "")}]}
    return a, ds


def urdu_codes(audit):
    """URDU courses the catalog requires (students exempt from Urdu replace them with another humanities course)."""
    return sorted({c for r in audit.get("requirements", []) if r.get("type") in ("all_of", "one_of")
                   for c in r.get("courses", []) if c.startswith("URDU ")})


def elective_options(audit, transcript, info):
    """Courses a student can pick as major electives: portal courses in the elective departments that the
    catalog doesn't already require and the student hasn't passed. info = {code: {title, credits}}."""
    el = [r for r in audit.get("requirements", []) if r.get("type") == "credits_from"]
    depts = {d for r in el for d in r.get("depts", [])}
    required = {c for r in audit.get("requirements", []) for c in r.get("courses", [])}
    taken = {norm(r.get("code")) for r in transcript.get("courses", [])
             if str(r.get("status", "")) in ("completed", "in_progress", "registered")}
    opts = [{"code": c, "title": v.get("title", ""), "credits": v.get("credits")} for c, v in info.items()
            if c.split()[0] in depts and c not in required and c not in taken]
    return {"credits": sum(int(r.get("credits") or 0) for r in el), "depts": sorted(depts),
            "courses": sorted(opts, key=lambda x: x["code"])}


def semesters_done(transcript):
    """Regular semesters with grades (in-progress and registered terms don't count yet)."""
    terms = {str(r.get("term") or "").strip() for r in transcript.get("courses", [])
             if str(r.get("grade", "")).upper() not in IN_PROGRESS_GRADES}
    return len({t for t in terms if t and "summer" not in t.lower() and not t.upper().endswith("SU")})


def term_sequence(start, regular_count, summer):
    """Terms from `start` covering `regular_count` regular semesters (summers in between when chosen)."""
    out, t, reg = [], start, 0
    while reg < regular_count:
        out.append(t)
        reg += t[4:] != "SU"
        t = next_term(t, summer)
    return out


def feasibility(credits_left, answers, start_term, normal_max=17):
    """answers: credits, current_semester, target_semesters, use_summer, summer_credits, danger_choice,
    overload_credits. Decides the credit load of every remaining term."""
    load = int(answers.get("credits") or 17)
    cur = int(answers.get("current_semester") or 1)
    target = int(answers.get("target_semesters") or 8)
    summer = answers.get("use_summer") == "yes"
    s_cr = int(answers.get("summer_credits") or 6) if summer else 0
    n_reg = max(1, target - cur + 1)

    def capacity(n, per):
        ts = term_sequence(start_term, n, summer)
        n_sum = sum(1 for x in ts if x[4:] == "SU")
        return n * per + n_sum * s_cr, ts, n_sum

    cap, terms, n_sum = capacity(n_reg, load)
    out = {"credits_left": credits_left, "load": load, "summer_credits": s_cr, "target_semesters": target,
           "current_semester": cur, "semesters_left": n_reg, "capacity": cap}
    if credits_left <= cap:
        out.update(danger=False, final_target=target, terms=terms,
                   message=f"You can finish in {target} semesters at {load} credit hours per semester"
                           + (f" plus {s_cr} in summers." if summer else "."))
    else:
        need = math.ceil((credits_left - n_sum * s_cr) / n_reg)
        extra = 0
        while capacity(n_reg + extra, load)[0] < credits_left and extra < 8:
            extra += 1
        # more credit hours within the normal limit is not an overload; overload = above the normal limit
        out.update(danger=True, credits_needed=need, normal_max=normal_max,
                   increase_to=need if need <= normal_max else None,
                   overload_needed=need if normal_max < need <= OVERLOAD_MAX else None,
                   overload_options=list(range(need, OVERLOAD_MAX + 1)) if normal_max < need <= OVERLOAD_MAX else [],
                   extra_semesters=extra, extra_target=target + extra,
                   message=f"At {load} credit hours you cannot finish in {target} semesters "
                           f"({credits_left:.0f} credits left, room for {cap:.0f}).")
        choice = answers.get("danger_choice")
        if choice == "increase" and need <= normal_max:
            out.update(load=need, final_target=target, terms=terms, chosen="increase")
        elif choice == "overload" and normal_max < need <= OVERLOAD_MAX:
            load = max(need, int(answers.get("overload_credits") or need))
            out.update(load=load, final_target=target, terms=terms, chosen="overload")
        elif choice == "extra":
            out.update(final_target=target + extra, terms=capacity(n_reg + extra, load)[1], chosen="extra")
        else:
            out.update(final_target=None, terms=terms, chosen=None)
    out["caps"] = [s_cr if t[4:] == "SU" else out["load"] for t in out["terms"]]
    return out


# ====================================================== next semester: 3 options
def make_options(audit, transcript, answers, term, sections, detail_fn):
    """3 clash-free options for `term` (remaining + offered + open seats) at the student's credit hours."""
    return timetable_options(find_eligible(audit, transcript, answers, term, sections, detail_fn))


def find_eligible(audit, transcript, answers, term, sections, detail_fn):
    """Step 1 of planning: remaining courses that are offered in `term`, have their prerequisites met and open
    seats — ranked — plus the blocked ones with the reason. Returns a working state for timetable_options()."""
    audit, ds = effective_audit(audit, transcript, answers)
    a = analyse(audit, transcript)
    g = a["gap"]
    f = feasibility(g["credits_left"], answers, term, int(answers.get("normal_max") or 17))
    catalog = catalog_from_sections(sections)
    cands = candidates(g, catalog)
    gp = {norm(r["code"]): float(r["grade_points"]) for r in transcript.get("courses", [])
          if norm(r.get("code")) and r.get("grade_points") not in (None, "")}
    prereqs, notes = {}, {}

    def load_prereq(c):
        if c["code"] in prereqs or not c.get("detail"):
            return
        try:
            d = detail_fn(c["detail"])
            txt = d.get("prerequisite") or ""
            prereqs[c["code"]] = parse_prereq("" if txt.lower() == "none" else txt)["tree"]
            notes[c["code"]] = txt or "None"
        except Exception:  # noqa: BLE001 — one missing detail must not stop planning
            prereqs[c["code"]] = {"op": "NONE"}; notes[c["code"]] = "could not read"

    for c in cands:
        if c["kind"] != "slot":
            load_prereq(c)
    prefs = {"difficulty": answers.get("difficulty") or "balanced", "interests": answers.get("interests") or [],
             "electives": answers.get("electives") or []}
    for c in [x for x in rank(cands, g, prefs, gp, prereqs) if x["kind"] == "slot"][:12]:
        load_prereq(c)

    passed = set(g["passed"])
    eligible, blocked = [], []
    for c in cands:
        tree = with_sequence(c["code"], prereqs.get(c["code"], {"op": "NONE"}))
        if c["kind"] == "slot" and c["code"] not in prereqs:
            continue
        if not met(tree, passed):
            blocked.append({"code": c["code"], "title": c["title"],
                            "why": "missing prerequisite: " + ", ".join(sorted(missing_for(tree, passed)))})
        elif not any((s.get("available") or 0) > 0 for s in c["sections"]):
            blocked.append({"code": c["code"], "title": c["title"], "why": "all sections full"})
        else:
            eligible.append(c)
    target = f["caps"][0] if f["caps"] else int(answers.get("credits") or 17)
    target = int(min(target, math.ceil(g["credits_left"]))) or target      # don't aim above what's left
    ranked = rank(eligible, g, prefs, gp, prereqs)
    failed_before = {norm(r.get("code")) for r in transcript.get("courses", [])
                     if str(r.get("grade", "")).upper() in ("F", "WF", "NC", "U")}
    for r in ranked:
        if r["code"] in failed_before:
            r["reasons"].insert(0, "repeat: you didn't pass this before")
    return {"analysis": a, "gap": g, "deficiency": ds, "feasibility": f, "term": term, "catalog": catalog,
            "passed": passed, "prereqs": prereqs, "notes": notes, "prefs": prefs, "target": target,
            "ranked": ranked, "blocked": blocked}


def timetable_options(st, exclude=()):
    """Step 2 of planning: up to 3 clash-free timetables from find_eligible()'s ranked courses.
    `exclude`: course codes the reviewer took out (e.g. a section that filled up)."""
    g, prefs, target, catalog = st["gap"], st["prefs"], st["target"], st["catalog"]
    ranked = [r for r in st["ranked"] if r["code"] not in set(exclude)]
    tt = build_timetables(ranked, g, target, prefs)
    if not tt["plans"]:                                    # retry without the hard-course cap
        tt = build_timetables(ranked, g, target, {**prefs, "difficulty": "challenging"})
    options = tt["plans"] or ([tt["partial"]] if tt.get("partial", {}).get("courses") else [])
    for o in options:
        o["validation"] = validate(o, catalog, st["passed"], st["prereqs"], max_load=target)
    credits = {c: float(v["credits"] or 3) for c, v in catalog.items()}
    term = st["term"]
    return {**st["analysis"], "deficiency": st["deficiency"], "feasibility": st["feasibility"], "term": term,
            "term_name": term_name(term), "credit_target": target, "options": options,
            "message": tt.get("message"), "blocked": st["blocked"],
            "not_offered": [c for c in g["must_take"] if c not in catalog], "prerequisites_read": st["notes"],
            "eligible": [{"code": r["code"], "title": r["title"], "credits": r["credits"], "kind": r["kind"],
                          "fills": r["fills"], "reasons": r["reasons"],
                          "open_sections": sum(1 for s in r["sections"] if (s.get("available") or 0) > 0)}
                         for r in ranked],
            "context": {"prereqs": st["prereqs"], "credits": credits}}


def future_plan(plan, chosen_index, suggest_fn=None):
    """After the student picks an option: subjects-only plan for every later semester.
    suggest_fn(items, terms, caps, passed, prereq_text) -> Gemma's semesters; checked by rules, else rules plan."""
    g, f, ctx = plan["gap"], plan["feasibility"], plan["context"]
    chosen = plan["options"][chosen_index]
    items = remaining_items(g, chosen)
    passed = set(g["passed"]) | {c["code"] for c in chosen["courses"]}
    prereqs = ctx["prereqs"]
    slot_cr = {i["code"]: i.get("credits", 3) for i in items if i["kind"] == "slot"}
    credits_of = lambda c: float(slot_cr.get(c) or ctx["credits"].get(c) or 3)
    terms, caps = f["terms"][1:], f["caps"][1:]
    if not terms:                                          # target already reached: keep adding regular terms
        terms = [next_term(plan["term"], False)]
        caps = [f["load"]]
    while sum(caps) < sum(credits_of(i["code"]) for i in items) and len(terms) < 12:
        terms.append(next_term(terms[-1], False)); caps.append(f["load"])
    base, left = rules_future(items, passed, prereqs, credits_of, terms, caps)
    source, issues, sems = "rules", [], base
    if suggest_fn:
        try:
            got = suggest_fn(items, terms, caps, sorted(passed),
                             {c: t for c, t in plan.get("prerequisites_read", {}).items()})
            sems_g = [{"term": t, "name": term_name(t), "courses": list(s)} for t, s in zip(terms, got)]
            issues = check_future(sems_g, items, passed, prereqs, credits_of, caps)
            placed = sum(len(s["courses"]) for s in sems_g)
            if not issues and placed == len(items):
                sems, source = sems_g, "gemma"
        except Exception as e:  # noqa: BLE001
            issues = [f"Gemma could not suggest a plan ({e})"]
    for s in sems:
        s["credits"] = sum(credits_of(c) for c in s["courses"])
        s["items"] = [{"code": c, "credits": credits_of(c)} for c in s["courses"]]
    sems = [s for s in sems if s["courses"]]
    return {"chosen": chosen, "semesters": sems, "source": source, "gemma_issues": issues,
            "unplaced": left if source == "rules" else [],
            "graduates": sems[-1]["name"] if sems else plan["term_name"]}


# ====================================================== progress dashboard (My Degree page)
def progress(audit, transcript, info=None):
    """Everything the progress dashboard shows: each requirement group with its completed and remaining
    courses and credit hours. info = {code: {"title", "credits"}} from the live catalog (for remaining courses)."""
    info = info or {}
    a = analyse(audit, transcript)
    g, done = a["gap"], passed_courses(transcript)

    def item(code, status, kind="course", label=None, credits=None):
        row = done.get(code) if code else None
        live = info.get(code, {}) if code else {}
        cr = credits if credits is not None else (_earned(row) if row else live.get("credits"))
        if row and status == "completed" and str(row.get("grade", "")).upper() in IN_PROGRESS_GRADES:
            status = "registered" if str(row.get("grade", "")).upper() == "REG" else "in_progress"
        return {"code": code, "title": label or (row or {}).get("title") or live.get("title") or "",
                "credits": float(cr) if cr not in (None, "") else 3.0, "estimated": cr in (None, ""),
                "grade": (row or {}).get("grade", ""), "status": status, "kind": kind}

    groups, used = [], set()
    for r in g["requirements"]:
        items = [item(c, "completed") for c in r["done"]]
        used |= set(r["done"])
        if r["type"] == "all_of":
            items += [item(c, "remaining") for c in r["missing"]]
        elif r["type"] == "one_of" and not r["complete"]:
            first = r["options"][0] if r["options"] else None
            items.append(item(first, "remaining", "choice", label="One of: " + " / ".join(r["options"])) | {"code": None})
        elif r["type"] == "n_from_depts":
            for _ in range(max(0, r["count_left"])):
                items.append(item(None, "remaining", "slot", f"Any course from {', '.join(r['depts'])}",
                                  credits=max(3, r.get("min_credits") or 0)) | {"estimated": True})
        elif r["type"] == "credits_from":
            for _ in range(math.ceil(r["credits_left"] / 3)):
                items.append(item(None, "remaining", "slot", f"Elective from {', '.join(r['depts'])}", credits=3)
                             | {"estimated": True})
        done_cr = sum(i["credits"] for i in items if i["status"] == "completed")
        groups.append({"order": int(r["id"][1:]), "group": r["group"], "type": r["type"], "note": r.get("note", ""), "items": items,
                       "done": sum(i["status"] == "completed" for i in items), "total": len(items),
                       "credits_done": done_cr, "credits_total": sum(i["credits"] for i in items),
                       "complete": r["complete"]})

    groups.sort(key=lambda x: x["order"])               # same order as the audit sheet
    extra = [item(c, "completed", "extra") for c in done if c not in used]
    attempts = [{"code": norm(r.get("code")), "title": r.get("title", ""), "grade": str(r.get("grade", "")).upper(),
                 "term": r.get("term", "")} for r in transcript.get("courses", [])
                if str(r.get("grade", "")).upper() in NOT_PASSED and norm(r.get("code"))]
    all_items = [i for gr in groups for i in gr["items"]]
    total_cr = float(audit.get("total_credits") or 0)
    ip_cr = sum(_earned(r) for r in done.values() if str(r.get("grade", "")).upper() in IN_PROGRESS_GRADES)
    earned = g["credits_earned"] - ip_cr
    return {"totals": {"required_credits": total_cr, "earned_credits": earned,
                       "remaining_credits": max(0.0, total_cr - earned), "in_progress_credits": ip_cr,
                       "courses_in_progress": sum(i["status"] == "in_progress" for gr in groups for i in gr["items"]),
                       "courses_registered": sum(i["status"] == "registered" for gr in groups for i in gr["items"]),
                       "percent": round(100 * earned / total_cr) if total_cr else 0,
                       "courses_total": len(all_items),
                       "courses_done": sum(i["status"] == "completed" for i in all_items),
                       "courses_left": sum(i["status"] == "remaining" for i in all_items),
                       "remaining_listed_credits": sum(i["credits"] for i in all_items if i["status"] == "remaining"),
                       "upper_done": g["upper_done"], "upper_needed": int(audit.get("min_upper_level_courses") or 0)},
            "cgpa": a["cgpa"], "retakes": a["retakes"], "groups": groups, "extra": extra, "attempts": attempts,
            "program": audit.get("program", ""), "catalog_year": audit.get("catalog_year", "")}
