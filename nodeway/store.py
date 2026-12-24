"""Constrained portable storage. All workflow and settings writes use replace-on-success."""

from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
from datetime import datetime
from pathlib import Path

from . import EXAMPLES, ROOT
from .graph import normalize, uid

MIB = 1024**2
FOLDERS = ('config', 'workflows', 'presets', 'images', 'exports', 'logs', 'chats', 'backups')
RESERVED = {'con', 'prn', 'aux', 'nul', *(f'com{i}' for i in range(10)), *(f'lpt{i}' for i in range(10))}
DEFAULTS = {
    'url': 'https://api.openai.com/v1',
    'model': 'gpt-4o-mini',
    'accent': 'Lagoon',
    'fontSize': 13,
    'motion': True,
    'radial': 'Click',
    'dwell': 380,
    'sounds': False,
    'volume': 32,
    'wallpaper': True,
    'grid': True,
    'actions': True,
    'markdown': True,
    'sendKey': 'Enter',
    'compact': False,
    'rememberConsent': False,
    'avatar': True,
    'autosave': True,
}


def component(value):
    if (
        not isinstance(value, str)
        or not 1 <= len(value) <= 120
        or value != value.strip(' .')
        or re.search(r'[<>:"/\\|?*\x00-\x1f]', value)
        or value.split('.')[0].casefold() in RESERVED
    ):
        raise ValueError(
            f'Not a portable name: {str(value)[:80]}. Use a name without special path characters.'
        )
    return value


def relative(value, limit=24):
    if not isinstance(value, str) or len(value) > 600 or len(value.split('/')) > limit:
        raise ValueError('Path is too long or nested too deeply.')
    return '/'.join(component(v) for v in value.split('/'))


def safe(root: Path, subpath: str):
    """Never follow links in a directory controlled by an imported name."""
    path = root
    for part in relative(subpath).split('/'):
        path = path / part
        if path.is_symlink() or (hasattr(path, 'is_junction') and path.is_junction()):
            raise ValueError(f'Links are not supported: {path.name}')
    if not path.resolve().is_relative_to(root.resolve()):
        raise ValueError('This path leaves the workspace.')
    return path


def read_bytes(path, limit=64 * MIB):
    path = Path(path)
    if not path.is_file() or path.stat().st_size > limit:
        raise ValueError(f'Expected a file no larger than {limit / MIB:g} MiB.')
    with path.open('rb') as handle:
        data = handle.read(limit + 1)
    if len(data) > limit:
        raise ValueError('File changed during read. Please try again.')
    return data


def read_json(path, limit=64 * MIB):
    return json.loads(read_bytes(path, limit).decode('utf-8-sig'))


def atomic(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    name = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
            name = handle.name
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(name, path)
    finally:
        if name and os.path.exists(name):
            os.remove(name)


def dump(path, obj, limit=64 * MIB):
    data = json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False).encode()
    if len(data) > limit:
        raise ValueError(f'This document exceeds {limit // MIB} MiB. Split it or use smaller pictures.')
    atomic(path, data)


def dated(stem, suffix):
    return f'{stem}-{datetime.now():%Y%m%d-%H%M%S}-{uid()[:8]}.{suffix}'


class Workspace:
    def __init__(self, home=ROOT):
        self.home = Path(home).resolve()
        self.home.mkdir(exist_ok=True, parents=True)
        for folder in FOLDERS:
            safe(self.home, folder).mkdir(exist_ok=True)
        self.wild = safe(self.home, 'wildcards')
        if not self.wild.exists():
            if (ROOT / 'starter-banks').exists():
                shutil.copytree(ROOT / 'starter-banks', self.wild)
            else:
                self.wild.mkdir()
        self.settings_path = self.home / 'config/settings.json'
        self.session_path = self.home / 'config/session.json'
        self.settings = DEFAULTS.copy()
        self.warning = ''
        if self.settings_path.is_file():
            try:
                stored = read_json(self.settings_path, MIB)
                for key, default in DEFAULTS.items():
                    if type(stored.get(key)) is type(default):
                        self.settings[key] = stored[key]
            except (ValueError, AttributeError, OSError):
                self.warning = 'Settings could not be read. Using defaults.'
        self.settings['url'] = os.getenv('NODEWAY_API_URL', self.settings['url'])
        self.settings['model'] = os.getenv('NODEWAY_MODEL', self.settings['model'])
        self.keys = {
            'api': os.getenv('NODEWAY_API_KEY', ''),
            'horde': os.getenv('STABLE_HORDE_API_KEY', ''),
        }

    def save_settings(self):
        dump(self.settings_path, {key: self.settings[key] for key in DEFAULTS})

    def files(self, tree):
        root = EXAMPLES if tree == 'examples' else self.home / tree
        for folder, dirs, files in os.walk(root, followlinks=False):
            parent = Path(folder)
            dirs[:] = sorted(s for s in dirs if not s.startswith('.') and not (parent / s).is_symlink())
            for name in sorted(files):
                if not name.endswith('.json') or name.startswith('.'):
                    continue
                path = parent / name
                if path.is_symlink():
                    continue
                try:
                    info = read_json(path)
                    yield path, str(info['name'])[:180], str(info['id'])
                except (OSError, ValueError, KeyError, TypeError):
                    yield path, '⚠ ' + path.stem, ''

    def library_path(self, tree, folder, key):
        if tree not in ('workflows', 'presets'):
            raise ValueError('Choose Workflows or Presets.')
        prefix = relative(folder, 12) + '/' if folder else ''
        return safe(self.home / tree, prefix + component(key) + '.json')

    def open(self, path, fresh=False):
        return normalize(read_json(path), fresh)

    def chat_path(self, key):
        return safe(self.home / 'chats', component(key) + '.json')

    def session(self, doc, dirty, tab):
        if self.settings['autosave']:
            dump(self.session_path, {'document': doc, 'dirty': dirty, 'tab': tab})

    def restore(self):
        if self.settings['autosave'] and self.session_path.is_file():
            try:
                data = read_json(self.session_path)
                return (
                    normalize(data.get('document', data)),
                    bool(data.get('dirty', True)),
                    max(0, min(4, int(data.get('tab', 0)))),
                )
            except (ValueError, KeyError, AttributeError, TypeError, IndexError, OSError):
                shutil.copyfile(
                    self.session_path, self.home / 'backups' / dated('unreadable-session', 'json')
                )
                self.warning = 'Could not recover the session. A copy is in backups.'
        return self.open(EXAMPLES / 'chat-with-a-character.json', True), False, 0
