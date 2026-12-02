"""PyQt5 GUI.

단축키 (게임 창이 앞에 있어도 동작)
  F7  감시 영역 지정 (좌상단에서 한 번, 우하단에서 한 번)
  F8  커서 위치 색을 감시 색으로 지정
  F9  선택한 루틴 녹화 시작/정지
  F10 매크로 시작/정지
  F12 긴급 정지
"""
from __future__ import annotations

import time

from pynput import keyboard
from PyQt5.QtCore import QObject, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QImage, QPixmap
from PyQt5.QtWidgets import (
    QButtonGroup, QCheckBox, QColorDialog, QDoubleSpinBox, QFileDialog, QFormLayout,
    QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMessageBox,
    QPlainTextEdit, QPushButton, QRadioButton, QSpinBox, QVBoxLayout, QWidget,
)

from .config import Config
from .gamewindow import GameWindow, cursor_pos, is_admin
from .keys import HOTKEYS, key_to_name
from .recorder import Recorder
from .routine import Routine
from .runner import REASONS, Runner
from .watcher import count_matching, grab_region, pixel_at

SLOTS = [("main_routine", "메인 루틴"), ("channel_routine", "채널 이동"), ("exit_routine", "종료 루틴")]


class Bridge(QObject):
    """다른 스레드 → GUI 스레드 신호 전달."""
    log = pyqtSignal(str)
    state = pyqtSignal(str)
    finished = pyqtSignal(str)
    hotkey = pyqtSignal(str)


def _spin(lo, hi, val, step=1, suffix=""):
    s = QSpinBox()
    s.setRange(lo, hi)
    s.setValue(int(val))
    s.setSingleStep(step)
    if suffix:
        s.setSuffix(suffix)
    return s


