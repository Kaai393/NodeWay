"""HTTPS adapters. No graph node can set a host or read credentials."""

from __future__ import annotations

import json
import math
import re
import time
from dataclasses import dataclass, field
from threading import Event
from urllib.parse import urlsplit

import httpx

from . import VERSION
from .catalog import MODELS
from .media import pack, pixels, png, shrink

HORDE = 'https://aihorde.net/api/v2'
AGENT = {'Client-Agent': f'NodeWay:{VERSION}:github.com/LeiLeiMio393/NodeWay'}
PUBLIC = '0000000000'  # AI Horde's documented anonymous queue identifier
IMAGE_PORTS = ['image', *(f'image{i}' for i in range(2, 6))]


class Cancelled(Exception):
    pass


@dataclass(frozen=True)
class Connection:
    url: str
    model: str
    api: str = field(default='', repr=False)
    horde: str = field(default='', repr=False)

    @classmethod
    def current(cls, workspace):
        return cls(
            workspace.settings['url'].strip().rstrip('/'),
            workspace.settings['model'].strip(),
            **workspace.keys,
        )

    def endpoint(self, path):
        parsed = urlsplit(self.url)
        if (
            parsed.scheme != 'https'
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
            or '\\' in self.url
        ):
            raise ValueError(
                'In Settings, enter a clean HTTPS API base, for example https://api.openai.com/v1.'
            )
        return self.url.rstrip('/') + path

    def headers(self):
        return {'Authorization': 'Bearer ' + self.api} if self.api else {}


def unescape(s):
    return re.sub(r'\\([\\nrt])', lambda m: {'n': '\n', 'r': '\r', 't': '\t', '\\': '\\'}[m[1]], s)


def common(n, config):
    model = n['model'].strip() or config.model
    if not model:
        raise ValueError('Set a model ID in Settings or on the request.')
    payload = {'model': model}
    if n['maxTokens']:
        payload[n.get('tokenField', 'max_tokens')] = n['maxTokens']
    for key, field_name, lo, hi in [
        ('temperature', 'temperature', 0, 2),
        ('topP', 'top_p', 0, 1),
        ('frequencyPenalty', 'frequency_penalty', -2, 2),
        ('presencePenalty', 'presence_penalty', -2, 2),
        ('topK', 'top_k', 0, 100000),
        ('minP', 'min_p', 0, 1),
        ('repetitionPenalty', 'repetition_penalty', 0, 100),
        ('seed', 'seed', -(2**63), 2**63 - 1),
    ]:
        value = n.get(key, '')
        if str(value).strip():
            try:
                value = int(value) if key in ('seed', 'topK') else float(value)
            except (ValueError, TypeError):
                raise ValueError(f'{field_name} needs a number.') from None
            if not math.isfinite(value) or not lo <= value <= hi:
                raise ValueError(f'{field_name} must be between {lo} and {hi}.')
            payload[field_name] = value
    stops = [unescape(line) for line in n['stops'].splitlines() if line]
    if len(stops) > 4:
        raise ValueError('Choose at most four stop sequences.')
    if stops:
        payload['stop'] = stops
    return payload


def build_completion(n, values, config, preview=False):
    payload = common(n, config)
    if n['kind'] == 'text_completion':
        payload['prompt'] = values.get('prompt', '')
        suffix = values.get('suffix', n['suffix'])
        if suffix:
            payload['suffix'] = suffix
        if n['bestOf'] > 1:
            payload['best_of'] = n['bestOf']
        if n['logprobs'] >= 0:
            payload['logprobs'] = n['logprobs']
        if n['echo']:
            payload['echo'] = True
        return '/completions', payload
    messages = []
    system = values.get('system', n['system'])
    if system:
        messages.append(dict(role='system', content=system))
    history = values.get('history', {})
    messages.extend(dict(m) for m in history.get('messages', []))
    if values.get('user'):
        messages.append(dict(role='user', content=values['user']))
    attachments = [values.get(key) for key in IMAGE_PORTS[: n['imageCount']] if values.get(key)]
    if n['imageRule'] != 'optional' and len(attachments) < n['imageCount']:
        raise ValueError('Every image input needs a picture. Check the image slots.')
    if attachments:
        images = []
        for j, data in enumerate(attachments):
            # Re-encode even tiny inputs to remove EXIF, card text and hidden PNG data.
            value = (
                f'[Image {j + 1} · metadata removed]'
                if preview
                else 'data:image/png;base64,' + shrink(data, limit=n['visionSize'])
            )
            images.append({'type': 'image_url', 'image_url': {'url': value}})
        if (
            not preview
            and n['imageRule'] == 'distinct'
            and len({p['image_url']['url'] for p in images}) != len(images)
        ):
            raise ValueError('Use different pictures for the comparison.')
        target = next((m for m in reversed(messages) if m['role'] == 'user'), None)
        if target is None:
            target = {'role': 'user', 'content': ''}
            messages.append(target)
        text = [{'type': 'text', 'text': target['content']}] if target['content'] else []
        target['content'] = images + text if n['imagesFirst'] else text + images
    if history.get('post'):
        messages.append(history['post'])
    prefill = values.get('prefill', n['prefill'])
    if prefill:
        messages.append(dict(role='assistant', content=prefill))
    if not messages:
        raise ValueError('Supply a prompt, a conversation or an image.')
    payload['messages'] = messages
    if n['reasoning'] != 'default':
        payload['reasoning_effort'] = n['reasoning']
    if n['jsonMode']:
        payload['response_format'] = {'type': 'json_object'}
    if n['stream']:
        payload['stream'] = True
    return '/chat/completions', payload


