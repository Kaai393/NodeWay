from threading import Event
from unittest import TestCase

import httpx

from nodeway.chat_text import readable
from nodeway.graph import make, new_graph, normalize
from nodeway.providers import Connection, Service


class TestDisplayAndTransport(TestCase):
    def test_text_cannot_load_external_resources(self):
        out = readable('**Song** <img src="never.png"> ![picture](file:///no) [link](https://example.org)')
        self.assertNotIn('<img', out)
        self.assertNotIn('href=', out)
        self.assertIn('<strong>Song</strong>', out)
        self.assertNotIn('https://example.org', out)

    def test_code_is_escaped(self):
        text = readable('```\n<script>alert(123)</script>\n```')
        self.assertIn('&lt;script&gt;', text)
        self.assertNotIn('<script>', text)

    def test_image_validated_on_open(self):
        doc = new_graph()
        doc['nodes'] = [make('image', image='aW52YWxpZA==')]
        with self.assertRaises(ValueError):
            normalize(doc)

    def test_sampler_query_sends_no_secrets(self):
        def mock(request):
            self.assertNotIn('authorization', request.headers)
            self.assertNotIn('apikey', request.headers)
            return httpx.Response(
                200,
                json={
                    'samplers': {'alpha': {}, 'beta': {}},
                    'hard_constraints': {
                        'rejected_sampler_scheduler_pairings': [{'scheduler': 'simple', 'sampler': 'beta'}]
                    },
                },
            )

        with Service(
            Connection('https://model.example/v1', 'x', 'test', 'test'), Event(), httpx.MockTransport(mock)
        ) as service:
            self.assertEqual(service.samplers(), ['alpha'])
