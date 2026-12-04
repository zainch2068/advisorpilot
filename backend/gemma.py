"""Local Ollama model (default Qwen3.5 2B) — used ONLY to explain recommendations and personalise the study plan.
It never reads documents and never decides eligibility; its plan is checked by planner.check_future.
"""
import json
import os

import requests

OLLAMA = "http://localhost:11434"
MODEL = os.environ.get("ADVISOR_MODEL", "qwen3.5:2b")
KEEP = "5m"                                   # free the RAM 5 min after last use
THREADS = max(1, (os.cpu_count() or 4) // 2)  # leave half the CPU for Windows


def warm_up():
    """Load the model into memory in the background so the first explanation doesn't wait ~25 s for loading."""
    try:
        requests.post(f"{OLLAMA}/api/generate", json={"model": MODEL, "keep_alive": KEEP}, timeout=120)
    except requests.RequestException:
        pass


def ollama_status() -> dict:
    try:
        models = [m["name"] for m in requests.get(f"{OLLAMA}/api/tags", timeout=3).json().get("models", [])]
        return {"running": True, "model": MODEL, "has_model": any(m.startswith(MODEL) for m in models)}
    except requests.RequestException:
        return {"running": False, "model": MODEL, "has_model": False}


def _ask(prompt: str, text: str, max_tokens: int | None = None) -> dict:
    full = prompt + ("\n\n" + text if text.strip() else "")
    last_error = ""
    for attempt in range(2):
        p = full if attempt == 0 else full + f"\n\nYour previous answer was not valid JSON ({last_error}). Reply with JSON only."
        r = requests.post(f"{OLLAMA}/api/generate", timeout=900, json={
            "model": MODEL, "prompt": p, "stream": False, "format": "json",
            "think": False,
            "options": {"temperature": 0, "num_ctx": 4096, "num_thread": THREADS,
                        **({"num_predict": max_tokens} if max_tokens else {})}, "keep_alive": KEEP})
        r.raise_for_status()
        try:
            return json.loads(r.json().get("response", ""))
        except json.JSONDecodeError as e:
            last_error = str(e)
    raise ValueError("The AI model did not return valid JSON.")


# ---------------------------------------------------------------- future semesters (subjects only)
FUTURE_PROMPT = """You are a university course advisor. Put the student's REMAINING items into future semesters.
Each item has a number. Return JSON only: {"semesters": [[1, 4, 7], [2, 3], ...]} — one list of item NUMBERS per
semester, in order. Rules: use every item number exactly once; a course must come AFTER the semester where its
prerequisite is done; stay within each semester's credit limit; put foundation and prerequisite courses early
and capstone/497 courses last.
"""


def suggest_future(items, terms, caps, passed, prereq_text, interests=()) -> list[list[str]]:
    lines = [f"{n}. {i['code']} ({i.get('credits', 3)} cr)" + (f" — prerequisite: {prereq_text[i['code']]}"
             if prereq_text.get(i["code"]) not in (None, "", "None") else "") for n, i in enumerate(items, 1)]
    sems = "\n".join(f"Semester {k + 1} ({t}): max {c} credits" for k, (t, c) in enumerate(zip(terms, caps)))
    body = ((f"Student's career interests: {', '.join(interests)}. Place courses that fit these interests where "
             "they help most, without breaking the rules.\n\n" if interests else "")
            + f"Already passed or planned: {', '.join(passed)}\n\nRemaining items:\n" + "\n".join(lines)
            + f"\n\nSemesters available:\n{sems}")
    d = _ask(FUTURE_PROMPT, body)
    out = []
    for sem in d.get("semesters") or []:
        out.append([items[int(n) - 1]["code"] for n in sem
                    if str(n).strip().isdigit() and 1 <= int(n) <= len(items)])
    return out


# ---------------------------------------------------------------- explain an option (Gemma decides nothing)
EXPLAIN_PROMPT = """You are a friendly university course advisor. The timetable below was ALREADY chosen and checked by
the university's rules (prerequisites, seats, clashes, credit hours). Do not change it or add courses.
Explain it to the student in 3-4 short sentences of plain English: why these courses now, how the workload looks,
and how it connects to their career interests. Mention only the warnings listed below; if it says "none", don't
mention warnings, exams or grade rules at all. Use only facts given below. Reply with the explanation only —
plain sentences, no JSON, no lists, no headings.
"""


def explain_option(option, plan, answers) -> str:
    courses = "\n".join(f"- {c['code']} {c['title']} ({c['credits']} cr, section {c['section']}): "
                        + "; ".join(c.get("reasons") or []) for c in option["courses"])
    f = plan.get("feasibility") or {}
    body = (f"Term: {plan.get('term_name')}. Total: {option['total_credits']} credit hours.\n"
            f"Career interests: {', '.join(answers.get('interests') or []) or 'not given'}.\n"
            f"Graduation status: {f.get('message', '')}\n"
            f"Warnings: {'; '.join(option.get('validation', {}).get('warnings') or []) or 'none'}\n\nCourses:\n{courses}")
    r = requests.post(f"{OLLAMA}/api/chat", timeout=900, json={
        "model": MODEL, "stream": False, "keep_alive": KEEP, "think": False,
        "messages": [{"role": "system", "content": EXPLAIN_PROMPT}, {"role": "user", "content": body}],
        "options": {"temperature": 0.2, "num_ctx": 4096, "num_predict": 300, "num_thread": THREADS}})
    r.raise_for_status()
    msg = r.json().get("message") or {}
    text = _clean(msg.get("content") or "")
    if not text:
        raise ValueError("the model returned an empty answer" +
                         (" (it only 'thought' — try another model)" if msg.get("thinking") else ""))
    return text


def _clean(text: str) -> str:
    """Plain text from a model reply: drop <think> blocks, code fences and a JSON wrapper if the model added one."""
    import re
    t = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip().strip("`").strip()
    if t.startswith("json"):
        t = t[4:].strip()
    if t.startswith("{"):
        try:
            d = json.loads(t)
            t = next((v for v in d.values() if isinstance(v, str) and v.strip()), t) if isinstance(d, dict) else t
        except json.JSONDecodeError:
            pass
    return t.strip()


# ---------------------------------------------------------------- advisor chat
CHAT_RULES = """You are a friendly academic advisor at Forman Christian College (FCCU), chatting with a student.
You are given the student's real academic data below. Rules:
- Ask about the student's future plans one short question at a time (career goal, specialisation, graduate study,
  how heavy a semester they want), then suggest subjects that fit.
- Suggest ONLY courses from the lists "Remaining required", "Eligible next term" or the elective areas below.
  Never invent course codes. Prefer courses in "Eligible next term" for the next semester.
- If the CGPA or major CGPA is low, say so kindly and suggest a lighter load or retaking low grades.
- Failed courses that are required must be repeated — mention them.
- You don't decide eligibility or timetables: the app's rules check prerequisites, seats and time clashes.
- Keep replies short (under 80 words), plain English, no tables."""


def chat(history: list[dict], context: str) -> str:
    """history: [{'role': 'user'|'assistant', 'content': ...}] (latest user message last)."""
    msgs = [{"role": "system", "content": CHAT_RULES + "\n\nSTUDENT DATA:\n" + context}]
    msgs += [{"role": m["role"], "content": m["content"]} for m in history[-8:]]
    r = requests.post(f"{OLLAMA}/api/chat", timeout=900, json={
        "model": MODEL, "messages": msgs, "stream": False, "keep_alive": KEEP, "think": False,
        "options": {"temperature": 0.3, "num_ctx": 4096, "num_predict": 170, "num_thread": THREADS}})
    r.raise_for_status()
    return str(r.json().get("message", {}).get("content", "")).strip()
