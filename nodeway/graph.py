"""Portable JSON model. There is no UI or network access in this module."""

from __future__ import annotations

import math
import re
from collections import deque
from copy import deepcopy
from uuid import uuid4

from .catalog import CARD, CAT, defaults, ports

TEXT_LIMIT = 2_000_000
ID = re.compile(r'[\w.-]{1,96}')


def uid():
    return uuid4().hex


def new_graph(name='Untitled workflow'):
    return dict(version=2, id=uid(), name=name, nodes=[], links=[])


def make(kind, x=0, y=0, label=None, **values):
    node = dict(
        id=uid(),
        kind=kind,
        label=label or CAT[kind].title,
        x=x,
        y=y,
        lite=True,
        group='',
        collapsed=False,
        cardWidth=252,
        cardHeight=0,
        **defaults(kind),
    )
    node.update(values)
    return node


def by_id(doc, key):
    return next((n for n in doc['nodes'] if n['id'] == key), None)


def incoming(doc, key):
    return {e['input']: (e['from'], e['port']) for e in doc['links'] if e['to'] == key}


def connect(doc, source, port, target, slot):
    link = {'from': source, 'port': port, 'to': target, 'input': slot}
    candidate = [e for e in doc['links'] if e['to'] != target or e['input'] != slot] + [link]
    plan({**doc, 'links': candidate})
    doc['links'] = candidate


def plan(doc, chat=False):
    """Stable Kahn ordering; chat takes the ancestor closure of the sole Return."""
    nodes = {n['id']: n for n in doc['nodes']}
    if len(nodes) != len(doc['nodes']) or len(nodes) > 300 or len(doc['links']) > 3000:
        raise ValueError('A graph needs unique IDs, at most 300 nodes and 3,000 wires.')
    before = {i: set() for i in nodes}
    after = {i: [] for i in nodes}
    occupied = set()
    sockets = {i: (ports(n), ports(n, True)) for i, n in nodes.items()}
    for edge in doc['links']:
        a, b, p, q = (edge.get(k) for k in ('from', 'to', 'port', 'input'))
        if a not in nodes or b not in nodes or p not in sockets[a][1] or q not in sockets[b][0]:
            raise ValueError(f'Unknown socket: {p} → {q}. Disconnect the wire before removing a socket.')
        src, dst = sockets[a][1][p], sockets[b][0][q]
        if src != dst and (src, dst) != ('number', 'text'):
            raise ValueError(f'A {src} output cannot feed a {dst} input.')
        if (b, q) in occupied:
            raise ValueError('One input can have only one wire.')
        occupied.add((b, q))
        if a not in before[b]:
            before[b].add(a)
            after[a].append(b)
    needed = set(nodes)
    returns = [i for i, n in nodes.items() if n['kind'] == 'return']
    if chat:
        if len(returns) != 1:
            raise ValueError(
                'Chat needs exactly one Return Chat Response. Choose a chat starter or connect a reply path.'
            )
        needed = set()
        stack = returns[:]
        while stack:
            key = stack.pop()
            if key not in needed:
                needed.add(key)
                stack.extend(before[key])
        if not any(nodes[k]['kind'] in ('chat_input', 'history') for k in needed):
            raise ValueError('Wire Chat History or Chat Input into the reply path to send messages.')
    pending = deque(k for k in nodes if not before[k])
    ordered = []
    while pending:
        key = pending.popleft()
        if key in needed:
            ordered.append(nodes[key])
        for dest in after[key]:
            before[dest].remove(key)
            if not before[dest]:
                pending.append(dest)
    if len(ordered) != len(needed):
        raise ValueError('That would create a loop. Connect the steps in one direction.')
    return ordered


def checked_string(value, limit=TEXT_LIMIT):
    if not isinstance(value, str) or len(value) > limit or '\x00' in value:
        raise ValueError(f'Expected plain text up to {limit:,} characters.')
    return value


def _identifier(value):
    if not isinstance(value, str) or not ID.fullmatch(value) or value in ('.', '..'):
        raise ValueError('Invalid workflow or node ID.')
    return value


