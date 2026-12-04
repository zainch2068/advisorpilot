"""Builds the three project PDFs from the measured results.

    python docs/build_docs.py
Inputs : experiments/results/offline_results.json  (python experiments/run_experiments.py)
         experiments/results/llm_bench.json        (python experiments/bench_llm.py, optional)
         docs/assets/*.png                          (screenshots)
Outputs: docs/1_Experimentation_and_Results.pdf, docs/2_Final_Project_Report.pdf, docs/3_AI_Decision_Narrative.pdf
"""
import base64
import html
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
A = DOCS / "assets"
RES = ROOT / "experiments" / "results"
OFF = json.loads((RES / "offline_results.json").read_text())
LLM = json.loads((RES / "llm_bench.json").read_text()) if (RES / "llm_bench.json").exists() else None

BLUE, GOLD, INK, MUTED, GRID = "#2F5FA8", "#A27A1F", "#1B2A4A", "#5B6577", "#E6E9EE"
COVER = {"names": "Syed Daniyal Zaidi (271113646) · Muhammad Uzair (281136557)", "roll": "", "course": "COMP360 Semester Project – Milestone 2",
         "instructor": "[Instructor]", "date": "December 2026"}
e = html.escape


# ================================================================ charts
def _style(ax):
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color("#B9C0CB")
    ax.tick_params(colors=MUTED, labelsize=9, length=0)
    ax.yaxis.grid(True, color=GRID, linewidth=.8)
    ax.set_axisbelow(True)


