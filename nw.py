"""Portable NodeWay entry point. Run --check without a display or provider keys."""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
import traceback
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description='NodeWay desktop workflow studio')
    parser.add_argument('workflow', nargs='?', type=Path, help='open a working copy of a JSON workflow')
    parser.add_argument(
        '--check', action='store_true', help='run a temporary, offline, offscreen startup check'
    )
    parser.add_argument('--data-dir', type=Path, help='store portable data in another writable folder')
    args = parser.parse_args()
    if args.check:
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from PySide6.QtCore import QLockFile
    from PySide6.QtWidgets import QApplication, QMessageBox

    from nodeway import ROOT, VERSION
    from nodeway.store import Workspace
    from nodeway.ui import theme
    from nodeway.ui.widgets import warn
    from nodeway.ui.window import Window

    app = QApplication([sys.argv[0]])
    app.setApplicationName('NodeWay')
    app.setApplicationVersion(VERSION)
    sandbox = tempfile.TemporaryDirectory() if args.check else None
    ws = Workspace(Path(sandbox.name) if sandbox else args.data_dir or ROOT)
    lock = QLockFile(str(ws.home / 'config/workspace.lock'))
    if not lock.tryLock(100):
        QMessageBox.warning(
            None,
            'Workspace busy',
            'This workspace is already open or not writable. Choose another folder with --data-dir.',
        )
        return 1
    errors = []

    def failed(kind, error, tb):
        traceback.print_exception(kind, error, tb)
        errors.append(str(error))
        if not args.check:
            warn(
                QApplication.activeModalWidget() or QApplication.activeWindow(),
                str(error)[:800] or kind.__name__,
            )

    sys.excepthook = failed
    try:
        theme.apply(ws.settings)
        window = Window(ws, args.workflow)
        window.show()
        if args.check:
            for i in range(5):
                window.go(i)
                app.processEvents()
                window.grab()
                app.processEvents()
            window.close()
            app.processEvents()
            if errors:
                raise RuntimeError(errors[0])
            print(f'NodeWay {VERSION}: five desktop views rendered offscreen. No provider calls.')
            return 0
        return app.exec()
    finally:
        lock.unlock()
        if sandbox:
            sandbox.cleanup()


if __name__ == '__main__':
    raise SystemExit(main())
