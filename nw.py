#!/usr/bin/env python3
"""Run NodeWay from any working directory: python /path/to/nw.py [workflow.json]."""

import logging
import sys

from PyQt6.QtCore import QTimer
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QApplication, QMessageBox

from nodeway.storage import Store
from nodeway.visuals import THEME
from nodeway.window import Window


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("NodeWay")
    app.setStyle("Fusion")
    app.setFont(QFont("Segoe UI" if sys.platform == "win32" else "Sans Serif", 10))
    app.setStyleSheet(THEME)
    try:
        store = Store()
        store.start_logging()
        store.load()
        window = Window(store)
    except Exception:
        logging.exception("Startup failed")
        QMessageBox.critical(
            None,
            "NodeWay",
            "Startup failed. Extract the entire repository to a writable folder and check logs/nodeway.log.",
        )
        return 1

    def exception_hook(kind, value, traceback):
        logging.error("Unhandled interface error", exc_info=(kind, value, traceback))
        window.notify("An error occurred. Open Logs for details.", True)

    sys.excepthook = exception_hook
    if len(sys.argv) > 1:
        QTimer.singleShot(0, lambda: window.import_file(sys.argv[1]))
    if app.primaryScreen().availableGeometry().width() < 1450:
        window.showMaximized()
    else:
        window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
