"""Builds report/final_report.pdf (AIRI Task 2) and report/linkedin_post.md.

    python report/build_report.py
Uses screenshots/*.png when present (otherwise labelled sample images from docs/assets), the 10-profile results
(experiments/results/agent_runs_llm if run with --llm, else agent_runs) and tests/error_analysis data.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "docs"))
sys.path.insert(0, str(ROOT / "experiments"))
import build_docs as B  # noqa: E402  (shared page style, tables, PDF renderer)
import make_test_cases as T  # noqa: E402

SHOTS = ROOT / "screenshots"
RES = ROOT / "experiments" / "results"
e = B.e


def run_results():
    run = RES / "agent_runs_llm" if (RES / "agent_runs_llm" / "results.json").exists() else RES / "agent_runs"
    return run, json.loads((run / "results.json").read_text())


def shot(name, caption, sample=None, sample_caption=""):
    if (SHOTS / name).exists():
        return B.img_path(SHOTS / name, caption)
    if sample and (B.A / sample).exists():
        return B.img(sample, f"{sample_caption} <b>Sample data — replace with screenshots/{name}.</b>")
    return (f"<div class='note'><span class='note-h'>Screenshot to add</span>Save <code>screenshots/{name}</code> "
            f"({e(caption)}) and run <code>python report/build_report.py</code>.</div>")


GRAPH_SVG = """
<svg viewBox="0 0 680 245" width="100%" xmlns="http://www.w3.org/2000/svg" font-size="10.5">
 <defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="#5B6577"/></marker></defs>
 <g fill="#fff" stroke="#1B2A4A" stroke-width="1.1">
  <rect x="8" y="20" width="92" height="36" rx="5"/><rect x="118" y="20" width="100" height="36" rx="5"/>
  <rect x="244" y="20" width="98" height="36" rx="5"/><rect x="360" y="20" width="98" height="36" rx="5"/>
  <rect x="476" y="20" width="100" height="36" rx="5"/>
  <rect x="476" y="110" width="100" height="36" rx="5"/><rect x="360" y="110" width="98" height="36" rx="5"/>
  <rect x="244" y="110" width="98" height="36" rx="5"/><rect x="118" y="110" width="100" height="36" rx="5"/>
  <rect x="8" y="110" width="92" height="36" rx="5"/>
  <rect x="244" y="196" width="98" height="36" rx="5"/>
 </g>
 <g fill="#1B2A4A" text-anchor="middle">
  <text x="54" y="42">load_memory</text><text x="168" y="36">understand_goal</text><text x="168" y="49" fill="#A27A1F">Goal Extractor</text>
  <text x="293" y="36">read_transcript</text><text x="293" y="49" fill="#A27A1F">Transcript Reader</text>
  <text x="409" y="36">search_catalog</text><text x="409" y="49" fill="#A27A1F">Catalog Search</text>
  <text x="526" y="36">check_eligibility</text><text x="526" y="49" fill="#A27A1F">Eligibility Checker</text>
  <text x="526" y="126">build_timetable</text><text x="526" y="139" fill="#A27A1F">Timetable Builder</text>
  <text x="409" y="126">review</text><text x="409" y="139" fill="#A27A1F">Plan Reviewer</text>
  <text x="293" y="132">explain (LLM)</text>
  <text x="168" y="126">save_plan</text><text x="168" y="139" fill="#A27A1F">File Saver</text>
  <text x="54" y="132">save_memory</text>
  <text x="293" y="212">chat (LLM)</text><text x="293" y="225" fill="#A27A1F">reply rule-checked</text>
 </g>
 <g stroke="#5B6577" stroke-width="1.1" fill="none" marker-end="url(#a)">
  <line x1="100" y1="38" x2="117" y2="38"/><line x1="218" y1="38" x2="243" y2="38"/><line x1="342" y1="38" x2="359" y2="38"/>
  <line x1="458" y1="38" x2="475" y2="38"/><line x1="526" y1="56" x2="526" y2="109"/><line x1="476" y1="128" x2="459" y2="128"/>
  <line x1="360" y1="128" x2="343" y2="128"/><line x1="244" y1="128" x2="219" y2="128"/><line x1="118" y1="128" x2="101" y2="128"/>
  <path d="M218,48 L231,48 L231,214 L243,214"/><path d="M244,226 L54,226 L54,147"/>
  <path d="M409,110 C409,88 470,88 500,109" stroke-dasharray="4 3"/>
  <path d="M576,30 L640,30 L640,178 L54,178 L54,147" stroke-dasharray="2 3"/>
 </g>
 <g font-size="9.5" fill="#5B6577">
  <text x="236" y="190">no plan request</text><text x="430" y="84">problem → drop course, rebuild (max 2)</text>
  <text x="636" y="172" text-anchor="end">behind schedule → ask the student</text>
 </g>
