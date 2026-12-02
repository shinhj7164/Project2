"""pynput 키 → pydirectinput 키 이름 변환.

문자키는 key.char 대신 가상키코드(vk)로 변환한다.
(한글 IME 가 켜져 있거나 Ctrl 을 누른 상태에서도 올바른 키 이름이 나오도록)
"""
from __future__ import annotations

from pynput.keyboard import Key, KeyCode

_SPECIAL_NAMES = {
    "alt": "alt", "alt_l": "altleft", "alt_r": "altright", "alt_gr": "altright",
    "ctrl": "ctrl", "ctrl_l": "ctrlleft", "ctrl_r": "ctrlright",
    "shift": "shift", "shift_l": "shiftleft", "shift_r": "shiftright",
    "space": "space", "enter": "enter", "esc": "esc", "tab": "tab",
    "backspace": "backspace", "delete": "delete", "insert": "insert",
    "home": "home", "end": "end", "page_up": "pageup", "page_down": "pagedown",
    "up": "up", "down": "down", "left": "left", "right": "right",
    "caps_lock": "capslock",
    **{f"f{i}": f"f{i}" for i in range(1, 13)},
}

SPECIAL: dict = {}
for _attr, _name in _SPECIAL_NAMES.items():
    _k = getattr(Key, _attr, None)
    if _k is not None:
        SPECIAL[_k] = _name

_VK_OEM = {
    0xBA: ";", 0xBB: "=", 0xBC: ",", 0xBD: "-", 0xBE: ".", 0xBF: "/",
    0xC0: "`", 0xDB: "[", 0xDC: "\\", 0xDD: "]", 0xDE: "'",
}

# 매크로 제어용 단축키 — 녹화에서 제외
HOTKEYS = {"f6", "f7", "f8", "f9", "f10", "f12"}


def key_to_name(key) -> str | None:
    if key in SPECIAL:
        return SPECIAL[key]
    if isinstance(key, KeyCode):
        vk = key.vk
        if vk is not None:
            if 0x30 <= vk <= 0x39 or 0x41 <= vk <= 0x5A:  # 0-9, A-Z
                return chr(vk).lower()
            if 0x60 <= vk <= 0x69:  # 숫자패드
                return f"num{vk - 0x60}"
            if vk in _VK_OEM:
                return _VK_OEM[vk]
        if key.char and key.char.isprintable():
            return key.char.lower()
    return None
