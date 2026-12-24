"""Conversation primitives. A pending job addresses a specific thread and message ID."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime

from .graph import checked_string, uid
from .store import MIB, dump, read_json


def message(role, text, alternatives=()):
    return {
        'id': uid(),
        'role': role,
        'variants': [text, *alternatives],
        'index': 0,
        'time': datetime.now().isoformat(timespec='minutes'),
    }


def thread(name='New conversation', messages=None):
    return {'id': uid(), 'name': name, 'draft': '', 'messages': deepcopy(messages or [])}


def content(m):
    return m['variants'][m['index']]


def selected(turns, end=None):
    return [{'role': m['role'], 'content': content(m)} for m in turns[:end]]


def recent(turns, limit):
    users = [i for i, m in enumerate(turns) if m['role'] == 'user']
    if limit and len(users) > limit:
        return turns[users[-limit] :]
    return turns[:]


def transcript(graph_name, t):
    sections = [f'# {graph_name} · {t["name"]}']
    for m in t['messages']:
        author = 'You' if m['role'] == 'user' else 'Assistant'
        sections.append(f'## {author}\n\n{content(m)}')
    return '\n\n'.join(sections) + '\n'


def alternative(m, text):
    m['variants'].append(checked_string(text))
    m['index'] = len(m['variants']) - 1


def _upgrade(raw):
    items = raw.get('threads', raw.get('conversations')) if isinstance(raw, dict) else None
    if items is None:
        items = [
            {
                'name': 'Conversation',
                'messages': raw if isinstance(raw, list) else raw.get('messages', raw.get('turns', [])),
            }
        ]
    if isinstance(items, dict):
        items = [{**v, 'id': k} for k, v in items.items()]
    result = []
    seen = set()
    for item in items:
        t = thread(checked_string(item.get('name', item.get('title', 'Conversation')), 180))
        t['id'] = checked_string(item.get('id', t['id']), 100)
        t['draft'] = checked_string(item.get('draft', ''))
        if t['id'] in seen:
            raise ValueError('Repeated conversation ID.')
        seen.add(t['id'])
        for m in item.get('messages', item.get('turns', [])):
            variants = m.get('variants', [m.get('content', m.get('text', ''))])
            idx = m.get('index', 0)
            if (
                m['role'] not in ('user', 'assistant')
                or not isinstance(variants, list)
                or not 0 <= idx < len(variants)
            ):
                raise ValueError('Invalid conversation message.')
            t['messages'].append(
                dict(
                    id=m.get('id', uid()),
                    role=m['role'],
                    variants=[checked_string(s) for s in variants],
                    index=idx,
                    time=checked_string(m.get('time', ''), 64),
                )
            )
        result.append(t)
    return result


class Threads:
    def __init__(self, workspace, key):
        self.path = workspace.chat_path(key)
        self.items = []
        self.active = ''
        if self.path.is_file():
            raw = read_json(self.path, 32 * MIB)
            self.items = _upgrade(raw)
            wanted = raw.get('active', raw.get('current', '')) if isinstance(raw, dict) else ''
            if self.items:
                self.active = wanted if self.find(wanted) else self.items[0]['id']

    def find(self, key):
        return next((t for t in self.items if t['id'] == key), None)

    @property
    def current(self):
        return self.find(self.active)

    def add(self, name='New conversation', messages=None):
        t = thread(name, messages)
        self.items.insert(0, t)
        self.active = t['id']
        return t

    def remove(self, key):
        self.items = [t for t in self.items if t['id'] != key]
        self.active = self.items[0]['id'] if self.items else ''

    def save(self):
        dump(self.path, dict(version=2, active=self.active, threads=self.items), 32 * MIB)
