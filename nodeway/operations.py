"""Deterministic, offline text operations. Bound expanding transforms before allocating."""

from __future__ import annotations

import difflib
import hashlib
import html
import json
import math
import random
import re
import textwrap
from collections import Counter
from itertools import zip_longest
from urllib.parse import quote, unquote

import regex
from markdown_it import MarkdownIt

from .graph import TEXT_LIMIT

WORD = re.compile(r"[^\W_]+(?:['’\-][^\W_]+)*")


def budget(size):
    if size > TEXT_LIMIT:
        raise ValueError('Result exceeds two million characters. Reduce the input or number of copies.')


def joined(sequence, sep='\n'):
    values = []
    length = 0
    for value in sequence:
        length += len(value) + (len(sep) if values else 0)
        budget(length)
        values.append(value)
    return sep.join(values)


def strict_json(s):
    def invalid(value):
        raise ValueError(f'{value} is not a valid JSON number.')

    def number(value):
        parsed = float(value)
        return parsed if math.isfinite(parsed) else invalid(value)

    return json.loads(s, parse_constant=invalid, parse_float=number)


def plain(value):
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, separators=(',', ':'))


def lookup(value, path, empty=False):
    values = [value]
    parts = re.findall(r'[^.\[\]]+|\[[^\]]*\]', path.removeprefix('$.'))
    if path in ('', '$'):
        return values
    if not parts:
        raise ValueError('Enter a key path, for example scenes[0].title.')
    for part in parts:
        step = []
        for obj in values:
            try:
                if part in ('[]', '[*]'):
                    if not isinstance(obj, list):
                        raise TypeError
                    step.extend(obj)
                elif part.startswith('[') or isinstance(obj, list):
                    step.append(obj[int(part.strip('[]'))])
                else:
                    step.append(obj[part])
            except (IndexError, KeyError, ValueError, TypeError):
                if not empty:
                    raise ValueError(f'No such JSON key or index: {part}') from None
        values = step
    return values


def markdown(text, urls, bullets):
    blocks = MarkdownIt('commonmark', {'html': False}).enable('table').enable('strikethrough').parse(text)
    rows = []
    marks = 0
    prefix = ''
    href = ''
    for token in blocks:
        if token.type == 'list_item_open':
            marks += 1
            prefix = '• ' if bullets else ''
        elif token.type in ('heading_open', 'blockquote_open', 'tr_open'):
            marks += 1
            if token.type == 'tr_open':
                prefix = ''
        elif token.type in ('fence', 'code_block', 'html_block'):
            rows.append(token.content.rstrip('\n'))
            marks += 1
        elif token.type == 'inline':
            row = prefix
            prefix = ''
            for t in token.children or []:
                if t.type in ('text', 'code_inline', 'html_inline', 'image'):
                    row += t.content
                    marks += int(t.type != 'text')
                elif t.type in ('softbreak', 'hardbreak'):
                    row += '\n'
                elif t.type == 'link_close' and urls:
                    row += f' ({href})'
                elif t.nesting == 1:
                    if t.type == 'link_open':
                        href = t.attrGet('href') or ''
                    marks += 1
            if token.level >= 3 and rows and rows[-1].endswith('\t'):
                rows[-1] += row
            else:
                rows.append(row)
        elif token.type in ('th_close', 'td_close') and rows:
            rows[-1] += '\t'
        elif token.type == 'tr_close' and rows:
            rows[-1] = rows[-1].rstrip('\t')
    return {'text': joined(rows), 'marks': marks}


def parse_tags(text, tags, strict):
    output = {}
    for tag in tags:
        name = regex.escape(tag)
        matcher = regex.compile(rf'<{name}(?:\s[^>]*)?>(.*?)</{name}\s*>', regex.S)
        matches = matcher.finditer(text, timeout=0.5)
        first = next(matches, None)
        val = first[1].strip() if first else ''
        if strict and (not val or next(matches, None) or val in output.values() or '###' in val):
            raise ValueError(f'Expected one distinct, non-empty positive prompt inside <{tag}>.')
        output[tag] = val
    return output


