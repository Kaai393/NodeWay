#!/usr/bin/env python3
"""Launch with python nw.py [workflow.json], or smoke-test with --check."""

import argparse
import logging
import os
import sys
import tempfile
from contextlib import nullcontext
from pathlib import Path

ROOT = Path(__file__).resolve().parent
log = logging.getLogger("nodeway.launcher")


def main():
    parser = argparse.ArgumentParser(description="NodeWay desktop editor")
    parser.add_argument("workflow", nargs="?", help="workflow JSON to import")
    parser.add_argument("--check", action="store_true", help="test a first launch in a temporary folder")
    args = parser.parse_args()
    if sys.version_info < (3, 10):
        print("NodeWay needs Python 3.10 or newer.", file=sys.stderr)
        return 1
    if args.check:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
    elif sys.platform.startswith("linux") and not any(
        os.environ.get(k) for k in ("DISPLAY", "WAYLAND_DISPLAY", "QT_QPA_PLATFORM")
    ):
        print("No desktop display. Start from a graphical session or use --check.", file=sys.stderr)
        return 1
    try:
        from PyQt6.QtCore import QTimer
        from PyQt6.QtGui import QFont
        from PyQt6.QtWidgets import QApplication, QMessageBox
        from nodeway import __version__
        from nodeway.storage import Store
        from nodeway.visuals import THEME
        from nodeway.window import Window
    except (ImportError, OSError) as exc:
        print(
            f"Cannot load NodeWay: {exc}\nExtract the entire folder, install Qt system libraries "
            f'if required, then run:\n"{sys.executable}" -m pip install -r "{ROOT / "requirements.txt"}"',
            file=sys.stderr,
        )
        return 1

    app = QApplication([sys.argv[0]])
    app.setApplicationName("NodeWay")
    app.setApplicationVersion(__version__)
    app.setStyle("Fusion")
    app.setFont(QFont("Segoe UI" if sys.platform == "win32" else "Sans Serif", 10))
    app.setStyleSheet(THEME)
    with (tempfile.TemporaryDirectory() if args.check else nullcontext(ROOT)) as folder:
        state = Path(folder)
        previous_hook = sys.excepthook
        failed = False

        def exception_hook(kind, value, traceback):
            nonlocal failed
            failed = True
            log.error("Interface error", exc_info=(kind, value, traceback))
            if args.check:
                QTimer.singleShot(0, app.quit)
            elif app.activeWindow() is not None and hasattr(app.activeWindow(), "notify"):
                app.activeWindow().notify("An error occurred. Open Logs for details.", True)

        sys.excepthook = exception_hook
        try:
            store = Store(state)
            store.start_logging()
            store.load()
            window = Window(store)
            if args.workflow and not args.check:
                QTimer.singleShot(0, lambda: window.import_file(args.workflow))
            screen = app.primaryScreen()
            if screen and screen.availableGeometry().width() < 1450 and not args.check:
                window.showMaximized()
            else:
                window.show()
            if args.check:
                if not store.library or not window.view.cards:
                    raise RuntimeError("No bundled workflow could be opened")
                QTimer.singleShot(160, window.close)
            code = app.exec()
            if args.check:
                if code or failed:
                    print(store.log_path.read_text(encoding="utf-8"), file=sys.stderr)
                    return 1
                print(f"NodeWay {__version__}: first launch passed ({len(store.library)} examples).")
            return code
        except Exception as exc:
            log.exception("Startup failed")
            tip = (f"{type(exc).__name__}: {exc}\n\nExtract the entire repository to a writable "
                   f"folder. See {state / 'logs/nodeway.log'} for details.")
            print(tip, file=sys.stderr)
            if not args.check:
                QMessageBox.critical(None, "NodeWay — startup failed", tip)
            return 1
        finally:
            sys.excepthook = previous_hook
            logging.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
