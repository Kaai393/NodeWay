"""Wildcard files, bank update protocol, reference index and bounded sampler."""

from __future__ import annotations

import math
import os
import re
from collections import Counter, defaultdict, deque
from dataclasses import dataclass
from difflib import unified_diff
from fnmatch import fnmatchcase
from pathlib import Path
from random import Random
from threading import RLock

from .store import MIB, atomic, dated, dump, read_bytes, relative, safe

REFERENCE = re.compile(r'__([^\r\n]{1,480}?)__')
HEADER = '# NodeWay wildcards bank: '
LOCK = RLock()


def entries(body):
    return [s.strip() for s in body.splitlines() if s.strip() and not s.lstrip().startswith('#')]


def key_name(key):
    key = relative(key)
    if (
        '__' in key
        or key.endswith('.txt')
        or key.startswith('#')
        or len(key) > 400
        or len(key.split('/')[-1]) > 110
    ):
        raise ValueError('Use a list name without __, # prefix or .txt extension.')
    return key


def check(files):
    if len(files) > 3000 or sum(len(v.encode()) for v in files.values()) > 16 * MIB:
        raise ValueError('One bank supports 3,000 lists and 16 MiB of UTF-8 text.')
    names = {}
    for name, body in files.items():
        if len(body.encode()) > 2 * MIB or '\x00' in body:
            raise ValueError(f'{name} exceeds 2 MiB or contains binary text.')
        parts = (key_name(name) + '.txt').split('/')
        for i in range(len(parts)):
            path = '/'.join(parts[: i + 1])
            token = (path, i == len(parts) - 1)
            if names.setdefault(path.casefold(), token) != token:
                raise ValueError(f'Paths collide on some computers: {path}')


def banks(root):
    options = ['']
    for parent, dirs, _ in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if not d.startswith('.') and not (Path(parent) / d).is_symlink())
        options.extend((Path(parent) / d).relative_to(root).as_posix() for d in dirs)
    return options


def load(root: Path, bank=''):
    base = safe(root, bank) if bank else root
    files = {}
    size = 0
    if base.exists() and not base.is_dir():
        raise ValueError('The bank name must point to a folder.')
    with LOCK:
        for folder, dirs, names in os.walk(base, followlinks=False):
            dirs[:] = sorted(d for d in dirs if not d.startswith('.'))
            for name in [*dirs, *names]:
                path = Path(folder) / name
                if path.is_symlink() or (hasattr(path, 'is_junction') and path.is_junction()):
                    raise ValueError('Please remove the link from this bank: ' + path.name)
            for name in sorted(names):
                if name.startswith('.') or not name.endswith('.txt'):
                    continue
                path = Path(folder) / name
                data = read_bytes(path, 2 * MIB)
                size += len(data)
                if size > 16 * MIB or len(files) >= 3000:
                    raise ValueError('Bank too large. Select a subfolder.')
                key = path.relative_to(base).with_suffix('').as_posix()
                files[key] = data.decode('utf-8-sig').replace('\r\n', '\n').rstrip('\n')
    check(files)
    return files


@dataclass
class Revision:
    bank: str
    before: dict[str, str]
    after: dict[str, str]

    @property
    def changed(self):
        return sorted(k for k, v in self.after.items() if self.before.get(k) != v)

    @property
    def deleted(self):
        return sorted(self.before.keys() - self.after.keys())

    def summary(self):
        return f'{self.bank or "wildcards"}  •  {len(self.changed)} changed  /  {len(self.deleted)} deleted'

    def diff(self):
        lines = []
        for key in self.changed + self.deleted:
            left = self.before.get(key, '').splitlines()
            right = self.after.get(key, '').splitlines()
            lines.append(
                ('DELETE ' if key not in self.after else 'NEW ' if key not in self.before else 'EDIT ')
                + key
            )
            lines.extend(unified_diff(left, right, n=2, lineterm=''))
            if len(lines) > 20000:
                lines.append('[Preview limited to 20,000 lines]')
                break
        return '\n'.join(lines)

    def commit(self, workspace):
        check(self.after)
        previous = {key.casefold(): key for key in self.before}
        if any(previous.get(key.casefold(), key) != key for key in self.after):
            raise ValueError('Case-only moves need a separate intermediate name and save.')
        root = workspace.wild
        base = safe(root, self.bank) if self.bank else root
        with LOCK:
            if load(root, self.bank) != self.before:
                raise ValueError(
                    'This bank has changed on disk. Export your draft and reload before saving.'
                )
            if not self.changed and not self.deleted:
                return
            for name in self.changed + self.deleted:
                safe(base, name + '.txt')
            backup = workspace.home / 'backups' / dated('bank', 'json')
            dump(backup, {'bank': self.bank, 'files': self.before})
            touched = []
            try:
                for k in self.changed:
                    path = safe(base, k + '.txt')
                    atomic(path, (self.after[k] + '\n').encode())
                    touched.append(k)
                for k in self.deleted:
                    safe(base, k + '.txt').unlink()
                    touched.append(k)
            except Exception:
                for k in reversed(touched):
                    path = safe(base, k + '.txt')
                    if k in self.before:
                        atomic(path, (self.before[k] + '\n').encode())
                    else:
                        path.unlink(missing_ok=True)
                raise
            for k in self.deleted:
                parent = (base / k).parent
                while parent != base:
                    try:
                        parent.rmdir()
                    except OSError:
                        break
                    parent = parent.parent