def _field(field, v):
    kind = field.style
    if kind == 'number' or kind == 'slider':
        if type(v) not in (int, float) or not math.isfinite(v) or not field.low <= v <= field.high:
            raise ValueError(f'{field.title} must be between {field.low} and {field.high}.')
        return type(field.default)(v)
    if kind == 'pick':
        if v not in field.choices:
            raise ValueError(f'Unsupported selection for {field.title}: {v}')
        return v
    if kind == 'check':
        if type(v) is not bool:
            raise ValueError(f'Expected a switch for {field.title}.')
        return v
    if kind == 'card':
        if not isinstance(v, dict):
            raise ValueError('Missing card fields.')
        return {k: checked_string(v[k]) for k in CARD if k in v}
    if kind == 'rows':
        if (
            not isinstance(v, list)
            or not 1 <= len(v) <= 500
            or len({_identifier(r['id']) for r in v}) != len(v)
        ):
            raise ValueError('Combine needs 1–500 rows with unique names.')
        return [
            dict(
                id=r['id'],
                prefix=checked_string(r.get('prefix', '')),
                postfix=checked_string(r.get('postfix', '')),
            )
            for r in v
        ]
    if kind == 'tags':
        if (
            not isinstance(v, list)
            or not 1 <= len(v) <= 64
            or len(set(v)) != len(v)
            or not all(re.fullmatch(r'[\w:.-]{1,64}', t) for t in v)
        ):
            raise ValueError('Use 1–64 unique tag names without spaces.')
        return v[:]
    if kind == 'picture':
        picture = checked_string(v, 18_000_000)
        if picture.startswith('data:image/'):
            picture = picture.split(',', 1)[-1]
        return picture
    return checked_string(v)


# Version 1 used one flat namespace. Translate data only; never import Python code.
_V1_FIELDS = {
    'maxTurns': 'turns',
    'historyTurns': 'turns',
    'find': 'pattern',
    'replace': 'replacement',
    'captureGroup': 'groupIndex',
    'capture': 'groupIndex',
    'ignore': 'ignoreCase',
    'isRegex': 'regex',
    'invert': 'remove',
    'promptCheck': 'validatePrompts',
    'validateImagePrompts': 'validatePrompts',
    'stop': 'stops',
    'stopSequences': 'stops',
    'minLetters': 'minLength',
    'collapseSpaces': 'collapse',
    'blankLines': 'blank',
    'algo': 'algorithm',
    'preserveUrls': 'urls',
    'extraPorts': 'expanded',
    'writeMetadata': 'metadata',
    'useAnonymous': 'anonymous',
    'slowWorkers': 'slow',
    'allowDowngrade': 'downgrade',
    'nodeWidth': 'cardWidth',
    'nodeHeight': 'cardHeight',
    'letterCase': 'mode',
    'wrapWidth': 'width',
    'padWidth': 'width',
    'padAlign': 'align',
    'padChar': 'fill',
    'pad': 'align',
    'rank': 'order',
    'sliceCount': 'count',
    'indentWidth': 'spaces',
    'dedent': 'remove',
    'escapeMode': 'mode',
    'escapeQuotes': 'quotes',
    'escapeDecode': 'decode',
    'jsonIndent': 'indent',
    'jsonMissing': 'missing',
    'jsonPath': 'path',
    'keyPath': 'path',
    'hashAlgo': 'algorithm',
    'hashUpper': 'upper',
    'loraEnabled': 'enabled',
    'loraName': 'name',
    'modelStrength': 'model',
    'clipStrength': 'clip',
    'triggerWords': 'trigger',
    'systemPrompt': 'system',
    'effort': 'reasoning',
    'requestSeed': 'seed',
    'completionSeed': 'seed',
    'endings': 'lineEndings',
    'blanks': 'blank',
    'spaces': 'collapse',
    'timesToRepeat': 'times',
    'topWords': 'top',
    'minChars': 'minLength',
}
_V1_COUNTS = {
    'replace': 'replaced',
    'extract': 'found',
    'filter': 'kept',
    'slice': 'kept',
    'listfilter': 'kept',
    'jsonfmt': 'items',
    'jsonget': 'found',
    'mdtext': 'marks',
    'split': 'parts',
    'diff': 'changed',
    'wildcards_read': 'files',
}


def upgrade_item(item):
    data = {**item.get('settings', {}), **item.get('adjustments', {}), **item}
    for key, alias in _V1_FIELDS.items():
        if key in data and alias not in data:
            data[alias] = data[key]
    if 'keepEmpty' in data:
        data['skipEmpty'] = not data['keepEmpty']
    if data.get('completionTokens'):
        data['tokenField'] = 'max_completion_tokens'
    if not data.get('reasoning'):
        data['reasoning'] = 'default'
    if 'stops' in data and isinstance(data['stops'], list):
        data['stops'] = '\n'.join(data['stops'])
    for key in (
        'seed',
        'temperature',
        'topP',
        'frequencyPenalty',
        'presencePenalty',
        'topK',
        'minP',
        'repetitionPenalty',
    ):
        if key in data and not isinstance(data[key], str):
            data[key] = '' if data[key] is None else str(data[key])
    for key in ('cardWidth', 'cardHeight'):
        if data.get(key) is None:
            data.pop(key, None)
    if data['kind'] == 'normalize':
        data.setdefault('trim', True)
    if data['kind'] == 'split':
        data.setdefault('skipEmpty', True)
    if data['kind'] in ('filter', 'replace', 'extract'):
        data.setdefault('multiline', False)
    return data