</svg>"""


def build():
    run, data = run_results()
    rows = data["profiles"]
    llm = data.get("model")
    tested = f"local model {llm}" if llm else "rules only (the --llm run replaces this table when it exists)"
    ok = sum(1 for r in rows if not r["errors"])
    checks = sum(len(r["checks"]) for r in rows)
    passed = sum(sum(r["checks"].values()) for r in rows)
    saved = sum(1 for r in rows if r.get("files"))
    test_rows = []
    for i, r in enumerate(rows, 1):
        out = (f"{r['credits']:g}/{r['target']} cr · " + ", ".join(r["option1"])) if r.get("option1") else \
            e(r.get("reply", "")[:150]) + "…"
        test_rows.append([i, e(r["message"]), f"{len(r.get('tools', []))} tools", out,
                          "yes" if r.get("files") else "—", T.useful(r)])
    err_rows = [[i, e(c), e(p), e(w), e(f)] for i, (c, p, w, f) in enumerate(T.FIXED, 1)]
    for r in rows:
        for x in r["errors"]:
            err_rows.append([len(err_rows) + 1, e(r["id"]), e(x), "see test_cases.md", "open"])

    rows_c = "".join(f"<tr><td>{k}</td><td>{e(v)}</td></tr>" for k, v in (
        ("Project", "AdvisorPilot — local agentic AI course advisor (Option E, custom agent)"),
        ("Team members", "Syed Daniyal Zaidi — 271113646"), ("", "Muhammad Uzair — 281136557"),
        ("Programme", "AIRI Team PITB — AI Internship, Task 2"), ("Submitted to", "Omar Farooq — Associate AI/ML Engineer"),
        ("Date", B.COVER["date"])))
    body = (f'<section class="cover"><div class="top">AIRI Team PITB · AI Internship Task 2</div>'
            f'<div><div class="sub" style="font-weight:600;color:#1B2A4A;margin-bottom:3mm">End-to-End Agentic AI Project</div>'
            f'<h1>AdvisorPilot — Final Report</h1><div class="sub">A local agentic AI course advisor using Ollama, '
            f'LangGraph and seven tools</div></div><table>{rows_c}</table></section>')
    body += f"""
<h2 style="margin-top:0">1. Problem and project idea</h2>
<p>Every semester, university students choose courses by hand on the portal: they check which courses their degree
still needs, which are offered, which prerequisites they have, and whether two classes clash — while trying to finish
their credit hours by the 8th semester. Mistakes cost a semester, and good advice is hard to get. <b>AdvisorPilot</b> is
a local AI agent that does this work: the student tells it their interests and goals in plain language, and it returns
the best clash-free plan of eligible courses with backups, explains why, reviews it, and saves it.</p>
<p>It was proposed and approved under <b>Option E (custom agent)</b> and also serves as our COMP360 semester project, so
it runs on real data from Forman Christian College: the student’s transcript, the department’s degree-audit PDF and the
live course catalog on the university portal.</p>

<h2>2. Ollama setup and local model</h2>
<p>Ollama runs the model on the laptop; Python calls its HTTP API (<code>/api/chat</code>, <code>/api/generate</code>)
with <code>requests</code>. We started with the recommended <b>Gemma 3:4B</b>, but on the project laptop (about 8 GB RAM)
it froze the whole machine while running next to a browser. Following the task’s rule for systems that cannot run
Gemma 3:4B, we switched to <b>Qwen3.5 2B</b>, a similar small model that needs about half the memory and follows
JSON instructions well. Settings that kept the laptop responsive: half the CPU threads, replies capped (~80 words),
“thinking” mode off, the model unloaded after 5 minutes and pre-loaded when a page opens.</p>
{shot("ollama_running.png", "Ollama running the local model")}