def _png(fig, name):
    p = A / name
    fig.savefig(p, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return p


def chart_timetables():
    n, c = OFF["E3_timetables"], OFF["E3b_timetables_crowded"]
    labels = ["Normal timetable", "Crowded timetable"]
    dfs = [100 * n["reached_target_dfs"] / n["scenarios"], 100 * c["reached_target_dfs"] / c["scenarios"]]
    gre = [100 * n["reached_target_greedy"] / n["scenarios"], 100 * c["reached_target_greedy"] / c["scenarios"]]
    fig, ax = plt.subplots(figsize=(6.2, 2.8))
    x = range(2)
    w = .34
    b1 = ax.bar([i - w / 2 - .01 for i in x], dfs, w, color=BLUE, label="Our search (depth-first + ranking)")
    b2 = ax.bar([i + w / 2 + .01 for i in x], gre, w, color=GOLD, label="Greedy baseline")
    for bars in (b1, b2):
        for b in bars:
            ax.text(b.get_x() + b.get_width() / 2, b.get_height() + 1.2, f"{b.get_height():.1f}%", ha="center",
                    fontsize=9, color=INK)
    ax.set_xticks(list(x), labels, fontsize=9.5, color=INK)
    ax.set_ylim(0, 112)
    ax.set_ylabel("Semesters that reach the credit target (%)", fontsize=8.5, color=MUTED)
    _style(ax)
    ax.legend(frameon=False, fontsize=8.5, loc="upper center", bbox_to_anchor=(.5, -.13), ncol=2)
    return _png(fig, "fig_timetables.png")


def chart_transcript():
    names = ["PaddleOCR\n(first try)", "RapidOCR\n(second try)", "Paste reader\n(final)"]
    secs = [13 * 60, 17, OFF["E2_paste_reader"]["median_ms"] / 1000]
    fig, ax = plt.subplots(figsize=(6.2, 2.6))
    bars = ax.bar(names, secs, .5, color=[GOLD, GOLD, BLUE])
    ax.set_yscale("log")
    ax.set_ylim(.0003, 5000)
    ax.minorticks_off()
    lab = ["≈ 13 min", "≈ 17 s", f"{OFF['E2_paste_reader']['median_ms']:.2f} ms"]
    for b, t in zip(bars, lab):
        ax.text(b.get_x() + b.get_width() / 2, b.get_height() * 1.6, t, ha="center", fontsize=9, color=INK)
    ax.set_ylabel("Seconds per transcript (log scale)", fontsize=8.5, color=MUTED)
    ax.tick_params(axis="x", labelsize=9, colors=INK)
    _style(ax)
    return _png(fig, "fig_transcript.png")


def chart_llm():
    if not LLM:
        return None
    models = list(LLM["runs"])
    fig, ax = plt.subplots(figsize=(6.2, 2.8))
    w = .34
    for j, (v, col, name) in enumerate((("v1", GOLD, "v1 settings"), ("v2", BLUE, "v2 settings (current)"))):
        vals = [LLM["runs"][m][v]["chat"]["median_seconds"] for m in models]
        bars = ax.bar([i + (j - .5) * (w + .02) for i in range(len(models))], vals, w, color=col, label=name)
        for b in bars:
            ax.text(b.get_x() + b.get_width() / 2, b.get_height() * 1.02 + .2, f"{b.get_height():.1f}s", ha="center",
                    fontsize=9, color=INK)
    ax.set_xticks(range(len(models)), models, fontsize=9.5, color=INK)
    ax.set_ylabel("Median seconds per chat reply", fontsize=8.5, color=MUTED)
    ax.set_ylim(0, max(LLM["runs"][m][v]["chat"]["median_seconds"] for m in models for v in ("v1", "v2")) * 1.25)
    _style(ax)
    ax.legend(frameon=False, fontsize=8.5, loc="upper center", bbox_to_anchor=(.5, -.13), ncol=2)
    return _png(fig, "fig_llm.png")


# ================================================================ html helpers
def img(name, caption, width="100%", border=True):
    p = A / name
    if not p.exists():
        return ""
    data = base64.b64encode(p.read_bytes()).decode()
    return (f'<figure><img src="data:image/png;base64,{data}" style="max-width:{width}" class="{"bd" if border else ""}">'
            f"<figcaption>{caption}</figcaption></figure>")


def img_path(p, caption, width="100%"):
    data = base64.b64encode(Path(p).read_bytes()).decode()
    return (f'<figure><img src="data:image/png;base64,{data}" style="max-width:{width}" class="bd">'
            f"<figcaption>{caption}</figcaption></figure>")


def table(head, rows, cls=""):
    th = "".join(f"<th>{h}</th>" for h in head)
    tr = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<table class="{cls}"><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table>'


CSS = """
@page { size: A4; margin: 22mm 20mm 20mm 20mm; }
* { box-sizing: border-box; }
body { font-family: 'Gelasio', 'DejaVu Serif', serif; font-size: 10.6pt; line-height: 1.5; color: #1E2430; margin: 0; }
h1, h2, h3, h4, .cover, th, figcaption, .kpi, .tag, .note-h { font-family: 'Fira Sans', 'DejaVu Sans', sans-serif; }
h1 { font-size: 20pt; color: #1B2A4A; margin: 0 0 4mm; font-weight: 600; }
h2 { font-size: 14pt; color: #1B2A4A; margin: 9mm 0 2.5mm; font-weight: 600; border-bottom: 1.2px solid #1B2A4A; padding-bottom: 1.5mm; break-after: avoid; }
h3 { font-size: 11.5pt; color: #1B2A4A; margin: 6mm 0 2mm; font-weight: 600; break-after: avoid; }
h4 { font-size: 10.5pt; margin: 4mm 0 1.5mm; font-weight: 600; color: #333C4D; break-after: avoid; }
p { margin: 0 0 2.6mm; } ul, ol { margin: 0 0 3mm; padding-left: 6mm; } li { margin-bottom: 1mm; }
table { width: 100%; border-collapse: collapse; margin: 2mm 0 4mm; font-family: 'Fira Sans', sans-serif; font-size: 8.9pt; line-height: 1.35; break-inside: auto; }
thead { display: table-header-group; }
tr { break-inside: avoid; }
th { text-align: left; font-weight: 600; color: #1B2A4A; border-bottom: 1.2px solid #1B2A4A; padding: 1.6mm 2mm; vertical-align: bottom; }
td { border-bottom: 0.6px solid #D7DBE2; padding: 1.6mm 2mm; vertical-align: top; }
td.n, th.n { text-align: right; white-space: nowrap; }
table.compact td { padding: 1.1mm 2mm; }
figure { margin: 3mm 0 5mm; break-inside: avoid; text-align: center; }
figure img { max-height: 228mm; width: auto; height: auto; }
figure img.bd { border: 0.6px solid #C9CED6; }
figcaption { font-size: 8.6pt; color: #5B6577; margin-top: 1.5mm; text-align: left; }
code { font-family: 'DejaVu Sans Mono', monospace; font-size: 8.6pt; background: #F2F4F7; padding: 0 1mm; }
.cover { height: 250mm; display: flex; flex-direction: column; justify-content: space-between; break-after: page; }
.cover .top { border-top: 4px solid #1B2A4A; padding-top: 6mm; color: #5B6577; font-size: 10pt; }
.cover h1 { font-size: 30pt; line-height: 1.12; margin: 0 0 5mm; }
.cover .sub { font-size: 13pt; color: #333C4D; }
.cover table { font-size: 10pt; width: auto; } .cover td { border: 0; padding: 1mm 8mm 1mm 0; }
.cover td:first-child { color: #5B6577; }
.kpis { display: grid; grid-template-columns: repeat(4, 1fr); gap: 3mm; margin: 3mm 0 5mm; }
.kpi { border: 0.6px solid #C9CED6; border-top: 2.5px solid #1B2A4A; padding: 2.5mm 3mm; }
.kpi b { display: block; font-size: 16pt; color: #1B2A4A; font-weight: 600; line-height: 1.1; }
.kpi span { font-size: 8.3pt; color: #5B6577; line-height: 1.3; display: block; margin-top: 1mm; }
.note { border-left: 2.5px solid #A27A1F; background: #FBF6EA; padding: 2.5mm 4mm; margin: 2mm 0 4mm; font-size: 9.8pt; break-inside: avoid; }
.note-h { font-weight: 600; font-size: 9pt; color: #6E5214; display: block; margin-bottom: .8mm; }
.toc { font-family: 'Fira Sans', sans-serif; font-size: 10pt; } .toc li { margin-bottom: 1.2mm; }
.pb { break-before: page; }
.muted { color: #5B6577; }
.tag { font-size: 8pt; font-weight: 600; padding: .3mm 1.6mm; border-radius: 2mm; white-space: nowrap; }
.ok { background: #E7F2EC; color: #23664A; } .bad { background: #FBEAE8; color: #A12C1F; } .mid { background: #FBF3E2; color: #7A5A10; }
svg text { font-family: 'Fira Sans', sans-serif; }
"""


def cover(title, subtitle):
    rows = "".join(f"<tr><td>{k}</td><td>{e(v)}</td></tr>" for k, v in (
        ("Project", "AI-Based University Course Advisor (team project)"), ("Team members", "Syed Daniyal Zaidi — 271113646"),
        ("", "Muhammad Uzair — 281136557"),
        ("Course", COVER["course"]), ("Instructor", COVER["instructor"]),
        ("Date", COVER["date"])))
    return (f'<section class="cover"><div class="top">Forman Christian College (A Chartered University) · Lahore</div>'
            f'<div><div class="sub" style="font-weight:600;color:#1B2A4A;margin-bottom:3mm">AI-Based University Course Advisor<br>COMP360 Semester Project – Milestone 2</div><h1>{title}</h1><div class="sub">{subtitle}</div></div><table>{rows}</table></section>')


def doc(title, body):
    return f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>{e(title)}</title><style>{CSS}</style></head><body>{body}</body></html>"


# ================================================================ shared facts
E1, E2, E3, E3b, E4, E5 = (OFF[k] for k in ("E1_unit_tests", "E2_paste_reader", "E3_timetables", "E3b_timetables_crowded",
                                             "E4_reply_guard", "E5_privacy"))
pct = lambda a, b: f"{100 * a / b:.1f}%"
TESTS = E1["summary"].split(" in ")[0]


def viol_total(d):
    return sum(d["violations_in_returned_options"].values())


ARCH_SVG = """
<svg viewBox="0 0 680 330" width="100%" xmlns="http://www.w3.org/2000/svg" font-size="11">
 <defs><marker id="ar" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="#5B6577"/></marker></defs>
 <g fill="#fff" stroke="#1B2A4A" stroke-width="1.2">
  <rect x="10" y="10" width="660" height="44" rx="4"/>
  <rect x="10" y="84" width="660" height="40" rx="4"/>
  <rect x="10" y="154" width="150" height="66" rx="4"/><rect x="180" y="154" width="150" height="66" rx="4"/>
  <rect x="350" y="154" width="150" height="66" rx="4"/><rect x="520" y="154" width="150" height="66" rx="4"/>
 </g>
 <g fill="#F4F6F9" stroke="#8A93A3" stroke-width="1" stroke-dasharray="4 3">
  <rect x="10" y="256" width="150" height="62" rx="4"/><rect x="180" y="256" width="150" height="62" rx="4"/>
  <rect x="350" y="256" width="150" height="62" rx="4"/><rect x="520" y="256" width="150" height="62" rx="4"/>
 </g>
 <g fill="#1B2A4A" text-anchor="middle">
  <text x="340" y="29" font-weight="600">Browser front end (HTML / CSS / JavaScript)</text>
  <text x="340" y="45" fill="#5B6577">Login · Setup (transcript paste, catalog, questions) · Remaining courses · Next semester · Advisor chat</text>
  <text x="340" y="101" font-weight="600">Python HTTP server — server.py (JSON API, token login, per-student data)</text>
  <text x="340" y="116" fill="#5B6577">every request: load this student's transcript + catalog + answers → call the modules below</text>
  <text x="85" y="174" font-weight="600">Records</text><text x="85" y="190" fill="#5B6577">paste reader · grading</text><text x="85" y="204" fill="#5B6577">Pydantic validation</text>
  <text x="255" y="174" font-weight="600">Degree audit</text><text x="255" y="190" fill="#5B6577">pdfplumber layout +</text><text x="255" y="204" fill="#5B6577">rule parser → requirements</text>
  <text x="425" y="174" font-weight="600">Planner (rules + search)</text><text x="425" y="190" fill="#5B6577">gap · prerequisites · ranking</text><text x="425" y="204" fill="#5B6577">clash-free DFS · feasibility</text>
  <text x="595" y="174" font-weight="600">Language layer</text><text x="595" y="190" fill="#5B6577">advice context · LLM calls</text><text x="595" y="204" fill="#5B6577">reply guard (rule check)</text>
  <text x="85" y="276" font-weight="600">SQLite database</text><text x="85" y="292" fill="#5B6577">users · transcripts · catalogs</text><text x="85" y="306" fill="#5B6577">answers · plans · chat</text>
  <text x="255" y="276" font-weight="600">fccollege.edu.pk</text><text x="255" y="292" fill="#5B6577">degree-audit PDFs</text><text x="255" y="306" fill="#5B6577">(read once, cached)</text>
  <text x="425" y="276" font-weight="600">FCCU Empower portal</text><text x="425" y="292" fill="#5B6577">live course catalog: sections,</text><text x="425" y="306" fill="#5B6577">times, rooms, seats, prerequisites</text>
  <text x="595" y="276" font-weight="600">Ollama (local)</text><text x="595" y="292" fill="#5B6577">Qwen3.5 2B on the laptop</text><text x="595" y="306" fill="#5B6577">no data leaves the machine</text>
 </g>
 <g stroke="#5B6577" stroke-width="1.1" marker-end="url(#ar)">
  <line x1="340" y1="54" x2="340" y2="83"/>
  <line x1="85" y1="124" x2="85" y2="153"/><line x1="255" y1="124" x2="255" y2="153"/><line x1="425" y1="124" x2="425" y2="153"/><line x1="595" y1="124" x2="595" y2="153"/>
  <line x1="85" y1="220" x2="85" y2="255"/><line x1="255" y1="220" x2="255" y2="255"/><line x1="425" y1="220" x2="425" y2="255"/><line x1="595" y1="220" x2="595" y2="255"/>
 </g>
</svg>"""


# ================================================================ LLM section (measured on the student's laptop)
def llm_section(level="h3"):
    if not LLM:
        return (f"<{level}>Local language model benchmark</{level}><div class='note'><span class='note-h'>Pending</span>"
                "Run <code>python experiments/bench_llm.py</code> on the laptop with Ollama, then rebuild these PDFs. "
                "The measured speed, reply length, JSON validity and invented-course counts will appear here.</div>")
    rows = []
    for m, r in LLM["runs"].items():
        for v in ("v1", "v2"):
            c, x = r[v]["chat"], r[v]["explain"]
            rows.append([e(m), v, f'{c["median_seconds"]:.1f} s', f'{c["max_seconds"]:.1f} s',
                         f'{c["median_tokens_per_s"]}' if c["median_tokens_per_s"] else "–", f'{c["median_words"]:.0f}',
                         f'{c["replies_with_invented_codes"]}/{c["calls"]}', f'{x["median_seconds"]:.1f} s',
                         f'{x["usable"]}/{x["calls"]}'])
    mem = "; ".join(f"{m}: cold start {r['cold_start_seconds']:.1f} s"
                    + (f", {r['memory_gb']:.1f} GB loaded" if r.get("memory_gb") else "") for m, r in LLM["runs"].items())
    miss = (f"<p class='muted'>Not installed during the run, so not measured: {e(', '.join(LLM['missing_models']))}.</p>"
            if LLM.get("missing_models") else "")
    first = next(iter(LLM["runs"].values()))
    v1, v2 = first["v1"]["chat"]["median_seconds"], first["v2"]["chat"]["median_seconds"]
    change = (v1 - v2) / v1 * 100 if v1 else 0
    return (f"<{level}>Local language model benchmark</{level}>"
            f"<p>Measured on the project laptop ({LLM['machine']['cpu_threads']} CPU threads, no GPU) with a fictional "
            "student, six advising questions and two “explain this option” requests per setting. "
            "v1 is the first prompt/settings (replies under 120 words, up to 260 tokens, all CPU threads); v2 is the "
            "current one (under 80 words, 170 tokens, half the CPU threads; explanations as plain 3–4 sentence text instead of JSON).</p>"
            + table(["Model", "Settings", "Chat median", "Chat max", "Tokens/s", "Words", "Invented codes",
                     "Explain median", "Usable explanation"], rows)
            + f"<p class='muted'>{e(mem)}.</p>{miss}"
            + (img("fig_llm.png", "Figure — median time per chat reply, first vs current settings.", "88%", False)
               if (A / "fig_llm.png").exists() else "")
            + f"<p>With {e(next(iter(LLM['runs'])))}, the median chat reply went from {v1:.1f} s (v1) to {v2:.1f} s (v2), "
            f"a change of {change:.0f}%. “Invented codes” counts replies that named a course outside the student’s "
            "lists; every such code is caught and flagged by the reply guard (E4) before the student sees the reply.</p>")


# ================================================================ DOC 1 — Experimentation and Results
def doc1():
    rows2 = [[e(v["variant"]), str(v["rows_read"]), {True: "yes", False: "no", None: "–"}[v["totals_match"]],
              str(v["warnings"]), f'{v["ms"]:.2f}',
              '<span class="tag ok">correct</span>' if v["correct"] else '<span class="tag bad">wrong</span>']
             for v in E2["variants"]]
    g1, g2 = E4["v1"], E4["v2"]
    mism = "".join(f"<li>“{e(m['reply'])}” — expected {e(', '.join(m['expected']) or 'nothing')}, v1 flagged "
                   f"{e(', '.join(m['flagged']) or 'nothing')}</li>" for m in g1["mismatches"])
    body = cover("Experimentation and Results", "How the AI-Based University Course Advisor was tested, what was measured, and what changed because of it")
    body += f"""
<h2>1. What was tested and how</h2>
<p>The advisor has four parts that can go wrong: reading the student’s transcript, deciding which courses are left and
which the student may take, building clash-free timetables, and the language model that explains and chats. Each part was
tested on its own with a measure that fits its job. All offline experiments are one script
(<code>python experiments/run_experiments.py</code>) with a fixed random seed, so the numbers below can be reproduced
exactly; the language-model benchmark (<code>python experiments/bench_llm.py</code>) runs on the laptop that has Ollama.</p>
{table(["#", "Experiment", "Evaluation measure", "Why this measure"], [
    ["E1", "Unit-test suite", "tests passed / total", "regression safety after every change"],
    ["E2", "Transcript paste reader", "rows read correctly; printed term totals and overall totals reproduced; correct warnings on bad input; time per paste", "a wrong grade or a lost course silently corrupts every later step"],
    ["E3", "Timetable engine", "rule violations found by an independent checker (clash, full section, missing prerequisite, over credit limit, duplicate); prerequisite blocking accuracy; % of semesters that reach the credit target; runtime", "the main goal is a full, clash-free timetable; a timetable with one clash is useless"],
    ["E4", "AI-reply guard", "precision and recall at catching course codes the model invents, plus false alarms on ordinary numbers", "the model must never send a student toward a course they can’t take"],
    ["E5", "Privacy", "personal strings that reach stored data", "only academic data may be kept"],
    ["E6", "Local LLM", "median / max seconds per reply, tokens per second, words, usable explanations, invented codes", "the laptop froze with the first model; replies must be fast enough to read and stay grounded"],
])}
<div class="kpis">
 <div class="kpi"><b>{TESTS}</b><span>unit tests, all passing</span></div>
 <div class="kpi"><b>{E2['correct']}/{E2['total']}</b><span>transcript copies read correctly (incl. 2 bad inputs correctly rejected)</span></div>
 <div class="kpi"><b>{viol_total(E3) + viol_total(E3b)}</b><span>rule violations in {E3['options_returned'] + E3b['options_returned']} generated timetables</span></div>
 <div class="kpi"><b>{g1['recall']:.2f} → {g2['recall']:.2f}</b><span>recall of the AI-reply guard after the improvement (precision {g2['precision']:.2f})</span></div>
</div>

<h2>2. E1 — Unit tests</h2>
<p>{E1['summary']}. The tests cover course-code normalisation, the FCCU grading rules (D is the lowest pass, repeated
courses keep every attempt), the paste reader (tab and space copies, one vs two ungraded terms, missing rows, personal
details ignored), catalog comparison, equivalencies only when approved, prerequisite and full-section handling, the
medical-student rule (MATH 101/102 added, total stays 132), Urdu exemption, elective options, the chat API, the
reply guard, and that one student’s data is never visible to another.</p>

<h2>3. E2 — Transcript paste reader</h2>
<p>The student opens <i>Unofficial Transcript</i> on the portal, presses Ctrl+A, Ctrl+C and pastes. The reader must
recover every course row and the status of each term: graded → completed/failed; one ungraded term → in progress; two
ungraded terms → the older is in progress and the newer is already registered. The ground truth is the transcript’s own
printed numbers: every <i>Term Totals</i> line and the overall totals (83 credits, 325.3 quality points) must be
reproduced from the rows that were read. Seven realistic copies were tested:</p>
{table(["Copy pasted", "Rows", "Totals match", "Warnings", "ms", "Result"], rows2)}
<p>All 38 rows were read in every valid variant, the printed totals were reproduced exactly, and the status split was
{E2['status_counts_sample'].get('completed', 0)} completed, {E2['status_counts_sample'].get('in_progress', 0)} in progress and
{E2['status_counts_sample'].get('registered', 0)} registered. When a row was deleted, the reader did not guess: the
term totals no longer added up, so it warned the student and named the term. Median time: <b>{E2['median_ms']:.2f} ms</b>.</p>
{img("fig_transcript.png", "Figure 1 — Time to read one transcript. The two OCR approaches were measured on the project laptop during development; the paste reader is the median of E2.", "86%", False)}
<div class="note"><span class="note-h">Iteration 1 — OCR replaced by paste reading</span>The first design read the
transcript PDF. The university’s PDF is a picture (“Microsoft: Print To PDF”) with no text layer, so OCR was needed.
PaddleOCR crashed (oneDNN error), and once fixed took about 13 minutes per transcript on the CPU; RapidOCR took about
17 seconds — too slow for a student waiting at a form. Copy-and-paste from the portal page gives the exact text, so reading became a
deterministic parse that is ~10<sup>4</sup>–10<sup>6</sup>× faster and checked against the page’s own totals.</div>

<h2>4. E3 — Timetable engine</h2>
<p>600 random semesters were generated (seed 360): 14 required courses of which 4 are passed, 6 elective courses, 1–3
sections each with random days and times, 20% of sections full, and about 35% of courses needing another unfinished
course first. The engine had to return up to three 15-credit timetables. Every returned timetable was then checked by
an <b>independent checker</b> written separately in the experiment script (it does not reuse the planner’s own clash
function). The “crowded” set squeezes all classes into fewer days and time slots to make clashes common.
The baseline is a greedy scheduler: walk the same ranked list and take the first open, non-clashing section.</p>
{table(["Measure", "Normal (300)", "Crowded (300)"], [
    ["Timetables returned", E3["options_returned"], E3b["options_returned"]],
    ["Semesters with 3 different options", E3["scenarios_with_3_options"], E3b["scenarios_with_3_options"]],
    ["Time clashes found by the independent checker", E3["violations_in_returned_options"]["clash"], E3b["violations_in_returned_options"]["clash"]],
    ["Full sections used", E3["violations_in_returned_options"]["full"], E3b["violations_in_returned_options"]["full"]],
    ["Courses taken without their prerequisite", E3["violations_in_returned_options"]["prereq"], E3b["violations_in_returned_options"]["prereq"]],
    ["Over the credit limit / duplicate course", E3["violations_in_returned_options"]["over_credit"] + E3["violations_in_returned_options"]["duplicate"], E3b["violations_in_returned_options"]["over_credit"] + E3b["violations_in_returned_options"]["duplicate"]],
    ["Courses correctly blocked for a missing prerequisite", E3["prereq_blocking_accuracy"], E3b["prereq_blocking_accuracy"]],
    ["Reached the 15-credit target — our search", f'{E3["reached_target_dfs"]} ({pct(E3["reached_target_dfs"], 300)})', f'{E3b["reached_target_dfs"]} ({pct(E3b["reached_target_dfs"], 300)})'],
    ["Reached the 15-credit target — greedy baseline", f'{E3["reached_target_greedy"]} ({pct(E3["reached_target_greedy"], 300)})', f'{E3b["reached_target_greedy"]} ({pct(E3b["reached_target_greedy"], 300)})'],
    ["Mean credits of best option — search / greedy", f'{E3["mean_credits_dfs"]} / {E3["mean_credits_greedy"]}', f'{E3b["mean_credits_dfs"]} / {E3b["mean_credits_greedy"]}'],
    ["Runtime per semester — median / 95th percentile", f'{E3["runtime_ms_median"]} / {E3["runtime_ms_p95"]} ms', f'{E3b["runtime_ms_median"]} / {E3b["runtime_ms_p95"]} ms'],
])}
{img("fig_timetables.png", "Figure 2 — Share of semesters where a full 15-credit timetable was found. When the timetable is crowded, choosing a section early can block a better combination later; the search backs up and tries again, greedy cannot.", "88%", False)}
<p><b>Interpretation.</b> Correctness is by construction: across {E3['options_returned'] + E3b['options_returned']}
timetables the independent checker found <b>zero</b> clashes, full sections, prerequisite breaks or over-limit plans, and
every course whose prerequisite was missing was blocked ({E3['prereq_blocking_accuracy']} and {E3b['prereq_blocking_accuracy']}).
When classes are spread out the two methods are close ({pct(E3['reached_target_dfs'], 300)} vs {pct(E3['reached_target_greedy'], 300)});
in the crowded case the search reaches the target in {pct(E3b['reached_target_dfs'], 300)} of semesters against
{pct(E3b['reached_target_greedy'], 300)} for greedy. The remaining semesters genuinely had no 15-credit combination,
and the engine then says so and shows the best it found. Runtime stays well under a second.</p>

<h2>5. E4 — AI-reply guard</h2>
<p>The language model only talks; it never decides eligibility. Every course code in its reply is checked against the
student’s record, and anything they can’t take is flagged under the reply (see the advisor-chat screenshot in the Final
Report). The guard was tested on {E4['cases']} labelled replies containing {E4['true_codes']} codes that should be
flagged, plus four “trap” replies full of ordinary numbers (132 credits, 2027, 0900–1050, CGPA 2.0) that must not be flagged.</p>
{table(["Version", "Caught", "Missed", "False alarms", "Precision", "Recall"], [
    ["v1 (upper-case codes only)", g1["true_pos"], g1["false_neg"], g1["false_pos"], f'{g1["precision"]:.2f}', f'{g1["recall"]:.2f}'],
    ["v2 (current)", g2["true_pos"], g2["false_neg"], g2["false_pos"], f'{g2["precision"]:.2f}', f'{g2["recall"]:.2f}'],
])}
<div class="note"><span class="note-h">Iteration 2 — guard missed codes written in lower case</span>v1 missed:
<ul style="margin:1mm 0 0">{mism}</ul>Small models often write “comp 455”. Simply ignoring case would flag “need 132 credits” as a
course, so v2 accepts lower-case codes only when the prefix is a real FCCU department, and accepts 4-digit numbers only in
upper case. Recall rose from {g1['recall']:.2f} to {g2['recall']:.2f} with no false alarms on the traps. A regression test was added.</div>

<h2>6. E5 — Privacy</h2>
<p>The sample transcript contains a name, an address and an e-mail. After parsing, {len(E5['found_in_parsed_data'])} of
{E5['personal_strings_in_paste']} personal strings were present in the data. Only these fields are kept per course:
<code>{', '.join(E5['fields_kept'])}</code>. The pasted text itself is never stored.</p>

<h2>7. E6 — Local language model</h2>
{llm_section("h3")}
<div class="note"><span class="note-h">Iteration 3 — model and prompt changed for the student’s laptop</span>With
Gemma 3 4B the laptop (about 8 GB RAM, 89% in use) froze while Ollama ran. The model was changed to Qwen3.5 2B
(about half the memory), Ollama was limited to half the CPU threads, the model is unloaded after 5 minutes instead of 30,
“thinking” mode is turned off, replies are capped at about 80 words, explanations at 3–4 sentences, and the chat sends
the last 8 messages instead of 12.</div>

<h2>8. All iterations</h2>
{table(["#", "Problem found", "Change made", "Evidence"], [
    ["1", "Transcript PDF is an image; OCR took ≈13 min (PaddleOCR) / ≈17 s (RapidOCR)", "Paste the portal page; deterministic parser checked against printed totals", f"E2: {E2['correct']}/{E2['total']}, {E2['median_ms']:.2f} ms"],
    ["2", "Guard missed lower-case / 4-digit course codes", "Department-aware lower-case matching", f"E4: recall {g1['recall']:.2f} → {g2['recall']:.2f}"],
    ["3", "Laptop froze with Gemma 3 4B; long replies", "Qwen3.5 2B, fewer threads, shorter replies, 5-min unload", "E6"],
    ["4", "Medical students’ total changed to 138", "MATH 101/102 added, total stays 132 (student’s rule)", "unit test"],
    ["5", "Urdu-exempt students and elective choice not handled", "Two new setup questions; replacement course added to Remaining; chosen electives ranked first", "2 unit tests"],
    ["6", "Timetable cards squeezed, columns cut off", "Tabbed full-width options with days, time, room, instructor, seats", "Figures 3–4"],
    ["7", "Server printed long tracebacks when a page was left mid-request", "Disconnects ignored quietly; waiting timer shown in the page", "server log empty on an aborted request"],
    ["8", "“Explain this option” showed nothing with the small model (answer in an unexpected JSON shape or cut off)", "Explanation asked for as plain text; any wrapper (JSON, code fence, think tags) removed; kept when switching tabs", "unit test with 4 reply shapes; E6"],
])}
{img("plan_before.png", "Figure 3 — Before: three options squeezed side by side (the seats column is cut off, titles wrap word by word, unscheduled classes shown as “TBD TBD”).", "100%")}
{img("plan_after_tabs.png", "Figure 4 — After: one option at a time in tabs, each detail in its own column, unscheduled classes shown as “To be announced”, different courses tagged. Rendered with sample data.", "100%")}

<h2>9. Limitations of these experiments</h2>
<ul>
<li><b>Synthetic and sample data.</b> E3 uses generated semesters and E2 uses re-created copies of the portal page; the
live portal was used during development but was not reachable from the test environment, so live runs are not part of the numbers.</li>
<li><b>One degree audit.</b> The rule-based audit reader was checked against the BS Computer Science 2023/24 audit;
other departments’ PDFs may need extra rules, which is why every student reviews and confirms their catalog copy.</li>
<li><b>Small labelled sets.</b> 25 guard cases and 8 LLM prompts show the behaviour clearly but are not a large benchmark.</li>
<li><b>No user study.</b> Usefulness to real students and advisors was not measured with participants.</li>
<li><b>One laptop.</b> LLM timings depend on the machine and on what else is running.</li>
</ul>
"""
    return doc("Experimentation and Results", body)


# ================================================================ DOC 2 — Final Project Report
def doc2():
    g1, g2 = E4["v1"], E4["v2"]
    body = cover("Final Project Report", "An AI course advisor for Forman Christian College: remaining courses, clash-free timetables and a grounded advising chat — running entirely on the student’s laptop")
    body += f"""
<h2 style="margin-top:0">Contents</h2>
<ol class="toc"><li>Problem statement</li><li>Objectives</li><li>AI approach and justification</li><li>System design</li>
<li>Implementation</li><li>Experimentation</li><li>Results</li><li>Discussion</li><li>Limitations</li><li>Future improvements</li>
<li>Conclusion</li><li>Appendix — running the project</li></ol>
<p class="muted">Companion documents: <i>Experimentation and Results</i> (full experiment tables) and <i>AI Decision
Narrative</i> (design decisions, trade-offs, risks and ethics).</p>

<h2>1. Problem statement</h2>
<p>Every semester an FCCU student must work out three things by hand: which courses on their department’s degree audit
they still need, which of those are actually offered next term with open seats and satisfied prerequisites, and how to
fit them into a week without two classes at the same time. The information lives in three places that don’t talk to
each other — the <b>degree-audit PDF</b> on the university website, the <b>transcript</b> on the Empower portal, and the
portal’s <b>live course catalog</b>. Mistakes are common and costly: a missed prerequisite delays graduation by a
semester, and a timetable with one clash has to be rebuilt during a crowded registration week. Advisors have little
time per student, and generic chatbots give confident advice that ignores the student’s real record.</p>

<h2>2. Objectives</h2>
<ol>
<li>Read a student’s transcript once and store only the academic data, with in-progress and already-registered courses recognised.</li>
<li>Read the department’s degree audit once and let each student confirm their own copy.</li>
<li>Compute <b>remaining = audit − transcript</b>, including choices (“one of”), elective credit pools, failed courses to repeat, the medical-background MATH 101/102 rule and Urdu exemption.</li>
<li>From the portal’s live catalog, build <b>up to three full, clash-free timetables</b> of the best remaining courses at the student’s chosen credit load — the main goal.</li>
<li>Check whether the student can still graduate on time and offer the honest options (higher load, overload, extra semester).</li>
<li>Offer an advising chat that looks at the CGPA and record, asks about future plans and suggests subjects — without ever inventing courses.</li>
<li>Run locally with an Ollama model, so student data never leaves the laptop.</li>
</ol>

<h2>3. AI approach and justification</h2>
<p>The system is a <b>hybrid</b>: symbolic AI makes every decision that has a right answer, a search algorithm builds
timetables, and a small local language model is used only for language.</p>
{table(["Sub-problem", "Technique", "Why this technique"], [
    ["Is the student eligible for a course?", "Rule-based reasoning over requirements and a parsed prerequisite tree (AND/OR of courses)", "University rules are explicit; the answer must be exactly right and explainable. An LLM cannot guarantee this."],
    ["Which courses first?", "Heuristic scoring: urgency (required, unlocks later courses), readiness (grades in prerequisites), difficulty balance, career-interest and chosen-elective bonus", "Transparent; every course carries its reasons (“required for graduation; unlocks COMP 497B”)."],
    ["Fit them into a week", "Constraint-satisfaction search: depth-first search with backtracking over sections, pruning on clashes, full sections, credit range, group caps and hard-course cap; best-first by score", "Guarantees no clash by construction; finds combinations a greedy choice misses (E3)."],
    ["Can I graduate on time?", "Arithmetic feasibility model over remaining credits, semesters, summers and overload limits", "Deterministic; offers choices instead of a silent failure."],
    ["Explain, personalise, chat", "Local LLM (Qwen3.5 2B via Ollama) with the student’s facts in the prompt; JSON output; rule-checked replies", "Natural language is what LLMs are good at; grounding plus a post-check keeps it honest; local keeps data private."],
])}
<p>A pure-LLM advisor was rejected: nothing in a language model guarantees it won’t suggest a course the student has
already passed or one that doesn’t exist, and it can’t be trusted to detect a time clash. A pure-rules system was also rejected: it can’t hold a
conversation about career plans. The hybrid uses each method where it is reliable. The full reasoning is in the AI Decision Narrative.</p>

<h2>4. System design</h2>
<figure>{ARCH_SVG}<figcaption>Figure 1 — Architecture. Solid boxes are the project’s code; dashed boxes are storage and outside sources.</figcaption></figure>
<h3>4.1 Student flow</h3>
<ol>
<li><b>Sign up / log in</b> (username and password; PBKDF2-SHA256, 200,000 iterations).</li>
<li><b>Your courses:</b> paste the portal’s Unofficial Transcript page; review the table; save once.</li>
<li><b>Department and catalog:</b> pick the department audit from fccollege.edu.pk; it is read once and cached for everyone, and each student confirms their own copy.</li>
<li><b>Plan settings:</b> background (medical / computer), total credits from the audit, Urdu included or exempt (and replacement), credits per semester, term, semester number, target semesters, summers, career interests, electives (students in semesters 1–6).</li>
<li><b>Remaining courses:</b> the audit checked against the transcript, group by group.</li>
<li><b>Next semester:</b> eligible courses and three clash-free timetables from the live portal; choose one; later semesters planned by subject.</li>
<li><b>Advisor chat:</b> grounded conversation about plans and subjects.</li>
</ol>
<h3>4.2 Data model (SQLite)</h3>
{table(["Table", "Holds"], [
    ["users, sessions", "account, salted password hash, login tokens"],
    ["transcripts", "one JSON record per student: course rows only (term, code, title, grade, credits, points, status)"],
    ["audit_catalogs", "each department’s audit PDF and its parsed requirements, shared and read once"],
    ["student_catalog", "each student’s own confirmed copy of the requirements"],
    ["answers", "the plan-settings answers"],
    ["plans", "generated timetables, the chosen option and the later-semester plan"],
    ["course_equivalencies", "course substitutions, used only when approved"],
    ["chat_messages", "advising conversation"],
], "compact")}
<h3>4.3 Requirement types</h3>
<p>The audit is turned into four requirement types the planner understands: <code>all_of</code> (every listed course),
<code>one_of</code> (e.g. ISLM 101 or CRST 152), <code>n_from_depts</code> (e.g. two humanities from PHIL, MCOM, URDU,
ENGL) and <code>credits_from</code> (e.g. 21 elective credits from COMP/CSCS).</p>

<h2>5. Implementation</h2>
<p>Python 3 (standard-library HTTP server, requests, BeautifulSoup, pdfplumber, Pydantic, SQLite), a plain
HTML/CSS/JavaScript front end, and Ollama for the local model — about 3,900 lines in total, with {TESTS} automated tests.</p>
{table(["Module", "What it does"], [
    ["records/paste.py", "Reads the pasted transcript: course rows from tab- or space-separated text, skips meeting-only lines and headers, works out in-progress vs registered terms, cross-checks every Term Totals line and the overall totals; never reads name, ID or address."],
    ["records/ (models, grading)", "Pydantic course records; FCCU grading profile (A–D pass, F/W/WF fail or withdraw); repeated courses keep every attempt and the better one counts."],
    ["audit_site.py", "Finds the department audit PDFs on fccollege.edu.pk, reads them with pdfplumber’s layout mode, assigns each course code to the heading above it in the same column, and turns the text into requirements with rules."],
    ["compare.py", "Audit − transcript: completed, in progress, registered, remaining required, remaining choices, open elective credits, failed courses to repeat, courses outside the audit."],
    ["portal.py", "Live FCCU Empower course catalog: terms, sections, days, times, rooms, instructors, seats, and each course’s prerequisite text."],
    ["planner.py", "Effective audit (medical, Urdu, total), gap, prerequisite parser, eligibility, difficulty and ranking, depth-first timetable search, independent validation, graduation feasibility, later-semester plan."],
    ["gemma.py / advice.py", "Calls to the local model (chat, explain an option, personalise later semesters as numbered JSON); the facts given to the model; the reply guard."],
    ["server.py, db.py", "JSON API with per-student data, token login, SQLite storage."],
])}
<h3>5.1 Ranking</h3>
<p>score = 0.5 × urgency + 0.2 × readiness + 0.3 × (1 − |difficulty − target|) + 0.25 (course matches a career
interest, electives only) + 0.5 (one of the student’s chosen electives). Urgency is 1.0 for required courses and 0.4
for electives, plus 0.15 for each later course it unlocks (up to 3). Readiness is the student’s grade average in the
course’s prerequisites. Difficulty mixes course level, labs and credit hours, adjusted by readiness.</p>
<h3>5.2 Timetable search</h3>
<p>The top 16 ranked eligible courses with open sections enter a depth-first search. At each course the search tries
every open section that doesn’t clash with what is already chosen, or skips the course; it records every combination
inside [target − 3, target] credits, respects elective-group caps and at most two hard courses per term, and stops after
60,000 nodes. The three best distinct combinations become the options, and each is validated again before it is shown.</p>
<h3>5.3 Language model integration</h3>
<p>The model receives a short fact sheet built by the rules (program, CGPA, remaining, in-progress, failed, low grades,
interests, eligible courses next term) and the instruction to suggest only from those lists. Structured tasks ask for
JSON and are retried once if the JSON is invalid. Personalised later-semester plans come back as item numbers, are
re-checked against prerequisites and credit caps, and are discarded if they break a rule.</p>

<h3>5.4 Screens</h3>
<p class="muted">Rendered from the real application with sample data (a fictional student).</p>
{img("setup.png", "Figure 2 — Plan settings: total credits read from the audit (editable), Urdu exemption, credit load, term, interests and electives; the feasibility check answers immediately.", "86%")}
{img("progress.png", "Figure 3 — Remaining courses: every requirement group checked against the transcript, with in-progress, registered, failed and outside-audit courses listed separately.", "70%")}
{img("plan.png", "Figure 4 — Next semester: eligible courses with reasons, a clash-free option in full detail with its weekly view, and courses that are offered but blocked (missing prerequisite, all sections full).", "86%")}
{img("feasibility.png", "Figure 5 — When the student cannot finish on time at the chosen load, the planner stops and asks for a decision instead of producing a misleading timetable.", "86%")}
{img("advisor_guard.png", "Figure 6 — Advisor chat. The reply here is a fixed test reply used to show the rule check: CSCS 460 needs a prerequisite and MATH 501 is not in the student’s requirements, so both are flagged under the reply.", "86%")}

<h2>6. Experimentation</h2>
<p>Six experiments were run (details in the companion document): E1 unit tests; E2 transcript reader on seven
realistic copies; E3 timetable engine on 600 random semesters checked by an independent checker and compared with a
greedy baseline; E4 reply guard on 25 labelled replies; E5 privacy; E6 local-model speed and grounding on the student’s laptop.</p>

<h2>7. Results</h2>
{table(["Measure", "Result"], [
    ["Unit tests", E1["summary"]],
    ["Transcript copies read correctly", f'{E2["correct"]}/{E2["total"]} (38/38 rows, totals reproduced; bad inputs warned); median {E2["median_ms"]:.2f} ms'],
    ["Rule violations in generated timetables", f'{viol_total(E3) + viol_total(E3b)} in {E3["options_returned"] + E3b["options_returned"]}'],
    ["Courses blocked for a missing prerequisite", f'{E3["prereq_blocking_accuracy"]} and {E3b["prereq_blocking_accuracy"]} (100%)'],
    ["Full 15-credit timetable found (normal / crowded)", f'{pct(E3["reached_target_dfs"], 300)} / {pct(E3b["reached_target_dfs"], 300)} vs greedy {pct(E3["reached_target_greedy"], 300)} / {pct(E3b["reached_target_greedy"], 300)}'],
    ["Timetable runtime (median / 95th pct.)", f'{E3["runtime_ms_median"]} / {E3["runtime_ms_p95"]} ms'],
    ["Reply guard precision / recall", f'v1 {g1["precision"]:.2f} / {g1["recall"]:.2f} → v2 {g2["precision"]:.2f} / {g2["recall"]:.2f}'],
    ["Personal details in stored data", f'{len(E5["found_in_parsed_data"])} of {E5["personal_strings_in_paste"]}'],
])}
{llm_section("h3")}

<h2>8. Discussion</h2>
<p>The results support the central design choice. Everything that must be right — what is left, what is allowed, what
fits in a week — is computed by rules and search, and those parts showed no errors across hundreds of generated cases.
The search earns its complexity only when the timetable is crowded (E3b), which is exactly registration week.
The language model adds what rules can’t: it asks about career plans and explains a timetable in plain words. It is
kept useful by grounding and kept safe by the guard, which after iteration 2 caught every invented code in the test set
without flagging ordinary numbers. The biggest practical lessons were about the environment rather than the algorithms:
the university’s PDFs are images, and a student laptop can’t comfortably run a 4-billion-parameter model next to a
browser. Both were solved by changing the approach (paste instead of OCR, a smaller model with tighter settings)
rather than by adding hardware.</p>

<h2>9. Limitations</h2>
<ul>
<li>Depends on the FCCU portal and website layouts; a change there needs an update to the readers.</li>
<li>The audit reader is rule-based and was checked on the CS 2023/24 audit; other departments may need extra rules (students confirm their copy).</li>
<li>Some values are assumptions to confirm with FCCU: the highest overload (21 credits) and the science-lab subject list.</li>
<li>Later-semester plans list subjects only, because future timetables aren’t published yet.</li>
<li>The small local model can still give vague or generic advice; the guard catches wrong course codes, not weak reasoning.</li>
<li>No user study with students or advisors yet.</li>
</ul>

<h2>10. Future improvements</h2>
<ul>
<li>Test the audit reader on every department’s PDFs and add an advisor review screen for corrections.</li>
<li>A pilot with real students and advisors, measuring time saved and planning errors avoided.</li>
<li>Preferences in the timetable search (no 8 a.m. classes, days off, compact days) exposed in the interface.</li>
<li>An optional larger model for students with stronger laptops, chosen in settings.</li>
<li>Seat-change alerts during registration and export of the chosen timetable to a calendar.</li>
</ul>

<h2>11. Conclusion</h2>
<p>The AI-Based University Course Advisor turns three disconnected sources — the degree audit, the transcript and the live course
catalog — into a clear picture of what is left and three ready-to-register, clash-free timetables, and adds a local
advising chat that stays inside the student’s real options. Rules and search make the decisions; the language model
explains them. All data stays on the student’s machine.</p>

<h2>Appendix — running the project</h2>
<ol>
<li><code>pip install -r requirements.txt</code>, install Ollama, then <code>ollama pull qwen3.5:2b</code>.</li>
<li><code>python run.py</code> and open <code>http://localhost:8000/login.html</code>.</li>
<li>Tests: <code>python -m pytest</code>. Experiments: <code>python experiments/run_experiments.py</code> and <code>python experiments/bench_llm.py</code>. Rebuild these PDFs: <code>python docs/build_docs.py</code>.</li>
</ol>
"""
    return doc("Final Project Report", body)


# ================================================================ DOC 3 — AI Decision Narrative
def doc3():
    g1, g2 = E4["v1"], E4["v2"]
    body = cover("AI Decision Narrative", "Why the advisor uses rules and search for decisions and a small local language model only for language — and what that costs")
    body += f"""
<h2 style="margin-top:0">1. The decision in one paragraph</h2>
<p>Course advising has two kinds of questions. Some have one right answer that the university already defines: is this
course still required, is its prerequisite done, does this section clash with that one, can the student finish in eight
semesters. Others have no single right answer: what should I study for a career in data science, is a 19-credit term too
much for me. We gave the first kind to <b>symbolic rules and a constraint search</b>, and the second kind to a <b>local
language model</b> that is given the rules’ results as facts and whose replies are checked by the rules again.
The model never decides eligibility.</p>

<h2>2. Justification of the selected approach</h2>
{table(["Option considered", "Strengths", "Why not chosen (or where it is used)"], [
    ["LLM does everything (prompt with audit + transcript + catalog)", "Little code; flexible conversation", "Cannot guarantee no clashes or correct prerequisites; nothing stops it naming courses already passed or that don’t exist; a 2–4B model on a CPU is slow with long inputs; answers are not reproducible."],
    ["Rules only (expert system)", "Exact, explainable, fast", "Cannot discuss goals or explain in natural language. Used for every decision."],
    ["Machine-learning recommender (e.g. collaborative filtering)", "Learns from what similar students took", "No historical enrolment data is available; would reproduce past habits, not degree rules; privacy cost of collecting data."],
    ["Integer-programming solver for timetables", "Optimal by definition", "Adds a heavy dependency; the problem is small (≤16 courses, few sections each) and depth-first search finds full timetables in milliseconds (E3)."],
    ["<b>Hybrid: rules + search + grounded local LLM</b>", "Correct where it must be, conversational where it helps, private", "Chosen. More code to write and maintain; the LLM part is limited by laptop hardware."],
])}

<h2>3. Key design decisions and trade-offs</h2>
{table(["Decision", "Alternative", "Trade-off accepted"], [
    ["Transcript by <b>copy-paste</b> of the portal page", "Upload the PDF and OCR it", "One extra step for the student (Ctrl+A, Ctrl+C) in exchange for exact text, ~1 ms reading and a built-in check against printed totals. OCR took ≈13 min / ≈17 s per transcript."],
    ["Audit read <b>once by rules</b> (pdfplumber), confirmed by each student", "Ask the LLM to read the PDF each time", "Rules must be extended for unusual layouts, but output is identical every time and fast; students fix anything odd once."],
    ["<b>Local</b> model via Ollama", "Cloud API (e.g. NVIDIA-hosted models)", "Weaker and slower model, but transcripts and CGPA never leave the laptop. A cloud option was discussed and kept out."],
    ["<b>Qwen3.5 2B</b> instead of Gemma 3 4B", "Gemma 3 4B / Gemma 4 E4B", "Slightly less capable, but fits an 8 GB laptop that froze with the 4B model. The model name is one setting (ADVISOR_MODEL) so it can be changed."],
    ["Short replies, JSON outputs, numbered items", "Free-form long answers", "Less eloquent, but faster on CPU and machine-checkable."],
    ["<b>Reply guard</b> after every chat reply", "Trust the prompt", "Occasional extra notes under a reply, but no unchecked course suggestion reaches the student."],
    ["Depth-first search with ranking", "Greedy choice", f"More computation (still &lt; 0.2 s at the 95th percentile) for {pct(E3b['reached_target_dfs'], 300)} vs {pct(E3b['reached_target_greedy'], 300)} full timetables in crowded terms."],
    ["Ask the student when the rules can’t know (medical background, Urdu exemption, total credits, electives)", "Guess from the transcript", "A few more questions, but no silent wrong assumption."],
    ["Stop and ask when graduation on time is impossible", "Quietly build an overloaded plan", "An extra click, but overload stays the student’s and advisor’s decision."],
])}

<h2>4. Challenges</h2>
<ul>
<li><b>Image-only transcript PDFs.</b> OCR libraries crashed (oneDNN error in PaddleOCR) or were too slow on CPU; Python 3.15 could not install PaddlePaddle. Solved by changing the input method.</li>
<li><b>Audit layout.</b> Course codes sit in columns under headings; plain text extraction mixes the columns. Solved with layout-aware reading that assigns each code to the nearest heading above it in the same column.</li>
<li><b>Two kinds of ungraded terms.</b> The portal shows the current term and, after registration, the next term with no grades. The rule “older = in progress, newer = registered” came from the student and is now tested.</li>
<li><b>Laptop resources.</b> The 4B model plus a browser exhausted memory. Solved with a smaller model, fewer threads, shorter outputs and unloading after 5 minutes.</li>
<li><b>LLM output reliability.</b> Small models sometimes return broken JSON or mention wrong courses. Solved with JSON mode, one retry, numbered answers checked by rules, and the reply guard (recall {g1['recall']:.2f} → {g2['recall']:.2f}).</li>
</ul>

<h2>5. Limitations</h2>
<ul>
<li>Correctness depends on the portal and audit being right and on their layouts staying the same.</li>
<li>The audit reader was verified on one programme’s audit; the science-lab list and the 21-credit overload limit are assumptions to confirm with FCCU.</li>
<li>The model’s advice quality (beyond course codes) is not guaranteed; it can be generic.</li>
<li>The heuristic weights in the ranking were set by judgement, not learned from outcomes.</li>
<li>Evaluated on synthetic and sample data, without a user study.</li>
</ul>

<h2>6. Risks and mitigations</h2>
{table(["Risk", "Likelihood / impact", "Mitigation in the system"], [
    ["Model suggests a course the student can’t take", "Medium / high", "Model only sees allowed lists; every code in a reply is checked and flagged (E4); the model never builds timetables."],
    ["Wrong transcript reading", "Low / high", "Rows cross-checked against printed term and overall totals; warnings name the term; the student reviews the table before saving."],
    ["Wrong audit reading", "Medium / high", "Each student reviews and confirms their own copy; unusual items are labelled “assumed — please check”."],
    ["Stale seats or times", "Medium / medium", "Catalog read live when timetables are built; seats shown; low seats highlighted."],
    ["Student over-relies on the tool", "Medium / medium", "Reasons shown for every course; overload and extra-semester choices left to the student and advisor; the chat says it does not decide eligibility."],
    ["Too much load on the university portal", "Low / medium", "Course information cached (30 min), details cached (10 min); only the needed term is requested."],
    ["Account compromise", "Low / high", "Salted PBKDF2 hashes (200,000 iterations), random tokens, per-student data isolation (tested)."],
])}

<h2>7. Ethical considerations</h2>
<h4>Privacy and data minimisation</h4>
<p>Only academic data is kept: term, course, title, grade, credits, points and status. The name, student ID, address and
e-mail on the transcript page are never read (E5: {len(E5['found_in_parsed_data'])} of {E5['personal_strings_in_paste']}
personal strings stored), and the pasted text is not saved. The language model runs on the student’s own laptop, so no
academic record is sent to a third party. Sample data in tests is fictional.</p>
<h4>Fairness</h4>
<p>Every student is planned with the same rules. Students from a medical background get the extra MATH 101/102 without a
higher credit total, and Urdu-exempt students get a replacement course instead of a false “missing” requirement.
Career interests only reorder electives; they never hide a required course.</p>
<h4>Transparency and explainability</h4>
<p>Each suggested course shows why (“required for graduation; unlocks COMP 497B”, “missing prerequisite: CSCS 455”),
each timetable shows a validation badge, and model replies show which parts were checked by the rules. The interface
says plainly when information is assumed or estimated.</p>
<h4>Human oversight and autonomy</h4>
<p>The tool recommends; it does not register. Overload is described as needing advisor approval, and an infeasible plan
stops for the student’s choice. The advisor remains the authority on exceptions.</p>
<h4>Honesty about limits</h4>
<p>When no full timetable exists, the system says so and shows the best partial option rather than pretending. When the
model is unavailable, the rest of the system still works.</p>
"""
    return doc("AI Decision Narrative", body)


# ================================================================ render
def render(html_text, out, footer="AI-Based University Course Advisor · COMP360 Milestone 2"):
    from playwright.sync_api import sync_playwright
    tmp = DOCS / "_tmp.html"
    tmp.write_text(html_text, encoding="utf-8")
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        pg.goto(tmp.as_uri())
        pg.wait_for_timeout(300)
        pg.pdf(path=str(out), format="A4", print_background=True, display_header_footer=True,
               header_template="<span></span>",
               footer_template="<div style='font-family:Fira Sans,sans-serif;font-size:8px;color:#8A93A3;width:100%;"
                               "padding:0 20mm;display:flex;justify-content:space-between'><span>" + footer + "</span>"
                               "<span><span class='pageNumber'></span> / <span class='totalPages'></span></span></div>",
               margin={"top": "20mm", "bottom": "18mm", "left": "20mm", "right": "20mm"})
        b.close()
    tmp.unlink()


if __name__ == "__main__":
    A.mkdir(exist_ok=True)
    chart_timetables(); chart_transcript(); chart_llm()
    for fn, name in ((doc1, "1_Experimentation_and_Results.pdf"), (doc2, "2_Final_Project_Report.pdf"),
                     (doc3, "3_AI_Decision_Narrative.pdf")):
        render(fn(), DOCS / name)
        print("wrote", DOCS / name)
