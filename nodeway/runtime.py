"""Snapshot evaluation. A preview has no transport and cannot write files."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from threading import Event
from typing import Callable

from . import banks, cards, media
from .catalog import MODELS, ports
from .conversation import recent
from .graph import TEXT_LIMIT, incoming, plan
from .operations import transform
from .providers import Cancelled, Connection, Service, build_completion, build_image
from .store import Workspace, atomic, dated


@dataclass
class Result:
    outputs: dict = field(default_factory=dict)
    reply: str = ''
    saved: list[Path] = field(default_factory=list)
    proposals: list[banks.Revision] = field(default_factory=list)
    requests: list[dict] = field(default_factory=list)
    trace: list[str] = field(default_factory=list)


@dataclass
class Snapshot:
    graph: dict
    turns: list[dict]
    config: Connection
    chat: bool = False
    thread_id: str = ''
    retry_id: str = ''


@dataclass
class Hooks:
    stop: Event = field(default_factory=Event)
    progress: Callable = lambda *_: None
    fragment: Callable = lambda *_: None
    picture: Callable = lambda *_: None


class Engine:
    def __init__(self, workspace: Workspace, snapshot: Snapshot, hooks=None, service_factory=Service):
        self.ws = workspace
        self.snap = snapshot
        self.hooks = hooks or Hooks()
        self.result = Result()
        self.factory = service_factory
        self.staged = []
        self.sources = {}
        self.indexes = {}
        self.step = 0
        self.size = 0

    def check(self):
        if self.hooks.stop.is_set():
            raise Cancelled('Stopped')

    def files(self, name):
        if name not in self.sources:
            self.sources[name] = banks.load(self.ws.wild, name)
        return self.sources[name]

    def evaluate(self, n, v, preview):
        k = n['kind']
        turns = self.snap.turns
        if k in ('text', 'read_text'):
            text = n['text']
            if n['dynamicPrompts']:
                key = n['bank']
                if key not in self.indexes:
                    self.indexes[key] = banks.Index(self.files(key))
                sampler = banks.Sampler(self.indexes[key], n['seed'])
                text = sampler.expand(text)
                self.result.trace.extend(sampler.trace)
            return {'text': text}
        if k == 'history':
            history = recent(turns, n['turns'])
            if v.get('greeting') and (
                not turns or (turns[0]['role'] != 'assistant' and len(history) == len(turns))
            ):
                history.insert(0, dict(role='assistant', content=v['greeting']))
            post = v.get('post', n['postMessage'])
            return {
                'history': {
                    'messages': history,
                    'post': dict(role=n['postRole'], content=post) if post else None,
                }
            }
        if k == 'chat_input':
            return {'text': next((t['content'] for t in reversed(turns) if t['role'] == 'user'), '')}
        if k == 'character':
            return cards.character(n, v)
        if k in ('read_st_card', 'write_st_card'):
            return cards.run(n, v)
        if k in ('llm', 'text_completion'):
            path, body = build_completion(n, v, self.snap.config, preview)
            if preview:
                self.result.requests.append({'node': n['label'], 'path': path, 'body': body})
                return {key: f'[{n["label"]} · {key} unavailable before running]' for key in ports(n, True)}
            with self.factory(self.snap.config, self.hooks.stop) as service:
                return service.complete(path, body, lambda text: self.hooks.fragment(n['id'], text))
        if k == 'image':
            data = n['image']
            if not data and n['required']:
                raise ValueError('This image is required.')
            if data and n['resize']:
                data = media.shrink(data, n['resizeMode'], n['resizePixels'], n['resizeMP'])
            return {'image': data, 'caption': n['caption']}
        if k in ('display_image', 'save_image'):
            if not v.get('image'):
                raise ValueError('Connect an image to preview.')
            return {'image': v['image']}
        if k == 'strip_metadata':
            return {'image': media.pack(media.png(media.pixels(v.get('image'))))}
        if k == 'read_metadata':
            return media.metadata(v.get('image'))
        if k == 'postprocessing':
            return {'image': media.grade(v.get('image'), n)}
        if k == 'size':
            return {'width': n['width'], 'height': n['height']}
        if k == 'lora':
            if not n['enabled']:
                return {'lora': None}
            if not n['name'].strip() or (n['isVersion'] and not n['name'].isdigit()):
                raise ValueError('Enter an adapter name or a numeric version ID.')
            return {
                'lora': dict(
                    name=n['name'].strip(),
                    model=n['model'],
                    clip=n['clip'],
                    is_version=n['isVersion'],
                    trigger=n['trigger'],
                )
            }
        if k in MODELS:
            body = build_image(n, v, self.snap.config)
            if preview:
                self.result.requests.append({'node': n['label'], 'path': 'AI Horde', 'body': body})
                return {'image': '[Generated picture]', 'seed': ''}
            with self.factory(self.snap.config, self.hooks.stop) as service:
                return service.generate(
                    n, body, lambda info: self.hooks.progress(self.step, self.size, info, n['id'])
                )
        if k == 'wildcards_read':
            files = self.files(n['bank'])
            return {'text': banks.serialize(n['bank'], files), 'files': len(files)}
        if k == 'wildcards_write':
            if preview:
                return {'report': '[Pending review]', 'files': 0, 'deleted': 0}
            name = n['bank']
            if any(p.bank == name for p in self.result.proposals):
                raise ValueError('Use one writer per bank per run.')
            update = banks.proposal(name, self.files(name), v.get('text', ''), n['allowDelete'])
            self.result.proposals.append(update)
            return {
                'report': update.summary() + ' • awaiting review',
                'files': len(update.changed),
                'deleted': len(update.deleted),
            }
        return transform(n, v)

    def run(self, preview=False):
        doc = self.snap.graph
        nodes = plan(doc, self.snap.chat)
        self.size = len(nodes)
        if not nodes:
            raise ValueError('Add at least one node to run.')
        produced = 0
        unresolved = set()
        for self.step, n in enumerate(nodes):
            self.check()
            k = n['kind']
            self.hooks.progress(self.step, self.size, n['label'], n['id'])
            values = {}
            inputs = ports(n)
            for slot, (source, port) in incoming(doc, n['id']).items():
                value = self.result.outputs[source][port]
                values[slot] = str(value) if inputs[slot] == 'text' else value
            try:
                kinds = ports(n, True)
                dependent = any(source in unresolved for source, _ in incoming(doc, n['id']).values())
                remote = k in (*MODELS, 'llm', 'text_completion')
                if preview and (dependent or remote):
                    unresolved.add(n['id'])
                if preview and dependent and not remote:
                    # A later parser cannot check a reply that does not exist yet.
                    marker = f'[{n["label"]} · needs a provider result]'
                    out = {
                        key: (
                            {'messages': [{'role': 'user', 'content': marker}]}
                            if typ == 'history'
                            else 1024
                            if typ == 'number'
                            else None
                            if typ == 'lora'
                            else marker
                        )
                        for key, typ in kinds.items()
                    }
                    if k in ('return', 'display'):
                        out['text'] = marker
                else:
                    out = self.evaluate(n, values, preview)
                for key, val in out.items():
                    if isinstance(val, str):
                        if key != 'image' and kinds.get(key, 'text') == 'text' and len(val) > TEXT_LIMIT:
                            raise ValueError('Text output exceeds two million characters.')
                        produced += len(val)
                if produced > 150_000_000:
                    raise ValueError(
                        'Run exceeded its memory budget. Split the graph into smaller workflows.'
                    )
                self.result.outputs[n['id']] = out
                if k == 'return':
                    if not out['text'].strip():
                        raise ValueError('No reply text. Connect a nonempty result.')
                    self.result.reply = out['text']
                if not preview:
                    if k in ('write_st_card', 'save_image'):
                        path = (
                            self.ws.home
                            / 'images'
                            / dated('ST-card' if k == 'write_st_card' else 'Image', 'png')
                        )
                        self.staged.append((path, media.png_file(out['image'])))
                    if k == 'save_text':
                        self.staged.append(
                            (self.ws.home / 'exports' / dated('Text', 'txt'), out['text'].encode())
                        )
                    if k in (*MODELS, 'write_st_card', 'display_image', 'postprocessing', 'save_image'):
                        self.hooks.picture(n['label'], out['image'])
            except (Cancelled, KeyboardInterrupt):
                raise
            except (ValueError, KeyError, IndexError, TypeError, TimeoutError, OSError) as exc:
                raise ValueError(f'{n["label"]}: {exc}') from exc
        self.check()
        if not preview:
            try:
                for path, data in self.staged:
                    atomic(path, data)
                    self.result.saved.append(path)
            except OSError:
                for path in self.result.saved:
                    path.unlink(missing_ok=True)
                raise
        self.hooks.progress(self.size, self.size, 'Complete', '')
        return self.result