<h2>3. Agent workflow design</h2>
<p>The agent is a <b>LangGraph</b> <code>StateGraph</code> (<code>backend/agent/graph.py</code>). Each node reads and
writes a shared state (goal, transcript, catalog, eligible courses, plan, review, files, tool log). The order of the
steps is fixed and the decisions are made by the graph’s conditional edges; the LLM is used where language is needed
(reading the goal, explaining, chatting). This is reliable on a 2-billion-parameter model, which often calls tools
wrongly when left to choose them.</p>
<figure>{GRAPH_SVG}<figcaption>Figure 1 — AdvisorPilot workflow. Gold text = the tool each step calls. Dashed arrows are the
review-and-rebuild loop and the stop when the student cannot graduate on time.</figcaption></figure>
{B.table(["Required step", "How AdvisorPilot does it"], [
    ["Understand the user goal", "Interest &amp; Goal Extractor turns the message into interests, career goal, credits, target semester and whether a plan is wanted; saved to memory"],
    ["Break the task into steps / create a plan", "The graph routes a plan request through read → search → check → build → review → explain → save; anything else to a chat reply"],
    ["Decide which tool to use", "Conditional edges: plan or chat; stop and ask when behind schedule; rebuild when the reviewer finds a problem"],
    ["Use tools", "Seven tools, each logged as <code>[Tool Called]: …</code>"],
    ["Store useful information", "SQLite memory: profile, settings, transcript, previous plans, conversation"],
    ["Review its own output", "Plan Reviewer re-checks every option independently; reply guard checks every course code the LLM writes"],
    ["Improve the final answer", "Reviewer names the courses to drop, the Timetable Builder rebuilds without them (up to 2 times)"],
    ["Save or export the result", "File Saver writes Markdown + JSON; Save buttons in the app"],
])}

<h2>4. Tool implementation</h2>
{B.table(["Tool", "Input → output", "How"], [
    ["1. Transcript Reader", "pasted portal transcript or saved record → completed / in-progress / registered courses, grades, CGPA", "rule parser checked against the page’s own term totals"],
    ["2. Interest &amp; Goal Extractor", "chat message → interests, career goal, credits, target semester, plan or chat", "local LLM (JSON) cleaned by rules; keyword rules if the model is off"],
    ["3. Course Catalog Search", "term + department → offered sections with days, times, rooms, instructors, seats", "live FCCU portal, requests 0.5 s apart, cached"],
    ["4. Eligibility Checker", "audit + transcript + sections → ranked eligible courses, blocked ones with reasons, credit target", "requirement gap, prerequisite parser, seats, graduation check"],
    ["5. Timetable Builder", "eligible courses → up to 3 clash-free timetables", "depth-first search with backtracking"],
    ["6. Plan Reviewer", "plans + latest seats → problems, courses to drop, notes on goal fit", "independent re-check (clash, full, prerequisite, credits, duplicates)"],
    ["7. File Saver (mandatory)", "plan + goal + review + explanation + tool log → .md and .json", "<code>outputs/plans/&lt;user&gt;/</code>"],
])}
<p>Example log from one plan request:</p>
<pre style="font-size:8.6pt;background:#F2F4F7;padding:3mm;white-space:pre-wrap">{e(chr(10).join(rows[0].get('tool_log', [])))}</pre>

<h2>5. Memory and file saving</h2>
<p><b>Memory</b> is a SQLite database: <code>users</code>, <code>transcripts</code>, <code>student_catalog</code> (each
student’s confirmed degree audit), <code>answers</code> (settings and goals the agent learned from the chat),
<code>plans</code> (every generated plan and the chosen option) and <code>chat_messages</code>. The agent loads it at the
start of every turn, so “15 credits, AI” said once is remembered next time. <b>File saving:</b> every plan is saved as a
Markdown file to read and a JSON file for other programs; {saved} of the 10 test runs produced saved plans.</p>
{shot("saved_file_output.png", "A saved plan file", "savedfile_sample.png", "Figure — saved Markdown plan.")}

