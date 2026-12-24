import json
import unittest
from tempfile import TemporaryDirectory

from nodeway import EXAMPLES
from nodeway.catalog import CAT, NETWORK, ports
from nodeway.conversation import Threads, alternative, content, message, recent, selected, transcript
from nodeway.graph import Document, connect, make, new_graph, normalize, plan
from nodeway.providers import Connection
from nodeway.runtime import Engine, Snapshot
from nodeway.store import Workspace, safe


class TestGraph(unittest.TestCase):
    def setUp(self):
        self.doc = new_graph('Use cases')
        self.doc['nodes'] = [
            make(k, id=k) for k in ['text', 'combine', 'image', 'display', 'return', 'chat_input', 'llm']
        ]

    def test_catalog_roundtrip(self):
        for kind in CAT:
            with self.subTest(kind=kind):
                doc = new_graph()
                doc['nodes'] = [make(kind)]
                self.assertEqual(normalize(json.loads(json.dumps(doc))), doc)
                self.assertTrue(CAT[kind].help)

    def test_cycles_invalid_types_and_replacement(self):
        d = self.doc
        connect(d, 'text', 'text', 'combine', 'a')
        with self.assertRaises(ValueError):
            connect(d, 'image', 'image', 'combine', 'a')
        with self.assertRaises(ValueError):
            connect(d, 'combine', 'text', 'combine', 'a')
        self.assertEqual(d['links'][0]['from'], 'text')
        connect(d, 'chat_input', 'text', 'combine', 'a')
        connect(d, 'combine', 'text', 'return', 'text')
        self.assertEqual(len(d['links']), 2)
        self.assertEqual([n['kind'] for n in plan(d, True)], ['chat_input', 'combine', 'return'])

    def test_role_guard(self):
        connect(self.doc, 'text', 'text', 'return', 'text')
        with self.assertRaises(ValueError):
            plan(self.doc, True)

    def test_history_immutable(self):
        doc = Document(self.doc)
        start = doc.doc
        doc.apply(lambda d: d['nodes'][1]['entries'][0].update(prefix='Hello '))
        self.assertEqual(start['nodes'][1]['entries'][0]['prefix'], '')
        doc.travel(True)
        self.assertEqual(doc.doc, start)
        doc.travel(False)
        self.assertNotEqual(doc.doc, start)
        with self.assertRaises(ValueError):
            doc.apply(lambda d: d['nodes'].extend(d['nodes']))
        self.assertEqual(len(doc.doc['nodes']), 7)

    def test_invalid_document(self):
        for change in ({'version': 999}, {'id': '../private'}, {'nodes': [dict(kind='unknown')]}):
            with self.assertRaises(ValueError):
                normalize({**self.doc, **change})
        self.doc['nodes'][0]['x'] = float('inf')
        with self.assertRaises(ValueError):
            normalize(self.doc)

    def test_strip_foreign_properties_and_keys(self):
        self.doc['nodes'][0].update(apiKey='anything', path='/path', url='https://example.com')
        self.assertNotIn('apiKey', normalize(self.doc)['nodes'][0])
        self.assertNotIn('path', normalize(self.doc)['nodes'][0])

    def test_v1_fields_and_ports(self):
        legacy = {
            'version': 1,
            'nodes': [
                {'kind': 'text', 'id': 't'},
                {'kind': 'interleave', 'id': 'i'},
                {'kind': 'pad', 'id': 'p', 'padChar': '-', 'padWidth': 41},
                {'kind': 'replace', 'id': 'r', 'isRegex': True, 'pattern': 'a'},
            ],
            'links': [
                {'from': 't', 'port': 'text', 'to': 'i', 'input': 'with'},
                {'from': 'r', 'port': 'count', 'to': 'p', 'input': 'text'},
            ],
        }
        result = normalize(legacy)
        self.assertEqual(result['links'][0]['input'], 'b')
        self.assertEqual(result['links'][1]['port'], 'replaced')
        self.assertEqual(result['nodes'][2]['width'], 41)
        self.assertTrue(result['nodes'][3]['regex'])


