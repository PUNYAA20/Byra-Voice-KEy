"""SQLite storage. Raw audio is never stored: it is forwarded to Eidos and discarded."""
import json
import os
import sqlite3
import time

DB_PATH = os.environ.get("EIDOS_DB", os.path.join(os.path.dirname(__file__), "eidos.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    speaker_id   TEXT PRIMARY KEY,
    display_name TEXT,
    language     TEXT,
    consent_at   REAL,
    samples      INTEGER DEFAULT 0,
    created_at   REAL
);
CREATE TABLE IF NOT EXISTS attempts (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    ts               REAL,
    speaker_id       TEXT,
    language         TEXT,
    purpose          TEXT,
    amount           INTEGER,
    source           TEXT,
    decision         TEXT,
    similarity       REAL,
    deepfake_verdict TEXT,
    deepfake_score   REAL,
    challenge_status TEXT,
    outcome          TEXT,
    reasons          TEXT,
    checks           TEXT,
    latency_ms       REAL,
    demo_mode        INTEGER,
    resolution       TEXT,
    resolved_by      TEXT,
    resolved_at      REAL,
    otp              TEXT
);
-- Every change to a person's voiceprint, for the audit record (no audio, only what happened and why).
CREATE TABLE IF NOT EXISTS voice_updates (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts          REAL,
    speaker_id  TEXT,
    kind        TEXT,   -- enrolment | renewal (2-yearly) | early_update (staff-approved) | staff_update (sample added at the counter)
    via         TEXT,   -- service_centre | voice_pass | staff_in_person
    attempt_id  INTEGER,
    samples     INTEGER,
    note        TEXT
);
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
"""
UPDATE_KINDS = ("renewal", "early_update", "staff_update")  # enrolment itself is not counted as an update


def conn():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    return c


def init():
    with conn() as c:
        c.executescript(SCHEMA)
        for stmt in ("ALTER TABLE attempts ADD COLUMN refresh_used INTEGER",   # added after the first release
                     "ALTER TABLE users ADD COLUMN early_update_allowed INTEGER DEFAULT 0"):
            try:
                c.execute(stmt)
            except sqlite3.OperationalError:
                pass


def meta_get(k, default=None):
    with conn() as c:
        r = c.execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone()
        return r["v"] if r else default


def meta_set(k, v):
    with conn() as c:
        c.execute("INSERT INTO meta(k, v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, v))


# ---------------------------------------------------------------- voiceprint update record
def log_voice_update(speaker_id, kind, via, attempt_id=None, samples=None, note=None):
    with conn() as c:
        c.execute("INSERT INTO voice_updates(ts, speaker_id, kind, via, attempt_id, samples, note) VALUES(?,?,?,?,?,?,?)",
                  (time.time(), speaker_id, kind, via, attempt_id, samples, note))


def voice_updates(speaker_id):
    with conn() as c:
        return [dict(r) for r in c.execute("SELECT * FROM voice_updates WHERE speaker_id=? ORDER BY ts", (speaker_id,))]


def all_voice_updates():
    with conn() as c:
        return [dict(r) for r in c.execute("SELECT * FROM voice_updates ORDER BY ts")]


def set_early_update_allowed(speaker_id, allowed):
    with conn() as c:
        c.execute("UPDATE users SET early_update_allowed=? WHERE speaker_id=?", (1 if allowed else 0, speaker_id))


def voice_summary(speaker_id, renewal_days, now=None):
    """Where this person's voiceprint stands: last update, next 2-yearly renewal, and how many updates per year."""
    now = now or time.time()
    user = get_user(speaker_id) or {}
    hist = voice_updates(speaker_id)
    enrolled = next((h["ts"] for h in hist if h["kind"] == "enrolment"), user.get("created_at"))
    last = max([h["ts"] for h in hist] + [enrolled or 0]) or None
    updates = [h for h in hist if h["kind"] in UPDATE_KINDS]
    by_year = {}
    for h in updates:
        y = time.localtime(h["ts"]).tm_year
        by_year[y] = by_year.get(y, 0) + 1
    next_due = (last + renewal_days * 86400) if last else None
    return {
        "enrolled_at": enrolled, "last_update_at": last, "next_due_at": next_due,
        "is_due": bool(next_due and now >= next_due),
        "early_update_allowed": bool(user.get("early_update_allowed")),
        "updates_total": len(updates), "updates_this_year": by_year.get(time.localtime(now).tm_year, 0),
        "updates_last_12_months": sum(1 for h in updates if now - h["ts"] <= 365 * 86400),
        "by_year": by_year, "history": hist,
    }


def similarity_history(speaker_id, n=8):
    """Recent Eidos similarities for one person (oldest first), for the voice-drift hint on the dashboard."""
    with conn() as c:
        rows = c.execute("SELECT similarity, decision FROM attempts WHERE speaker_id=? AND similarity IS NOT NULL "
                         "ORDER BY id DESC LIMIT ?", (speaker_id, n)).fetchall()
    return [{"similarity": r["similarity"], "decision": r["decision"]} for r in reversed(rows)]


def upsert_user(speaker_id, display_name, language, samples):
    now = time.time()
    with conn() as c:
        c.execute(
            """INSERT INTO users(speaker_id, display_name, language, consent_at, samples, created_at)
               VALUES(?,?,?,?,?,?)
               ON CONFLICT(speaker_id) DO UPDATE SET display_name=excluded.display_name,
               language=excluded.language, samples=excluded.samples""",
            (speaker_id, display_name, language, now, samples, now),
        )


def get_user(speaker_id):
    with conn() as c:
        r = c.execute("SELECT * FROM users WHERE speaker_id=?", (speaker_id,)).fetchone()
        return dict(r) if r else None


def delete_user(speaker_id):
    with conn() as c:
        c.execute("DELETE FROM users WHERE speaker_id=?", (speaker_id,))
        c.execute("DELETE FROM voice_updates WHERE speaker_id=?", (speaker_id,))


def list_users():
    with conn() as c:
        return [dict(r) for r in c.execute("SELECT * FROM users ORDER BY created_at DESC")]


def log_attempt(**kw):
    kw["ts"] = time.time()
    kw["reasons"] = json.dumps(kw.get("reasons", []))
    kw["checks"] = json.dumps(kw.get("checks", []))
    cols = ",".join(kw.keys())
    qs = ",".join("?" for _ in kw)
    with conn() as c:
        cur = c.execute(f"INSERT INTO attempts({cols}) VALUES({qs})", list(kw.values()))
        return cur.lastrowid


def get_attempt(aid):
    with conn() as c:
        r = c.execute("SELECT * FROM attempts WHERE id=?", (aid,)).fetchone()
        return dict(r) if r else None


def update_attempt(aid, **kw):
    sets = ",".join(f"{k}=?" for k in kw)
    with conn() as c:
        c.execute(f"UPDATE attempts SET {sets} WHERE id=?", list(kw.values()) + [aid])


def recent_soft_failures(speaker_id, window_s=900):
    """Retries in the last 15 minutes, used to stop asking and offer a fallback."""
    since = time.time() - window_s
    with conn() as c:
        # The counter restarts after a PASS or any FALLBACK/FLAG (a fresh journey).
        last = c.execute(
            "SELECT MAX(ts) t FROM attempts WHERE speaker_id=? AND outcome IN ('PASS','FALLBACK','FLAG')",
            (speaker_id,),
        ).fetchone()["t"] or 0
        r = c.execute(
            "SELECT COUNT(*) n FROM attempts WHERE speaker_id=? AND ts>? AND outcome='RETRY'",
            (speaker_id, max(since, last)),
        ).fetchone()
        return r["n"]


def attempts(limit=200):
    with conn() as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM attempts ORDER BY id DESC LIMIT ?", (limit,))]
    for r in rows:
        r["reasons"] = json.loads(r["reasons"] or "[]")
        r["checks"] = json.loads(r["checks"] or "[]")
        r.pop("otp", None)
    return rows
