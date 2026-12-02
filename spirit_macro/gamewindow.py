"""게임 창 찾기 / 좌표 변환 / Windows 유틸.

모든 녹화 좌표는 게임 창 '클라이언트 영역' 좌상단 기준 상대좌표로 저장한다.
그래서 창을 옮겨도 같은 위치를 클릭한다.
"""
from __future__ import annotations

import ctypes
import sys

IS_WINDOWS = sys.platform == "win32"

if IS_WINDOWS:
    import win32api
    import win32con
    import win32gui
else:  # 개발용(리눅스 등)에서 import 만 되도록
    win32api = win32con = win32gui = None


def enable_dpi_awareness() -> None:
    """디스플레이 배율(125%, 150%)에서도 좌표가 어긋나지 않게 한다. 다른 모듈보다 먼저 호출."""
    if not IS_WINDOWS:
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # per-monitor
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def set_timer_resolution(ms: int = 1) -> None:
    """sleep 정밀도를 1ms 로 (기본 ~15ms). 재생 타이밍 정확도용."""
    if IS_WINDOWS:
        try:
            ctypes.windll.winmm.timeBeginPeriod(ms)
        except Exception:
            pass


def is_admin() -> bool:
    if not IS_WINDOWS:
        return True
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def cursor_pos() -> tuple[int, int]:
    if IS_WINDOWS:
        return win32api.GetCursorPos()
    return 0, 0


def find_window(title_part: str) -> int | None:
    """제목에 title_part 가 포함된 보이는 창의 핸들."""
    if not IS_WINDOWS or not title_part:
        return None
    needle = title_part.lower()
    found: list[int] = []

    def cb(hwnd, _):
        if win32gui.IsWindowVisible(hwnd) and needle in win32gui.GetWindowText(hwnd).lower():
            found.append(hwnd)
        return True

    win32gui.EnumWindows(cb, None)
    return found[0] if found else None


class GameWindow:
    def __init__(self, title: str = ""):
        self.title = title
        self._hwnd: int | None = None

    @property
    def hwnd(self) -> int | None:
        if not IS_WINDOWS:
            return None
        if self._hwnd and win32gui.IsWindow(self._hwnd):
            return self._hwnd
        self._hwnd = find_window(self.title)
        return self._hwnd

    def found(self) -> bool:
        return self.hwnd is not None

    def client_rect(self) -> tuple[int, int, int, int]:
        """(화면 x, 화면 y, 폭, 높이). 창이 없으면 화면 전체 기준(0,0)."""
        hwnd = self.hwnd
        if not hwnd:
            return 0, 0, 0, 0
        _, _, w, h = win32gui.GetClientRect(hwnd)
        x, y = win32gui.ClientToScreen(hwnd, (0, 0))
        return x, y, w, h

    def origin(self) -> tuple[int, int]:
        x, y, _, _ = self.client_rect()
        return x, y

    def to_relative(self, sx: int, sy: int) -> tuple[int, int]:
        ox, oy = self.origin()
        return sx - ox, sy - oy

    def to_screen(self, rx: int, ry: int) -> tuple[int, int]:
        ox, oy = self.origin()
        return rx + ox, ry + oy

    def focus(self) -> bool:
        hwnd = self.hwnd
        if not hwnd:
            return False
        try:
            if win32gui.IsIconic(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            # 포그라운드 전환 제한 우회: ALT 한번 눌렀다 떼기
            win32api.keybd_event(win32con.VK_MENU, 0, 0, 0)
            win32api.keybd_event(win32con.VK_MENU, 0, win32con.KEYEVENTF_KEYUP, 0)
            win32gui.SetForegroundWindow(hwnd)
            return True
        except Exception:
            return False
