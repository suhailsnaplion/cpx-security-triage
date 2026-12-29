"""A small notebook for one agent. Each agent has its own table and never opens another's.

With Supabase set up, notes go to the table memory_<agent>. Without it, to a local file.
"""

import json
from threading import Lock

from alert_helper import config, database

HOW_MANY = 100  # only look at the most recent notes


class Memory:
    def __init__(self, agent_name):
        self.table = f"memory_{agent_name}"
        self.path = config.STORAGE_DIR / f"{self.table}.jsonl"
        self.lock = Lock()  # several alerts can run at once: one reader or writer at a time

    def add(self, entry: dict):
        if config.USE_SUPABASE:
            database.insert(self.table, {"entry": entry})
            return
        with self.lock:
            self.path.parent.mkdir(exist_ok=True)
            with self.path.open("a", encoding="utf-8") as file:
                file.write(json.dumps(entry) + "\n")

    def recent(self, source: str) -> list[dict]:
        """Return the latest notes about one alert source, newest first."""
        if config.USE_SUPABASE:
            rows = database.select(
                self.table,
                select="entry",
                order="id.desc",
                limit=HOW_MANY,
                **{"entry->>source": f"eq.{source}"},
            )
            return [row["entry"] for row in rows]
        with self.lock:
            text = self.path.read_text(encoding="utf-8") if self.path.exists() else ""
        entries = [json.loads(line) for line in text.split("\n") if line]
        return [entry for entry in reversed(entries) if entry["source"] == source][:HOW_MANY]
