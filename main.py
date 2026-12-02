import os
import sys

from spirit_macro.gamewindow import enable_dpi_awareness, set_timer_resolution

# Qt/pynput 보다 먼저 DPI 설정 (화면 배율 사용 시 좌표 어긋남 방지)
enable_dpi_awareness()
set_timer_resolution(1)

from PyQt5.QtCore import Qt  # noqa: E402
from PyQt5.QtWidgets import QApplication  # noqa: E402

from spirit_macro import style  # noqa: E402
from spirit_macro.gui import MainWindow  # noqa: E402


def main():
    os.chdir(os.path.dirname(os.path.abspath(__file__)))  # config.json / routines 위치 고정
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(sys.argv)
    style.apply(app)  # Windows 다크 모드면 자동으로 다크 테마
    w = MainWindow()
    w.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
