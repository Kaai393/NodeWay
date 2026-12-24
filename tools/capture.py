"""Capture real widgets, not mockups. All illustrative chat turns are local test data."""

from __future__ import annotations

import argparse
import os
import sys
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QPoint
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from nodeway import EXAMPLES, ROOT
from nodeway.conversation import message, thread
from nodeway.store import Workspace, dump
from nodeway.ui import theme
from nodeway.ui.gallery import Viewer
from nodeway.ui.inspector import Inspector
from nodeway.ui.settings import Settings
from nodeway.ui.window import Window


def settle(ms=130):
    for _ in range(3):
        QApplication.processEvents()
    QTest.qWait(ms)
    QApplication.processEvents()


def illustrate(w):
    book = w.threads
    t = book.current
    t['name'] = 'One song before sunrise'
    t['messages'].extend(
        [
            message('user', 'I missed the last train. I’m walking home along the river instead.'),
            message(
                'assistant',
                'The river route? Good choice. The whole city turns upside down in the water at this hour. What can you hear out there?',
            ),
            message(
                'user',
                'Rain on the railing, a bicycle bell, and your show. Pick a song for the rest of my walk?',
            ),
            message(
                'assistant',
                'I’ve got just the record. A soft piano, a brushed snare, and a little bit of tape hiss. Let’s leave the first few seconds quiet so the rain can play along.',
                ['Something with a slow pulse, then. Tell me when the bridge comes into view.'],
            ),
        ]
    )
    for i, m in enumerate(t['messages']):
        m['time'] = f'{date.today().isoformat()}T00:{38 + i:02d}'
    for name, prompt in [
        ('Lights on the Han', 'How does the city sound tonight?'),
        ('Sleeve notes', 'What record did you find?'),
        ('The night bus', 'I am waiting for the night bus.'),
        ('A rainy Thursday', 'Morning from Busan!'),
    ]:
        book.items.append(
            thread(name, [message('user', prompt), message('assistant', 'Welcome to After Hours.')])
        )
    w.chat.sync()
    w.library.fill_threads()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--extras', type=Path, help='additional UI crops for the guide, outside docs')
    args = parser.parse_args()
    docs = ROOT / 'docs'
    docs.mkdir(exist_ok=True)
    app = QApplication([])
    with TemporaryDirectory() as tmp:
        ws = Workspace(tmp)
        ws.settings.update(motion=False, sounds=False, model='gpt-4o-mini')
        first = ws.open(EXAMPLES / 'prompt-builder.json', True)
        first['name'] = 'Seoul · Prompt studies'
        dump(ws.library_path('workflows', '', first['id']), first)
        ws.keys = {'api': '', 'horde': ''}
        theme.apply(ws.settings)
        w = Window(ws)
        w.resize(1600, 970)
        w.want_library = True
        w.show()
        w.adapt()
        w.split.setSizes([258, 1340, 0])
        settle()

        def shot(widget, name, folder=docs):
            settle()
            image = widget.grab()
            assert image.save(str(folder / (name + '.png')))
            print(name, image.width(), image.height())

        if args.extras:
            extra = args.extras
            extra.mkdir(parents=True, exist_ok=True)
            shot(w, 'first', extra)
        illustrate(w)
        settle()
        w.chat.area.verticalScrollBar().setValue(w.chat.area.verticalScrollBar().maximum())
        shot(w, 'chat')
        w.go(2)
        w.toggle_library()
        settle()
        w.editor.view.fit()
        settle()
        canvas = w.editor.view
        at = canvas.viewport().mapToGlobal(
            QPoint(canvas.viewport().width() - 226, canvas.viewport().height() - 209)
        )
        w.editor.add_ring(at, canvas.mapToScene(canvas.viewport().mapFromGlobal(at)))
        settle()
        wheel = canvas._wheel
        if app.platformName() == 'xcb':
            origin = w.mapToGlobal(QPoint(0, 0))
            app.primaryScreen().grabWindow(0, origin.x(), origin.y(), w.width(), w.height()).save(
                str(docs / 'editor.png')
            )
        else:
            shot(w, 'editor')
        if args.extras:
            shot(wheel, 'wheel', args.extras)
        wheel.close()
        settle()
        w.toggle_library()
        if args.extras:
            w.go(1)
            shot(w, 'lite', extra)
            w.go(3)
            settle()
            w.manager.map.fit()
            shot(w, 'banks', extra)
            w.go(0)
            settings = Settings(w)
            settings.show()
            shot(settings, 'settings', extra)
            settings.reject()
            inspect = Inspector(w, 'model')
            inspect.show()
            shot(inspect, 'inspect', extra)
            inspect.reject()
            w.resize(800, 555)
            w.want_library = False
            w.adapt()
            settle()
            shot(w, 'small', extra)
            w.go(3)
            settle()
            w.manager.map.fit()
            shot(w, 'smallbank', extra)
            w.resize(1600, 970)
            w.want_library = False
            w.adapt()
            settle()
            w.manager.select('scenes/after-hours')
            w.manager.seed.setText('4')
            w.manager.sample()
            w.manager.map.fit()
            shot(w, 'bank-guide', extra)

            def offline(slug):
                sample = ws.open(EXAMPLES / (slug + '.json'), True)
                for n in sample['nodes']:
                    if n.get('dynamicPrompts'):
                        n['seed'] = '14'
                w.load_document(sample, None, 1, force=True)
                settle()
                w.run()
                for _ in range(80):
                    settle(40)
                    if not w.queue.active:
                        break
                assert w.queue.jobs[-1].state == 'Complete'
                w.notice.hide()
                settle()

            offline('prompt-builder')
            shot(w, 'lite-guide', extra)
            offline('color-studio')
            w.go(4)
            w.toggle_tasks()
            shot(w, 'gallery', extra)
            image = Viewer(w, w.gallery.recent[0][2])
            image.resize(1080, 494)
            image.show()
            settle()
            image.fit()
            shot(image, 'viewer', extra)
            image.accept()
            from PySide6.QtGui import QIcon

            from nodeway import ASSETS

            QIcon(str(ASSETS / 'way.svg')).pixmap(280, 280).save(str(extra / 'logo.png'))
        w.close()
        app.processEvents()


if __name__ == '__main__':
    main()
