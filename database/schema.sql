-- FCCU Course Advisor — SQLite tables (db.py runs this automatically)
CREATE TABLE IF NOT EXISTS users (
  user_id    INTEGER PRIMARY KEY AUTOINCREMENT,
  username   TEXT UNIQUE NOT NULL,
  name       TEXT,
  pw_hash    TEXT NOT NULL,
  salt       TEXT NOT NULL,
  created_at TEXT
);
CREATE TABLE IF NOT EXISTS sessions (
  token      TEXT PRIMARY KEY,
  user_id    INTEGER REFERENCES users(user_id),
  created_at TEXT
);
-- each student's confirmed academic record (course rows in data_json)
CREATE TABLE IF NOT EXISTS transcripts (
  user_id     INTEGER PRIMARY KEY REFERENCES users(user_id),
  file        BLOB,
  file_name   TEXT,
  file_type   TEXT,
  data_json   TEXT,
  uploaded_at TEXT
);
CREATE TABLE IF NOT EXISTS audit_catalogs (
  catalog_id  INTEGER PRIMARY KEY AUTOINCREMENT,
  department  TEXT,
  title       TEXT,
  year        TEXT,
  url         TEXT UNIQUE,
  file        BLOB,
  data_json   TEXT,
  confirmed   INTEGER DEFAULT 0,
  saved_at    TEXT
);
CREATE TABLE IF NOT EXISTS student_catalog (
  user_id    INTEGER PRIMARY KEY REFERENCES users(user_id),
  catalog_id INTEGER REFERENCES audit_catalogs(catalog_id),
  data_json  TEXT,
  confirmed  INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS answers (
  user_id    INTEGER PRIMARY KEY REFERENCES users(user_id),
  data_json  TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS plans (
  plan_id     INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id     INTEGER REFERENCES users(user_id),
  term        TEXT,
  plan_json   TEXT,
  chosen      INTEGER,
  future_json TEXT,
  created_at  TEXT
);

-- approved course equivalencies: a course taken under from_code counts as to_code.
-- catalog_id NULL = applies to every catalog. Only rows with approved = 1 are used.
CREATE TABLE IF NOT EXISTS course_equivalencies (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  catalog_id  INTEGER REFERENCES audit_catalogs(catalog_id),
  from_code   TEXT NOT NULL,
  to_code     TEXT NOT NULL,
  note        TEXT,
  approved    INTEGER DEFAULT 0,
  created_at  TEXT
);

-- advisor chat with Gemma, per student
CREATE TABLE IF NOT EXISTS chat_messages (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id    INTEGER REFERENCES users(user_id),
  role       TEXT,          -- 'user' | 'assistant'
  content    TEXT,
  created_at TEXT
);
