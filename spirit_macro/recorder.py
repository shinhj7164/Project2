"""키보드 + 마우스 클릭 녹화."""
from __future__ import annotations

import threading
import time

from pynput import keyboard, mouse

from .gamewindow import GameWindow
from .keys import HOTKEYS, key_to_name
from .routine import Routine


class Recorder:
    def __init__(self, gw: GameWindow):
        self.gw = gw
        self._events: list[dict] = []
        self._pressed: set[str] = set()
        self._t0 = 0.0
        self._lock = threading.Lock()
        self._kb: keyboard.Listener | None = None
        self._ms: mouse.Listener | None = None

    @property
    def recording(self) -> bool:
        return self._kb is not None

    def start(self) -> None:
        if self.recording:
            return
        self._events = []
        self._pressed = set()
        self._t0 = time.perf_counter()
        self._kb = keyboard.Listener(on_press=self._on_press, on_release=self._on_release)
        self._ms = mouse.Listener(on_click=self._on_click)
        self._kb.start()
        self._ms.start()

    def stop(self) -> Routine:
        for listener in (self._kb, self._ms):
            if listener:
                listener.stop()
        self._kb = self._ms = None
        t = self._now()
        with self._lock:
            # 녹화 중 눌린 채로 끝난 키는 떼기 이벤트 추가
            for name in list(self._pressed):
                self._events.append({"t": t, "type": "key_up", "key": name})
            events = list(self._events)
        return Routine(events=events)

    def _now(self) -> float:
        return round(time.perf_counter() - self._t0, 4)

    def _add(self, ev: dict) -> None:
        with self._lock:
            self._events.append(ev)

    def _on_press(self, key):
        name = key_to_name(key)
        if not name or name in HOTKEYS:
            return
        if name in self._pressed:  # 키 꾹 누를 때 반복 입력 무시
            return
        self._pressed.add(name)
        self._add({"t": self._now(), "type": "key_down", "key": name})

    def _on_release(self, key):
        name = key_to_name(key)
        if not name or name in HOTKEYS:
            return
        self._pressed.discard(name)
        self._add({"t": self._now(), "type": "key_up", "key": name})

    def _on_click(self, x, y, button, pressed):
        btn = {mouse.Button.left: "left", mouse.Button.right: "right",
               mouse.Button.middle: "middle"}.get(button)
        if not btn:
            return
        rx, ry = self.gw.to_relative(int(x), int(y))
        self._add({"t": self._now(), "type": "mouse_down" if pressed else "mouse_up",
                   "button": btn, "x": rx, "y": ry})