class TestRuntime(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ws = Workspace(self.tmp.name)
        self.config = Connection('https://example.org/v1', 'default')

    def engine(self, doc, chat=False):
        return Engine(self.ws, Snapshot(doc, [{'role': 'user', 'content': 'test'}], self.config, chat))

    def test_shipped_examples(self):
        starters = sorted(EXAMPLES.glob('*.json'))
        self.assertEqual(len(starters), 19)
        for path in starters:
            with self.subTest(path=path.stem):
                doc = self.ws.open(path)
                network = sum(n['kind'] in NETWORK for n in doc['nodes'])
                for n in doc['nodes']:
                    if n['kind'] == 'image' and not n['image']:
                        n['image'] = 'preview'
                result = self.engine(doc).run(preview=bool(network))
                self.assertEqual(len(result.requests), network)
                self.assertEqual(len(result.outputs), len(doc['nodes']))

    def test_no_unrelated_generation(self):
        doc = self.ws.open(EXAMPLES / 'local-chat.json')
        doc['nodes'].extend([make('llm'), make('anima')])
        self.assertEqual(self.engine(doc, True).run().reply, '“test”')

    def test_atomic_late_failure(self):
        doc = new_graph()
        doc['nodes'] = [
            make('text', id='in', text='notes'),
            make('save_text', id='save'),
            make('jsonfmt', id='bad'),
        ]
        connect(doc, 'in', 'text', 'save', 'text')
        connect(doc, 'save', 'text', 'bad', 'text')
        with self.assertRaises(ValueError):
            self.engine(doc).run()
        self.assertEqual(list((self.ws.home / 'exports').iterdir()), [])
        doc['nodes'][0]['text'] = '{}'
        a = self.engine(doc).run()
        b = self.engine(doc).run()
        self.assertNotEqual(a.saved, b.saved)
        self.assertEqual(a.saved[0].read_text(), '{}')

    def test_recover_and_keys(self):
        self.ws.keys['api'] = 'should-not-persist'
        self.ws.save_settings()
        self.assertNotIn('should-not-persist', self.ws.settings_path.read_text())
        d = new_graph('Portable')
        self.ws.session(d, True, 3)
        self.assertEqual(Workspace(self.tmp.name).restore(), (d, True, 3))
        for path in ('../../x', 'bad/./xx', 'CON', 'x:bad', '/absolute'):
            with self.assertRaises(ValueError):
                safe(self.ws.home, path)

    def test_threads_variants_and_drafts(self):
        book = Threads(self.ws, 'radio')
        t = book.add('Morning')
        t['draft'] = 'Hello'
        m = message('assistant', 'one')
        alternative(m, 'two')
        t['messages'].append(m)
        book.add('Fork', t['messages'])
        book.current['messages'][0]['index'] = 0
        book.save()
        reopened = Threads(self.ws, 'radio')
        self.assertEqual(content(reopened.current['messages'][0]), 'one')
        self.assertEqual(content(t['messages'][0]), 'two')
        self.assertEqual(reopened.find(t['id'])['draft'], 'Hello')
        self.assertIn('## Assistant\n\ntwo', transcript('Test', t))
        turns = selected([message('user', '1'), message('assistant', '2'), message('user', '3')])
        self.assertEqual([m['content'] for m in recent(turns, 1)], ['3'])
        self.assertEqual(recent(turns, 0), turns)

    def test_context_has_distinct_legs(self):
        doc = self.ws.open(EXAMPLES / 'chat-with-a-character.json')
        result = self.engine(doc, True).run(preview=True)
        messages = result.requests[0]['body']['messages']
        self.assertEqual([m['role'] for m in messages], ['system', 'assistant', 'user', 'system'])
        self.assertIn('Play Seo Yuna', messages[0]['content'])
        self.assertNotIn('{{user}}', messages[0]['content'])
        self.assertNotIn('Original fictional adult', messages[0]['content'])
        self.assertNotIn(messages[1]['content'], messages[0]['content'])
        self.assertNotIn(messages[3]['content'], messages[0]['content'])
        self.assertEqual(sum(m['content'] == 'test' for m in messages), 1)
        self.assertEqual(len(ports(doc['nodes'][0], True)), 18)
        self.assertEqual(result.saved, [])

    def test_card_extras_are_opt_in(self):
        doc = self.ws.open(EXAMPLES / 'chat-with-a-character.json')
        actor = next(n for n in doc['nodes'] if n['kind'] == 'character')
        actor['pattern'] = 'Play {name}. Public name: {nickname}'
        self.assertEqual(len(ports(actor)), 17)
        self.assertEqual(len(ports(actor, compact=True)), 10)
        self.assertNotIn('Public name: Yuna', self.engine(doc, True).run(True).outputs['voice']['system'])
        connect(doc, 'card', 'nickname', 'voice', 'nickname')
        self.assertIn('Public name: Yuna', self.engine(doc, True).run(True).outputs['voice']['system'])
