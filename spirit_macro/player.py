"""루틴 재생 (pydirectinput — DirectInput 게임용 스캔코드 입력)."""
from __future__ import annotations

import time
from typing import Callable

import pydirectinput

from .gamewindow import GameWindow
from .routine import Routine

pydirectinput.PAUSE = 0  # 이벤트 사이 기본 대기 제거 (타이밍은 녹화값 사용)
pydirectinput.FAILSAFE = False


class Player:
    def __init__(self, gw: GameWindow, log: Callable[[str], None] = print):
        self.gw = gw
        self.log = log

    def play(self, routine: Routine, should_abort: Callable[[], bool], speed: float = 1.0) -> bool:
        """루틴을 1회 재생. 끝까지 재생하면 True, 중단되면 False.
        중단/종료 시 눌려 있는 키와 버튼은 모두 뗀다."""
        speed = max(speed, 0.1)
        keys: set[str] = set()
        buttons: set[str] = set()
        start = time.perf_counter()
        try:
            for ev in routine.events:
                target = start + ev["t"] / speed
                while True:
                    if should_abort():
                        return False
                    remain = target - time.perf_counter()
                    if remain <= 0:
                        break
                    time.sleep(min(remain, 0.01))
                self._do(ev, keys, buttons)
            return True
        finally:
            for k in keys:
                pydirectinput.keyUp(k)
            for b in buttons:
                pydirectinput.mouseUp(button=b)

    def _do(self, ev: dict, keys: set[str], buttons: set[str]) -> None:
        t = ev["type"]
        if t == "key_down":
            pydirectinput.keyDown(ev["key"])
            keys.add(ev["key"])
        elif t == "key_up":
            pydirectinput.keyUp(ev["key"])
            keys.discard(ev["key"])
        elif t in ("mouse_down", "mouse_up"):
            x, y = self.gw.to_screen(ev["x"], ev["y"])
            pydirectinput.moveTo(x, y)
            if t == "mouse_down":
                pydirectinput.mouseDown(button=ev["button"])
                buttons.add(ev["button"])
            else:
                pydirectinput.mouseUp(button=ev["button"])
                buttons.discard(ev["button"])