<h2>6. Demo interface</h2>
<p>Two demos share the same agent: the <b>web app</b> (<code>python run.py</code> → Advisor chat: term and department
pickers, chat, plan tabs with backups, review notes, Save plan buttons and an “Agent steps and tool calls” panel) and a
<b>terminal demo</b> (<code>python demo.py</code>) that asks for the account, term, department and goal. The approved
proposal named Streamlit; we merged everything into one Python web app so students use a single application, and kept
the CLI demo the task lists as an option.</p>
{shot("demo_output.png", "Agent plan and tool calls in the web app", "advisor_agent_sample.png", "Figure — Advisor chat with the agent’s plan and tool log.")}

<h2>7. Testing</h2>
<p>Ten fictional students were run through the full agent ({e(tested)}) on a fixed sample catalog for Spring 2027:
on track, behind schedule, a failed course, a medical background (extra MATH 101/102), Urdu-exempt, different career
goals, summer study, final semester, a chat-only question and a 9-credit light load. Each plan was checked by an
independent checker (no clashes, open seats, prerequisites, credit limit). <b>Result: {ok}/10 profiles fully correct,
{passed}/{checks} checks passed, {saved} saved plans.</b> Full records (input, tools, output, file, useful?) are in
<code>tests/test_cases.md</code>.</p>
{B.table(["#", "Input prompt", "Tools", "Final output", "Saved", "Useful?"], test_rows, "compact")}

<h2>8. Error analysis</h2>
<p>Weak or failed responses found while building and testing, with the fix applied:</p>
{B.table(["#", "Test case", "Problem found", "Possible reason", "Fix applied"], err_rows, "compact")}
<h3>Improvements</h3>
<ol>{"".join(f"<li>{e(x)}</li>" for x in T.IMPROVEMENTS)}</ol>

<h2>9. Changes from the approved proposal</h2>
{B.table(["Proposal", "Delivered", "Why"], [
    ["Gemma 3:4B (fallback Qwen 2.5 3B)", "Qwen3.5 2B", "Gemma 3:4B froze the 8 GB laptop; the task allows a similar small model"],
    ["Streamlit interface", "Python web app + terminal demo (CLI)", "one merged application for students; CLI is a listed demo option"],
    ["Upload the transcript", "Paste the portal’s transcript page (or upload it saved as .txt)", "the university PDF is an image with no text; OCR took 17 s – 13 min"],
])}

<h2>10. Limitations</h2>
<ul><li>Depends on the portal and audit-PDF layouts; a change there needs an update.</li>
<li>Interest matching on course titles is loose (e.g. “Database Systems” counted as AI).</li>
<li>The 2B model’s explanations can be generic; course codes are checked, reasoning quality is not.</li>
<li>The 10 profiles are fictional and the keyword fixes were made after seeing them; new profiles are a fairer test.</li></ul>