def normalize(raw, fresh=False, *, validate_images=True):
    """Allow-list all persisted fields. A graph can never supply connection credentials or paths."""
    if not isinstance(raw, dict) or raw.get('version', 1) not in (1, 2):
        raise ValueError('Unsupported NodeWay document version.')
    out = new_graph(checked_string(raw.get('name', 'Imported workflow'), 180))
    if not fresh:
        out['id'] = _identifier(raw.get('id', uid()))
    if not isinstance(raw.get('nodes'), list) or len(raw['nodes']) > 300:
        raise ValueError('Expected a list of up to 300 nodes.')
    loaded_assets = set()
    for item in raw['nodes']:
        kind = item['kind']
        if kind not in CAT:
            raise ValueError(f'Unknown node type: {kind}')
        if raw.get('version', 1) == 1:
            item = upgrade_item(item)
        n = make(kind)
        n['id'] = _identifier(item['id'])
        for k in ('label', 'group'):
            n[k] = checked_string(item.get(k, n[k]), 180)
        for k in ('x', 'y', 'cardWidth', 'cardHeight'):
            value = item.get(k, n[k])
            if not isinstance(value, (int, float)) or not math.isfinite(value) or abs(value) > 200000:
                raise ValueError('Invalid canvas position.')
            n[k] = round(value)
        n['cardWidth'] = min(900, max(220, n['cardWidth']))
        n['cardHeight'] = min(1200, max(0, n['cardHeight']))
        for k in ('lite', 'collapsed'):
            n[k] = bool(item.get(k, n[k]))
        for field in CAT[kind].fields:
            if field.key in item:
                n[field.key] = _field(field, item[field.key])
        if validate_images and n.get('image') and n['image'] not in loaded_assets:
            from .media import open_image, unpack

            try:
                open_image(unpack(n['image']))
            except (OSError, ValueError) as exc:
                raise ValueError(f'{n["label"]}: invalid embedded image.') from exc
            loaded_assets.add(n['image'])
        if 'stFields' in n:
            from .cards import values

            values('alternate_greetings', n['stFields'].get('alternate_greetings', ''))
        out['nodes'].append(n)
    out['links'] = [
        {k: checked_string(e[k], 96) for k in ('from', 'port', 'to', 'input')} for e in raw.get('links', [])
    ]
    if raw.get('version', 1) == 1:
        kinds = {n['id']: n['kind'] for n in out['nodes']}
        for e in out['links']:
            if kinds.get(e['to']) == 'interleave':
                e['input'] = {'text': 'a', 'with': 'b'}.get(e['input'], e['input'])
            if e['port'] == 'count':
                e['port'] = _V1_COUNTS.get(kinds.get(e['from']), 'count')
    plan(out)
    return out


class Document:
    """Edits are transactions. Immutable strings, including image bytes, are shared on copy."""

    def __init__(self, doc):
        self.doc = normalize(doc)
        self.undo = []
        self.redo = []
        self.revision = 0

    def apply(self, mutation):
        draft = deepcopy(self.doc)
        mutation(draft)
        new = normalize(draft, validate_images=False)
        if new == self.doc:
            return False
        self.undo.append(self.doc)
        del self.undo[:-50]
        # History shares immutable strings. Do not pin dozens of replaced image buffers.
        images = {}
        for i in range(len(self.undo) - 1, -1, -1):
            for node in self.undo[i]['nodes']:
                if node.get('image'):
                    images[id(node['image'])] = len(node['image'])
            if sum(images.values()) > 80_000_000:
                del self.undo[: i + 1]
                break
        self.redo.clear()
        self.doc = new
        self.revision += 1
        return True

    def travel(self, backwards):
        src, dst = (self.undo, self.redo) if backwards else (self.redo, self.undo)
        if not src:
            return False
        dst.append(self.doc)
        self.doc = src.pop()
        self.revision += 1
        return True