def _dspin(lo, hi, val, step=0.1, suffix=""):
    s = QDoubleSpinBox()
    s.setRange(lo, hi)
    s.setDecimals(1)
    s.setSingleStep(step)
    s.setValue(float(val))
    if suffix:
        s.setSuffix(suffix)
    return s


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Spirit Macro")
        self.cfg = Config.load()
        self.gw = GameWindow(self.cfg.window_title)
        self.recorder = Recorder(self.gw)
        self.runner: Runner | None = None
        self.region_first: tuple[int, int] | None = None

        self.bridge = Bridge()
        self.bridge.log.connect(self.append_log)
        self.bridge.state.connect(self.set_state)
        self.bridge.finished.connect(self.on_finished)
        self.bridge.hotkey.connect(self.on_hotkey)

        self._build_ui()
        self._refresh_slot_labels()

        self.tick = QTimer(self)
        self.tick.timeout.connect(self._on_tick)
        self.tick.start(500)

        self.hk_listener = keyboard.Listener(on_press=self._hotkey_press)
        self.hk_listener.start()

        if not is_admin():
            self.append_log("[주의] 관리자 권한이 아닙니다. 게임에 입력이 안 먹으면 관리자 권한으로 실행하세요.")

    # ------------------------------------------------------------ UI
    def _build_ui(self):
        root = QWidget()
        lay = QVBoxLayout(root)

        # 게임 창
        g = QGroupBox("게임 창")
        h = QHBoxLayout(g)
        self.title_edit = QLineEdit(self.cfg.window_title)
        self.title_edit.setPlaceholderText("창 제목 일부 (예: 게임 이름)")
        btn_find = QPushButton("찾기")
        btn_find.clicked.connect(self.find_window)
        self.win_label = QLabel("-")
        h.addWidget(self.title_edit, 1)
        h.addWidget(btn_find)
        h.addWidget(self.win_label)
        lay.addWidget(g)

        # 루틴
        g = QGroupBox("루틴  (F9: 선택한 루틴 녹화 시작/정지)")
        grid = QGridLayout(g)
        self.slot_group = QButtonGroup(self)
        self.slot_edits: dict[str, QLineEdit] = {}
        self.slot_labels: dict[str, QLabel] = {}
        for row, (key, name) in enumerate(SLOTS):
            rb = QRadioButton(name)
            rb.setChecked(row == 0)
            self.slot_group.addButton(rb, row)
            edit = QLineEdit(getattr(self.cfg, key))
            edit.editingFinished.connect(self._refresh_slot_labels)
            browse = QPushButton("…")
            browse.setFixedWidth(30)
            browse.clicked.connect(lambda _, k=key: self.browse_routine(k))
            label = QLabel("-")
            grid.addWidget(rb, row, 0)
            grid.addWidget(edit, row, 1)
            grid.addWidget(browse, row, 2)
            grid.addWidget(label, row, 3)
            self.slot_edits[key] = edit
            self.slot_labels[key] = label
        self.rec_btn = QPushButton("녹화 시작 (F9)")
        self.rec_btn.clicked.connect(self.toggle_record)
        grid.addWidget(self.rec_btn, len(SLOTS), 0, 1, 4)
        lay.addWidget(g)

        # 실행 + 타이머
        row = QHBoxLayout()
        g = QGroupBox("실행")
        f = QFormLayout(g)
        self.loop_chk = QCheckBox("메인 루틴 반복")
        self.loop_chk.setChecked(self.cfg.loop)
        self.speed_spin = _dspin(0.1, 5.0, self.cfg.speed, 0.1, "x")
        f.addRow(self.loop_chk)
        f.addRow("재생 속도", self.speed_spin)
        hb = QHBoxLayout()
        self.start_btn = QPushButton("시작 (F10)")
        self.start_btn.clicked.connect(self.toggle_run)
        hb.addWidget(self.start_btn)
        f.addRow(hb)
        self.state_label = QLabel("대기")
        self.state_label.setStyleSheet("font-weight: bold;")
        f.addRow("상태", self.state_label)
        row.addWidget(g)

        g = QGroupBox("자동 종료 타이머")
        f = QFormLayout(g)
        self.timer_chk = QCheckBox("사용")
        self.timer_chk.setChecked(self.cfg.timer_enabled)
        hm = QHBoxLayout()
        self.timer_h = _spin(0, 23, self.cfg.timer_minutes // 60, suffix=" 시간")
        self.timer_m = _spin(0, 59, self.cfg.timer_minutes % 60, suffix=" 분")
        hm.addWidget(self.timer_h)
        hm.addWidget(self.timer_m)
        self.timeout_exit_chk = QCheckBox("만료 시 종료 루틴 실행")
        self.timeout_exit_chk.setChecked(self.cfg.run_exit_on_timeout)
        self.remain_label = QLabel("-")
        self.remain_label.setStyleSheet("font-size: 16px; font-weight: bold;")
        f.addRow(self.timer_chk)
        f.addRow("실행 시간", hm)
        f.addRow(self.timeout_exit_chk)
        f.addRow("남은 시간", self.remain_label)
        row.addWidget(g)
        lay.addLayout(row)

        # 화면 감시
        g = QGroupBox("화면 감시  (F7: 영역 지정 ×2, F8: 커서 위치 색 지정)")
        grid = QGridLayout(g)
        self.watch_chk = QCheckBox("다른 유저 감지 사용")
        self.watch_chk.setChecked(self.cfg.watch_enabled)
        grid.addWidget(self.watch_chk, 0, 0, 1, 2)

        rx, ry, rw, rh = self.cfg.watch_region
        self.reg_x, self.reg_y = _spin(-5000, 10000, rx), _spin(-5000, 10000, ry)
        self.reg_w, self.reg_h = _spin(0, 5000, rw), _spin(0, 5000, rh)
        reg = QHBoxLayout()
        for lbl, w in (("x", self.reg_x), ("y", self.reg_y), ("w", self.reg_w), ("h", self.reg_h)):
            reg.addWidget(QLabel(lbl))
            reg.addWidget(w)
        grid.addWidget(QLabel("감시 영역"), 1, 0)
        grid.addLayout(reg, 1, 1)

        col = QHBoxLayout()
        self.color_btn = QPushButton()
        self.color_btn.setFixedWidth(60)
        self.color_btn.clicked.connect(self.pick_color_dialog)
        self.tol_spin = _spin(0, 128, self.cfg.watch_tolerance)
        self.minpx_spin = _spin(1, 10000, self.cfg.watch_min_pixels)
        col.addWidget(self.color_btn)
        col.addWidget(QLabel("허용오차"))
        col.addWidget(self.tol_spin)
        col.addWidget(QLabel("최소 픽셀"))
        col.addWidget(self.minpx_spin)
        grid.addWidget(QLabel("감지 색"), 2, 0)
        grid.addLayout(col, 2, 1)
        self._set_color(self.cfg.watch_color)

        tim = QHBoxLayout()
        self.interval_spin = _dspin(0.2, 10, self.cfg.watch_interval, 0.1, " 초")
        self.confirm_spin = _spin(1, 10, self.cfg.watch_confirm_frames, suffix=" 회")
        tim.addWidget(QLabel("캡처 주기"))
        tim.addWidget(self.interval_spin)
        tim.addWidget(QLabel("연속 감지"))
        tim.addWidget(self.confirm_spin)
        grid.addWidget(QLabel("주기"), 3, 0)
        grid.addLayout(tim, 3, 1)

        ev = QHBoxLayout()
        self.retry_spin = _spin(1, 20, self.cfg.channel_retry, suffix=" 회")
        self.settle_spin = _dspin(0, 60, self.cfg.channel_settle_sec, 0.5, " 초")
        self.check_spin = _dspin(0.5, 60, self.cfg.channel_check_sec, 0.5, " 초")
        ev.addWidget(QLabel("채널 이동 최대"))
        ev.addWidget(self.retry_spin)
        ev.addWidget(QLabel("로딩 대기"))
        ev.addWidget(self.settle_spin)
        ev.addWidget(QLabel("재확인"))
        ev.addWidget(self.check_spin)
        grid.addWidget(QLabel("대응"), 4, 0)
        grid.addLayout(ev, 4, 1)

        self.fail_exit_chk = QCheckBox("채널 이동 모두 실패 시 종료 루틴 실행")
        self.fail_exit_chk.setChecked(self.cfg.exit_on_fail)
        grid.addWidget(self.fail_exit_chk, 5, 0, 1, 2)

        test = QHBoxLayout()
        btn_test = QPushButton("감지 테스트")
        btn_test.clicked.connect(self.test_watch)
        self.preview = QLabel()
        self.preview.setFixedSize(200, 120)
        self.preview.setStyleSheet("border: 1px solid #888;")
        self.preview.setAlignment(Qt.AlignCenter)
        self.test_label = QLabel("-")
        test.addWidget(btn_test)
        test.addWidget(self.preview)
        test.addWidget(self.test_label, 1)
        grid.addLayout(test, 6, 0, 1, 2)
        lay.addWidget(g)

        # 로그
        self.log_box = QPlainTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setMaximumBlockCount(1000)
        lay.addWidget(self.log_box, 1)

        self.setCentralWidget(root)
        self.resize(640, 820)

    # ------------------------------------------------------------ 설정
    def collect_config(self) -> Config:
        c = self.cfg
        c.window_title = self.title_edit.text().strip()
        for key, edit in self.slot_edits.items():
            setattr(c, key, edit.text().strip())
        c.loop = self.loop_chk.isChecked()
        c.speed = self.speed_spin.value()
        c.timer_enabled = self.timer_chk.isChecked()
        c.timer_minutes = self.timer_h.value() * 60 + self.timer_m.value()
        c.run_exit_on_timeout = self.timeout_exit_chk.isChecked()
        c.watch_enabled = self.watch_chk.isChecked()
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

    # ------------------------------------------------------------ 게임 창
    def find_window(self):
        self.gw.title = self.title_edit.text().strip()
        self.gw._hwnd = None
        if self.gw.found():
            x, y, w, h = self.gw.client_rect()
            self.win_label.setText(f"찾음 {w}×{h} @({x},{y})")
            self.collect_config()
        else:
            self.win_label.setText("못 찾음")

    # ------------------------------------------------------------ 루틴/녹화
    def current_slot(self) -> str:
        return SLOTS[self.slot_group.checkedId()][0]

    def browse_routine(self, key: str):
        path, _ = QFileDialog.getSaveFileName(self, "루틴 파일", self.slot_edits[key].text(),
                                              "Routine (*.json)",
                                              options=QFileDialog.DontConfirmOverwrite)
        if path:
            self.slot_edits[key].setText(path)
            self._refresh_slot_labels()

    def _refresh_slot_labels(self):
        for key, edit in self.slot_edits.items():
            try:
                r = Routine.load_optional(edit.text().strip())
                self.slot_labels[key].setText(r.summary() if r else "없음")
            except Exception:
                self.slot_labels[key].setText("파일 오류")

    def toggle_record(self):
        if self.runner:
            self.append_log("실행 중에는 녹화할 수 없습니다.")
            return
        if self.recorder.recording:
            routine = self.recorder.stop()
            key = self._rec_slot
            path = self.slot_edits[key].text().strip()
            if not routine.events:
                self.append_log("녹화된 입력이 없어 저장하지 않았습니다.")
            else:
                routine.save(path)
                self.append_log(f"녹화 저장: {path} ({routine.summary()})")
            self.rec_btn.setText("녹화 시작 (F9)")
            self.rec_btn.setStyleSheet("")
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
            self.rec_btn.setText("녹화 정지 (F9)")
            self.rec_btn.setStyleSheet("background: #d33; color: white;")
            self.set_state(f"녹화 중: {name}")

    # ------------------------------------------------------------ 실행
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
        self.start_btn.setText("정지 (F10)")
        self.set_state("실행 중")

    def emergency_stop(self):
        if self.runner:
            self.runner.request_stop()
            self.append_log("긴급 정지 (F12)")
        if self.recorder.recording:
            self.toggle_record()

    def on_finished(self, reason: str):
        self.append_log(f"정지됨 — {REASONS.get(reason, reason)}")
        self.runner = None
        self.start_btn.setText("시작 (F10)")
        self.set_state(f"정지 ({REASONS.get(reason, reason)})")
        self.remain_label.setText("-")

    def _on_tick(self):
        if self.runner:
            rem = self.runner.remaining()
            if rem is None:
                self.remain_label.setText("무제한")
            else:
                s = int(rem)
                self.remain_label.setText(f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}")

    # ------------------------------------------------------------ 감시 설정
    def _set_color(self, rgb):
        self.cfg.watch_color = [int(v) for v in rgb]
        r, g, b = self.cfg.watch_color
        self.color_btn.setStyleSheet(f"background: rgb({r},{g},{b});")
        self.color_btn.setToolTip(f"RGB({r}, {g}, {b})")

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
        img = grab_region(self.gw, cfg.watch_region)
        if img is None:
            self.test_label.setText("영역을 먼저 지정하세요")
            return
        n = count_matching(img, cfg.watch_color, cfg.watch_tolerance)
        hit = n >= cfg.watch_min_pixels
        self.test_label.setText(f"일치 픽셀 {n}개 → {'감지됨' if hit else '없음'}")
        h, w, _ = img.shape
        qimg = QImage(img.tobytes(), w, h, 3 * w, QImage.Format_RGB888)
        self.preview.setPixmap(QPixmap.fromImage(qimg).scaled(
            self.preview.size(), Qt.KeepAspectRatio, Qt.FastTransformation))

    # ------------------------------------------------------------ 단축키
    def _hotkey_press(self, key):  # pynput 스레드
        name = key_to_name(key)
        if name in HOTKEYS:
            self.bridge.hotkey.emit(name)

    def on_hotkey(self, name: str):
        try:
            if name == "f7":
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

    # ------------------------------------------------------------ 기타
    def append_log(self, msg: str):
        self.log_box.appendPlainText(f"[{time.strftime('%H:%M:%S')}] {msg}")

    def set_state(self, s: str):
        self.state_label.setText(s)

    def closeEvent(self, e):
        if self.runner:
            self.runner.request_stop()
            self.runner.join(timeout=3)
        if self.recorder.recording:
            self.recorder.stop()
        self.hk_listener.stop()
        self.collect_config()
        super().closeEvent(e)
