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
sys.dont_write_bytecode = True
log = logging.getLogger("nodeway.launcher")


def main():
    parser = argparse.ArgumentParser(description="NodeWay desktop editor")
    parser.add_argument("workflow", nargs="?", help="workflow JSON to import")
    parser.add_argument("--check", action="store_true", help="test an isolated first launch")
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
        context = (
            tempfile.TemporaryDirectory(dir=ROOT, prefix=".check-")
            if args.check
            else nullcontext(ROOT)
        )
        with context as folder:
            return launch(Path(folder), args)
    except (OSError, ValueError, ImportError) as exc:
        print(
            f"Cannot load NodeWay: {exc}\nExtract the entire repository to a writable folder, "
            f'install Qt system libraries if required, then run:\n"{sys.executable}" -m pip install '
            f'-r "{ROOT / "requirements.txt"}"',
            file=sys.stderr,
        )
        return 1


def launch(state, args):
    from nodeway.storage import Store, directory

    store = Store(state)
    config = state / "config"
    cache = directory(config, "cache")
    for key in ("TMP", "TEMP", "TMPDIR", "XDG_CACHE_HOME"):
        os.environ[key] = str(cache)
    os.environ["XDG_CONFIG_HOME"] = str(config)
    if sys.platform.startswith("linux") and not os.environ.get("XDG_RUNTIME_DIR"):
        runtime = directory(config, "runtime")
        runtime.chmod(0o700)
        os.environ["XDG_RUNTIME_DIR"] = str(runtime)
    tempfile.tempdir = str(cache)
    store.start_logging()
    try:
        from PyQt6.QtCore import QSettings, Qt, QTimer
        from PyQt6.QtGui import QFont, QFontDatabase
        from PyQt6.QtWidgets import QApplication, QMessageBox

        from nodeway import __version__
        from nodeway.visuals import THEME
        from nodeway.window import Window
    except (ImportError, OSError):
        log.exception("Dependency load failed")
        logging.shutdown()
        raise

    # Avoid desktop-global file dialog history and registry settings.
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(config))
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_DontUseNativeDialogs)
    app = QApplication([sys.argv[0]])
    app.setApplicationName("NodeWay")
    app.setOrganizationName("NodeWay")
    app.setApplicationVersion(__version__)
    app.setStyle("Fusion")
    families = set(QFontDatabase.families())
    preferred = ("Segoe UI", "Inter", "Noto Sans")
    family = next((name for name in preferred if name in families), "Sans Serif")
    app.setFont(QFont(family, 10))
    app.setStyleSheet(THEME)
    previous_hook = sys.excepthook
    failed = False

    def exception_hook(kind, value, traceback):
        nonlocal failed
        failed = True
        log.error("Interface error", exc_info=(kind, value, traceback))
        if args.check:
            QTimer.singleShot(0, app.quit)
        elif hasattr(app.activeWindow(), "notify"):
            app.activeWindow().notify("An error occurred. Open Logs for details.", True)

    sys.excepthook = exception_hook
    try:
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
            if store.library or window.view.cards or window.doc["nodes"]:
                raise RuntimeError("First launch must have an empty library and canvas")
            QTimer.singleShot(160, window.close)
        code = app.exec()
        if args.check:
            if code or failed:
                print(store.log_path.read_text(encoding="utf-8"), file=sys.stderr)
                return 1
            print(f"NodeWay {__version__}: empty library and editor startup passed.")
        return code
    except Exception as exc:
        log.exception("Startup failed")
        tip = f"{type(exc).__name__}: {exc}\n\nSee {store.log_path} for details."
        print(tip, file=sys.stderr)
        if not args.check:
            QMessageBox.critical(None, "NodeWay — startup failed", tip)
        return 1
    finally:
        sys.excepthook = previous_hook
        logging.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
