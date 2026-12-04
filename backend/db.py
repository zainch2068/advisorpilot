"""SQLite storage: database/course_advisor.db (tables in database/schema.sql).

users            username + salted PBKDF2 password hash
sessions         login tokens
transcripts      each student's confirmed academic record (course rows)
audit_catalogs   one row per degree-audit PDF: the PDF + the automatic reading, cached so it is downloaded/read once
student_catalog  each student's OWN copy of their catalog (their edits + confirmation) — never shared
answers          the student's MCQ answers (credit hours, summer, deficiency, overload…)
chat_messages    the student's advisor chat with Gemma
plans            next-semester options, the chosen one and the future plan
"""
import hashlib
import hmac
import json
import secrets
import sqlite3
from datetime import datetime
from pathlib import Path

DB_DIR = Path(__file__).resolve().parent.parent / "database"
DB_PATH = DB_DIR / "course_advisor.db"          # created automatically on first run
SCHEMA = (DB_DIR / "schema.sql").read_text(encoding="utf-8")


def connect():
    DB_DIR.mkdir(exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    cols = {r[1] for r in con.execute("PRAGMA table_info(student_catalog)")}
    if "data_json" not in cols:                       # database made by the previous version
        con.execute("ALTER TABLE student_catalog ADD COLUMN data_json TEXT")
        con.execute("ALTER TABLE student_catalog ADD COLUMN confirmed INTEGER DEFAULT 0")
    return con


def _now():
    return datetime.now().isoformat(timespec="seconds")


# ---------------------------------------------------------------- auth
def _hash(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 200_000).hex()


def create_user(username: str, password: str, name: str = "") -> int:
    username = username.strip().lower()
    if len(username) < 3 or not username.replace("_", "").replace(".", "").isalnum():
        raise ValueError("Username: at least 3 letters/numbers (. and _ allowed).")
    if len(password) < 6:
        raise ValueError("Password must be at least 6 characters.")
    salt = secrets.token_hex(16)
    with connect() as con:
        if con.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
            raise ValueError("That username is taken.")
        return con.execute("INSERT INTO users(username,name,pw_hash,salt,created_at) VALUES(?,?,?,?,?)",
                           (username, name.strip(), _hash(password, salt), salt, _now())).lastrowid


def login(username: str, password: str) -> str:
    with connect() as con:
        u = con.execute("SELECT * FROM users WHERE username=?", (username.strip().lower(),)).fetchone()
        if not u or not hmac.compare_digest(u["pw_hash"], _hash(password, u["salt"])):
            raise ValueError("Wrong username or password.")
        token = secrets.token_urlsafe(32)
        con.execute("INSERT INTO sessions VALUES(?,?,?)", (token, u["user_id"], _now()))
        return token


def logout(token: str):
    with connect() as con:
        con.execute("DELETE FROM sessions WHERE token=?", (token,))


def user_for(token: str) -> dict | None:
    if not token:
        return None
    with connect() as con:
        r = con.execute("SELECT u.user_id, u.username, u.name FROM sessions s JOIN users u USING(user_id) "
                        "WHERE s.token=?", (token,)).fetchone()
        return dict(r) if r else None


# ---------------------------------------------------------------- transcript
def save_transcript(user_id: int, data: dict):
    """The student's confirmed academic record (course rows only)."""
    with connect() as con:
        con.execute("INSERT OR REPLACE INTO transcripts VALUES(?,?,?,?,?,?)",
                    (user_id, None, "", "", json.dumps(data), _now()))


def load_transcript(user_id: int) -> dict | None:
    with connect() as con:
        r = con.execute("SELECT data_json, uploaded_at FROM transcripts WHERE user_id=?", (user_id,)).fetchone()
    return {**json.loads(r["data_json"]), "uploaded_at": r["uploaded_at"]} if r else None


# ---------------------------------------------------------------- audit catalogs (shared by all students)
def get_catalog(url: str = None, catalog_id: int = None) -> dict | None:
    with connect() as con:
        r = con.execute("SELECT catalog_id, department, title, year, url, data_json, confirmed, saved_at "
                        "FROM audit_catalogs WHERE url=? OR catalog_id=?", (url, catalog_id)).fetchone()
    if not r:
        return None
    d = dict(r)
    d["data"] = json.loads(d.pop("data_json") or "null")
    return d


def save_catalog(department, title, year, url, pdf, data, confirmed) -> int:
    with connect() as con:
        old = con.execute("SELECT catalog_id FROM audit_catalogs WHERE url=?", (url,)).fetchone()
        if old:
            con.execute("UPDATE audit_catalogs SET data_json=?, confirmed=?, saved_at=?"
                        + (", file=?" if pdf else "") + " WHERE catalog_id=?",
                        (json.dumps(data), int(confirmed), _now(), *([pdf] if pdf else []), old["catalog_id"]))
            return old["catalog_id"]
        return con.execute("INSERT INTO audit_catalogs(department,title,year,url,file,data_json,confirmed,saved_at) "
                           "VALUES(?,?,?,?,?,?,?,?)",
                           (department, title, year, url, pdf, json.dumps(data), int(confirmed), _now())).lastrowid


def link_catalog(user_id: int, catalog_id: int, data: dict):
    """Give the student their own copy of the catalog (unconfirmed until they confirm it)."""
    with connect() as con:
        con.execute("INSERT OR REPLACE INTO student_catalog VALUES(?,?,?,0)", (user_id, catalog_id, json.dumps(data)))


def confirm_student_catalog(user_id: int, data: dict):
    with connect() as con:
        con.execute("UPDATE student_catalog SET data_json=?, confirmed=1 WHERE user_id=?", (json.dumps(data), user_id))


def student_catalog(user_id: int) -> dict | None:
    """The student's own catalog: shared title/url + THEIR data and confirmation."""
    with connect() as con:
        r = con.execute("SELECT catalog_id, data_json, confirmed FROM student_catalog WHERE user_id=?", (user_id,)).fetchone()
    if not r:
        return None
    c = get_catalog(catalog_id=r["catalog_id"])
    c["data"], c["confirmed"] = json.loads(r["data_json"] or "null") or c["data"], r["confirmed"]
    return c


# ---------------------------------------------------------------- answers + plans
def save_answers(user_id: int, data: dict):
    with connect() as con:
        con.execute("INSERT OR REPLACE INTO answers VALUES(?,?,?)", (user_id, json.dumps(data), _now()))


def load_answers(user_id: int) -> dict:
    with connect() as con:
        r = con.execute("SELECT data_json FROM answers WHERE user_id=?", (user_id,)).fetchone()
    return json.loads(r["data_json"]) if r else {}


def save_plan(user_id: int, term: str, plan: dict) -> int:
    with connect() as con:
        return con.execute("INSERT INTO plans(user_id,term,plan_json,created_at) VALUES(?,?,?,?)",
                           (user_id, term, json.dumps(plan), _now())).lastrowid


def choose_plan(user_id: int, plan_id: int, index: int, future: dict):
    with connect() as con:
        con.execute("UPDATE plans SET chosen=?, future_json=? WHERE plan_id=? AND user_id=?",
                    (index, json.dumps(future), plan_id, user_id))


def load_plan(user_id: int, plan_id: int = None) -> dict | None:
    with connect() as con:
        q = "SELECT * FROM plans WHERE user_id=?" + (" AND plan_id=?" if plan_id else "") + " ORDER BY plan_id DESC LIMIT 1"
        r = con.execute(q, (user_id, plan_id) if plan_id else (user_id,)).fetchone()
    if not r:
        return None
    return {"plan_id": r["plan_id"], "term": r["term"], "plan": json.loads(r["plan_json"]), "chosen": r["chosen"],
            "future": json.loads(r["future_json"]) if r["future_json"] else None, "created_at": r["created_at"]}


# ---------------------------------------------------------------- approved course equivalencies
def equivalencies(catalog_id: int | None) -> list[dict]:
    with connect() as con:
        rows = con.execute("SELECT from_code, to_code, note, approved FROM course_equivalencies "
                           "WHERE approved=1 AND (catalog_id IS NULL OR catalog_id=?)", (catalog_id,)).fetchall()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------- advisor chat
def chat_history(user_id: int, limit: int = 40) -> list[dict]:
    with connect() as con:
        rows = con.execute("SELECT role, content, created_at FROM chat_messages WHERE user_id=? "
                           "ORDER BY id DESC LIMIT ?", (user_id, limit)).fetchall()
    return [dict(r) for r in reversed(rows)]


def add_chat(user_id: int, role: str, content: str):
    with connect() as con:
        con.execute("INSERT INTO chat_messages(user_id, role, content, created_at) VALUES(?,?,?,?)",
                    (user_id, role, content, _now()))


def clear_chat(user_id: int):
    with connect() as con:
        con.execute("DELETE FROM chat_messages WHERE user_id=?", (user_id,))


def setup_status(user_id: int) -> dict:
    t, c, a = load_transcript(user_id), student_catalog(user_id), load_answers(user_id)
    return {"transcript": bool(t), "catalog": bool(c and c["confirmed"]), "answers": bool(a.get("credits")),
            "catalog_title": c["title"] if c else None}
