"""A small notebook for one agent. Each agent has its own file and never opens another's."""

import json
from threading import Lock

from alert_helper import config


class Memory:
    def __init__(self, agent_name):
        self.path = config.STORAGE_DIR / f"memory_{agent_name}.jsonl"
        self.lock = Lock()  # several alerts can run at once: one reader or writer at a time

    def add(self, entry: dict):
        self.path.parent.mkdir(exist_ok=True)
        with self.lock, self.path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(entry) + "\n")

    def all(self) -> list[dict]:
        with self.lock:
            text = self.path.read_text(encoding="utf-8") if self.path.exists() else ""
        return [json.loads(line) for line in text.split("\n") if line]

    def clear(self):
        self.path.unlink(missing_ok=True)
