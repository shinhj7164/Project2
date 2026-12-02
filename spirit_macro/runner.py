"""메인 실행 흐름.

  메인 루틴 반복 재생
    ├─ 타이머 만료 → 정지 (옵션: 종료 루틴 실행)
    └─ 다른 유저 감지 → 메인 루틴 즉시 중단
         → 채널 이동 루틴 → 대기 → 재확인
             ├─ 안 보이면 메인 루틴 재개
             └─ N회 실패 → 정지 (옵션: 종료 루틴 실행)
"""
from __future__ import annotations

import threading
import time
import traceback
from typing import Callable

from .config import Config
from .gamewindow import GameWindow
from .player import Player
from .routine import Routine
from .watcher import Watcher

REASONS = {
    "stopped": "사용자 정지",
    "timeout": "타이머 만료",
    "done": "루틴 완료",
    "evade_failed": "채널 이동 후에도 계속 감지됨",
    "error": "오류",
}


class Runner(threading.Thread):
    def __init__(self, cfg: Config, gw: GameWindow,
                 log: Callable[[str], None],
                 on_state: Callable[[str], None],
                 on_finish: Callable[[str], None]):
        super().__init__(daemon=True)
        self.cfg = cfg
        self.gw = gw
        self.log = log
        self.on_state = on_state
        self.on_finish = on_finish
        self.player = Player(gw, log)
        self.stop_event = threading.Event()
        self.alert = threading.Event()
        self.watcher: Watcher | None = None
        self.deadline = (time.monotonic() + cfg.timer_minutes * 60) if cfg.timer_enabled else None

    # ---- 외부에서 호출 ----
    def request_stop(self) -> None:
        self.stop_event.set()

    def remaining(self) -> float | None:
        if self.deadline is None:
            return None
        return max(0.0, self.deadline - time.monotonic())

    # ---- 내부 ----
    def _timed_out(self) -> bool:
        return self.deadline is not None and time.monotonic() >= self.deadline

    def _sleep(self, sec: float) -> None:
        self.stop_event.wait(sec)

    def run(self) -> None:
        reason = "stopped"
        try:
            main = Routine.load_optional(self.cfg.main_routine)
            if main is None:
                self.log(f"메인 루틴이 없습니다: {self.cfg.main_routine}")
                reason = "error"
                return
            channel = Routine.load_optional(self.cfg.channel_routine)
            exit_r = Routine.load_optional(self.cfg.exit_routine)

            if self.gw.title and not self.gw.focus():
                self.log("게임 창을 찾지 못했습니다. 화면 절대좌표 기준으로 동작합니다.")

            if self.cfg.watch_enabled:
                self.watcher = Watcher(self.gw, self.cfg, self.alert, self.log)
                self.watcher.start()
                if channel is None:
                    self.log("[주의] 채널 이동 루틴이 없어 감지 시 바로 정지합니다.")

            self.log(f"시작 — 메인 루틴 {main.summary()}")
            while not self.stop_event.is_set():
                if self._timed_out():
                    reason = "timeout"
                    break
                self.on_state("실행 중")
                done = self.player.play(
                    main,
                    lambda: self.stop_event.is_set() or self.alert.is_set() or self._timed_out(),
                    self.cfg.speed,
                )
                if self.stop_event.is_set():
                    break
                if self._timed_out():
                    reason = "timeout"
                    break
                if self.alert.is_set():
                    if not self._evade(channel):
                        reason = "evade_failed"
                        break
                    continue
                if done and not self.cfg.loop:
                    reason = "done"
                    break

            run_exit = (reason == "timeout" and self.cfg.run_exit_on_timeout) or \
                       (reason == "evade_failed" and self.cfg.exit_on_fail)
            if run_exit and not self.stop_event.is_set():
                if exit_r:
                    self.on_state("종료 루틴")
                    self.log("종료 루틴 실행")
                    self.player.play(exit_r, self.stop_event.is_set, 1.0)
                else:
                    self.log("종료 루틴이 없어 매크로만 정지합니다.")
        except Exception:
            self.log(traceback.format_exc())
            reason = "error"
        finally:
            if self.watcher:
                self.watcher.stop()
            self.on_finish(reason)

    def _evade(self, channel: Routine | None) -> bool:
        if channel is None:
            return False
        for attempt in range(1, self.cfg.channel_retry + 1):
            if self.stop_event.is_set():
                return True
            self.on_state(f"채널 이동 {attempt}/{self.cfg.channel_retry}")
            self.log(f"채널 이동 루틴 실행 ({attempt}/{self.cfg.channel_retry})")
            self.player.play(channel, self.stop_event.is_set, 1.0)
            # 맵 로딩 대기 → 감지 상태 초기화 → 일정 시간 관찰
            self._sleep(self.cfg.channel_settle_sec)
            self.alert.clear()
            if self.watcher:
                self.watcher.reset()
            self._sleep(self.cfg.channel_check_sec)
            if self.stop_event.is_set():
                return True
            if not self.alert.is_set():
                self.log("이동한 채널에 다른 유저 없음 → 메인 루틴 재개")
                return True
            self.log("이동한 채널에서도 감지됨")
        return False
