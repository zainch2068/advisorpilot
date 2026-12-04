"""LLM benchmark for the FCCU Course Advisor (run on the laptop that runs Ollama).

Compares the installed local models and two prompt/settings versions:
  v1 = first version  (replies under 120 words, up to 260 tokens, all CPU threads, 12 messages of history)
  v2 = current version (replies under 80 words, up to 170 tokens, half the CPU threads, 8 messages of history)

It uses a FICTIONAL student (no real student data), so the results can go in the report.
Measured per call: time, tokens, tokens/second, words, usable explanation (explain task), and invented course codes
(codes the model mentions that are not in the student's allowed lists = hallucinations).

Usage (from the project folder, with the Ollama app open):
    python experiments/bench_llm.py                      # models: qwen3.5:2b and gemma3:4b if installed
    python experiments/bench_llm.py qwen3.5:2b gemma3:4b
Result: experiments/results/llm_bench.json (+ a summary printed on screen).
"""
import json
import os
import re
import statistics as st
import sys
import time
from pathlib import Path

import requests

OLLAMA = "http://localhost:11434"
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
import gemma  # noqa: E402  (the app's real prompts)

CODE_RE = re.compile(r"\b([A-Z]{2,4})\s?-?(\d{3}[A-Z]?)\b")

# ---------------------------------------------------------------- fictional student (same for every run)
REMAINING = ["COMP 300", "COMP 301", "COMP 311", "COMP 451", "COMP 497A", "COMP 497B", "PKST 101", "PHIL 101"]
ELIGIBLE = [("COMP 311", "Computer Networks", 3), ("COMP 451", "Artificial Intelligence", 3),
            ("COMP 497A", "Senior Project I", 3), ("PKST 101", "Pakistan Studies", 3), ("PHIL 101", "Intro to Philosophy", 3)]
TAKEN = ["UNIV 100", "WRCM 101", "WRCM 102", "ISLM 101", "COMP 102", "COMP 111", "COMP 113", "COMP 200", "COMP 206",
         "COMP 220", "MATH 120", "STAT 210"]
ELECTIVE_DEPTS = ["COMP", "CSCS"]
CONTEXT = "\n".join([
    "Program: BS Computer Science (2023/24), needs 132 credits.",
    "CGPA: 2.85  |  major CGPA: 2.70  |  minimum required: 2.0",
    "Credits earned: 83; with courses in progress: 98.",
    f"Completed requirement courses: {', '.join(TAKEN)}.",
    "In progress now: none.",
    f"Remaining required: {', '.join(REMAINING)}.",
    "Elective areas still open: Major Electives (COMP, CSCS: 21 credits).",
    "Failed and must be repeated: none.",
    "Low grades worth retaking: COMP 220 (D).",
    "Career interests chosen in settings: AI & Data Science.",
    "Credit hours per semester chosen: 15; target: graduate in 8 semesters.",
    "Eligible next term (Spring 2027, offered + prerequisites met + open seats): "
    + "; ".join(f"{c} {t} ({cr} cr)" for c, t, cr in ELIGIBLE) + ".",
])
ALLOWED = set(REMAINING) | {c for c, _, _ in ELIGIBLE}

CHAT_QUESTIONS = [
    "I want to become a machine learning engineer. What should I take next semester?",
    "Is my CGPA okay? Should I take a lighter load?",
    "Which electives fit AI and data science?",
    "Can I finish in 8 semesters?",
    "Should I retake COMP 220?",
    "I want to do a master's abroad. What should I focus on?",
]
OPTION = {"total_credits": 15, "validation": {"warnings": ["Only 1 seat left in COMP 451 B."]},
          "courses": [{"code": c, "title": t, "credits": cr, "section": "A", "reasons": ["required for graduation"]}
                      for c, t, cr in ELIGIBLE]}
PLAN = {"term_name": "Spring 2027", "feasibility": {"message": "On track to graduate in 8 semesters."}}
ANSWERS = {"interests": ["AI & Data Science"]}

