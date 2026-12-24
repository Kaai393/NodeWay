import base64
import json
from io import BytesIO
from threading import Event
from unittest import TestCase
from unittest.mock import Mock
from zipfile import ZipFile

import httpx
from PIL import Image

from nodeway import EXAMPLES, cards, media
from nodeway.catalog import CARD, MODELS
from nodeway.graph import make
from nodeway.providers import PUBLIC, Cancelled, Connection, Service, build_completion, build_image


def picture(colour='#a63371'):
    return media.pack(media.png(Image.new('RGBA', (10, 7), colour)))


class TestMedia(TestCase):
    def test_strip_and_exif(self):
        p = Image.new('RGB', (60, 140), '#000080')
        raw = media.pack(
            media.png(
                p, {'parameters': 'sky\nNegative prompt: blur\nSteps: 8, Seed: 234', 'Hidden': 'secret'}
            )
        )
        info = media.metadata(raw)
        self.assertEqual(info['prompt'], 'sky')
        self.assertEqual(info['negative'], 'blur')
        small = media.shrink(raw, limit=70)
        self.assertEqual(media.pixels(small).size, (30, 70))
        self.assertNotIn('secret', media.metadata(small)['metadata'])
        self.assertEqual(media.pixels(media.shrink(raw, 'shortest', 30)).size, (30, 70))

    def test_grade_orientation(self):
        p = Image.new('RGBA', (4, 2), (122, 45, 33, 100))
        p.putpixel((0, 0), (50, 60, 70, 0))
        data = media.pack(media.png(p, {'caption': 'do not retain'}))
        self.assertEqual(media.grade(data, {}), data)
        graded = media.grade(
            data, dict(rotate=90, flipX=True, hue=-90, temperature=45, bloom=40, hdr=11, sharpness=25)
        )
        out = media.pixels(graded)
        self.assertEqual(out.size, (2, 4))
        self.assertEqual(out.getpixel((0, 0))[3], 0)
        self.assertEqual(out.getpixel((1, 2))[3], 100)
        self.assertNotIn('caption', media.metadata(graded)['metadata'])

    def test_card_fields(self):
        values = {k: 'Hello ' + k for k in CARD}
        values.update(
            name='야간 라디오',
            tags='jazz, pop',
            alternate_greetings='["one\\ntwo", "three"]',
            character_book='{"entries":[]}',
            extensions='{}',
        )
        generated = cards.write(picture(), values)
        pic = media.open_image(media.unpack(generated))
        for key, version in [('ccv3', 3), ('chara', 2)]:
            decoded = json.loads(base64.b64decode(pic.info[key]))
            self.assertEqual(decoded['spec_version'], str(version) + '.0')
            self.assertEqual(decoded['data']['alternate_greetings'], ['one\ntwo', 'three'])
        source = cards.read(media.unpack(generated))
        reader = make('read_st_card', **source)
        out = cards.run(reader, {})
        self.assertEqual(set(out), {'image', *CARD})
        self.assertEqual(out['name'], values['name'])
        self.assertNotIn('ccv3', media.metadata(out['image'])['metadata'])
        self.assertEqual(out['scenario'], 'Hello scenario')
        writer = make('write_st_card', **source)
        out = cards.run(writer, {'name': ''})
        self.assertEqual(cards.read(media.unpack(out['image']))['stFields']['name'], '')

    def test_prefer_v3_and_fallback(self):
        a = base64.b64encode(b'{"name":"old"}').decode()
        b = base64.b64encode(b'{"data":{"name":"new"}}').decode()
        p = media.pixels(picture())
        self.assertEqual(cards.read(media.png(p, {'ccv3': b, 'chara': a}))['stFields']['name'], 'new')
        self.assertEqual(cards.read(media.png(p, {'ccv3': 'bad', 'chara': a}))['stFields']['name'], 'old')
        self.assertEqual(cards.read(b'{"char_name":"legacy"}')['stFields']['name'], 'legacy')
        self.assertEqual(
            cards.read((EXAMPLES / 'assets/Yuna.png').read_bytes())['stFields']['name'], 'Seo Yuna'
        )

    def test_charx_reads_in_memory(self):
        buf = BytesIO()
        with ZipFile(buf, 'w') as data:
            data.writestr(
                'card.json',
                json.dumps(
                    {'data': {'name': 'Night', 'assets': [{'type': 'icon', 'uri': 'embeded://icon.png'}]}}
                ),
            )
            data.writestr('icon.png', media.unpack(picture()))
        self.assertTrue(cards.read(buf.getvalue())['image'])

    def test_alternate_user_post(self):
        n = make('character', pattern='{name}: {description}', userName='Sam', greetingIndex=1)
        out = cards.character(
            n,
            {
                'name': 'Night',
                'description': 'DJ',
                'first_mes': 'first',
                'alternate_greetings': 'Hi {{user}}',
                'post_history_instructions': 'Stay {{char}}.',
            },
        )
        self.assertEqual(out, {'system': 'Night: DJ', 'greeting': 'Hi Sam', 'post': 'Stay Night.'})