def match_tool(n, text):
    mode = n['kind']
    if not n['pattern']:
        raise ValueError('Enter a search pattern.')
    pattern = n['pattern'] if n['regex'] else regex.escape(n['pattern'])
    if n['whole']:
        pattern = r'(?<!\w)(?:' + pattern + r')(?!\w)'
    try:
        rx = regex.compile(
            pattern,
            (regex.MULTILINE if n['multiline'] else 0) | (regex.IGNORECASE if n['ignoreCase'] else 0),
        )
        if mode == 'filter':
            rows = []
            for s in text.splitlines():
                if bool(rx.search(s, timeout=0.08)) != n['remove']:
                    rows.append(s)
            return dict(text=joined(rows), kept=len(rows))
        if mode == 'replace':
            count = last = size = 0
            chunks = []
            for match in rx.finditer(text, timeout=1.5):
                replacement = match.expand(n['replacement']) if n['regex'] else n['replacement']
                size += match.start() - last + len(replacement)
                budget(size)
                chunks.extend((text[last : match.start()], replacement))
                last = match.end()
                count += 1
                if count == n['limit']:
                    break
            return dict(text=joined((*chunks, text[last:]), ''), replaced=count)
        if n['groupIndex'] > rx.groups:
            raise ValueError(f'The pattern has only {rx.groups} capture groups.')
        found = []
        seen = set()
        size = 0
        for match in rx.finditer(text, timeout=1.5):
            part = match[n['groupIndex']] or ''
            if n['unique'] and part in seen:
                continue
            size += len(part) + len(n['separator'])
            budget(size)
            found.append(part)
            if n['unique']:
                seen.add(part)
        return dict(text=joined(found, n['separator']), found=len(found))
    except TimeoutError:
        raise ValueError('This expression took too long. Use a simpler pattern.') from None
    except regex.error as error:
        raise ValueError(f'Check the pattern: {error}') from None


