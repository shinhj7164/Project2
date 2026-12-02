"""PyQt5 GUI (One UI 스타일).

단축키 (게임 창이 앞에 있어도 동작)
  F6  템플릿 이미지 캡처 (좌상단에서 한 번, 우하단에서 한 번)
  F7  감시 영역 지정 (좌상단에서 한 번, 우하단에서 한 번)
  F8  커서 위치 색을 감시 색으로 지정
  F9  선택한 루틴 녹화 시작/정지
  F10 매크로 시작/정지
  F12 긴급 정지
"""
from __future__ import annotations

import glob
import os
import time

from pynput import keyboard
from PyQt5.QtCore import QObject, Qt, QTimer, QUrl, pyqtSignal
from PyQt5.QtGui import QColor, QDesktopServices, QImage, QPixmap
from PyQt5.QtWidgets import (
    QButtonGroup, QColorDialog, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QMainWindow,
    QMessageBox, QPlainTextEdit, QPushButton, QRadioButton, QScrollArea, QVBoxLayout, QWidget,
)

from . import style
from .config import Config
from .gamewindow import GameWindow, cursor_pos, is_admin
from .keys import HOTKEYS, key_to_name
from .recorder import Recorder
from .routine import Routine
from .runner import REASONS, Runner
from .detector import Detector, draw_boxes, imwrite_rgb, scan_templates
from .style import Card, Segmented, Switch, chip_style, hbox, number, section
from .watcher import effective_region, grab_region, grab_screen_rect, pixel_at

SLOTS = [("main_routine", "메인 루틴"), ("channel_routine", "채널 이동"), ("exit_routine", "종료 루틴")]
WATCH_MODES = [("color", "색"), ("template", "템플릿"), ("both", "둘 다")]


def rgb_pixmap(img) -> QPixmap:
    h, w, _ = img.shape
    return QPixmap.fromImage(QImage(img.tobytes(), w, h, 3 * w, QImage.Format_RGB888))


class Bridge(QObject):
    """다른 스레드 → GUI 스레드 신호 전달."""
    log = pyqtSignal(str)
    state = pyqtSignal(str)
    finished = pyqtSignal(str)
    hotkey = pyqtSignal(str)


