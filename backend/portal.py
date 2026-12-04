"""Live access to the FCCU Empower public Course Catalog (no login pages).

Same requests the portal's own page makes:
  GET  fusebox.cfm?fuseaction=CourseCatalog&rpt=1      -> terms, departments, token
  POST fusebox.cfm?fuseaction=CourseCatalog&rpt=1      -> departments offered in a term
  POST cfcs/courseCatalog.cfc?method=GetList           -> sections (times, rooms, seats, instructors)
  POST cfcs/courseCatalog.cfc?method=GetMoreInfo&id=…  -> course notes / prerequisite
"""
import json
import re
import threading
import time
from urllib.parse import quote

import requests
from bs4 import BeautifulSoup

BASE = "https://mysis-fccollege.empower-xl.com"
CATALOG = BASE + "/fusebox.cfm?fuseaction=CourseCatalog&rpt=1"
GETLIST = BASE + "/cfcs/courseCatalog.cfc?method=GetList"
MOREINFO = BASE + "/cfcs/courseCatalog.cfc?method=GetMoreInfo"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) FCCU-catalog-student-project"
MIN_GAP = 0.5          # seconds between portal requests


class Portal:
    """One browser-like session with the portal."""

    def __init__(self):
        self.s = requests.Session()
        self.s.headers.update({"User-Agent": UA})
        self.lock = threading.Lock()
        self.last = 0.0

    def _req(self, method, url, data=None, raw_body=None, ajax=False):
        with self.lock:
            wait = MIN_GAP - (time.time() - self.last)
            if wait > 0:
                time.sleep(wait)
            headers = {}
            if ajax:
                headers["X-Requested-With"] = "XMLHttpRequest"
            if raw_body is not None:
                headers["Content-Type"] = "application/x-www-form-urlencoded; charset=UTF-8"
            r = self.s.request(method, url, data=raw_body if raw_body is not None else data,
                               headers=headers, timeout=40)
            self.last = time.time()
            r.raise_for_status()
            return r.text

    def page(self, term=None):
        """Catalog page (fresh token). With a term, the portal reloads the dropdowns for that term."""
        f = parse_form(self._req("GET", CATALOG))
        if term:
            f2 = parse_form(self._req("POST", CATALOG, data={**f["hidden"], "empower_global_term_id": term}))
            f2["hidden"] = f2["hidden"] or f["hidden"]
            return f2
        return f

    def sections(self, term, dept="", descr=""):
        token = self.page()["hidden"].get("token", "")
        fields = [("fuseaction", "CourseCatalog"), ("screen_width", "1280"), ("token", token),
                  ("empower_global_term_id", term), ("cs_descr", descr), ("empower_global_dept_id", dept),
                  ("empower_global_course_id", ""), ("cs_sess_id", ""), ("cs_loca_id", ""), ("cs_inst_id", ""),
                  ("cs_classroom", ""), ("cs_emph_id", ""), ("CS_time_start", ""), ("CS_time_end", ""), ("status", "1")]
        body = "&".join(f"{k}={quote(str(v))}" for k, v in fields)
        resp = json.loads(self._req("POST", GETLIST, raw_body=body, ajax=True))
        if not resp.get("SUCCESS"):
            raise RuntimeError(resp.get("MSG") or "portal returned no data")
        return parse_sections(resp.get("html", ""))

    def detail(self, cid, fuseaction, token):
        # values are sent raw (not URL-encoded), exactly like the portal's own script does
        url = f"{MOREINFO}&id={cid}&fuseaction={fuseaction}&token={token}"
        resp = json.loads(self._req("POST", url, ajax=True))
        if not resp.get("SUCCESS"):
            raise RuntimeError(resp.get("MSG") or "no detail")
        return parse_detail(resp.get("html", ""))


INFO_CACHE = {"at": 0.0, "map": {}, "terms": []}


def course_info() -> dict:
    """{code: {title, credits}} from the two newest regular terms on the portal (live, cached 30 min)."""
    if time.time() - INFO_CACHE["at"] < 1800 and INFO_CACHE["map"]:
        return INFO_CACHE
    terms = [t for t, _ in PORTAL.page()["selects"].get("empower_global_term_id", []) if re.fullmatch(r"\d{4}(SP|SU|FA)", t)]
    info, used = {}, []
    for t in [x for x in terms if not x.endswith("SU")][:2]:
        for sec in PORTAL.sections(t, ""):
            info.setdefault(sec["code"], {"title": sec["title"], "credits": sec["credits"]})
        used.append(t)
    INFO_CACHE.update(at=time.time(), map=info, terms=used)
    return INFO_CACHE


DETAIL_CACHE: dict = {}          # course detail rarely changes; kept 10 minutes while the server runs


