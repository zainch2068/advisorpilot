"""FCCU Course Advisor — backend server.   Run from the project folder:  python run.py

Flow: sign up / log in -> 1 your courses (picked from the course list, validated, saved) -> 2 department +
catalog (degree-audit PDF from fccollege.edu.pk, read by rules, each student confirms their own copy) ->
3 plan settings (MCQ) -> remaining courses -> next term from the LIVE portal: 3 clash-free options -> pick one ->
later semesters. Eligibility, credits and clashes are decided by rules; Gemma only explains and personalises.
"""
import functools
import http.server
import json
import threading
import time
import webbrowser
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import audit_site
import db
import gemma
import planner
import advice
import compare
import records
from portal import PORTAL, cached_detail, course_info

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"          # html, css, js
PORT = 8000

PUBLIC_GET = {"/api/terms", "/api/departments", "/api/sections", "/api/detail", "/api/ollama", "/api/catalogs"}
PUBLIC_POST = {"/api/signup", "/api/login"}


def log(msg):
    print(f"[{datetime.now():%H:%M:%S}] {msg}")


# browser closed the connection (page refreshed / left while waiting) — harmless, so not logged
GONE = (ConnectionAbortedError, ConnectionResetError, BrokenPipeError)

class Handler(http.server.SimpleHTTPRequestHandler):
    def handle(self):
        try:
            super().handle()
        except GONE:
            pass

    def log_message(self, fmt, *args):
        pass

    def send_json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        try:
            self.end_headers()
            self.wfile.write(body)
        except GONE:            # the browser left or refreshed before the answer was ready — nothing to send to
            self.close_connection = True

    def token(self):
        h = self.headers.get("Authorization", "")
        return h[7:] if h.startswith("Bearer ") else ""

    def body(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        if n > 25 * 1024 * 1024:
            raise ValueError("Request is too large (max 25 MB).")
        return json.loads(self.rfile.read(n) or b"{}")

    def route(self, method):
        u = urlparse(self.path)
        if method == "GET" and not u.path.startswith("/api/"):
            return super().do_GET()
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            body = self.body() if method == "POST" else {}
            user = db.user_for(self.token())
            public = PUBLIC_GET if method == "GET" else PUBLIC_POST
            if u.path not in public and not user:
                return self.send_json({"error": "Please log in.", "login": True}, 401)
            fn = ROUTES.get((method, u.path))
            if not fn:
                return self.send_json({"error": "unknown endpoint"}, 404)
            self.send_json(fn(user, q, body))
        except GONE:
            self.close_connection = True
        except Exception as e:  # noqa: BLE001 — every problem is shown in the page
            log(f"ERROR {u.path}: {e}")
            self.send_json({"error": str(e)}, 400)

    def do_GET(self):
        self.route("GET")

    def do_POST(self):
        self.route("POST")


# ================================================================ live portal (public)
def api_terms(user, q, b):
    f = PORTAL.page()
    return {"terms": f["selects"].get("empower_global_term_id", [])}


def api_departments(user, q, b):
    f = PORTAL.page(q["term"])
    return {"term": q["term"], "departments": [d for d in f["selects"].get("empower_global_dept_id", [])
                                                if d[0].upper() != "TEST"]}


def api_sections(user, q, b):
    secs = PORTAL.sections(q["term"], q.get("dept", ""), q.get("descr", ""))
    log(f"{q['term']} {q.get('dept') or 'ALL'}: {len(secs)} sections")
    return {"term": q["term"], "dept": q.get("dept", ""), "sections": secs}


def api_detail(user, q, b):
    return PORTAL.detail(q["cid"], q.get("fuseaction", "CourseCatalog"), q["token"])


def api_ollama(user, q, b):
    return gemma.ollama_status()


def api_warm(user, q, b):
    threading.Thread(target=gemma.warm_up, daemon=True).start()
    return {"ok": True}



# ================================================================ auth
def api_signup(user, q, b):
    db.create_user(b.get("username", ""), b.get("password", ""), b.get("name", ""))
    return {"token": db.login(b["username"], b["password"])}


def api_login(user, q, b):
    return {"token": db.login(b.get("username", ""), b.get("password", ""))}


def api_logout(user, q, b):
    db.logout(b.get("token", ""))
    return {"ok": True}


def api_me(user, q, b):
    return {"user": user, "setup": db.setup_status(user["user_id"])}


# ================================================================ 1. transcript
def api_courses(user, q, b):
    """Searchable course list for picking courses by hand: every course on the live portal (latest two regular
    terms, all departments) + the student's catalog courses."""
    try:
        ci = course_info(); info, terms = ci["map"], ci["terms"]
    except Exception as e:  # noqa: BLE001 — offline: catalog courses only
        log(f"course list unavailable: {e}"); info, terms = {}, []
    mine = set()
    cat = db.student_catalog(user["user_id"])
    if cat and cat.get("data"):
        mine = {c for r in cat["data"]["requirements"] for c in r.get("courses", [])}
    codes = sorted(set(info) | mine)
    return {"courses": [{"code": c, "title": (info.get(c) or {}).get("title", ""),
                         "credits": (info.get(c) or {}).get("credits"), "mine": c in mine} for c in codes],
            "from_terms": terms}


def api_transcript_paste(user, q, b):
    """Text copied from the portal's transcript page -> course rows for review (nothing is saved here, and the
    pasted text itself is never stored). Official titles and current-course credit hours come from the portal."""
    from records.paste import parse_paste
    text = str(b.get("text") or "")
    if len(text) > 300_000:
        raise ValueError("That's too much text — copy only the transcript page.")
    draft = parse_paste(text)
    try:
        info = course_info()["map"]
    except Exception as e:  # noqa: BLE001 — offline: keep the copied titles, student enters missing credits
        log(f"course list unavailable: {e}"); info = {}
    for r in draft["courses"]:
        official = (info.get(r["code"]) or {})
        if official.get("title") and len(official["title"]) >= len(r["title"]):
            r["title"] = official["title"]                # the page cuts long titles short
        if r["credits_attempted"] is None and r["grade"] in ("IP", "REG"):
            if official.get("credits"):
                r["credits_attempted"] = official["credits"]
            else:
                r["flags"].append("enter the credit hours")
    log(f"{user['username']}: pasted transcript — {len(draft['courses'])} rows"
        + (", totals match" if draft["totals_match"] else ""))
    return {"draft": draft}


def api_transcript_confirm(user, q, b):
    """Courses the student entered -> validated records (Pydantic + grading rules) -> saved."""
    recs, errors = records.finalize(b["data"].get("courses") or [], profile="fccu")
    if errors:
        raise ValueError("Please fix: " + " ".join(errors[:6]) + (" …" if len(errors) > 6 else ""))
    if not recs:
        raise ValueError("Add at least one course.")
    data = {"courses": [r.model_dump(mode="json") for r in recs], "profile": "fccu"}
    db.save_transcript(user["user_id"], data)
    return {"ok": True, "courses": len(recs)}


def api_transcript(user, q, b):
    return {"transcript": db.load_transcript(user["user_id"])}


# ================================================================ 2. department + catalog (degree audit)
def api_catalogs(user, q, b):
    return {"departments": audit_site.list_catalogs(force=q.get("refresh") == "1")}


def api_catalog_select(user, q, b):
    """Student picks a catalog. The PDF is downloaded and read only the first time anyone picks it (cached);
    every student gets their OWN copy to review and confirm — one student's edits never reach another."""
    url = b["url"]
    if not url.startswith("https://www.fccollege.edu.pk/"):
        raise ValueError("Catalog must come from fccollege.edu.pk.")
    cached = db.get_catalog(url=url)
    if cached:
        log(f"{user['username']}: catalog {cached['title']} already read — own copy for review")
    else:
        pdf = audit_site.fetch_pdf(url)
        data = audit_site.read_catalog(pdf)
        cid = db.save_catalog(b.get("department", ""), b.get("title", ""), audit_site.catalog_year(b.get("title", "")),
                              url, pdf, data, confirmed=False)
        cached = db.get_catalog(catalog_id=cid)
        log(f"{user['username']}: read catalog {b.get('title')} ({data['source']}, {len(data['requirements'])} groups)")
    db.link_catalog(user["user_id"], cached["catalog_id"], cached["data"])
    return {"catalog": db.student_catalog(user["user_id"]), "reused": False}


def api_catalog_confirm(user, q, b):
    mine = db.student_catalog(user["user_id"])
    if not mine or mine["catalog_id"] != int(b["catalog_id"]):
        raise ValueError("Choose the catalog again.")
    data = audit_site.clean_audit(b["data"])
    data["deficiency"] = b["data"].get("deficiency") or (mine["data"] or {}).get("deficiency")
    data["source"] = (mine["data"] or {}).get("source", "")
    data.pop("warnings", None)
    if not data["requirements"] or not data.get("total_credits"):
        raise ValueError("The catalog needs total credits and at least one requirement.")
    db.confirm_student_catalog(user["user_id"], data)       # saved to THIS student's account only
    return {"ok": True}


def api_catalog(user, q, b):
    return {"catalog": db.student_catalog(user["user_id"])}


# ================================================================ 3. questions + remaining
def _docs(user):
    t, c = db.load_transcript(user["user_id"]), db.student_catalog(user["user_id"])
    if not t:
        raise ValueError("Add and save your courses first (Setup, step 1).")
    if not c or not c["confirmed"]:
        raise ValueError("Choose and confirm your department catalog first.")
    maps = db.equivalencies(c["catalog_id"])
    t = {**t, "courses": compare.apply_equivalencies(t.get("courses", []), maps)}
    return c["data"], t


def _normal_max(user, audit):
    """Usual full load: CS 19, other departments 17 (the student still chooses)."""
    c = db.student_catalog(user["user_id"]) or {}
    return 19 if "computer" in (c.get("department", "") + audit.get("program", "")).lower() else 17


def api_questions(user, q, b):
    """Everything the MCQ page needs: detected values + current answers + feasibility check."""
    audit, tr = _docs(user)
    ans = db.load_answers(user["user_id"])
    ds = planner.deficiency_status(audit, tr, ans.get("deficiency"))
    eff, _ = planner.effective_audit(audit, tr, ans)
    g = planner.gap(eff, tr)
    done = planner.semesters_done(tr) or tr.get("semesters_completed") or 0
    nmax = _normal_max(user, audit)
    code = lambda t: (t.split()[1] + {"Spring": "SP", "Summer": "SU", "Fall": "FA", "Winter": "WI"}.get(t.split()[0], "")) if t else ""
    reg = sorted({r.get("term", "") for r in tr.get("courses", []) if str(r.get("grade", "")).upper() == "REG"})
    ipt = sorted({r.get("term", "") for r in tr.get("courses", []) if str(r.get("grade", "")).upper() == "IP"})
    from records.paste import term_key
    after = planner.next_term(code(max(reg, key=term_key)), False) if reg else None
    out = {"answers": ans, "deficiency": ds, "credits_left": g["credits_left"], "semesters_done": done,
           "registered_terms": reg, "in_progress_terms": ipt, "plan_from_term": after,
           "suggested": {"credits": nmax, "current_semester": int(done) + 1, "target_semesters": 8},
           "overload_max": planner.OVERLOAD_MAX, "normal_max": nmax,
           "catalog_total": audit.get("total_credits"),
           "deficiency_courses": (audit.get("deficiency") or {}).get("courses") or [],
           "urdu_courses": planner.urdu_codes(audit)}
    try:
        out["electives"] = planner.elective_options(audit, tr, course_info()["map"])
    except Exception as e:  # noqa: BLE001 — offline: no elective list
        log(f"elective list unavailable: {e}"); out["electives"] = {"credits": 0, "depts": [], "courses": []}
    if ans.get("credits"):
        out["feasibility"] = planner.feasibility(g["credits_left"], ans, q.get("term") or ans.get("term") or "2027SP", nmax)
    return out


def api_answers(user, q, b):
    keep = {k: b[k] for k in ("credits", "current_semester", "target_semesters", "use_summer", "summer_credits",
                              "deficiency", "danger_choice", "overload_credits", "term", "background",
                              "total_credits", "interests", "urdu_included", "urdu_replacement",
                              "electives") if k in b}
    if keep.get("urdu_replacement"):
        from audit_site import norm_code
        code = norm_code(keep["urdu_replacement"])
        if not code:
            raise ValueError("Please type the replacement course code like PHIL 101.")
        keep["urdu_replacement"] = code
    if keep.get("urdu_included") == "yes":
        keep["urdu_replacement"] = None
    old = db.load_answers(user["user_id"])
    if "danger_choice" not in keep and any(k in keep and keep[k] != old.get(k) for k in
                                           ("credits", "current_semester", "target_semesters", "use_summer",
                                            "summer_credits", "deficiency", "background", "total_credits")):
        old.pop("danger_choice", None); old.pop("overload_credits", None)   # situation changed: ask again
    ans = {**old, **keep}
    db.save_answers(user["user_id"], ans)
    return api_questions(user, {"term": ans.get("term")}, {})


def api_remaining(user, q, b):
    audit, tr = _docs(user)
    eff, ds = planner.effective_audit(audit, tr, db.load_answers(user["user_id"]))
    try:
        ci = course_info(); info, src = ci["map"], ci["terms"]
    except Exception as e:  # noqa: BLE001 — offline: credits for remaining courses are estimated
        log(f"course info unavailable: {e}"); info, src = {}, []
    data = planner.progress(eff, tr, info)
    data.update(info_terms=src, deficiency=ds, comparison=compare.compare(eff, tr))
    return data


# ================================================================ 4. next semester options + future plan
def api_options(user, q, b):
    audit, tr = _docs(user)
    ans = db.load_answers(user["user_id"])
    if not ans.get("credits"):
        raise ValueError("Answer the questions first.")
    term = b["term"]
    ans = {**ans, "term": term}
    db.save_answers(user["user_id"], ans)
    eff, _ = planner.effective_audit(audit, tr, ans)
    nmax = _normal_max(user, audit)
    ans["normal_max"] = nmax
    f = planner.feasibility(planner.gap(eff, tr)["credits_left"], ans, term, nmax)
    if f["danger"] and not f.get("chosen"):
        return {"needs_choice": True, "feasibility": f}
    secs = PORTAL.sections(term)                      # every department: gen-eds and electives too
    log(f"{user['username']}: planning {term} from {len(secs)} live sections")
    plan = planner.make_options(audit, tr, ans, term, secs, cached_detail)
    pid = db.save_plan(user["user_id"], term, plan)
    return {"plan_id": pid, "plan": _public(plan)}


def api_choose(user, q, b):
    saved = db.load_plan(user["user_id"], int(b["plan_id"]))
    idx = int(b["index"])
    future = planner.future_plan(saved["plan"], idx, None)          # rules: instant
    db.choose_plan(user["user_id"], saved["plan_id"], idx, future)
    log(f"{user['username']}: chose option {idx + 1}")
    return {"future": future}


def api_personalize(user, q, b):
    """Gemma re-orders the remaining courses around the student's interests; rules check it before it's used."""
    saved = db.load_plan(user["user_id"])
    if saved is None or saved["chosen"] is None:
        raise ValueError("Choose a next-semester option first.")
    ans = db.load_answers(user["user_id"])
    fn = lambda *a: gemma.suggest_future(*a, interests=ans.get("interests") or [])
    future = planner.future_plan(saved["plan"], saved["chosen"], fn)
    if future["source"] == "gemma":
        db.choose_plan(user["user_id"], saved["plan_id"], saved["chosen"], future)
    return {"future": future}


def api_explain(user, q, b):
    """Gemma explains one option in plain words. It is given the rules' results; it decides nothing."""
    saved = db.load_plan(user["user_id"], int(b["plan_id"]))
    opt = saved["plan"]["options"][int(b["index"])]
    ans = db.load_answers(user["user_id"])
    return {"text": gemma.explain_option(opt, saved["plan"], ans)}


def api_plan(user, q, b):
    p = db.load_plan(user["user_id"])
    if p:
        p["plan"] = _public(p["plan"])
    return {"saved": p}


# ================================================================ advisor chat (Gemma talks, rules check)
def _chat_ctx(user):
    audit, tr = _docs(user)
    ans = db.load_answers(user["user_id"])
    eff, _ = planner.effective_audit(audit, tr, ans)
    saved = db.load_plan(user["user_id"])
    return advice.build(eff, tr, ans, saved["plan"] if saved else None)


def api_chat_get(user, q, b):
    ctx = _chat_ctx(user)
    hist = db.chat_history(user["user_id"])
    if not hist:
        db.add_chat(user["user_id"], "assistant", advice.opening(ctx, user.get("name") or user["username"]))
        hist = db.chat_history(user["user_id"])
    return {"messages": hist, "ollama": gemma.ollama_status(),
            "summary": {"cgpa": ctx["cgpa"].get("cgpa"), "major_cgpa": ctx["cgpa"].get("major_cgpa"),
                        "remaining": ctx["remaining_count"], "eligible": ctx["eligible_count"]}}


def api_chat_post(user, q, b):
    text = str(b.get("message") or "").strip()[:1000]
    if not text:
        raise ValueError("Type a message.")
    ctx = _chat_ctx(user)
    db.add_chat(user["user_id"], "user", text)
    try:
        reply = gemma.chat(db.chat_history(user["user_id"]), ctx["context"])
    except Exception as e:  # noqa: BLE001 — keep the student's message; explain what's wrong
        raise ValueError(f"The AI model isn't answering ({e.__class__.__name__}). Open the Ollama app and try again.") from e
    notes = advice.check_reply(reply, ctx)
    if notes:
        reply += "\n\n[Checked by the rules]\n" + "\n".join("• " + n for n in notes)
    db.add_chat(user["user_id"], "assistant", reply)
    return {"reply": reply, "notes": notes}


def api_chat_reset(user, q, b):
    db.clear_chat(user["user_id"])
    return api_chat_get(user, q, b)


# ================================================================ AdvisorPilot agent (LangGraph) in the advisor chat
AGENT_FILE = __import__("re").compile(r"^[\w.-]+\.(md|json)$")


def api_agent(user, q, b):
    """One turn of the agent: reads the goal, and for a plan request runs all tools (catalog, eligibility,
    timetable, review, save). Returns the reply, the plan, the tool-call log and the saved file names."""
    from agent.graph import run_agent
    uid = user["user_id"]
    message = str(b.get("message") or "").strip()[:2000]
    if not message:
        raise ValueError("Type a message.")
    choice = b.get("choice")
    if choice in ("increase", "overload", "extra"):
        db.save_answers(uid, {**db.load_answers(uid), "danger_choice": choice})
    out = run_agent(uid, user["username"], message, term=str(b.get("term") or ""),
                    department=str(b.get("department") or ""), plan=bool(choice) or bool(b.get("plan")))
    log(f"{user['username']}: agent — {' > '.join(out.get('steps', []))}")
    plan = out.get("plan") if not out.get("needs_choice") else None
    keep = ("code", "title", "section", "credits", "meetings", "instructor", "available", "reasons")
    return {
        "reply": out.get("reply") or out.get("error") or "", "error": out.get("error"),
        "steps": out.get("steps", []), "tool_log": out.get("tool_log", []), "needs_choice": bool(out.get("needs_choice")),
        "goal": {k: v for k, v in (out.get("goal") or {}).items() if k != "summary"},
        "review": {k: v for k, v in (out.get("review") or {}).items() if k != "summary"},
        "explanation": out.get("explanation", ""),
        "files": {k: Path(v).name for k, v in (out.get("files") or {}).items() if k in ("markdown", "json")},
        "plan": None if not plan else {
            "term": plan["term"], "term_name": plan["term_name"], "credit_target": plan["credit_target"],
            "message": plan.get("message"), "feasibility_message": (plan.get("feasibility") or {}).get("message"),
            "blocked": plan.get("blocked", []),
            "options": [{"total_credits": o["total_credits"], "ok": o.get("validation", {}).get("ok", True),
                         "courses": [{k: c.get(k) for k in keep} for c in o["courses"]]} for o in plan["options"]]},
    }


def api_agent_file(user, q, b):
    """A saved plan file of THIS student (name only — no paths)."""
    from agent.tools import PLANS_DIR
    import re
    name = q.get("name", "")
    if not AGENT_FILE.match(name):
        raise ValueError("Unknown file.")
    path = PLANS_DIR / re.sub(r"[^A-Za-z0-9_.-]", "_", user["username"])[:40] / name
    if not path.is_file():
        raise ValueError("File not found — ask the advisor for a plan again.")
    return {"name": name, "content": path.read_text(encoding="utf-8")}


def _public(plan):
    return {k: v for k, v in plan.items() if k != "context"}


ROUTES = {
    ("GET", "/api/terms"): api_terms, ("GET", "/api/departments"): api_departments,
    ("GET", "/api/sections"): api_sections, ("GET", "/api/detail"): api_detail, ("GET", "/api/ollama"): api_ollama, ("POST", "/api/warm"): api_warm,
    ("POST", "/api/signup"): api_signup, ("POST", "/api/login"): api_login, ("POST", "/api/logout"): api_logout,
    ("GET", "/api/me"): api_me,
    ("POST", "/api/transcript/confirm"): api_transcript_confirm, ("POST", "/api/transcript/paste"): api_transcript_paste,
    ("GET", "/api/transcript"): api_transcript,
    ("GET", "/api/catalogs"): api_catalogs, ("POST", "/api/catalog/select"): api_catalog_select,
    ("POST", "/api/catalog/confirm"): api_catalog_confirm, ("GET", "/api/catalog"): api_catalog,
    ("GET", "/api/questions"): api_questions, ("POST", "/api/answers"): api_answers,
    ("GET", "/api/remaining"): api_remaining,
    ("POST", "/api/options"): api_options, ("POST", "/api/choose"): api_choose, ("GET", "/api/plan"): api_plan,
    ("GET", "/api/chat"): api_chat_get, ("POST", "/api/chat"): api_chat_post, ("POST", "/api/chat/reset"): api_chat_reset,
    ("POST", "/api/agent"): api_agent, ("GET", "/api/agent/file"): api_agent_file,
    ("GET", "/api/courses"): api_courses, ("POST", "/api/personalize"): api_personalize, ("POST", "/api/explain"): api_explain,
}


def main():
    handler = functools.partial(Handler, directory=str(FRONTEND))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), handler)
    url = f"http://localhost:{PORT}/login.html"
    print(f"FCCU Course Advisor: {url}\nLive course catalog: http://localhost:{PORT}/home.html\nCtrl+C to stop.")
    threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Stopped.")


if __name__ == "__main__":
    main()
