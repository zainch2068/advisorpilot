"""FCCU degree-audit checklists: https://www.fccollege.edu.pk/degree-audit-checklists/

1. list_catalogs()  -> every department and its catalog PDFs (scraped from the page's accordions)
2. fetch_pdf(url)   -> PDF bytes
3. read_layout(pdf) -> page text with the 2-column layout kept (pdfplumber) + a code->section map built
                       from word positions, so "Core Courses" and "Supporting courses" are not mixed up
4. rule_parse(...)  -> requirements built by rules from that layout
5. read_catalog(pdf) -> the final, checked requirement data (steps 3 + 4 + clean_audit)
"""
import io
import re
import time

import pdfplumber
import requests
from bs4 import BeautifulSoup

PAGE = "https://www.fccollege.edu.pk/degree-audit-checklists/"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) FCCU-course-advisor-student-project"
CODE_RE = re.compile(r"\b([A-Z]{2,4})\s+(\d{3}[A-Z]?)\b")
_CACHE = {"at": 0.0, "data": None}


# ---------------------------------------------------------------- 1. catalog list
def list_catalogs(force: bool = False) -> list[dict]:
    """[{department, catalogs: [{title, url, year}]}] — cached for 1 hour."""
    if _CACHE["data"] and not force and time.time() - _CACHE["at"] < 3600:
        return _CACHE["data"]
    html = requests.get(PAGE, headers={"User-Agent": UA}, timeout=40).text
    soup = BeautifulSoup(html, "html.parser")
    out = []
    for panel in soup.select(".fusion-panel"):
        head = panel.select_one(".fusion-toggle-heading") or panel.select_one(".panel-title")
        body = panel.select_one(".panel-body") or panel
        if not head:
            continue
        cats = []
        for a in body.find_all("a", href=True):
            title = " ".join(a.get_text(" ").split())
            if title and a["href"].lower().split("?")[0].endswith(".pdf"):
                cats.append({"title": title, "url": a["href"], "year": catalog_year(title)})
        if cats:
            out.append({"department": " ".join(head.get_text(" ").split()), "catalogs": cats})
    _CACHE.update(at=time.time(), data=out)
    return out


def _plural(w: str) -> str:
    w = re.sub(r"(ies|es|s)$", lambda m: "y" if m.group(1) == "ies" else ("e" if m.group(1) == "es" and w.endswith("ces") else ""), w)
    return w[:-1] + "ies" if w.endswith("y") else w + "s"


def catalog_year(title: str) -> str:
    """'Computer Science 2023-2024 Catalog' -> '2023-24'; '2015/16 thru 2018/19' -> '2015/16-2018/19'."""
    years = re.findall(r"(20\d\d)\s*[-/]\s*(20\d\d|\d\d)", title)
    if years:
        return " to ".join(f"{a}-{b[-2:]}" for a, b in years)
    one = re.findall(r"20\d\d", title)
    return one[0] if one else ""


# ---------------------------------------------------------------- 2. download
def fetch_pdf(url: str) -> bytes:
    r = requests.get(url, headers={"User-Agent": UA}, timeout=60)
    r.raise_for_status()
    if not r.content.startswith(b"%PDF"):
        raise ValueError("The catalog link did not return a PDF.")
    return r.content


# ---------------------------------------------------------------- 3. layout-aware reading
def read_layout(pdf_bytes: bytes) -> dict:
    """Returns {'text': layout text, 'sections': {code: heading}, 'codes': [all codes in order]}."""
    pages_text, sections, codes = [], {}, []
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        for page in pdf.pages:
            pages_text.append(page.extract_text(layout=True) or "")
            segs = _segments(page.extract_words(keep_blank_chars=False, use_text_flow=False))
            headings = []                                   # (top, x0, text)
            for s in segs:
                txt = s["text"]
                if ":" in txt and not CODE_RE.search(txt.split(":")[0]) and not txt[0].isdigit():
                    headings.append((s["top"], s["x0"], txt.split(":")[0].strip()))
                for m in CODE_RE.finditer(txt):
                    code = f"{m.group(1)} {m.group(2)}"
                    if code in sections:
                        continue
                    # nearest heading above whose column overlaps this segment's start
                    above = [h for h in headings if h[0] < s["top"] and abs(h[1] - s["x0"]) < 120]
                    if not above:
                        above = [h for h in headings if h[0] < s["top"] and h[1] <= s["x0"] + 10]
                    sections[code] = above[-1][2] if above else ""
                    codes.append(code)
    if not "".join(pages_text).strip():
        raise ValueError("This PDF has no text layer (it is a scanned image).")
    return {"text": "\n".join(pages_text), "sections": sections, "codes": codes}


