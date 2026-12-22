"""Monthly quota using a SQLite database on a persistent mounted volume."""
import sqlite3
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path

LIMIT = 1000

def reserve(path, now=None):
    if not Path(path).is_absolute() or not Path(path).parent.is_dir():
        raise RuntimeError("Persistent quota storage unavailable")
    month = (now or datetime.now(ZoneInfo("Asia/Jerusalem"))).astimezone(ZoneInfo("Asia/Jerusalem")).strftime("%Y-%m")
    with sqlite3.connect(path, timeout=10, isolation_level=None) as db:
        db.execute("CREATE TABLE IF NOT EXISTS quota (month TEXT PRIMARY KEY, used INTEGER NOT NULL)")
        db.execute("BEGIN IMMEDIATE")
        db.execute("INSERT OR IGNORE INTO quota VALUES (?,0)", (month,))
        changed = db.execute("UPDATE quota SET used=used+1 WHERE month=? AND used<?", (month,LIMIT)).rowcount
        if not changed:
            db.rollback()
            raise RuntimeError("Google monthly quota exhausted")
        used = db.execute("SELECT used FROM quota WHERE month=?", (month,)).fetchone()[0]
        db.commit()
        return {"month":month,"used":used,"remaining":LIMIT-used}
