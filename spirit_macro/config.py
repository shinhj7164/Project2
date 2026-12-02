"""설정 저장/불러오기 (config.json)."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field, fields

CONFIG_PATH = "config.json"


@dataclass
class Config:
    # 게임 창
    window_title: str = ""

    # 루틴 파일
    main_routine: str = "routines/main.json"
    channel_routine: str = "routines/channel.json"
    exit_routine: str = "routines/exit.json"

    # 재생
    loop: bool = True
    speed: float = 1.0

    # 자동 종료 타이머
    timer_enabled: bool = True
    timer_minutes: int = 180
    run_exit_on_timeout: bool = False

    # 화면 감시 (좌표는 게임 창 클라이언트 영역 기준)
    watch_enabled: bool = False
    watch_mode: str = "color"  # color | template | both
    watch_region: list = field(default_factory=lambda: [0, 0, 0, 0])  # x, y, w, h
    watch_color: list = field(default_factory=lambda: [255, 0, 0])  # RGB
    watch_tolerance: int = 20
    watch_min_pixels: int = 3
    watch_interval: float = 1.0
    watch_confirm_frames: int = 2

    # 템플릿 매칭
    template_dir: str = "templates"
    template_threshold: float = 0.80
    template_min_matches: int = 1

    # 감지 시 대응
    channel_retry: int = 3
    channel_settle_sec: float = 5.0
    channel_check_sec: float = 4.0
    exit_on_fail: bool = True

    def save(self, path: str = CONFIG_PATH) -> None:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(asdict(self), f, ensure_ascii=False, indent=2)

    @classmethod
    def load(cls, path: str = CONFIG_PATH) -> "Config":
        if not os.path.exists(path):
            return cls()
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, json.JSONDecodeError):
            return cls()
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in data.items() if k in known})