def transform(n, v):
    k = n['kind']
    s = v.get('text', '')
    sep = n.get('separator', '\n')
    if k in ('display', 'save_text', 'return'):
        return {'text': s}
    if k == 'combine':
        return {
            'text': joined(
                (
                    row['prefix'] + v.get(row['id'], '') + row['postfix']
                    for row in n['entries']
                    if not n['skipEmpty'] or v.get(row['id'], '').strip()
                ),
                sep,
            )
        }
    if k == 'template':
        parts = re.split(r'\{([a-d])\}', n['pattern'])
        return {'text': joined((v.get(p, '') if i % 2 else p for i, p in enumerate(parts)), '')}
    if k == 'xml':
        return parse_tags(s, n['tags'], n['validatePrompts'])
    if k in ('replace', 'extract', 'filter'):
        return match_tool(n, s)
    if k == 'escape':
        if n['mode'] == 'xml':
            out = html.unescape(s) if n['decode'] else html.escape(s, quote=n['quotes'])
        elif n['mode'] == 'json':
            out = json.loads('"' + s + '"') if n['decode'] else json.dumps(s, ensure_ascii=False)[1:-1]
        else:
            if n['decode'] and re.search(r'%(?![\da-fA-F]{2})', s):
                raise ValueError('Invalid percent-encoding.')
            out = unquote(s, errors='strict') if n['decode'] else quote(s, safe='')
        return dict(text=out, count=sum(1 for a, b in zip_longest(out, s) if a != b))
    if k == 'jsonfmt':
        obj = strict_json(s)
        args = dict(indent=n['indent']) if n['indent'] else dict(separators=(',', ':'))
        encoder = json.JSONEncoder(ensure_ascii=False, sort_keys=n['sortKeys'], **args)
        return dict(
            text=joined(encoder.iterencode(obj), ''), items=len(obj) if isinstance(obj, (dict, list)) else 1
        )
    if k == 'jsonget':
        values = lookup(strict_json(s), n['path'], n['missing'] == 'empty')
        if n['jsonArrayLines'] and len(values) == 1 and isinstance(values[0], list):
            values = values[0]
        return dict(text=joined(map(plain, values), sep), found=len(values))
    if k == 'hash':
        checksum = hashlib.new(n['algorithm'], s.encode(), usedforsecurity=False).hexdigest()
        return dict(text=checksum.upper() if n['upper'] else checksum, count=len(s))
    if k == 'mdtext':
        return markdown(s, n['urls'], n['bullets'])
    if k == 'stats':
        words = WORD.findall(s)
        values = {
            'words': len(words),
            'distinct': len({w.casefold() for w in words}),
            'characters': len(s),
            'noSpaces': sum(not c.isspace() for c in s),
            'lines': len(s.splitlines()),
            'sentences': sum(bool(p.strip()) for p in re.split(r'[.?!。！？]+', s)),
            'paragraphs': sum(bool(p.strip()) for p in re.split(r'\n\s*\n', s)),
            'reading': math.ceil(len(words) / 220),
        }
        names = [
            'Words',
            'Distinct words',
            'Characters',
            'Without spaces',
            'Lines',
            'Sentences',
            'Paragraphs',
            'Reading time (min)',
        ]
        return dict(
            text=joined(f'{label}: {value:,}' for label, value in zip(names, values.values())), **values
        )
    if k == 'wordfreq':
        scores = Counter(
            w for w in WORD.findall(s.casefold() if n['ignoreCase'] else s) if len(w) >= n['minLength']
        )
        ranked = sorted(scores, key=lambda w: (-scores[w] if n['order'] == 'count' else 0, w.casefold()))
        ranked = ranked[: n['top'] or None]
        return dict(text=joined(f'{w}: {scores[w]}' for w in ranked), count=len(ranked))
    if k == 'truncate':
        end = n['limit']
        if n['unit'] == 'words':
            spans = re.finditer(r'\S+', s)
            end = next((m.end() for i, m in enumerate(spans, 1) if i == end), len(s))
            if not s[end:].strip():
                end = len(s)
        return dict(text=s[:end] + (n['suffix'] if end < len(s) else ''))
    if k == 'case':
        mode = n['mode']
        if mode == 'sentence':
            return dict(
                text=re.sub(r'(^|[.!?。！？]\s+)(\w)', lambda m: m[1] + m[2].upper(), s.lower(), flags=re.M)
            )
        if mode == 'title':
            return dict(text=WORD.sub(lambda m: m[0].capitalize(), s))
        return dict(text=s.upper() if mode == 'upper' else s.lower())
    if k == 'normalize':
        if n['lineEndings']:
            s = s.replace('\r\n', '\n').replace('\r', '\n')
        if n['tabs']:
            s = s.expandtabs(n['tabSize'])
        if n['trim']:
            s = re.sub(r'[ \t]+(?=\r?$)', '', s, flags=re.M)
        if n['collapse']:
            s = re.sub(
                r'(?m)^[ \t]+|[ \t]{2,}',
                lambda m: '' if not m.start() or s[m.start() - 1] == '\n' else ' ',
                s,
            )
        if n['blank'] == 'remove':
            s = joined(row for row in s.splitlines() if row.strip())
        if n['blank'] == 'collapse':
            s = re.sub(r'\n(?:[ \t]*\n){2,}', '\n\n', s)
        if n['strip']:
            s = s.strip()
        if n['endNewline'] and not s.endswith('\n'):
            s += '\n'
        return dict(text=s)
    if k == 'repeat':
        budget((len(s) + len(sep)) * n['times'] - len(sep))
        return dict(text=sep.join([s] * n['times']), count=n['times'])
    if k == 'split':
        if not sep:
            raise ValueError('Choose a nonempty separator.')
        parts = [p.strip() if n['trim'] else p for p in s.split(sep) if not n['skipEmpty'] or p.strip()]
        return dict(text=joined(parts), parts=len(parts))

    def rows(value):
        return [r for r in value.splitlines() if not n.get('skipEmpty') or r.strip()]

    if k in ('interleave', 'diff'):
        a, b = rows(v.get('a', '')), rows(v.get('b', ''))
        if k == 'interleave':
            return dict(
                text=joined(x for pair in zip_longest(a, b) for x in pair if x is not None),
                count=len(a) + len(b),
            )
        if max(len(a), len(b)) > 40000:
            raise ValueError('Compare up to 40,000 lines per draft.')
        changes = list(difflib.unified_diff(a, b, 'A', 'B', lineterm='', n=n['context']))
        return dict(text=joined(changes), changed=sum(x.startswith(('+', '-')) for x in changes[2:]))
    lines = rows(s)

    def fold(row):
        row = row.strip() if n.get('trim') else row
        return row.casefold() if n.get('ignoreCase') else row

    if k in ('sort', 'dedupe'):
        if k == 'dedupe' or n['unique']:
            seen = set()
            unique = []
            for row in lines:
                key = fold(row)
                if key not in seen:
                    unique.append(row)
                    seen.add(key)
            removed = len(lines) - len(unique)
            lines = unique
        if k == 'dedupe':
            return dict(text=joined(lines), kept=len(lines), count=removed)

        def sort_key(row):
            if n['order'] in ('short', 'long'):
                return len(row)
            if not n['natural']:
                return fold(row)
            return [int(x) if i % 2 else x for i, x in enumerate(re.split(r'(\d+)', fold(row)))]

        lines.sort(key=sort_key, reverse=n['order'] in ('za', 'long'))
    elif k == 'listfilter':
        allowed = {fold(r) for r in rows(v.get('list', ''))}
        lines = [r for r in lines if (fold(r) in allowed) == (n['mode'] == 'shared')]
        return dict(text=joined(lines), kept=len(lines))
    elif k == 'slice':
        step = n['count']
        lines = lines[
            {
                'first': slice(step),
                'last': slice(-step, None),
                'skip': slice(step, None),
                'every': slice(None, None, step),
            }[n['mode']]
        ]
        return dict(text=joined(lines), kept=len(lines))
    elif k == 'shuffle':
        if n['unique']:
            lines = list(dict.fromkeys(lines))
        random.Random(n['seed'] or None).shuffle(lines)
        lines = lines[: n['pick'] or None]
    elif k == 'reverse':
        return dict(text=joined(reversed(lines)), count=len(lines))
    elif k == 'join':
        return dict(text=joined((r.strip() if n['trim'] else r for r in lines), sep), count=len(lines))
    elif k == 'wrap':
        width = n['width']
        if n['reflow']:
            lines = [' '.join(p.splitlines()) for p in re.split(r'\n\s*\n', s)]
        lines = (
            textwrap.fill(row, width, break_long_words=n['breakWords'], break_on_hyphens=False)
            if len(row) > width and row.strip()
            else row
            for row in lines
        )
    elif k == 'indent':
        lines = (
            re.sub('^ {1,' + str(n['spaces']) + '}', '', r) if n['remove'] else ' ' * n['spaces'] + r
            for r in lines
        )
    elif k == 'number':
        width = len(str(n['start'] + len(lines) - 1)) if n['align'] else 0
        lines = (str(i).rjust(width) + sep + row for i, row in enumerate(lines, n['start']))
    elif k == 'pad':
        if len(n['fill']) != 1:
            raise ValueError('Choose exactly one fill character.')
        func = {'end': str.ljust, 'start': str.rjust, 'center': str.center}[n['align']]
        count = sum(len(r) < n['width'] for r in lines)
        return dict(text=joined(func(r, n['width'], n['fill']) for r in lines), count=count)
    else:
        raise ValueError('No local operation for ' + k)
    return {'text': joined(lines)}
