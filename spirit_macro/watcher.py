"""화면 감시: 지정 영역(예: 미니맵)에서 특정 색(다른 유저 점) 픽셀 수를 센다."""
from __future__ import annotations

import threading
import time
from typing import Callable

import mss
import numpy as np

from .gamewindow import GameWindow


def count_matching(img_rgb: np.ndarray, color, tol: int) -> int:
    """RGB 각 채널 차이가 tol 이하인 픽셀 수."""
    diff = np.abs(img_rgb.astype(np.int16) - np.asarray(color, dtype=np.int16))
    return int(np.count_nonzero(np.all(diff <= tol, axis=-1)))


def grab_rgb(sct, left: int, top: int, width: int, height: int) -> np.ndarray:
    shot = sct.grab({"left": left, "top": top, "width": width, "height": height})
    bgra = np.asarray(shot)
    return bgra[:, :, 2::-1].copy()  # BGRA → RGB


def grab_region(gw: GameWindow, region) -> np.ndarray | None:
    """게임 창 기준 영역을 RGB 배열로. (GUI 미리보기/테스트용)"""
    x, y, w, h = region
    if w <= 0 or h <= 0:
        return None
    sx, sy = gw.to_screen(x, y)
    with mss.mss() as sct:
        return grab_rgb(sct, sx, sy, w, h)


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
        self.region = list(cfg.watch_region)
        self.color = list(cfg.watch_color)
        self.tol = int(cfg.watch_tolerance)
        self.min_pixels = max(1, int(cfg.watch_min_pixels))
        self.interval = max(0.1, float(cfg.watch_interval))
        self.confirm = max(1, int(cfg.watch_confirm_frames))
        self.alert = alert
        self.log = log
        self._stop = threading.Event()
        self._hits = 0
        self.last_count = 0

    def stop(self) -> None:
        self._stop.set()

    def reset(self) -> None:
        self._hits = 0

    def run(self) -> None:
        x, y, w, h = self.region
        if w <= 0 or h <= 0:
            self.log("[감시] 감시 영역이 지정되지 않아 감시를 하지 않습니다.")
            return
        # mss 는 스레드마다 따로 만들어야 함 (Windows)
        with mss.mss() as sct:
            while not self._stop.is_set():
                try:
                    sx, sy = self.gw.to_screen(x, y)
                    img = grab_rgb(sct, sx, sy, w, h)
                    n = count_matching(img, self.color, self.tol)
                    self.last_count = n
                    if n >= self.min_pixels:
                        self._hits += 1
                        if self._hits >= self.confirm and not self.alert.is_set():
                            self.log(f"[감시] 다른 유저 감지 (일치 픽셀 {n}개)")
                            self.alert.set()
                    else:
                        self._hits = 0
                except Exception as e:  # 창 최소화 등
                    self.log(f"[감시] 캡처 실패: {e}")
                self._stop.wait(self.interval)