def _segments(words: list[dict]) -> list[dict]:
    """Group words into rows, then split each row into column segments at big horizontal gaps."""
    rows = {}
    for w in words:
        rows.setdefault(round(w["top"] / 3), []).append(w)
    segs = []
    for key in sorted(rows):
        row = sorted(rows[key], key=lambda w: w["x0"])
        cur = [row[0]]
        for w in row[1:]:
            if w["x0"] - cur[-1]["x1"] > 25:                # column gap
                segs.append(_seg(cur)); cur = [w]
            else:
                cur.append(w)
        segs.append(_seg(cur))
    return segs


def _seg(ws):
    return {"text": " ".join(w["text"] for w in ws).replace("_", " ").strip(), "x0": ws[0]["x0"], "top": ws[0]["top"]}


# ---------------------------------------------------------------- 4. rules (backup + check for Gemma)
def rule_parse(layout: dict) -> dict:
    t = re.sub(r"[ \t]+", " ", layout["text"])
    num = lambda pat, d=None, f=int: (f(m.group(1)) if (m := re.search(pat, t, re.I)) else d)
    audit = {"program": "", "catalog_year": "", "requirements": [], "deficiency": None,
             "total_credits": num(r"(\d{3})\s*earned credits"),
             "min_cgpa": num(r"CGPA\s*(\d\.\d+)\s*\+", 2.0, float),
             "min_major_cgpa": num(r"Major CGPA\s*(\d\.\d+)", None, float),
             "min_upper_level_courses": num(r"300/400 level courses\s*\(need\s*(\d+)\)")}
    head = re.search(r"Degree Audit\s+(.+?)\s{2,}(\d{4}/\d{2,4})", layout["text"])
    if head:
        audit["program"], audit["catalog_year"] = head.group(1).strip(), head.group(2)
    # one_of: "ISLM 101 or CRST 152 (note)"
    one_of_codes = set()
    for m in re.finditer(r"([A-Z]{2,4} \d{3}[A-Z]?) or ([A-Z]{2,4} \d{3}[A-Z]?)\s*(\(([^)]*)\))?", t):
        audit["requirements"].append({"group": "Religious / choice", "type": "one_of",
                                      "courses": [m.group(1), m.group(2)], "note": m.group(4) or ""})
        one_of_codes |= {m.group(1), m.group(2)}
    # deficiency
    dm = re.search(r"deficiency courses?\s*\(?((?:[A-Z]{2,4} \d{3}[A-Z]?(?:\s*(?:&|and|,)\s*)?)+)", t, re.I)
    defi = sorted(set(CODE_RE.findall(dm.group(1)))) if dm else []
    defi_codes = {f"{a} {b}" for a, b in defi}
    if defi_codes:
        audit["deficiency"] = {"courses": sorted(defi_codes), "total_credits": num(r"will be (\d{3})"),
                               "note": "Pre-medical background or no Mathematics at Intermediate/A-Level"}
    # all_of per layout section
    groups = {}
    for code in layout["codes"]:
        if code in one_of_codes or code in defi_codes:
            continue
        groups.setdefault(layout["sections"].get(code) or "Required courses", []).append(code)
    for g, cs in groups.items():
        if "cgpa" in g.lower():          # CSCS 100 is only mentioned in the CGPA note
            continue
        audit["requirements"].append({"group": g, "type": "all_of", "courses": cs, "note": ""})
    # "N other humanities:" / "N Other Social Sciences:" + department list on the next line
    lines = [l.strip() for l in layout["text"].splitlines()]
    for i, l in enumerate(lines):
        m = re.match(r"(\d)\s+(?:other\s+)?([A-Za-z ]+?)s?:", l, re.I)
        if m and i + 1 < len(lines):
            depts = re.findall(r"\b([A-Z]{3,4})\b", lines[i + 1])
            if len(depts) >= 3:
                audit["requirements"].append({"group": _plural(m.group(2).strip().title()), "type": "n_from_depts",
                                              "count": int(m.group(1)), "depts": depts, "min_credits": 0, "note": ""})
        lab = re.match(r"(\d)\s+science lab course of (\d) credits\s*(\(([^)]*)\))?", l, re.I)
        if lab:
            audit["requirements"].append({"group": "Science Lab", "type": "n_from_depts", "count": int(lab.group(1)),
                                          "min_credits": int(lab.group(2)),
                                          "note": ((lab.group(4) or "") + " · subject list not printed in the PDF (assumed) — please check").strip(" ·"),
                                          "depts": ["BIOL", "CHEM", "ENVR", "BTNY", "ZOOL", "BIOT"]})
        el = re.search(r"Electives?:?\s*\(Must total (\d+) credit", l, re.I)
        if el:
            depts = sorted({d for d in re.findall(r"\b([A-Z]{4})\b", " ".join(lines[i + 1:i + 6])) if not CODE_RE.search(d + " 100")})
            audit["requirements"].append({"group": "Major Electives", "type": "credits_from", "credits": int(el.group(1)),
                                          "depts": depts or ["CSCS"], "note": ""})
    return audit