class TestService(TestCase):
    def setUp(self):
        self.config = Connection('https://model.example/v1', 'chat-model', 'test-session', 'personal-test')

    def test_model_payload(self):
        n = make(
            'llm',
            system='not used',
            seed='-5',
            stops=r'\nEND',
            reasoning='high',
            temperature='0.8',
            prefill='Sure,',
            jsonMode=True,
            tokenField='max_completion_tokens',
        )
        history = {
            'messages': [dict(role='user', content='hello')],
            'post': dict(role='system', content='Be brief.'),
        }
        path, body = build_completion(
            n, {'image': picture(), 'system': '', 'history': history}, self.config
        )
        self.assertEqual(path, '/chat/completions')
        self.assertEqual(body['seed'], -5)
        self.assertIn('max_completion_tokens', body)
        self.assertEqual(body['stop'], ['\nEND'])
        self.assertEqual([v['role'] for v in body['messages']], ['user', 'system', 'assistant'])
        self.assertEqual(body['messages'][0]['content'][0]['text'], 'hello')
        self.assertEqual(history['messages'][0]['content'], 'hello')
        self.assertNotIn('test-session', json.dumps(body))
        self.assertNotIn('test-session', repr(self.config))

    def test_attachment_privacy_and_checks(self):
        card = cards.write(picture(), {'name': 'secret character'})
        n = make('llm', imageCount=2, imageRule='distinct', imagesFirst=True)
        with self.assertRaises(ValueError):
            build_completion(n, {'image': card}, self.config)
        with self.assertRaises(ValueError):
            build_completion(n, {'image': card, 'image2': picture()}, self.config)
        _, body = build_completion(n, {'user': 'hi', 'image': card, 'image2': picture('red')}, self.config)
        data = body['messages'][0]['content'][0]['image_url']['url'].split(',')[1]
        self.assertNotIn('ccv3', media.metadata(data)['metadata'])

    def test_service_contract_and_stream(self):
        def handle(req):
            self.assertEqual(req.headers['Authorization'], 'Bearer test-session')
            self.assertEqual(req.url.path, '/v1/chat/completions')
            if json.loads(req.content).get('stream'):
                return httpx.Response(
                    200, text='data: {"choices":[{"delta":{"content":"Hi"}}]}\n\ndata: [DONE]\n\n'
                )
            return httpx.Response(
                200, json={'choices': [{'message': {'content': 'Ready', 'reasoning_content': 'Separate'}}]}
            )

        with Service(self.config, Event(), httpx.MockTransport(handle)) as s:
            parts = []
            answer = s.complete('/chat/completions', {}, parts.append)
            self.assertEqual(answer, dict(reply='Ready', thinking='Separate'))
            self.assertEqual(s.complete('/chat/completions', {'stream': True}, parts.append)['reply'], 'Hi')
            self.assertEqual(parts, ['Hi'])

    def test_completion(self):
        path, body = build_completion(
            make('text_completion', suffix='final', logprobs=2, bestOf=2),
            {'prompt': '  hello ', 'suffix': ''},
            self.config,
        )
        self.assertEqual(path, '/completions')
        self.assertEqual(body['prompt'], '  hello ')
        self.assertNotIn('suffix', body)
        self.assertEqual(body['best_of'], 2)
        with Service(
            self.config,
            Event(),
            httpx.MockTransport(
                lambda req: httpx.Response(
                    200, json={'choices': [{'text': ' cool ', 'logprobs': {'a': 2}}]}
                )
            ),
        ) as s:
            result = s.complete(path, body, lambda *_: None)
            self.assertEqual(result['text'], ' cool ')
            self.assertEqual(json.loads(result['logprobs']), {'a': 2})

    def test_errors_no_redirect(self):
        for url in ['http://model.example', 'https://user:pass@server', 'https://server?token=none']:
            with self.assertRaises(ValueError):
                Connection(url, 'test').endpoint('/models')
        with Service(
            self.config,
            Event(),
            httpx.MockTransport(
                lambda req: httpx.Response(302, headers={'Location': 'https://other.example/'})
            ),
        ) as s:
            with self.assertRaisesRegex(ValueError, '302'):
                s.models()
        for update in [{'seed': str(2**70)}, {'stops': '1\n2\n3\n4\n5'}, {'temperature': 'NaN'}]:
            with self.assertRaises(ValueError):
                build_completion(make('llm', **update), {'user': 'hi'}, self.config)

    def test_horde_submission_and_metadata(self):
        n = make('moss', metadata=True)
        body = build_image(
            n,
            dict(
                text='valley',
                negative='fog',
                width=1000,
                lora1=dict(name='10', model=1, clip=1, is_version=False, trigger='ink'),
            ),
            self.config,
        )
        self.assertEqual(body['prompt'], 'valley, ink###fog')
        self.assertEqual(body['params']['width'], 1024)
        self.assertEqual(body['models'], [MODELS['moss']])
        self.assertFalse(body['nsfw'])
        self.assertTrue(body['shared'])

        def handle(req):
            if req.method == 'POST':
                self.assertEqual(req.headers['apikey'], PUBLIC)
                return httpx.Response(200, json={'id': 'sample'})
            self.assertNotIn('apikey', req.headers)
            if '/check/' in req.url.path:
                return httpx.Response(200, json={'done': True})
            return httpx.Response(200, json={'generations': [{'img': picture(), 'seed': '123'}]})

        stop = Event()
        stop.wait = Mock(return_value=False)
        with Service(self.config, stop, httpx.MockTransport(handle)) as s:
            result = s.generate(n, body, lambda *_: None)
        self.assertEqual(result['seed'], '123')
        self.assertEqual(media.metadata(result['image'])['prompt'], 'valley, ink')

    def test_cancel_horde(self):
        calls = []

        def handle(req):
            calls.append(req.method)
            return httpx.Response(200, json={'id': 'job'})

        stop = Event()
        stop.wait = Mock(return_value=True)
        n = make('krea')
        body = build_image(n, {'text': 'blossom'}, self.config)
        with Service(self.config, stop, httpx.MockTransport(handle)) as s:
            with self.assertRaises(Cancelled):
                s.generate(n, body, lambda *_: None)
        self.assertEqual(calls, ['POST', 'DELETE'])
