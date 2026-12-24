import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch

from nodeway.banks import Index, Revision, Sampler, check, load, proposal, serialize
from nodeway.store import Workspace, atomic


class TestBank(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ws = Workspace(self.tmp.name)
        self.files = {
            'root': '__tone__\n__blue__',
            'blue': '# comment\nbright blue',
            'mood/tone': 'calm\nquiet',
        }

    def test_roundtrip_escaped(self):
        files = {**self.files, 'edge': '# comment\n\\word\n## END FILE\nline'}
        update = proposal('B', {}, serialize('B', files))
        self.assertEqual(update.after, files)
        update.commit(self.ws)
        self.assertEqual(load(self.ws.wild, 'B'), files)
        self.assertTrue(list((self.ws.home / 'backups').glob('bank-*.json')))

    def test_implicit_preservation_explicit_deletes(self):
        text = serialize('bank', {'blue': 'New'})
        r = proposal('bank', self.files, text)
        self.assertIn('root', r.after)
        text += '\n## DELETE FOLDER: mood'
        with self.assertRaises(ValueError):
            proposal('bank', self.files, text)
        r = proposal('bank', self.files, text, True)
        self.assertEqual(r.deleted, ['mood/tone'])
        with self.assertRaises(ValueError):
            proposal('bank', self.files, text + '\n## FILE: mood/new\nhey\n## END FILE', True)
        with self.assertRaises(ValueError):
            proposal('other', self.files, text, True)

    def test_rollback_and_conflicts(self):
        Revision('Bank', {}, self.files).commit(self.ws)
        rev = Revision('Bank', self.files, {'blue': 'first', 'root': 'new'})
        calls = []

        def fail(path, data):
            calls.append(path)
            if len(calls) == 2:
                raise OSError('disk full')
            atomic(path, data)

        with patch('nodeway.banks.atomic', side_effect=fail), self.assertRaises(OSError):
            rev.commit(self.ws)
        self.assertEqual(load(self.ws.wild, 'Bank'), self.files)
        (self.ws.wild / 'Bank/blue.txt').write_text('other edit', encoding='utf-8')
        with self.assertRaises(ValueError):
            rev.commit(self.ws)

    def test_unsafe_paths(self):
        for name in ('../file', '/path', 'a//b', 'aux', 'foo.txt', 'x\\y', 'bad__name'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                check({name: 'x'})
        with self.assertRaises(ValueError):
            check({'Shade': 'a', 'shade': 'b'})
        try:
            (self.ws.wild / 'link').symlink_to(self.ws.home)
        except OSError:
            self.skipTest('Symlinks unavailable')
        with self.assertRaises(ValueError):
            load(self.ws.wild, 'link')
        with self.assertRaises(ValueError):
            Revision('link', {}, self.files).commit(self.ws)

    def test_rename(self):
        index = Index(self.files)
        renamed = index.rename('mood/tone', 'colour/warm')
        self.assertEqual(renamed['root'], '__colour/warm__\n__blue__')
        self.assertIn('__soft/tone__', Index(self.files).rename('mood', 'soft', True)['root'])
        with self.assertRaises(ValueError):
            index.rename('root', 'blue')

    def test_nested_scopes_and_aliases(self):
        scoped = Index({'a/x': '__y__', 'a/y': 'one', 'b/x': '__y__', 'b/y': 'two'})
        self.assertEqual(Sampler(scoped).expand('__a/x__ __b/x__'), 'one two')
        self.assertFalse(scoped.resolve('y'))
        self.assertEqual(scoped.resolve('a/*'), ['a/x', 'a/y'])
        self.assertFalse(Index(load(self.ws.wild)).issues)

    def test_diagnostics_and_depth(self):
        idx = Index({'x': '__y__', 'y': '__x__', 'z': '__unknown__', 'nil': '#nothing'})
        self.assertEqual(set(idx.issues), {'x', 'y', 'z', 'nil'})
        for name in idx.files:
            with self.assertRaises(ValueError):
                Sampler(idx).expand('__' + name + '__')
        long = Index({str(i): '__' + str(i + 1) + '__' for i in range(1300)})
        self.assertEqual(long.layers['1250'], 1250)
        with self.assertRaises(ValueError):
            Sampler(long).expand('__0__')

    def test_seed_choices_trace(self):
        idx = Index(self.files)

        def draw():
            return Sampler(idx, 'radio').expand('{ice|{pearl|cloud}} {2$$a|b|c} __root__')

        self.assertEqual(draw(), draw())
        rng = Sampler(idx)
        self.assertEqual(rng.expand('{0::no|1::yes}'), 'yes')
        self.assertEqual(rng.expand('${name={x|x}}${name} + ${name}'), 'x + x')
        self.assertEqual(rng.expand('__blue__'), 'bright blue')
        self.assertTrue(rng.trace)

    def test_case_only_rename_requires_intermediate_save(self):
        Revision('B', {}, {'sky': 'blue'}).commit(self.ws)
        with self.assertRaises(ValueError):
            Revision('B', {'sky': 'blue'}, {'SKY': 'red'}).commit(self.ws)
        self.assertEqual(load(self.ws.wild, 'B'), {'sky': 'blue'})
