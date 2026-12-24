import unittest

from nodeway.graph import make
from nodeway.operations import transform


class TestText(unittest.TestCase):
    def op(self, kind, text='', **props):
        return transform(make(kind, **props), dict(text=text))

    def test_table(self):
        cases = [
            ('replace', 'Hello', {'pattern': 'L', 'ignoreCase': True, 'replacement': '!'}, 'He!!o'),
            ('extract', 'a1 bb2', {'pattern': r'(\w+?)\d', 'regex': True, 'groupIndex': 1}, 'a\nbb'),
            ('split', 'a, b,,c', {'skipEmpty': True}, 'a\nb\nc'),
            ('filter', 'a\nab\nb', {'pattern': '^a', 'regex': True}, 'a\nab'),
            ('normalize', '  a   b  \r\n\t\n c', {'blank': 'remove', 'collapse': True}, 'a b\nc'),
            ('case', 'I’M here', {'mode': 'title'}, 'I’m Here'),
            ('truncate', '  A   B c', {'limit': 2}, '  A   B…'),
            ('escape', '& <abc>', {}, '&amp; &lt;abc&gt;'),
            ('escape', 'a b/', {'mode': 'url'}, 'a%20b%2F'),
            ('sort', 'no9\nno2\nno18', {}, 'no2\nno9\nno18'),
            ('sort', 'a\nbbb\ncc', {'order': 'long'}, 'bbb\ncc\na'),
            ('slice', 'b\na\nc', {'mode': 'every', 'count': 2}, 'b\nc'),
            ('indent', 'a\nb', {'spaces': 1}, ' a\n b'),
            ('number', 'a\nb', {'start': 9}, ' 9. a\n10. b'),
            ('join', 'a\n\nb', {'skipEmpty': True}, 'a, b'),
            ('dedupe', 'ABC\nabc\nxyz', {}, 'ABC\nxyz'),
            ('reverse', 'a\nb', {}, 'b\na'),
            ('repeat', 'hi', {'times': 3, 'separator': '!'}, 'hi!hi!hi'),
            ('pad', 'red', {'fill': '·', 'align': 'center', 'width': 7}, '··red··'),
            ('wordfreq', 'A a A b', {}, 'a: 3\nb: 1'),
            ('wrap', 'a   b', {}, 'a   b'),
            ('jsonfmt', '{"b":1,"a":2}', {'indent': 0, 'sortKeys': True}, '{"a":2,"b":1}'),
            ('jsonget', '{"scenes":[{"id":"a"},{"id":"b"}]}', {'path': 'scenes[].id'}, 'a\nb'),
            ('mdtext', '# Title\n\n**Text** and [link](https://example.org)', {}, 'Title\nText and link'),
            ('hash', 'abc', {}, 'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad'),
        ]
        for kind, text, props, expected in cases:
            with self.subTest(kind=kind):
                self.assertEqual(self.op(kind, text, **props)['text'], expected)

    def test_multiple_sources(self):
        a = {'a': 'one\ntwo', 'b': 'three'}
        self.assertEqual(transform(make('interleave'), a)['text'], 'one\nthree\ntwo')
        self.assertEqual(transform(make('diff'), a)['changed'], 3)
        self.assertEqual(transform(make('listfilter'), {'text': 'rain\nSun', 'list': 'sun'})['text'], 'Sun')
        self.assertEqual(
            transform(make('template', pattern='{a} {a} / {b}'), {'a': '{b}', 'b': 'OK'})['text'],
            '{b} {b} / OK',
        )
        self.assertEqual(
            transform(make('combine', skipEmpty=True), {'a': '', 'b': 'Hello'})['text'], 'Hello'
        )

    def test_count_and_shuffle(self):
        self.assertEqual(self.op('stats', 'sun SUN 🌒 air')['distinct'], 2)
        args = {'seed': 'night', 'skipEmpty': True, 'pick': 2}
        text = 'a\nb\nc\n \nd'
        self.assertEqual(self.op('shuffle', text, **args), self.op('shuffle', text, **args))
        self.assertEqual(self.op('extract', 'Here here', pattern='here', ignoreCase=True)['found'], 2)
        self.assertEqual(self.op('replace', 'abb', pattern='b')['replaced'], 2)

    def test_errors(self):
        for bad in ('NaN', '{"x":Infinity}', '1e9000', '[1,]'):
            with self.assertRaises(ValueError):
                self.op('jsonfmt', bad)
        with self.assertRaises(ValueError):
            self.op('escape', '%XY', mode='url', decode=True)
        with self.assertRaises(ValueError):
            self.op('repeat', 'x' * 3000, times=1000)
        with self.assertRaises(ValueError):
            self.op('extract', 'abc', pattern='a', groupIndex=1)

    def test_batch_validation(self):
        obj = self.op('xml', '<p>cold</p> <q>sun</q>', tags=['p', 'q'], validatePrompts=True)
        self.assertEqual(obj, {'p': 'cold', 'q': 'sun'})
        for text in ('<p>cold</p>', '<p>A</p><q>A</q>', '<p>A</p><q>B###</q>', '<p>A</p><q>B</q><q>C</q>'):
            with self.assertRaises(ValueError):
                self.op('xml', text, tags=['p', 'q'], validatePrompts=True)
