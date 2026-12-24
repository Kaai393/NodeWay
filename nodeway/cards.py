"""SillyTavern character fields. Data only: never evaluate scripts, links or extensions."""

from __future__ import annotations

import base64
import json
import re
from io import BytesIO
from zipfile import ZipFile, is_zipfile

from .catalog import CARD
from .graph import checked_string
from .media import open_image, pack, pixels, png, unpack
from .operations import strict_json

ARRAYS = {'tags', 'alternate_greetings', 'group_only_greetings'}
OBJECTS = {'character_book', 'extensions'}
LEGACY = {
    'name': 'char_name',
    'description': 'char_persona',
    'scenario': 'world_scenario',
    'first_mes': 'char_greeting',
    'mes_example': 'example_dialogue',
}


def fields(obj):
    if not isinstance(obj, dict):
        raise ValueError('Expected a card object.')
    raw = obj.get('data', obj)
    if not isinstance(raw, dict) or not (CARD.keys() & raw.keys() or 'char_name' in raw):
        raise ValueError('No character definitions were found.')
    out = {}
    for k in CARD:
        value = raw.get(k, raw.get(LEGACY.get(k, ''), ''))
        if value is None:
            value = ''
        if k in ARRAYS and isinstance(value, list):
            if not all(isinstance(s, str) for s in value):
                raise ValueError(f'Invalid {CARD[k]} array.')
            delim = ', ' if k == 'tags' else '\n'
            if any(
                (',' if k == 'tags' else '\n') in s or s.startswith('[') or s != s.strip() for s in value
            ):
                value = json.dumps(value, ensure_ascii=False)
            else:
                value = delim.join(value)
        if k in OBJECTS and isinstance(value, dict):
            value = json.dumps(value, ensure_ascii=False, indent=2)
        out[k] = checked_string(value)
    return out


def values(k, text):
    if text.strip().startswith('['):
        items = strict_json(text)
        if not isinstance(items, list) or not all(isinstance(s, str) for s in items):
            raise ValueError('Expected a JSON list of strings.')
        return items
    return [s.strip() for s in text.split(',' if k == 'tags' else '\n') if s.strip()]


def definition(data, version=3):
    result = {}
    for k in CARD:
        if k in ('nickname', 'group_only_greetings') and version == 2:
            continue
        val = data.get(k, '')
        if k in ARRAYS:
            val = values(k, val)
        elif k in OBJECTS:
            if k == 'character_book' and not val:
                continue
            val = strict_json(val or '{}')
            if not isinstance(val, dict):
                raise ValueError(f'{CARD[k]} must be a JSON object.')
        result[k] = val
    return {'spec': f'chara_card_v{version}', 'spec_version': f'{version}.0', 'data': result}


def read(raw):
    portrait = ''
    if raw.startswith(b'\x89PNG'):
        image = open_image(raw)
        for key in ('ccv3', 'chara'):
            try:
                record = image.info.get(key, '')
                if record:
                    data = fields(strict_json(base64.b64decode(record).decode('utf-8-sig')))
                    break
            except (ValueError, TypeError, UnicodeError):
                continue
        else:
            raise ValueError('No valid ccv3 or chara record. Choose the original PNG or a card JSON.')
        portrait = pack(png(pixels(pack(raw))))
    elif is_zipfile(BytesIO(raw)):
        # Read only two bounded members in memory; do not extract archives to disk.
        with ZipFile(BytesIO(raw)) as z:

            def member(name):
                info = z.getinfo(name)
                if info.file_size > 12_000_000:
                    raise ValueError('Card asset is too large.')
                return z.read(info)

            obj = strict_json(member('card.json').decode('utf-8-sig'))
            data = fields(obj)
            for asset in obj.get('data', {}).get('assets', []):
                uri = asset.get('uri', '')
                if asset.get('type') == 'icon' and uri.startswith(('embeded://', 'embedded://')):
                    portrait = pack(png(pixels(pack(member(uri.split('://', 1)[1])))))
                    break
    else:
        data = fields(strict_json(raw.decode('utf-8-sig')))
    return {'stFields': data, 'image': portrait}


def write(portrait, data):
    records = {}
    for key, version in [('chara', 2), ('ccv3', 3)]:
        raw = json.dumps(definition(data, version), ensure_ascii=False).encode()
        if len(raw) > 720_000:
            raise ValueError('Card definitions are too large for a portable PNG.')
        records[key] = base64.b64encode(raw).decode()
    return pack(png(pixels(portrait), records))


def run(node, inputs):
    if node['kind'] == 'read_st_card':
        source = read(unpack(inputs['image'])) if 'image' in inputs else node
        return {**dict.fromkeys(CARD, ''), **source['stFields'], 'image': source['image']}
    merged = {key: inputs.get(key, node['stFields'].get(key, '')) for key in CARD}
    return {'image': write(inputs.get('image', node['image']), merged)}


def character(node, inputs):
    """Single pass substitution only; never treat a card's braces as executable templates."""
    name = inputs.get('name', '').strip() or 'the character'
    aliases = {'char': name, 'user': node['userName'].strip() or 'You', 'original': ''}

    def macros(s):
        return re.sub(r'\{\{(char|user|original)\}\}', lambda m: aliases[m[1].lower()], s, flags=re.I)

    def fill(match):
        key = match[1]
        if key == 'name':
            return name
        return inputs.get(key, '') if key in CARD else match[0]

    rows = []
    for line in node['pattern'].splitlines():
        if any(
            '{' + k + '}' in line and not inputs.get(k) for k in ('personality', 'scenario')
        ) and line.startswith(('Personality:', 'Scene:')):
            continue
        if line == 'Dialogue examples:' and not inputs.get('mes_example'):
            continue
        rows.append(re.sub(r'(?<!\{)\{(\w+)\}(?!\})', fill, line))
    system = macros(re.sub(r'\n{3,}', '\n\n', '\n'.join(rows))).strip()
    openings = [
        inputs.get('first_mes', ''),
        *values('alternate_greetings', inputs.get('alternate_greetings', '')),
    ]
    idx = node['greetingIndex']
    greeting = macros(openings[idx] if idx < len(openings) else openings[0])
    post = macros(inputs.get('post_history_instructions', '')) if node['usePost'] else ''
    return dict(system=system, greeting=greeting, post=post)
