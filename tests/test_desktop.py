"""Qt interaction checks. Every test uses a fresh, offline temporary workspace."""

import os

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from nodeway import EXAMPLES
from nodeway.catalog import CAT
from nodeway.conversation import content
from nodeway.graph import make, new_graph
from nodeway.providers import Service
from nodeway.store import Workspace
from nodeway.ui import theme
from nodeway.ui.inspector import Inspector, SizePicker
from nodeway.ui.window import Window


class TestDesktop(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.errors = []
        self.handler = sys.excepthook
        sys.excepthook = lambda kind, value, tb: self.errors.append((kind, str(value)))
        self.tmp = TemporaryDirectory()
        self.ws = Workspace(self.tmp.name)
        self.ws.settings.update(motion=False, sounds=False)
        self.ws.keys = {'api': '', 'horde': ''}
        theme.apply(self.ws.settings)
        self.w = Window(self.ws)
        self.w.resize(1390, 842)
        self.w.show()
        self.wait()

    def tearDown(self):
        self.w.manager.files = self.w.manager.original.copy()
        self.w.close()
        self.wait()
        self.w.deleteLater()
        self.app.processEvents()
        sys.excepthook = self.handler
        self.tmp.cleanup()
        self.assertEqual(self.errors, [])

    def wait(self, ms=20):
        self.app.processEvents()
        QTest.qWait(ms)
        self.app.processEvents()

    def drain(self):
        for _ in range(150):
            self.wait(8)
            if not self.w.queue.active:
                break
        self.assertFalse(self.w.queue.active)

    def switch(self, slug, tab=0):
        self.w.load_document(self.ws.open(EXAMPLES / (slug + '.json'), True), None, tab, force=True)
        self.wait()

    def test_tabs_inspect_help(self):
        self.assertEqual([b.text() for b in self.w.nav], ['Chat', 'Lite', 'Editor', 'Wildcards', 'Gallery'])
        for i in range(5):
            QTest.mouseClick(self.w.nav[i], Qt.LeftButton)
            self.wait()
            self.assertEqual(self.w.tab, i)
        self.w.go(2)
        self.wait()
        v = self.w.editor.view
        tile = v.tiles['card']
        pt = v.mapFromScene(tile.pos() + QPointF(70, 20))
        with patch('nodeway.ui.widgets.warn') as notify:
            self.w.lens.toggle()
            QTest.mouseClick(v.viewport(), Qt.LeftButton, Qt.NoModifier, pt)
            self.wait()
            self.assertFalse(self.w.lens.active)
            self.assertTrue(notify.called)
            self.assertIn('Read ST Card', notify.call_args[0][1])
        self.w.editor.palette()
        self.wait()
        wheel = v._wheel
        QTest.keyClick(wheel, Qt.Key_1)
        self.wait()
        self.assertEqual(len(wheel.stack), 2)
        QTest.keyClick(wheel, Qt.Key_1)
        self.wait()
        self.assertEqual(len(self.w.doc['nodes']), 6)

    def test_cards_and_threads(self):
        self.assertTrue(self.w.chat.card)
        self.assertEqual(len(self.w.threads.current['messages'][0]['variants']), 3)
        self.w.chat.editor.setPlainText('a draft')
        first = self.w.threads.active
        self.w.chat.new_thread()
        self.wait()
        self.assertEqual(self.w.chat.editor.toPlainText(), '')
        self.w.chat.switch(first)
        self.assertEqual(self.w.chat.editor.toPlainText(), 'a draft')
        self.w.chat.bubbles[0].shift(1)
        self.wait()
        self.assertIn('studio lights', content(self.w.threads.current['messages'][0]))
        self.w.chat.fork(0)
        self.assertNotEqual(self.w.threads.active, first)

    def test_retry_and_chat_only_path(self):
        self.switch('local-chat')
        self.w.chat.editor.setPlainText('good night')
        QTest.keyClick(self.w.chat.editor, Qt.Key_Return)
        self.drain()
        turns = self.w.threads.current['messages']
        self.assertEqual(content(turns[-1]), '“good night”')
        self.w.chat.retry(1)
        self.drain()
        self.assertEqual(len(turns), 2)
        self.assertEqual(len(turns[1]['variants']), 2)
        self.w.chat.fork(0, True)
        self.assertEqual(self.w.chat.editor.toPlainText(), 'good night')
        self.assertFalse(self.w.threads.current['messages'])

    def test_mocked_character_response_routed_to_original(self):
        original = self.w.threads.current
        with (
            patch.object(self.w, 'request_consent', return_value=True),
            patch.object(Service, 'complete', return_value={'reply': 'Welcome', 'thinking': ''}) as call,
        ):
            self.w.chat.editor.setPlainText('Hello')
            self.w.chat.send()
            self.w.chat.new_thread()
            self.drain()
            self.assertEqual(content(original['messages'][-1]), 'Welcome')
            self.assertEqual(len(self.w.threads.current['messages']), 1)
            messages = call.call_args[0][1]['messages']
            self.assertEqual([t['role'] for t in messages], ['system', 'assistant', 'user', 'system'])

    def test_decline_keeps_draft(self):
        with patch.object(self.w, 'request_consent', return_value=False):
            self.w.chat.editor.setPlainText('do not send')
            self.w.chat.send()
        self.assertEqual(self.w.threads.current['draft'], 'do not send')
        self.assertFalse(self.w.queue.active)

    def test_offline_queue(self):
        self.switch('prompt-builder', 1)
        q = self.w.queue
        q.paused = True
        self.w.run()
        self.w.run()
        self.assertEqual(len(q.active), 2)
        q.promote(q.jobs[1])
        q.cancel(q.jobs[0])
        self.assertEqual(q.jobs[0].state, 'Stopped')
        q.paused = False
        q.dispatch()
        self.drain()
        self.assertTrue(any(j.result and j.result.outputs['preview']['text'] for j in q.jobs))
        self.w.toggle_tasks()
        self.wait()
        self.assertEqual(self.w.tasks.items.count(), 2)

    def test_socket_drag_undo_resize(self):
        d = new_graph()
        d['nodes'] = [make('text', 0, 0, id='a'), make('display', 420, 0, id='b')]
        self.w.load_document(d, None, 2, force=True)
        self.wait()
        v = self.w.editor.view
        v.fit()
        start = v.mapFromScene(v.tiles['a'].socket(True, 'text'))
        end = v.mapFromScene(v.tiles['b'].socket(False, 'text'))
        QTest.mousePress(v.viewport(), Qt.LeftButton, Qt.NoModifier, start)
        QTest.mouseMove(v.viewport(), end, 20)
        QTest.mouseRelease(v.viewport(), Qt.LeftButton, Qt.NoModifier, end)
        self.wait()
        self.assertEqual(len(self.w.doc['links']), 1)
        self.w.travel(True)
        self.assertFalse(self.w.doc['links'])
        self.w.travel(False)
        tile = v.tiles['a']
        pt = v.mapFromScene(tile.pos() + QPointF(tile.w - 10, tile.h - 9))
        QTest.mousePress(v.viewport(), Qt.LeftButton, Qt.NoModifier, pt)
        QTest.mouseMove(v.viewport(), pt + QPoint(60, 35), 20)
        QTest.mouseRelease(v.viewport(), Qt.LeftButton, Qt.NoModifier, pt + QPoint(60, 35))
        self.wait()
        self.assertGreater(self.w.doc['nodes'][0]['cardWidth'], 252)
        QTest.mouseClick(v.viewport(), Qt.RightButton, Qt.NoModifier, end)
        self.wait()
        self.assertFalse(self.w.doc['links'])

    def test_all_inspector_fields(self):
        doc = new_graph()
        doc['nodes'] = [make(k, id=k) for k in CAT]
        self.w.load_document(doc, None, 2, force=True)
        self.wait()
        for n in self.w.doc['nodes']:
            with self.subTest(kind=n['kind']):
                inspect = Inspector(self.w, n['id'])
                inspect.show()
                self.app.processEvents()
                for field in CAT[n['kind']].fields:
                    output = inspect.readers[field.key]()
                    if field.style == 'card':
                        self.assertFalse(any(output.values()))
                    else:
                        self.assertEqual(output, n[field.key])
                inspect.reject()
                inspect.deleteLater()
        size = SizePicker(self.w)
        self.assertEqual(size.grid.count(), 35)
        size.reject()

    def test_bank_edits(self):
        self.w.go(3)
        self.wait()
        m = self.w.manager
        m.select('light')
        m.editor.appendPlainText('__missing__')
        m.analyse()
        self.assertIn('light', m.index.issues)
        m.editor.undo()
        m.analyse()
        self.assertNotIn('light', m.index.issues)
        m.test.setText('__scenes/after-hours__')
        m.seed.setText('1')
        m.sample()
        result = m.results.toPlainText()
        self.assertTrue(result)
        m.sample()
        self.assertEqual(result, m.results.toPlainText())
        self.assertTrue(m.trace)
        m.snapshot({**m.files, 'new': 'a\nb'}, 'new')
        m.travel(True)
        self.assertNotIn('new', m.files)
        m.travel(False)
        self.assertIn('new', m.files)

    def test_gallery(self):
        self.switch('color-studio', 1)
        self.w.run()
        self.drain()
        self.w.go(4)
        self.wait()
        self.assertEqual(len(self.w.gallery.recent), 1)
        self.assertEqual(self.w.gallery.grid.count(), 1)
        self.w.gallery.action('input')
        self.wait()
        self.assertEqual(self.w.tab, 2)
        self.assertEqual(self.w.doc['nodes'][-1]['kind'], 'image')

    def test_context_preview_has_readable_roles_without_network(self):
        from nodeway.conversation import selected
        from nodeway.providers import Connection
        from nodeway.runtime import Engine, Snapshot
        from nodeway.ui.context import ContextView

        turns = selected(self.w.threads.current['messages'])
        turns.append(dict(role='user', content='An unreleased song'))
        snap = Snapshot(
            self.w.doc, turns, Connection('https://model.example/v1', 'example', 'unused-test'), True
        )
        with patch.object(Service, 'complete', side_effect=AssertionError('No transport in preview')):
            result = Engine(self.ws, snap).run(preview=True)
        dialog = ContextView(self.w, 'Test', 'Card → Prompt → Request', 2, result)
        self.assertEqual(dialog.tabs.count(), 2)
        self.assertIn('SYSTEM', dialog.pages[0])
        self.assertIn('ASSISTANT', dialog.pages[0])
        self.assertEqual(dialog.pages[0].count('An unreleased song'), 1)
        self.assertNotIn('unused-test', dialog.pages[1])
        dialog.reject()

    def test_failed_save_keeps_submission_and_title(self):
        self.switch('local-chat')
        self.w.chat.editor.setPlainText('hold this draft')
        t = self.w.threads.current
        start = t['name']
        with (
            patch.object(self.w.threads, 'save', side_effect=OSError('disk full')),
            self.assertRaises(OSError),
        ):
            self.w.submit(text=t['draft'])
        self.assertFalse(t['messages'])
        self.assertEqual(t['name'], start)
        self.assertEqual(t['draft'], 'hold this draft')
        self.assertFalse(self.w.queue.active)

    def test_lite_edits_invalidate_old_results(self):
        self.switch('prompt-builder', 1)
        self.w.run()
        self.drain()
        self.assertIn('preview', self.w.outputs)
        self.w.set_node('scene', {'text': 'Updated scene'}, inline=True)
        self.wait()
        self.assertNotIn('preview', self.w.outputs)
        self.w.run()
        self.drain()
        self.assertIn('Updated scene', self.w.outputs['preview']['text'])
