"""루틴(녹화된 이벤트 목록) 데이터 모델.

이벤트 형식:
  {"t": 1.234, "type": "key_down",   "key": "a"}
  {"t": 1.500, "type": "key_up",     "key": "a"}
  {"t": 2.000, "type": "mouse_down", "button": "left", "x": 120, "y": 340}
  {"t": 2.080, "type": "mouse_up",   "button": "left", "x": 120, "y": 340}
t 는 루틴 시작 기준 초, x/y 는 게임 창 클라이언트 기준 좌표.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field


@dataclass
class Routine:
    events: list[dict] = field(default_factory=list)

    @property
    def duration(self) -> float:
        return self.events[-1]["t"] if self.events else 0.0

    def __len__(self) -> int:
        return len(self.events)

    def summary(self) -> str:
        keys = sum(1 for e in self.events if e["type"] == "key_down")
        clicks = sum(1 for e in self.events if e["type"] == "mouse_down")
        return f"{self.duration:.1f}초 / 키 {keys}회 / 클릭 {clicks}회"

    def save(self, path: str) -> None:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"version": 1, "events": self.events}, f, ensure_ascii=False, indent=1)

    @classmethod
    def load(cls, path: str) -> "Routine":
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        events = data["events"] if isinstance(data, dict) else data
        events.sort(key=lambda e: e["t"])
        return cls(events=events)

    @classmethod
    def load_optional(cls, path: str) -> "Routine | None":
        if not path or not os.path.exists(path):
            return None
        r = cls.load(path)
        return r if r.events else None