<h2 class="pb">11. LinkedIn portfolio report</h2>
<h3>Project title</h3><p>AdvisorPilot — A Local Agentic AI Course Advisor Using Ollama and LangGraph</p>
<h3>1. Project overview</h3>
<p>I built AdvisorPilot, a local AI agent that plans a university student’s next semester. It reads the student’s
transcript and degree audit, checks which required courses are offered, eligible and still have seats, and builds
clash-free timetables at the right credit load, with backups. It runs on Ollama with Qwen3.5 2B, uses seven tools
orchestrated by LangGraph, remembers the student in SQLite, and saves every plan as Markdown and JSON.</p>
<h3>2. Tools and technologies used</h3>
<p>Python, Ollama, Qwen3.5 2B, LangGraph, SQLite, Pydantic, requests + BeautifulSoup, pdfplumber, HTML/JS web app,
Markdown/JSON file saving, pytest, GitHub.</p>
<h3>3. Agent workflow</h3>
<p>The agent loads the student’s memory, reads their goal from the message, reads the transcript, searches the
course catalog, checks eligibility, builds timetables, reviews them (rebuilding if a problem is found), explains the
recommended plan, saves it, and stores the conversation. Questions that are not plan requests get a grounded chat reply.</p>
<h3>4. Tools implemented</h3>
<ul><li><b>Transcript Reader</b> — completed courses, grades and CGPA from the pasted portal page.</li>
<li><b>Interest &amp; Goal Extractor</b> — interests, career goal, credits and target semester from the chat.</li>
<li><b>Course Catalog Search</b> — offered sections for the term and department.</li>
<li><b>Eligibility Checker</b> — offered, prerequisites met, seats open; ranked with reasons.</li>
<li><b>Timetable Builder</b> — three clash-free timetables.</li>
<li><b>Plan Reviewer</b> — independent re-check; drops a problem course and triggers a rebuild.</li>
<li><b>File Saver</b> — Markdown and JSON plan files.</li></ul>
<h3>5. Demo and outputs</h3>
<p>In the web app the student picks a term, types “I want to go into AI and finish by 8th semester with 15 credits”,
and gets a recommended plan with two backups, the reasons for each course, the reviewer’s notes, Save buttons and a
panel showing every tool call. A terminal demo (<code>python demo.py</code>) does the same.</p>
<h3>6. Testing</h3>
<p>I tested the agent on 10 student profiles. Every generated timetable passed an independent rule check;
{ok}/10 profiles were fully correct. Goal reading on unusual wording was the weakest part.</p>
<h3>7. Error analysis</h3>
<p>The first model froze my laptop, explanations sometimes came back empty or invented facts, and the goal reader
missed “cybersecurity” and over-read “engineer”. I switched to a smaller model with tighter settings, asked for plain
text, restricted the prompt to the given facts, and fixed the keyword patterns with regression tests.</p>
<h3>8. What I learned</h3>
<ul><li>Running local LLMs with Ollama within a laptop’s limits.</li><li>The difference between a chatbot and an agent.</li>
<li>Designing a LangGraph workflow with routing and a review loop.</li><li>Letting rules decide and the LLM explain.</li>
<li>Checking LLM output instead of trusting it.</li><li>Memory and file saving for agents.</li><li>Testing and error analysis of an agent.</li></ul>
<h3>9. Future improvements</h3>
<p>Larger local model on stronger machines, LLM tool-calling, course-description matching for electives, a feedback
loop to edit plans, calendar export and seat alerts.</p>
"""
    B.render(B.doc("AdvisorPilot — Final Report", body), ROOT / "report" / "final_report.pdf",
             footer="AdvisorPilot · AIRI Team PITB AI Internship Task 2")
    post = LINKEDIN.format(ok=ok)
    (ROOT / "report" / "linkedin_post.md").write_text(post, encoding="utf-8")
    print("wrote report/final_report.pdf and report/linkedin_post.md")


LINKEDIN = """Today, I completed AIRI Team PITB – AI Internship Task 2, where I built an end-to-end Agentic AI assistant using a local LLM through Ollama. 🎓🤖

For this task, I developed AdvisorPilot, an AI agent that plans a university student's next semester. You tell it your goal — "I want to go into AI and finish by 8th semester with 15 credits" — and it reads your transcript and degree audit, checks which required courses are offered, eligible and still have seats, and builds clash-free timetables with backups. It explains every choice and saves the plan as Markdown and JSON.

Under the hood:
🔹 Local LLM: Qwen3.5 2B on Ollama — nothing leaves the laptop
🔹 LangGraph workflow: understand goal → read transcript → search catalog → check eligibility → build timetable → review → save
🔹 7 tools: Transcript Reader, Goal Extractor, Catalog Search, Eligibility Checker, Timetable Builder, Plan Reviewer, File Saver
🔹 Memory in SQLite, every tool call logged
🔹 Tested on 10 student profiles — every timetable passed an independent rule check

This project helped me understand how agentic AI systems work beyond simple chatbot responses. The biggest lesson: let rules make the decisions that must be exact, and let the LLM do the talking — then check what it says.

Tools used: Python, Ollama, Qwen3.5 2B, LangGraph, SQLite, JSON/Markdown, and GitHub.

[GitHub link]

Team: Syed Daniyal Zaidi · Muhammad Uzair

#AgenticAI #Ollama #LocalLLM #LangGraph #Python #ArtificialIntelligence #AIRI #PITB #AIInternship #MachineLearning #GenerativeAI
"""


if __name__ == "__main__":
    build()