def cached_detail(d: dict) -> dict:
    key = d["cid"]
    hit = DETAIL_CACHE.get(key)
    if hit and time.time() - hit[0] < 600:
        return hit[1]
    info = PORTAL.detail(d["cid"], d.get("fuseaction") or "CourseCatalog", d["token"])
    DETAIL_CACHE[key] = (time.time(), info)
    return info


# ---------------------------------------------------------------- parsing (BeautifulSoup)
def clean(t):
    return " ".join((t or "").replace("\xa0", " ").split())


def cell_lines(div):
    return [clean(x) for x in div.get_text("\n").split("\n") if clean(x)]


def parse_form(html):
    soup = BeautifulSoup(html, "html.parser")
    hidden = {i["name"]: i.get("value", "") for i in soup.find_all("input", {"type": "hidden"}) if i.get("name")}
    selects = {}
    for s in soup.find_all("select"):
        selects[s.get("name")] = [[o.get("value", ""), clean(o.get_text())] for o in s.find_all("option") if o.get("value")]
    return {"hidden": hidden, "selects": selects}


SECTION_RE = re.compile(r"^([A-Z]{2,4})\s+(\d{3}[A-Z]?)\s+([A-Z0-9]{1,3})$")
TIME_RE = re.compile(r"(\d{1,2}:\d{2})\s*-\s*(\d{1,2}:\d{2})")


def parse_meeting(cells):
    """Cells after the course/credit columns: classroom, schedule, instructor, [offer, available, detail]."""
    m = {"room": " ".join(cell_lines(cells[0])) if cells else "TBD", "start_date": None, "days": "",
         "start": None, "end": None}
    for line in (cell_lines(cells[1]) if len(cells) > 1 else []):
        if line.startswith("start:"):
            m["start_date"] = line.split(":", 1)[1].strip()
        elif TIME_RE.search(line):
            a, b = TIME_RE.search(line).groups()
            m["start"], m["end"] = a.zfill(5), b.zfill(5)
        elif re.fullmatch(r"[MTWRFSU ]+", line):
            m["days"] = line.replace(" ", "")
    instructor = clean(cells[2].get_text()) if len(cells) > 2 else ""
    nums = [clean(c.get_text()) for c in cells[3:5]]
    link = cells[-1].select_one("span.detail > a") if cells else None
    return m, instructor, nums, link


def parse_sections(html):
    """Each section starts with a row whose 2nd column is 'COMP 102 A' + title; lab/extra meetings follow
    in rows that start with an empty wide column. Offer/Available/Detail sit on the section's last row."""
    soup = BeautifulSoup(html, "html.parser")
    out, cur = [], None
    for row in soup.select("div.ui-grid-row"):
        cells = row.find_all("div", recursive=False)
        if len(cells) < 2 or row.find("hr") or row.find("form"):
            continue
        lines = cell_lines(cells[1])
        sm = SECTION_RE.match(lines[0]) if lines else None
        if sm and len(cells) >= 6:
            cur = {"code": f"{sm.group(1)} {sm.group(2)}", "section": sm.group(3), "title": " ".join(lines[1:]),
                   "credits": _num(cells[2].get_text()), "instructor": "", "offer": None, "available": None,
                   "meetings": [], "detail": None}
            out.append(cur)
            rest = cells[3:]
        elif cur is not None and "start:" in row.get_text():
            rest = cells[1:]
        else:
            continue
        m, instructor, nums, link = parse_meeting(rest)
        cur["meetings"].append(m)
        cur["instructor"] = cur["instructor"] or instructor
        if len(nums) == 2 and all(n.isdigit() for n in nums):
            cur["offer"], cur["available"] = int(nums[0]), int(nums[1])
        if link is not None:
            cur["detail"] = {"cid": link.get("data-cid"), "fuseaction": link.get("data-fuseaction"),
                             "token": link.get("data-token")}
    return out


def _num(t):
    try:
        return float(clean(t))
    except ValueError:
        return None


def parse_detail(html):
    soup = BeautifulSoup(html, "html.parser")
    info = {}
    for row in soup.select("div.ui-grid-row"):
        cells = row.find_all("div", recursive=False)
        if len(cells) >= 2:
            label = clean(cells[0].get_text())
            value = "\n".join(cell_lines(cells[1]))
            if label:
                info.setdefault(label, value)
            elif value and "title" not in info:
                info["title"] = value
    notes = info.get("Course Notes", "")
    pre = re.search(r"Pre-?requisites?\s*:\s*(.+)", notes, re.I)
    return {"course": info.get("Course"), "title": info.get("title"), "end_date": info.get("End Date"),
            "notes": notes, "prerequisite": pre.group(1).strip() if pre else None,
            "lab": "lab course" in notes.lower()}


# ---------------------------------------------------------------- local web server
PORTAL = Portal()