def serialize(bank, files):
    lines = [HEADER + (bank or 'wildcards'), '# Each list contains one entry per line.']
    for path, body in sorted(files.items()):
        lines.append('## FILE: ' + path)
        lines.extend(('\\' if s.startswith(('#', '\\')) else '') + s for s in body.splitlines())
        lines.append('## END FILE')
    return '\n'.join(lines)


def proposal(bank, files, text, allow_delete=False):
    """Omitted files do not mean delete. Review is a separate, explicit UI step."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != HEADER + (bank or 'wildcards'):
        raise ValueError('Missing or mismatched bank header.')
    pending = None
    rows = []
    writes = {}
    removals = set()
    folders = set()
    for i, s in enumerate(lines[1:], 2):
        if pending is not None:
            if s == '## END FILE':
                writes[pending] = '\n'.join(rows).rstrip('\n')
                pending = None
            elif s.startswith('#'):
                raise ValueError(f'Escape a leading # inside a list at line {i}.')
            else:
                rows.append(s[1:] if s.startswith(('\\#', '\\\\')) else s)
            continue
        if not s.strip() or s.startswith('# '):
            continue
        match = re.fullmatch(r'## (FILE|DELETE FILE|DELETE FOLDER): (.+)', s)
        if not match:
            raise ValueError(f'Unexpected bank directive at line {i}.')
        command, key = match.groups()
        key_name(key)
        if key in writes or key in removals or key in folders:
            raise ValueError(f'Conflicting actions for {key}.')
        if command == 'FILE':
            pending = key
            rows = []
        elif not allow_delete:
            raise ValueError('Deletion is disabled on this node.')
        elif command == 'DELETE FILE':
            if key not in files:
                raise ValueError(f'No file named {key}.')
            removals.add(key)
        else:
            found = {k for k in files if k.startswith(key + '/')}
            if not found:
                raise ValueError(f'No folder named {key}.')
            removals.update(found)
            folders.add(key)
    if pending is not None or not (writes or removals):
        raise ValueError('Incomplete or empty bank proposal.')
    if writes.keys() & removals or any(k.startswith(f + '/') for k in writes for f in folders):
        raise ValueError('Cannot change and delete the same path.')
    updated = {k: v for k, v in files.items() if k not in removals}
    updated.update(writes)
    check(updated)
    return Revision(bank, files, updated)


class Index:
    """Resolve relative paths, aliases and glob references once per editing snapshot."""

    def __init__(self, files):
        self.files = files
        self.names = defaultdict(list)
        self.edges = {k: Counter() for k in files}
        self.back = {k: set() for k in files}
        self.issues = defaultdict(list)
        self.cache = {}
        for key in files:
            self.names[key.split('/')[-1]].append(key)
        total = 0
        for key, body in files.items():
            for i, line in enumerate(body.splitlines(), 1):
                if line.lstrip().startswith('#'):
                    continue
                for ref in REFERENCE.findall(line):
                    targets = self.resolve(ref, key)
                    if not targets:
                        self.issues[key].append(f'Line {i} • missing or ambiguous: {ref}')
                    total += 1 + len(targets)
                    if total > 150000:
                        raise ValueError('Too many links. Open a smaller bank.')
                    for target in targets:
                        self.edges[key][target] += 1
                        self.back[target].add(key)
            if not entries(body):
                self.issues[key].append('No usable entries')
        self.layers = self._layers()

    def resolve(self, ref, source=''):
        folder = source.rpartition('/')[0]
        cache_key = (folder, ref)
        if cache_key not in self.cache:
            values = []
            while True:
                path = f'{folder}/{ref}' if folder else ref
                if '*' in path:
                    values = sorted(k for k in self.files if fnmatchcase(k, path))
                elif path in self.files:
                    values = [path]
                if values or not folder:
                    break
                folder = folder.rpartition('/')[0]
            if not values and len(self.names.get(ref, ())) == 1:
                values = self.names[ref]
            self.cache[cache_key] = values
        return self.cache[cache_key]

    def _layers(self):
        # Iterative depth-first traversal marks actual cycle members, not downstream leaves.
        visited = set()
        active = {}
        cycles = set()
        for name in self.files:
            if name in visited:
                continue
            stack = [(name, iter(self.edges[name]))]
            active[name] = 0
            while stack:
                node, children = stack[-1]
                target = next(children, None)
                if target is None:
                    visited.add(node)
                    active.pop(node)
                    stack.pop()
                elif target in active:
                    cycles.update(n for n, _ in stack[active[target] :])
                elif target not in visited:
                    active[target] = len(stack)
                    stack.append((target, iter(self.edges[target])))
        for k in cycles:
            self.issues[k].append('Circular reference')
        degree = {k: len(v - cycles) for k, v in self.back.items()}
        queue = deque(k for k, d in degree.items() if not d or k in cycles)
        layers = dict.fromkeys(self.files, 0)
        while queue:
            k = queue.popleft()
            for target in self.edges[k]:
                if target in cycles:
                    continue
                layers[target] = max(layers[target], layers[k] + 1)
                if k not in cycles:
                    degree[target] -= 1
                    if not degree[target]:
                        queue.append(target)
        return layers

    def rename(self, old, new, folder=False):
        key_name(new)
        moved = {
            k: new + k[len(old) :] for k in self.files if (k.startswith(old + '/') if folder else k == old)
        }
        if not moved or any(k in self.files and k not in moved for k in moved.values()):
            raise ValueError('Choose an unused destination.')

        def rewrite(match, source):
            ref = match[1]
            if folder and ref.startswith(old + '/'):
                return '__' + new + ref[len(old) :] + '__'
            targets = self.resolve(ref, source)
            if len(targets) == 1 and targets[0] in moved and '*' not in ref:
                target = moved[targets[0]]
                for j in range(len(source.split('/')) - 1, 0, -1):
                    base = '/'.join(source.split('/')[:j]) + '/'
                    if base + ref == targets[0] and target.startswith(base):
                        target = target[len(base) :]
                        break
                return '__' + target + '__'
            return match[0]

        result = {moved.get(k, k): REFERENCE.sub(lambda m: rewrite(m, k), v) for k, v in self.files.items()}
        check(result)
        return result


class Sampler:
    """A seed owns a local RNG. Recursive draws never access filesystem paths."""

    def __init__(self, index: Index, seed=''):
        self.index = index
        self.rng = Random(seed if seed != '' else None)
        self.trace = []
        self.count = 0
        self.variables = {}

    def choose(self, options, count=1):
        weighted = []
        for option in options:
            m = re.match(r'^(\d+(?:\.\d+)?)::(.*)$', option, re.S)
            weight = float(m[1]) if m else 1
            if not math.isfinite(weight) or weight < 0:
                raise ValueError('Invalid weight.')
            if weight:
                weighted.append((weight, m[2] if m else option))
        if not 1 <= count <= min(100, len(weighted)):
            raise ValueError('Not enough nonzero choices for this draw.')
        result = []
        for _ in range(count):
            idx = self.rng.choices(range(len(weighted)), weights=[p[0] for p in weighted])[0]
            result.append(weighted.pop(idx)[1])
        return result

    def expand(self, text, chain=(), depth=0):
        if depth > 36 or self.count > 5000 or len(text) > 2_000_000:
            raise ValueError('Expansion limit reached. Shorten the list or check for a loop.')
        self.count += 1
        out = []
        i = total = 0
        while i < len(text):
            ref = REFERENCE.match(text, i) if text.startswith('__', i) else None
            if ref:
                options = self.index.resolve(ref[1], chain[-1] if chain else '')
                if not options:
                    raise ValueError('Missing or ambiguous list: ' + ref[1])
                key = self.rng.choice(options)
                if key in chain:
                    raise ValueError('Circular reference: ' + ' → '.join((*chain, key)))
                values = entries(self.index.files[key])
                if not values:
                    raise ValueError(f'{key} has no entries.')
                choice = self.choose(values)[0]
                self.trace.append(f'{key}  →  {choice[:100]}')
                part = self.expand(choice, (*chain, key), depth + 1)
                i = ref.end()
            elif text[i] == '\\' and i + 1 < len(text) and text[i + 1] in '_{}|\\':
                part = text[i + 1]
                i += 2
            elif text[i] == '{' or text.startswith('${', i):
                variable = text[i] == '$'
                i += 2 if variable else 1
                start = i
                level = 0
                choices = []
                while i < len(text):
                    if text[i] == '\\':
                        i += 2
                        continue
                    if text[i] == '{':
                        level += 1
                    elif text[i] == '}':
                        if level == 0:
                            break
                        level -= 1
                    elif text[i] == '|' and level == 0:
                        choices.append(text[start:i])
                        start = i + 1
                    i += 1
                if i >= len(text):
                    raise ValueError('Unclosed choice. Add a closing brace or escape it.')
                choices.append(text[start:i])
                i += 1
                if variable:
                    name, eq, value = '|'.join(choices).partition('=')
                    if eq:
                        self.variables[name] = self.expand(value, chain, depth + 1)
                        part = ''
                    elif name in self.variables:
                        part = self.variables[name]
                    else:
                        raise ValueError('Unknown variable ' + name)
                elif len(choices) == 1:
                    part = '{' + self.expand(choices[0], chain, depth + 1) + '}'
                else:
                    count = 1
                    m = re.match(r'^(\d+)\$\$(.*)', choices[0], re.S)
                    if m:
                        count = int(m[1])
                        choices[0] = m[2]
                    part = ', '.join(self.expand(s, chain, depth + 1) for s in self.choose(choices, count))
            else:
                match = re.compile(r'[^_{}$\\]+').match(text, i)
                part = match[0] if match else text[i]
                i += len(part)
            total += len(part)
            if total > 2_000_000:
                raise ValueError('Expanded prompt too long.')
            out.append(part)
        return ''.join(out)