def build_image(n, v, config):
    prompt = v.get('text', '').strip()
    negative = v.get('negative', '').strip()
    if not prompt or '###' in prompt + negative:
        raise ValueError('Supply a positive prompt. Use the separate Negative socket instead of ###.')

    def dimension(k):
        return max(64, min(3072, int((int(v.get(k, n[k])) + 32) // 64) * 64))

    params = dict(
        width=dimension('width'),
        height=dimension('height'),
        n=1,
        steps=n['steps'],
        cfg_scale=n['cfg'],
        sampler_name=n['sampler'].strip() or 'er_sde',
        scheduler='simple',
    )
    if n['seed']:
        params['seed'] = n['seed']
    adapters = []
    for i in range(1, 6):
        data = v.get(f'lora{i}')
        if data:
            adapters.append({k: data[k] for k in ('name', 'model', 'clip', 'is_version')})
            if data.get('trigger'):
                prompt += ', ' + data['trigger']
    if adapters:
        params['loras'] = adapters
    public = n['anonymous'] or not config.horde or config.horde == PUBLIC
    return dict(
        prompt=prompt + ('###' + negative if negative else ''),
        params=params,
        models=[MODELS[n['kind']]],
        nsfw=False,
        censor_nsfw=True,
        slow_workers=n['slow'],
        extra_slow_workers=n['extraSlow'],
        trusted_workers=n['trusted'],
        replacement_filter=n['replaceUnsafe'],
        allow_downgrade=n['downgrade'],
        r2=False,
        shared=public,
    )


def status(response):
    if not response.is_success:
        msg = {
            400: 'Check model and supported settings.',
            401: 'Check your API key.',
            402: 'Check your account balance.',
            403: 'Access denied.',
            404: 'Verify the base URL and model ID.',
            429: 'Rate or quota limit reached.',
        }
        raise ValueError(
            f'Provider returned HTTP {response.status_code}. '
            + msg.get(response.status_code, 'No automatic retry was made.')
        )


class Service:
    def __init__(self, config: Connection, stop: Event, transport=None):
        self.config = config
        self.stop = stop
        self.client = httpx.Client(
            timeout=httpx.Timeout(90, connect=12),
            follow_redirects=False,
            trust_env=False,
            transport=transport,
        )

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.client.close()

    def check(self):
        if self.stop.is_set():
            raise Cancelled('Stopped')

    def request(self, method, url, *, binary=False, **kwargs):
        self.check()
        with self.client.stream(method, url, **kwargs) as response:
            status(response)
            data = bytearray()
            for chunk in response.iter_bytes(65536):
                self.check()
                if len(data) + len(chunk) > 22_000_000:
                    raise ValueError('Provider response is too large.')
                data.extend(chunk)
            if binary:
                return bytes(data)
            try:
                return json.loads(data)
            except (ValueError, UnicodeError):
                raise ValueError('The service did not return JSON. Verify the API base.') from None

    def models(self):
        info = self.request('GET', self.config.endpoint('/models'), headers=self.config.headers())
        return sorted(item['id'] for item in info.get('data', []) if isinstance(item.get('id'), str))

    def workers(self, model):
        data = self.request('GET', HORDE + '/status/models?type=image', headers=AGENT)
        return sum(int(item.get('count', 0)) for item in data if item.get('name') == model)

    def samplers(self):
        data = self.request('GET', HORDE + '/status/sampler_constraints', headers=AGENT)
        rules = data.get('hard_constraints', {}).get('rejected_sampler_scheduler_pairings', [])
        blocked = {rule['sampler'] for rule in rules if rule.get('scheduler') == 'simple'}
        return sorted(k for k in data['samplers'] if k not in blocked)

    def complete(self, path, body, partial):
        url = self.config.endpoint(path)
        headers = self.config.headers()
        if body.get('stream'):
            self.check()
            result = []
            reason = []
            length = 0
            finished = False
            with self.client.stream('POST', url, headers=headers, json=body) as response:
                status(response)
                for line in response.iter_lines():
                    self.check()
                    if not line.startswith('data:'):
                        continue
                    event = line[5:].strip()
                    if event == '[DONE]':
                        finished = True
                        break
                    data = json.loads(event)
                    if data.get('error'):
                        raise ValueError('The provider stopped the stream.')
                    if not data.get('choices'):
                        continue
                    choice = data['choices'][0]
                    delta = choice.get('delta', {})
                    text = delta.get('content') or ''
                    thinking = delta.get('reasoning_content') or delta.get('reasoning') or ''
                    length += len(text) + len(thinking)
                    if length > 2_000_000:
                        raise ValueError('Response too long.')
                    if text:
                        result.append(text)
                        partial(text)
                    if thinking:
                        reason.append(thinking)
                    if choice.get('finish_reason'):
                        finished = True
            if not finished:
                raise ValueError('Stream ended early. Disable streaming if not supported.')
            return {'reply': ''.join(result), 'thinking': ''.join(reason)}
        data = self.request('POST', url, headers=headers, json=body)
        if not data.get('choices'):
            raise ValueError('The provider returned no choices.')
        choice = data['choices'][0]
        if path == '/completions':
            return {
                'text': choice.get('text', ''),
                'logprobs': json.dumps(choice['logprobs'], ensure_ascii=False)
                if choice.get('logprobs')
                else '',
            }
        m = choice.get('message', {})
        return dict(
            reply=m.get('content') or m.get('refusal') or '',
            thinking=m.get('reasoning_content') or m.get('reasoning') or '',
        )

    def generate(self, n, body, report):
        headers = {**AGENT, 'apikey': PUBLIC if body['shared'] else self.config.horde}
        ticket = self.request('POST', HORDE + '/generate/async', json=body, headers=headers)
        key = ticket.get('id', '')
        if not re.fullmatch(r'[\w-]{1,96}', key):
            raise ValueError('Image service did not return a job ID.')
        url = HORDE + '/generate/status/' + key
        deadline = time.monotonic() + 600
        try:
            while True:
                if self.stop.wait(3):
                    raise Cancelled('Stopped')
                if time.monotonic() > deadline:
                    raise TimeoutError('Image queue timed out after ten minutes.')
                info = self.request('GET', HORDE + '/generate/check/' + key, headers=AGENT)
                if info.get('faulted'):
                    raise ValueError('No image worker completed the request.')
                if info.get('done'):
                    break
                report(f'Queue {info.get("queue_position", "?")} · about {info.get("wait_time", "?")} s')
            result = self.request('GET', url, headers=AGENT)
        except (Cancelled, TimeoutError):
            try:
                self.client.delete(url, headers=headers, timeout=5)
            except httpx.HTTPError:
                pass
            raise
        if not result.get('generations'):
            raise ValueError('No image returned.')
        image = result['generations'][0]
        if image.get('censored'):
            raise ValueError('The image was withheld by the service.')
        data = image['img']
        if data.startswith('https://'):
            loc = urlsplit(data)
            if (
                not (loc.hostname or '').endswith(('.r2.dev', '.aihorde.net', '.stablehorde.net'))
                or loc.username
            ):
                raise ValueError('Unexpected image download host.')
            data = pack(self.request('GET', data, binary=True))
        pic = pixels(data)
        seed = str(image.get('seed', ''))
        p = body['params']
        records = {}
        if n['metadata']:
            text = body['prompt'].replace('###', '\nNegative prompt: ')
            records['parameters'] = (
                f'{text}\nSteps: {p["steps"]}, Sampler: {p["sampler_name"]}, Schedule type: simple, CFG scale: {p["cfg_scale"]}, Seed: {seed}, Size: {pic.width}x{pic.height}, Model: {body["models"][0]}, LoRAs: {p.get("loras", [])}'
            )
        return {'image': pack(png(pic, records)), 'seed': seed}