def fmt_hms(sec: float) -> str:
    s = int(sec)
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Spirit Macro")
        self.cfg = Config.load()
        self.gw = GameWindow(self.cfg.window_title)
        self.recorder = Recorder(self.gw)
        self.runner: Runner | None = None
        self.region_first: tuple[int, int] | None = None
        self.template_first: tuple[int, int] | None = None
        self.slot_paths = {key: getattr(self.cfg, key) for key, _ in SLOTS}

        self.bridge = Bridge()
        self.bridge.log.connect(self.append_log)
        self.bridge.state.connect(self.set_state)
        self.bridge.finished.connect(self.on_finished)
        self.bridge.hotkey.connect(self.on_hotkey)

        self._build_ui()
        self._refresh_slot_labels()
        self.set_state("대기")

        self.tick = QTimer(self)
        self.tick.timeout.connect(self._on_tick)
        self.tick.start(500)
        self._on_tick()

        self.hk_listener = keyboard.Listener(on_press=self._hotkey_press)
        self.hk_listener.start()

        if not is_admin():
            self.append_log("[주의] 관리자 권한이 아닙니다. 게임에 입력이 안 먹으면 관리자 권한으로 실행하세요.")

    # ============================================================ UI
    def _build_ui(self):
        root = QWidget()
        root.setObjectName("root")
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._build_header())

        body = QWidget()
        body.setObjectName("scrollBody")
        lay = QVBoxLayout(body)
        lay.setContentsMargins(16, 4, 16, 20)
        lay.setSpacing(8)

        self.sections: dict[str, tuple[QWidget, QWidget, QWidget]] = {}
        for key, title, card in (
            ("window", "게임 창", self._card_window()),
            ("routine", "루틴", self._card_routines()),
            ("timer", "자동 종료 타이머", self._card_timer()),
            ("watch", "다른 유저 감지", self._card_watch()),
            ("color", "색 감지", self._card_color()),
            ("template", "템플릿 매칭", self._card_template()),
            ("evade", "감지 시 대응", self._card_evade()),
            ("play", "재생", self._card_play()),
            ("log", "기록", self._card_log()),
        ):
            gap = QWidget()
            gap.setFixedHeight(10)
            label = section(title)
            lay.addWidget(gap)
            lay.addWidget(label)
            lay.addWidget(card)
            self.sections[key] = (gap, label, card)
        lay.addStretch(1)
        self._on_mode_changed(self.mode_seg.value())
        self._refresh_templates()

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)

        self.setCentralWidget(root)
        self.resize(480, 900)
        self.setMinimumWidth(440)

    def _build_header(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(28, 36, 28, 16)
        v.setSpacing(6)

        top = QHBoxLayout()
        title = QLabel("Spirit Macro")
        title.setObjectName("appTitle")
        self.chip = QLabel()
        top.addWidget(title)
        top.addStretch(1)
        top.addWidget(self.chip, 0, Qt.AlignVCenter)
        v.addLayout(top)

        v.addSpacing(18)
        self.big_time = QLabel("00:00:00")
        self.big_time.setObjectName("bigTime")
        self.big_time.setAlignment(Qt.AlignCenter)
        self.big_time_sub = QLabel("자동 종료까지")
        self.big_time_sub.setObjectName("bigTimeSub")
        self.big_time_sub.setAlignment(Qt.AlignCenter)
        v.addWidget(self.big_time)
        v.addWidget(self.big_time_sub)
        v.addSpacing(18)

        btns = QHBoxLayout()
        btns.setSpacing(10)
        self.rec_btn = QPushButton("녹화  F9")
        self.rec_btn.setObjectName("tonal")
        self.rec_btn.setCursor(Qt.PointingHandCursor)
        self.rec_btn.clicked.connect(self.toggle_record)
        self.start_btn = QPushButton("시작  F10")
        self.start_btn.setObjectName("primary")
        self.start_btn.setCursor(Qt.PointingHandCursor)
        self.start_btn.clicked.connect(self.toggle_run)
        btns.addWidget(self.rec_btn, 1)
        btns.addWidget(self.start_btn, 2)
        v.addLayout(btns)

        hint = QLabel("F12 긴급 정지")
        hint.setObjectName("rowSub")
        hint.setAlignment(Qt.AlignCenter)
        v.addWidget(hint)
        return w

    def _card_window(self) -> Card:
        c = Card()
        self.title_edit = QLineEdit(self.cfg.window_title)
        self.title_edit.setPlaceholderText("창 제목 일부 (예: 게임 이름)")
        find = QPushButton("찾기")
        find.setObjectName("link")
        find.setCursor(Qt.PointingHandCursor)
        find.clicked.connect(self.find_window)
        edit_row = QWidget()
        h = QHBoxLayout(edit_row)
        h.setContentsMargins(0, 12, 0, 4)
        h.addWidget(self.title_edit, 1)
        h.addWidget(find)
        c.add(edit_row)
        self.win_row = c.add_row("연결 상태", sub="찾기를 눌러 게임 창을 연결하세요")
        return c

    def _card_routines(self) -> Card:
        c = Card()
        self.slot_group = QButtonGroup(self)
        self.slot_rows = {}
        for i, (key, name) in enumerate(SLOTS):
            rb = QRadioButton()
            rb.setChecked(i == 0)
            rb.setCursor(Qt.PointingHandCursor)
            self.slot_group.addButton(rb, i)
            btn = QPushButton("파일")
            btn.setObjectName("link")
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _, k=key: self.browse_routine(k))
            self.slot_rows[key] = c.add_row(name, btn, "-", leading=rb)
        note = QLabel("선택한 루틴이 F9 녹화 대상이 됩니다")
        note.setObjectName("rowSub")
        note.setContentsMargins(0, 10, 0, 10)
        c.add(note)
        return c

    def _card_timer(self) -> Card:
        c = Card()
        self.timer_chk = Switch(self.cfg.timer_enabled)
        c.add_row("사용", self.timer_chk, "시간이 되면 자동으로 정지합니다")
        self.timer_h = number(0, 23, self.cfg.timer_minutes // 60, width=56)
        self.timer_m = number(0, 59, self.cfg.timer_minutes % 60, width=56)
        c.add_row("실행 시간", hbox(self.timer_h, "시간", self.timer_m, "분"))
        self.timeout_exit_chk = Switch(self.cfg.run_exit_on_timeout)
        c.add_row("만료 시 종료 루틴 실행", self.timeout_exit_chk, "끄면 매크로만 멈춥니다")
        for w in (self.timer_chk,):
            w.toggled.connect(self._on_tick)
        for w in (self.timer_h, self.timer_m):
            w.valueChanged.connect(self._on_tick)
        return c

    def _card_watch(self) -> Card:
        c = Card()
        self.watch_chk = Switch(self.cfg.watch_enabled)
        c.add_row("사용", self.watch_chk, "주기적으로 화면을 캡처해 다른 유저를 찾습니다")

        self.mode_seg = Segmented(WATCH_MODES, self.cfg.watch_mode, self._on_mode_changed)
        self.mode_row = c.add_row("감지 방식", self.mode_seg)

        rx, ry, rw, rh = self.cfg.watch_region
        self.reg_x, self.reg_y = number(-5000, 10000, rx, width=58), number(-5000, 10000, ry, width=58)
        self.reg_w, self.reg_h = number(0, 5000, rw, width=58), number(0, 5000, rh, width=58)
        self.region_row = c.add_row("감시 영역", hbox("x", self.reg_x, "y", self.reg_y),
                                    "F7 — 좌상단, 우하단 순서로")
        c.add_row("영역 크기", hbox("w", self.reg_w, "h", self.reg_h))
        self.interval_spin = number(0.2, 10, self.cfg.watch_interval, 0.1, 1, " 초")
        c.add_row("캡처 주기", self.interval_spin)
        self.confirm_spin = number(1, 10, self.cfg.watch_confirm_frames, suffix=" 회")
        c.add_row("연속 감지", self.confirm_spin, "오탐 방지")

        test = QWidget()
        h = QHBoxLayout(test)
        h.setContentsMargins(0, 12, 0, 12)
        self.preview = QLabel()
        self.preview.setObjectName("preview")
        self.preview.setFixedSize(150, 100)
        self.preview.setAlignment(Qt.AlignCenter)
        right = QVBoxLayout()
        self.test_label = QLabel("현재 화면으로 감지 결과를 확인합니다")
        self.test_label.setObjectName("rowSub")
        self.test_label.setWordWrap(True)
        btn = QPushButton("감지 테스트")
        btn.setCursor(Qt.PointingHandCursor)
        btn.clicked.connect(self.test_watch)
        right.addWidget(self.test_label)
        right.addWidget(btn, 0, Qt.AlignLeft)
        h.addWidget(self.preview)
        h.addSpacing(8)
        h.addLayout(right, 1)
        c.add(test)
        return c

    def _card_color(self) -> Card:
        c = Card()
        self.color_btn = QPushButton()
        self.color_btn.setFixedSize(32, 32)
        self.color_btn.setCursor(Qt.PointingHandCursor)
        self.color_btn.clicked.connect(self.pick_color_dialog)
        self.color_row = c.add_row("감지 색", self.color_btn, "F8 — 커서 위치 색 가져오기")
        self._set_color(self.cfg.watch_color)
        self.tol_spin = number(0, 128, self.cfg.watch_tolerance)
        c.add_row("허용 오차", self.tol_spin, "클수록 비슷한 색까지 감지")
        self.minpx_spin = number(1, 10000, self.cfg.watch_min_pixels)
        c.add_row("최소 픽셀 수", self.minpx_spin, "이만큼 일치해야 감지로 판단")
        return c

    def _card_template(self) -> Card:
        c = Card()
        folder = QPushButton("폴더")
        folder.setObjectName("link")
        folder.setCursor(Qt.PointingHandCursor)
        folder.clicked.connect(self.open_template_dir)
        clear = QPushButton("비우기")
        clear.setObjectName("link")
        clear.setCursor(Qt.PointingHandCursor)
        clear.clicked.connect(self.clear_templates)
        self.tpl_row = c.add_row("템플릿 이미지", hbox(folder, clear, spacing=0),
                                 "F6 — 찾을 대상의 좌상단, 우하단 순서로")

        self.thumb_box = QWidget()
        self.thumb_lay = QHBoxLayout(self.thumb_box)
        self.thumb_lay.setContentsMargins(0, 10, 0, 12)
        self.thumb_lay.setSpacing(8)
        c.add(self.thumb_box)

        self.tpl_thr_spin = number(0.5, 0.99, self.cfg.template_threshold, 0.01, 2)
        c.add_row("일치 기준", self.tpl_thr_spin, "높을수록 엄격 (0.80 권장)")
        self.tpl_min_spin = number(1, 20, self.cfg.template_min_matches, suffix=" 개")
        c.add_row("최소 매칭 수", self.tpl_min_spin, "내 캐릭터도 잡히면 2로 올리세요")
        return c

    def _on_mode_changed(self, mode: str):
        show = {"color": mode in ("color", "both"), "template": mode in ("template", "both")}
        if hasattr(self, "sections"):
            for key, visible in show.items():
                for w in self.sections[key]:
                    w.setVisible(visible)
        sub = "F7 — 좌상단, 우하단 순서로"
        if show["template"]:
            sub += " · 비워두면 게임 창 전체"
        self.region_row.set_sub(sub)

    def _template_dir(self) -> str:
        return self.cfg.template_dir or "templates"

    def _refresh_templates(self):
        while self.thumb_lay.count():
            item = self.thumb_lay.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        paths = sorted(glob.glob(os.path.join(self._template_dir(), "*.png")))
        ok, skipped = scan_templates(self._template_dir())
        sub = f"{len(ok)}개 사용"
        if skipped:
            sub += f" · {len(skipped)}개 제외(단색/너무 작음)"
        self.tpl_row.set_sub(sub + " · F6 — 찾을 대상의 좌상단, 우하단 순서로")
        for p in paths[:6]:
            lb = QLabel()
            lb.setObjectName("thumb")
            lb.setFixedSize(52, 52)
            lb.setAlignment(Qt.AlignCenter)
            lb.setToolTip(os.path.basename(p))
            pm = QPixmap(p)
            if not pm.isNull():
                lb.setPixmap(pm.scaled(46, 46, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            self.thumb_lay.addWidget(lb)
        if len(paths) > 6:
            more = QLabel(f"+{len(paths) - 6}")
            more.setObjectName("rowSub")
            self.thumb_lay.addWidget(more)
        if not paths:
            empty = QLabel("아직 템플릿이 없습니다")
            empty.setObjectName("rowSub")
            self.thumb_lay.addWidget(empty)
        self.thumb_lay.addStretch(1)

    def open_template_dir(self):
        d = os.path.abspath(self._template_dir())
        os.makedirs(d, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(d))

    def clear_templates(self):
        paths = glob.glob(os.path.join(self._template_dir(), "*.png"))
        if not paths:
            return
        if QMessageBox.question(self, "템플릿 비우기", f"템플릿 {len(paths)}개를 삭제할까요?") \
                != QMessageBox.Yes:
            return
        for p in paths:
            os.remove(p)
        self.append_log(f"템플릿 {len(paths)}개 삭제")
        self._refresh_templates()

    def capture_template_point(self):
        sx, sy = cursor_pos()
        if self.template_first is None:
            self.template_first = (sx, sy)
            self.append_log("템플릿 좌상단 지정 — 우하단에서 F6 한 번 더")
            return
        x0, y0 = self.template_first
        self.template_first = None
        img = grab_screen_rect(x0, y0, sx, sy)
        if img is None:
            self.append_log("템플릿이 너무 작습니다 (3×3 이상)")
            return
        path = os.path.join(self._template_dir(), time.strftime("tpl_%Y%m%d_%H%M%S.png"))
        if imwrite_rgb(path, img):
            self.append_log(f"템플릿 저장: {os.path.basename(path)} ({img.shape[1]}×{img.shape[0]})")
            if os.path.basename(path) in scan_templates(self._template_dir())[1]:
                self.append_log("[주의] 거의 단색이라 매칭에 쓸 수 없습니다. 단색 점은 색 감지를 쓰세요.")
        self._refresh_templates()

    def _card_evade(self) -> Card:
        c = Card()
        self.retry_spin = number(1, 20, self.cfg.channel_retry, suffix=" 회")
        c.add_row("채널 이동 최대", self.retry_spin)
        self.settle_spin = number(0, 60, self.cfg.channel_settle_sec, 0.5, 1, " 초")
        c.add_row("로딩 대기", self.settle_spin, "채널 이동 후 맵 로딩 시간")
        self.check_spin = number(0.5, 60, self.cfg.channel_check_sec, 0.5, 1, " 초")
        c.add_row("재확인 시간", self.check_spin, "이 시간 동안 감지 없으면 메인 루틴 재개")
        self.fail_exit_chk = Switch(self.cfg.exit_on_fail)
        c.add_row("모두 실패 시 종료 루틴", self.fail_exit_chk)
        return c

    def _card_play(self) -> Card:
        c = Card()
        self.loop_chk = Switch(self.cfg.loop)
        c.add_row("메인 루틴 반복", self.loop_chk)
        self.speed_spin = number(0.1, 5.0, self.cfg.speed, 0.1, 1, " x")
        c.add_row("재생 속도", self.speed_spin)
        return c

    def _card_log(self) -> Card:
        c = Card()
        self.log_box = QPlainTextEdit()
        self.log_box.setObjectName("log")
        self.log_box.setReadOnly(True)
        self.log_box.setMaximumBlockCount(1000)
        self.log_box.setFixedHeight(180)
        wrap = QWidget()
        v = QVBoxLayout(wrap)
        v.setContentsMargins(0, 12, 0, 12)
        v.addWidget(self.log_box)
        c.add(wrap)
        return c

    # ============================================================ 설정
    def collect_config(self) -> Config:
        c = self.cfg
        c.window_title = self.title_edit.text().strip()
        for key, path in self.slot_paths.items():
            setattr(c, key, path)
        c.loop = self.loop_chk.isChecked()
        c.speed = self.speed_spin.value()
        c.timer_enabled = self.timer_chk.isChecked()
        c.timer_minutes = self.timer_h.value() * 60 + self.timer_m.value()
        c.run_exit_on_timeout = self.timeout_exit_chk.isChecked()
        c.watch_enabled = self.watch_chk.isChecked()
        c.watch_mode = self.mode_seg.value()
        c.template_threshold = round(self.tpl_thr_spin.value(), 2)
        c.template_min_matches = self.tpl_min_spin.value()
        c.watch_region = [self.reg_x.value(), self.reg_y.value(), self.reg_w.value(), self.reg_h.value()]
        c.watch_tolerance = self.tol_spin.value()
        c.watch_min_pixels = self.minpx_spin.value()
        c.watch_interval = self.interval_spin.value()
        c.watch_confirm_frames = self.confirm_spin.value()
        c.channel_retry = self.retry_spin.value()
        c.channel_settle_sec = self.settle_spin.value()
        c.channel_check_sec = self.check_spin.value()
        c.exit_on_fail = self.fail_exit_chk.isChecked()
        self.gw.title = c.window_title
        c.save()
        return c

    # ============================================================ 게임 창
    def find_window(self):
        self.gw.title = self.title_edit.text().strip()
        self.gw._hwnd = None
        if self.gw.found():
            x, y, w, h = self.gw.client_rect()
            self.win_row.set_sub(f"연결됨 · {w}×{h} · 위치 ({x}, {y})")
            self.collect_config()
        else:
            self.win_row.set_sub("창을 찾지 못했습니다")

    # ============================================================ 루틴/녹화
    def current_slot(self) -> str:
        return SLOTS[self.slot_group.checkedId()][0]

    def browse_routine(self, key: str):
        path, _ = QFileDialog.getSaveFileName(self, "루틴 파일", self.slot_paths[key],
                                              "Routine (*.json)",
                                              options=QFileDialog.DontConfirmOverwrite)
        if path:
            self.slot_paths[key] = path
            self._refresh_slot_labels()

    def _refresh_slot_labels(self):
        for key, path in self.slot_paths.items():
            fname = os.path.basename(path) or "-"
            try:
                r = Routine.load_optional(path)
                info = r.summary() if r else "녹화 안 됨"
            except Exception:
                info = "파일 오류"
            self.slot_rows[key].set_sub(f"{info} · {fname}")

    def toggle_record(self):
        if self.runner:
            self.append_log("실행 중에는 녹화할 수 없습니다.")
            return
        if self.recorder.recording:
            routine = self.recorder.stop()
            path = self.slot_paths[self._rec_slot]
            if not routine.events:
                self.append_log("녹화된 입력이 없어 저장하지 않았습니다.")
            else:
                routine.save(path)
                self.append_log(f"녹화 저장: {path} ({routine.summary()})")
            self._set_rec_button(False)
            self.set_state("대기")
            self._refresh_slot_labels()
        else:
            self.collect_config()
            if not self.gw.found():
                self.append_log("[주의] 게임 창을 못 찾아 클릭 좌표를 화면 절대좌표로 저장합니다.")
            self._rec_slot = self.current_slot()
            self.recorder.start()
            name = dict(SLOTS)[self._rec_slot]
            self.append_log(f"[{name}] 녹화 시작 — 게임에서 동작 후 F9 로 정지")
            self._set_rec_button(True)
            self.set_state(f"녹화 중 · {name}")

    def _set_rec_button(self, recording: bool):
        self.rec_btn.setText("녹화 정지  F9" if recording else "녹화  F9")
        self.rec_btn.setObjectName("tonalRec" if recording else "tonal")
        self._repolish(self.rec_btn)

    # ============================================================ 실행
    def toggle_run(self):
        if self.runner:
            self.runner.request_stop()
            self.append_log("정지 요청")
            return
        if self.recorder.recording:
            self.append_log("녹화 중에는 실행할 수 없습니다.")
            return
        cfg = self.collect_config()
        if cfg.timer_enabled and cfg.timer_minutes <= 0:
            QMessageBox.warning(self, "타이머", "실행 시간을 1분 이상으로 설정하세요.")
            return
        b = self.bridge
        self.runner = Runner(cfg, self.gw, b.log.emit, b.state.emit, b.finished.emit)
        self.runner.start()
        self._set_run_button(True)
        self.set_state("실행 중")

    def _set_run_button(self, running: bool):
        self.start_btn.setText("정지  F10" if running else "시작  F10")
        self.start_btn.setObjectName("danger" if running else "primary")
        self._repolish(self.start_btn)

    def emergency_stop(self):
        if self.runner:
            self.runner.request_stop()
            self.append_log("긴급 정지 (F12)")
        if self.recorder.recording:
            self.toggle_record()

    def on_finished(self, reason: str):
        text = REASONS.get(reason, reason)
        self.append_log(f"정지됨 — {text}")
        self.runner = None
        self._set_run_button(False)
        self.set_state(f"정지 · {text}")
        self._on_tick()

    def _on_tick(self, *_):
        if self.runner:
            rem = self.runner.remaining()
            if rem is None:
                self.big_time.setText("∞")
                self.big_time_sub.setText("타이머 꺼짐")
            else:
                self.big_time.setText(fmt_hms(rem))
                self.big_time_sub.setText("자동 종료까지")
        else:
            if self.timer_chk.isChecked():
                mins = self.timer_h.value() * 60 + self.timer_m.value()
                self.big_time.setText(fmt_hms(mins * 60))
                self.big_time_sub.setText("설정된 실행 시간")
            else:
                self.big_time.setText("∞")
                self.big_time_sub.setText("타이머 꺼짐")

    # ============================================================ 감시 설정
    def _set_color(self, rgb):
        self.cfg.watch_color = [int(v) for v in rgb]
        r, g, b = self.cfg.watch_color
        self.color_btn.setStyleSheet(
            f"background: rgb({r},{g},{b}); border-radius: 16px; "
            f"border: 2px solid {style.T['divider']}; padding: 0;")
        self.color_btn.setToolTip(f"RGB({r}, {g}, {b})")
        self.color_row.set_sub(f"RGB({r}, {g}, {b}) · F8 — 커서 위치 색 가져오기")

    def pick_color_dialog(self):
        c = QColorDialog.getColor(QColor(*self.cfg.watch_color), self)
        if c.isValid():
            self._set_color([c.red(), c.green(), c.blue()])

    def pick_color_at_cursor(self):
        sx, sy = cursor_pos()
        rgb = pixel_at(sx, sy)
        self._set_color(rgb)
        self.append_log(f"감지 색 지정: RGB{rgb}")

    def pick_region_point(self):
        rx, ry = self.gw.to_relative(*cursor_pos())
        if self.region_first is None:
            self.region_first = (rx, ry)
            self.append_log(f"영역 좌상단 ({rx},{ry}) — 우하단에서 F7 한 번 더")
            return
        x0, y0 = self.region_first
        self.region_first = None
        x, y = min(x0, rx), min(y0, ry)
        w, h = abs(rx - x0), abs(ry - y0)
        self.reg_x.setValue(x)
        self.reg_y.setValue(y)
        self.reg_w.setValue(w)
        self.reg_h.setValue(h)
        self.append_log(f"감시 영역 지정: x={x} y={y} w={w} h={h}")

    def test_watch(self):
        cfg = self.collect_config()
        img = grab_region(self.gw, effective_region(self.gw, cfg))
        if img is None:
            self.test_label.setText("영역을 먼저 지정하세요")
            return
        hit, detail, boxes = Detector(cfg).check(img)
        self.test_label.setText(f"{'감지됨' if hit else '감지 안 됨'}\n{detail}")
        self.preview.setPixmap(rgb_pixmap(draw_boxes(img, boxes)).scaled(
            self.preview.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))

    # ============================================================ 단축키
    def _hotkey_press(self, key):  # pynput 스레드
        name = key_to_name(key)
        if name in HOTKEYS:
            self.bridge.hotkey.emit(name)

    def on_hotkey(self, name: str):
        try:
            if name == "f6":
                self.capture_template_point()
            elif name == "f7":
                self.pick_region_point()
            elif name == "f8":
                self.pick_color_at_cursor()
            elif name == "f9":
                self.toggle_record()
            elif name == "f10":
                self.toggle_run()
            elif name == "f12":
                self.emergency_stop()
        except Exception as e:
            self.append_log(f"단축키 처리 오류: {e}")

    # ============================================================ 기타
    @staticmethod
    def _repolish(w: QWidget):
        w.style().unpolish(w)
        w.style().polish(w)

    def append_log(self, msg: str):
        self.log_box.appendPlainText(f"{time.strftime('%H:%M:%S')}  {msg}")

    def set_state(self, s: str):
        if s.startswith("녹화"):
            kind = "rec"
        elif s.startswith("채널") or s.startswith("종료"):
            kind = "warn"
        elif s.startswith("실행"):
            kind = "run"
        else:
            kind = "idle"
        self.chip.setText(f"●  {s}")
        self.chip.setStyleSheet(chip_style(kind))

    def closeEvent(self, e):
        if self.runner:
            self.runner.request_stop()
            self.runner.join(timeout=3)
        if self.recorder.recording:
            self.recorder.stop()
        self.hk_listener.stop()
        self.collect_config()
        super().closeEvent(e)