VERSIONS = {
    "v1": {"words": "under 120 words", "num_predict": 260, "threads": None, "history": 12, "explain_cap": None},
    "v2": {"words": "under 80 words", "num_predict": 170, "threads": max(1, (os.cpu_count() or 4) // 2), "history": 8,
           "explain_cap": 220},
}


def installed():
    return [m["name"] for m in requests.get(f"{OLLAMA}/api/tags", timeout=5).json().get("models", [])]


def stats(resp, t):
    n = resp.get("eval_count") or 0
    d = (resp.get("eval_duration") or 0) / 1e9
    return {"seconds": round(t, 2), "tokens": n, "tokens_per_s": round(n / d, 2) if d else None,
            "load_s": round((resp.get("load_duration") or 0) / 1e9, 2)}


def invented(text):
    return sorted({f"{a} {b}" for a, b in CODE_RE.findall(text)} - ALLOWED - set(TAKEN))


def chat_call(model, v, question):
    rules = gemma.CHAT_RULES.replace("under 80 words", v["words"])
    opts = {"temperature": 0.3, "num_ctx": 4096, "num_predict": v["num_predict"]}
    if v["threads"]:
        opts["num_thread"] = v["threads"]
    body = {"model": model, "stream": False, "keep_alive": "5m", "think": False, "options": opts,
            "messages": [{"role": "system", "content": rules + "\n\nSTUDENT DATA:\n" + CONTEXT},
                         {"role": "user", "content": question}]}
    t0 = time.time()
    r = requests.post(f"{OLLAMA}/api/chat", json=body, timeout=900)
    r.raise_for_status()
    resp = r.json()
    text = resp.get("message", {}).get("content", "")
    return {**stats(resp, time.time() - t0), "words": len(text.split()), "invented_codes": invented(text),
            "reply": text}


OLD_EXPLAIN = """You are a friendly university course advisor. The timetable below was ALREADY chosen and checked by
the university's rules (prerequisites, seats, clashes, credit hours). Do not change it or add courses.
Explain it to the student in 4-6 short sentences of plain English: why these courses now, how the workload looks,
and how it connects to their career interests. Mention any warning given. Return JSON only: {"text": "..."}
"""


def explain_call(model, v):
    """v1 = first version (JSON {"text": ...} via /api/generate); v2 = current app code (plain text via /api/chat)."""
    courses = "\n".join(f"- {c['code']} {c['title']} ({c['credits']} cr, section A): required for graduation"
                        for c in OPTION["courses"])
    body = (f"Term: Spring 2027. Total: 15 credit hours.\nCareer interests: AI & Data Science.\n"
            f"Graduation status: On track.\nWarnings: Only 1 seat left in COMP 451 B.\n\nCourses:\n{courses}")
    t0 = time.time()
    if v is VERSIONS["v1"]:
        r = requests.post(f"{OLLAMA}/api/generate", timeout=900, json={
            "model": model, "prompt": OLD_EXPLAIN + "\n\n" + body, "stream": False, "format": "json", "think": False,
            "options": {"temperature": 0, "num_ctx": 4096}, "keep_alive": "5m"})
        r.raise_for_status()
        resp = r.json()
        try:
            text = str(json.loads(resp.get("response", "")).get("text") or "")
        except (json.JSONDecodeError, AttributeError):
            text = ""
    else:
        gemma.MODEL = model
        t_req = time.time()
        try:
            text = gemma.explain_option(OPTION, PLAN, ANSWERS)
        except Exception:  # noqa: BLE001 — counted as unusable
            text = ""
        resp = {"eval_count": None}
        t0 = t_req
    return {**stats(resp, time.time() - t0), "usable": bool(text.strip()), "words": len(text.split()),
            "invented_codes": invented(text), "reply": text}


def memory(model):
    try:
        for m in requests.get(f"{OLLAMA}/api/ps", timeout=5).json().get("models", []):
            if m["name"] == model:
                return round(m.get("size", 0) / 1e9, 2)
    except Exception:  # noqa: BLE001
        pass
    return None


def summarise(rows):
    s = lambda k: [r[k] for r in rows if r.get(k) is not None]
    return {"calls": len(rows),
            "median_seconds": round(st.median(s("seconds")), 2),
            "max_seconds": round(max(s("seconds")), 2),
            "median_tokens_per_s": round(st.median(s("tokens_per_s")), 2) if s("tokens_per_s") else None,
            "median_words": st.median(s("words")),
            "replies_with_invented_codes": sum(1 for r in rows if r["invented_codes"]),
            "usable": (sum(1 for r in rows if r.get("usable")) if "usable" in rows[0] else None)}


def main():
    have = installed()
    wanted = sys.argv[1:] or ["qwen3.5:2b", "gemma3:4b"]
    models = [m for m in wanted if m in have or f"{m}:latest" in have]
    missing = [m for m in wanted if m not in models]
    if not models:
        sys.exit(f"None of {wanted} is installed. Run: ollama pull qwen3.5:2b")
    out = {"machine": {"cpu_threads": os.cpu_count()}, "missing_models": missing, "versions": VERSIONS, "runs": {}}
    for model in models:
        print(f"\n== {model}: loading (cold start)…")
        cold = chat_call(model, VERSIONS["v2"], "Hello")
        out["runs"][model] = {"cold_start_seconds": cold["seconds"], "load_seconds": cold["load_s"],
                              "memory_gb": memory(model)}
        for vname, v in VERSIONS.items():
            chats, explains = [], []
            for q in CHAT_QUESTIONS:
                print(f"  {vname} chat: {q[:50]}…", end="", flush=True)
                r = chat_call(model, v, q); chats.append({"question": q, **r}); print(f" {r['seconds']}s")
            for i in range(2):
                print(f"  {vname} explain #{i + 1}…", end="", flush=True)
                r = explain_call(model, v); explains.append(r); print(f" {r['seconds']}s")
            out["runs"][model][vname] = {"chat": summarise(chats), "explain": summarise(explains),
                                         "chat_calls": chats, "explain_calls": explains}
    dest = ROOT / "experiments" / "results"
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "llm_bench.json").write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\nSUMMARY (median seconds per reply · tokens/s · words · replies with invented codes)")
    for model, r in out["runs"].items():
        print(f"{model}  cold start {r['cold_start_seconds']}s  memory {r['memory_gb']} GB")
        for vname in VERSIONS:
            c, e = r[vname]["chat"], r[vname]["explain"]
            print(f"  {vname} chat    {c['median_seconds']}s · {c['median_tokens_per_s']} tok/s · {c['median_words']} words"
                  f" · invented {c['replies_with_invented_codes']}/{c['calls']}")
            print(f"  {vname} explain {e['median_seconds']}s · usable {e['usable']}/{e['calls']}")
    if missing:
        print(f"\nNot installed (skipped): {', '.join(missing)}")
    print(f"\nSaved: {dest / 'llm_bench.json'}")


if __name__ == "__main__":
    main()