# ---------------------------------------------------------------- 5. validation + final result
TYPES = ("all_of", "one_of", "n_from_depts", "credits_from")


def norm_code(code) -> str | None:
    m = CODE_RE.search(str(code or "").upper())
    return f"{m.group(1)} {m.group(2)}" if m else None


def codes_in_text(text: str) -> set[str]:
    return {f"{a} {b}" for a, b in CODE_RE.findall((text or "").upper())}


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------- transcript
# ---------------------------------------------------------------- audit

def clean_audit(d: dict) -> dict:
    reqs, warnings = [], []
    for i, r in enumerate(d.get("requirements") or []):
        t = r.get("type")
        if t not in TYPES:
            warnings.append(f"Dropped a requirement with unknown type {t!r}")
            continue
        item = {"group": (r.get("group") or f"Requirement {i + 1}").strip(), "type": t, "note": r.get("note") or ""}
        if t in ("all_of", "one_of"):
            codes = [norm_code(c) for c in r.get("courses") or []]
            bad = [c for c, n in zip(r.get("courses") or [], codes) if not n]
            if bad:
                warnings.append(f"{item['group']}: unreadable course codes {bad}")
            item["courses"] = list(dict.fromkeys(c for c in codes if c))
        else:
            item["depts"] = list(dict.fromkeys(str(x).upper().strip() for x in r.get("depts") or []
                                               if re.fullmatch(r"[A-Za-z]{2,4}", str(x).strip())))
            if t == "n_from_depts":
                item["count"] = int(_num(r.get("count")) or 1)
                item["min_credits"] = int(_num(r.get("min_credits")) or 0)
            else:
                item["credits"] = int(_num(r.get("credits")) or 0)
        reqs.append(item)
    total = _num(d.get("total_credits"))
    if not total or not 100 <= total <= 170:
        warnings.append(f"Total credits '{d.get('total_credits') or ''}' looks wrong — please check it.")
    upper = _num(d.get("min_upper_level_courses"))
    if upper and upper > 40:
        warnings.append(f"300/400-level courses needed is {upper:.0f}? That should be a count like 12.")
    seen = {}
    for r in reqs:
        for c in r.get("courses", []):
            if c in seen:
                warnings.append(f"{c} appears in both '{seen[c]}' and '{r['group']}'.")
            seen.setdefault(c, r["group"])
    return {"program": d.get("program") or "", "catalog_year": d.get("catalog_year") or "",
            "total_credits": int(total) if total else None, "min_cgpa": _num(d.get("min_cgpa")),
            "min_major_cgpa": _num(d.get("min_major_cgpa")),
            "min_upper_level_courses": int(upper) if upper else None,
            "requirements": reqs, "warnings": warnings}


def read_catalog(pdf_bytes: bytes) -> dict:
    """PDF -> checked requirements. Every course code must really appear in the PDF; deficiency courses are kept
    separate (they only apply to some students)."""
    layout = read_layout(pdf_bytes)
    rules = rule_parse(layout)
    out = clean_audit(rules)
    in_pdf = codes_in_text(layout["text"])
    defi = set((rules.get("deficiency") or {}).get("courses") or [])
    for r in out["requirements"]:
        if "courses" in r:
            r["courses"] = [c for c in r["courses"] if c in in_pdf and c not in defi]
    out["requirements"] = [r for r in out["requirements"] if r.get("courses") or r.get("depts")]
    for k in ("total_credits", "min_cgpa", "min_major_cgpa", "min_upper_level_courses", "program", "catalog_year"):
        if rules.get(k) not in (None, ""):
            out[k] = rules[k]
    out["deficiency"] = rules.get("deficiency")
    out["source"] = "rules"
    return out
