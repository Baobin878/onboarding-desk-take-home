"""The CRM attributes all API writes to one user. Keep the real operator here."""

import json
import sqlite3
from datetime import datetime, timezone


class Activity:
    def __init__(self, path: str):
        # The app runs one event loop. Each short SQLite operation is synchronous.
        self.db = sqlite3.connect(path)
        self.db.execute("""
            CREATE TABLE IF NOT EXISTS activity (
                id INTEGER PRIMARY KEY, at TEXT NOT NULL, operator TEXT NOT NULL,
                action TEXT NOT NULL, case_id TEXT NOT NULL, before_json TEXT,
                after_json TEXT, error TEXT
            )
        """)

    def close(self):
        self.db.close()

    def record(self, now: datetime, operator: str, action: str, case_id: str,
               before: dict | None, after: dict | None, error: str | None):
        at = now.astimezone(timezone.utc).isoformat(timespec="microseconds")
        with self.db:
            self.db.execute(
                """INSERT INTO activity (at, operator, action, case_id, before_json, after_json, error)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (at, operator, action, case_id, json.dumps(before), json.dumps(after), error),
            )

    def page(self, case_id: str | None, page: int, size: int) -> dict:
        where, args = (" WHERE case_id = ?", (case_id,)) if case_id else ("", ())
        total = self.db.execute("SELECT COUNT(*) FROM activity" + where, args).fetchone()[0]
        # Sequence breaks timestamp ties, especially when APP_NOW is fixed.
        result = self.db.execute(
            "SELECT id, at, operator, action, case_id, before_json, after_json, error FROM activity"
            + where + " ORDER BY at DESC, id DESC LIMIT ? OFFSET ?",
            (*args, size, min((page - 1) * size, total)),
        )
        rows = [
            {"id": str(row_id), "at": at, "operator": operator, "action": action,
             "caseId": cid, "before": json.loads(before), "after": json.loads(after),
             "result": "failed" if error else "success", "error": error}
            for row_id, at, operator, action, cid, before, after, error in result
        ]
        return {"rows": rows, "total": total}
