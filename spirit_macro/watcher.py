"""화면 감시: 감시 영역을 주기적으로 캡처해서 Detector 로 다른 유저를 판정한다."""
from __future__ import annotations

import threading
from typing import Callable

import mss
import numpy as np

from .detector import Detector
from .gamewindow import GameWindow


def grab_rgb(sct, left: int, top: int, width: int, height: int) -> np.ndarray:
    shot = sct.grab({"left": left, "top": top, "width": width, "height": height})
    bgra = np.asarray(shot)
    return bgra[:, :, 2::-1].copy()  # BGRA → RGB


def effective_region(gw: GameWindow, cfg) -> list[int] | None:
    """감시할 영역 (게임 창 기준). 템플릿 모드에서 영역을 안 정했으면 게임 창 전체."""
    x, y, w, h = cfg.watch_region
    if w > 0 and h > 0:
        return [x, y, w, h]
    if cfg.watch_mode in ("template", "both"):
        _, _, cw, ch = gw.client_rect()
        if cw > 0 and ch > 0:
            return [0, 0, cw, ch]
    return None


def grab_region(gw: GameWindow, region) -> np.ndarray | None:
    """게임 창 기준 영역을 RGB 배열로. (GUI 미리보기/테스트용)"""
    if not region:
        return None
    x, y, w, h = region
    if w <= 0 or h <= 0:
        return None
    sx, sy = gw.to_screen(x, y)
    with mss.mss() as sct:
        return grab_rgb(sct, sx, sy, w, h)


def grab_screen_rect(x0: int, y0: int, x1: int, y1: int) -> np.ndarray | None:
    """화면 절대좌표 두 점으로 만든 사각형 캡처 (템플릿 저장용)."""
    x, y, w, h = min(x0, x1), min(y0, y1), abs(x1 - x0), abs(y1 - y0)
    if w < 3 or h < 3:
        return None
    with mss.mss() as sct:
        return grab_rgb(sct, x, y, w, h)


def pixel_at(sx: int, sy: int) -> tuple[int, int, int]:
    with mss.mss() as sct:
        px = grab_rgb(sct, sx, sy, 1, 1)[0, 0]
    return int(px[0]), int(px[1]), int(px[2])


class Watcher(threading.Thread):
    """confirm_frames 번 연속 감지되면 alert 이벤트를 세운다."""

    def __init__(self, gw: GameWindow, cfg, alert: threading.Event,
                 log: Callable[[str], None] = print):
        super().__init__(daemon=True)
        self.gw = gw
        self.cfg = cfg
        self.detector = Detector(cfg)
        self.interval = max(0.1, float(cfg.watch_interval))
        self.confirm = max(1, int(cfg.watch_confirm_frames))
        self.alert = alert
        self.log = log
        self._stop = threading.Event()
        self._hits = 0

    def stop(self) -> None:
        self._stop.set()

    def reset(self) -> None:
        self._hits = 0

    def run(self) -> None:
        region = effective_region(self.gw, self.cfg)
        if not region:
            self.log("[감시] 감시 영역이 지정되지 않아 감시를 하지 않습니다.")
            return
        if self.detector.uses_template:
            self.log(f"[감시] 템플릿 {len(self.detector.templates)}개 불러옴")
            if self.detector.skipped:
                self.log(f"[감시] 단색이거나 너무 작아 제외: {', '.join(self.detector.skipped)}")
        x, y, w, h = region
        # mss 는 스레드마다 따로 만들어야 함 (Windows)
        with mss.mss() as sct:
            while not self._stop.is_set():
                try:
                    sx, sy = self.gw.to_screen(x, y)
                    img = grab_rgb(sct, sx, sy, w, h)
                    hit, detail, _ = self.detector.check(img)
                    if hit:
                        self._hits += 1
                        if self._hits >= self.confirm and not self.alert.is_set():
                            self.log(f"[감시] 다른 유저 감지 ({detail})")
                            self.alert.set()
                    else:
                        self._hits = 0
                except Exception as e:  # 창 최소화 등
                    self.log(f"[감시] 캡처 실패: {e}")
                self._stop.wait(self.interval)
