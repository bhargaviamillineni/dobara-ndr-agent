"""Conversations saved in SQLite, so a restart does not lose them. TMS keys are never written to disk."""
import json, sqlite3, threading


class Store:
    def __init__(self, path="dobara.db"):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.lock = threading.Lock()
        with self.lock, self.db:
            self.db.execute("CREATE TABLE IF NOT EXISTS conversations (id TEXT PRIMARY KEY, data TEXT)")

    def save(self, conv):
        with self.lock, self.db:
            self.db.execute("INSERT OR REPLACE INTO conversations VALUES (?, ?)",
                            (conv["id"], json.dumps(conv, ensure_ascii=False)))

    def get(self, conv_id):
        with self.lock:
            row = self.db.execute("SELECT data FROM conversations WHERE id = ?", (conv_id,)).fetchone()
        return json.loads(row[0]) if row else None

    def all(self):
        with self.lock:
            rows = self.db.execute("SELECT data FROM conversations").fetchall()
        return [json.loads(r[0]) for r in rows]
