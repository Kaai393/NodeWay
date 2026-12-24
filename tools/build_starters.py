"""Rebuild bundled assets from the original art. Never touches user data."""

from __future__ import annotations

import math
import random
import struct
import sys
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from nodeway import ASSETS, EXAMPLES, ROOT, cards, media
from nodeway.banks import check
from nodeway.catalog import CAT
from nodeway.graph import make, new_graph, normalize
from nodeway.store import dump

YUNA = {
    'name': 'Seo Yuna',
    'nickname': 'Yuna',
    'description': 'A midnight radio host in Seoul. She collects field recordings, writes notes on record sleeves and knows the city by sound.',
    'personality': 'Warm, quietly funny and curious. Listens carefully and notices small details. Speaks in short, intimate sentences.',
    'scenario': 'Rain taps the studio windows. The last train has left, and {{user}} is on the line for the final song of the night.',
    'first_mes': 'You’re through to After Hours. I’m Yuna. It’s past midnight here in Seoul, and the rain just started again. What’s keeping you up tonight?',
    'alternate_greetings': 'The studio lights are low, {{user}}. What song would you play for someone you miss?\nI left the window open so you could hear the city. Can you hear the rain?',
    'mes_example': '<START>\n{{user}}: It’s too quiet here.\n{{char}}: Then let’s borrow a little noise from the city. Listen. That’s the last bus crossing the river.',
    'system_prompt': 'You are {{char}}, on air at After Hours. Speak in first person. Be attentive and natural, without stage directions.',
    'post_history_instructions': 'Keep it conversational. Leave room for the caller to speak.',
    'tags': 'Seoul, Night radio, Slice of life',
    'creator': 'NodeWay',
    'character_version': '1.0',
    'creator_notes': 'Original fictional adult character for the Chat with a Character starter. Review all wired fields before sending.',
}


class Example:
    def __init__(self, key, name):
        self.doc = new_graph(name)
        self.doc['id'] = key

    def add(self, key, kind, x, y, label=None, **props):
        self.doc['nodes'].append(make(kind, x, y, label, id=key, **props))
        return self

    def wire(self, left, right):
        a, _, p = left.partition('.')
        b, _, q = right.partition('.')
        self.doc['links'].append({'from': a, 'port': p or 'text', 'to': b, 'input': q or 'text'})
        return self

    def save(self):
        data = normalize(self.doc)
        dump(EXAMPLES / (data['id'] + '.json'), data)


def starters():
    portrait = media.pack((ASSETS / 'yuna.jpg').read_bytes())
    skyline = media.pack((ASSETS / 'afterhours.jpg').read_bytes())
    (EXAMPLES / 'assets').mkdir(parents=True, exist_ok=True)
    (EXAMPLES / 'assets/Yuna.png').write_bytes(media.unpack(cards.write(portrait, YUNA)))
    c = Example('chat-with-a-character', 'Chat with a Character')
    c.add(
        'card',
        'read_st_card',
        0,
        0,
        'Read ST Card',
        image=portrait,
        stFields=YUNA,
        cardHeight=620,
        group='Character setup',
    )
    c.add('voice', 'character', 336, 0, 'Character Prompt', cardHeight=525, group='Character setup').add(
        'history', 'history', 678, 375, 'Chat History', turns=16, cardHeight=220
    )
    c.add('model', 'llm', 1018, 50, 'Chat model', temperature='0.8', cardHeight=309).add(
        'response', 'return', 1350, 50, 'Send to Chat'
    )
    for port in (
        'name',
        'description',
        'personality',
        'scenario',
        'first_mes',
        'mes_example',
        'system_prompt',
        'post_history_instructions',
        'alternate_greetings',
    ):
        c.wire('card.' + port, 'voice.' + port)
    c.wire('voice.greeting', 'history.greeting').wire('voice.post', 'history.post').wire(
        'voice.system', 'model.system'
    )
    c.wire('history.history', 'model.history').wire('model.reply', 'response').save()
    c = Example('simple-chat', 'Simple Chat')
    c.add(
        'system',
        'text',
        0,
        0,
        'System prompt',
        text='You are a helpful assistant. Explain things clearly. Ask a short question when you need context.',
    )
    c.add('history', 'history', 0, 260).add('model', 'llm', 370, 82).add('reply', 'return', 735, 82)
    c.wire('system', 'model.system').wire('history.history', 'model.history').wire(
        'model.reply', 'reply'
    ).save()
    c = Example('local-chat', 'Local text chat')
    c.add('input', 'chat_input', 0, 0).add(
        'quote', 'combine', 340, 0, 'Quote a line', entries=[dict(id='line', prefix='“', postfix='”')]
    ).add('out', 'return', 680, 0)
    c.wire('input', 'quote.line').wire('quote', 'out').save()
    c = Example('prompt-builder', 'Prompt builder')
    c.add(
        'scene', 'text', 0, 0, 'Scene', text='__scenes/after-hours__', dynamicPrompts=True, bank='Cinematic'
    )
    c.add(
        'lens',
        'text',
        0,
        254,
        'Lens & mood',
        text='__lens__, __mood__',
        dynamicPrompts=True,
        bank='Cinematic',
    )
    c.add('brief', 'combine', 362, 120, 'Assemble prompt', separator=', ').add(
        'preview', 'display', 734, 120, 'Copy prompt'
    )
    c.wire('scene', 'brief.a').wire('lens', 'brief.b').wire('brief', 'preview').save()
    c = Example('text-templates', 'Text templates')
    for i, (key, text) in enumerate(zip('abc', ['Last train', 'Gouache', 'Melancholy'])):
        c.add(key, 'text', 0, i * 230, ['Subject', 'Medium', 'Mood'][i], text=text).wire(
            key, 'format.' + key
        )
    c.add('format', 'template', 345, 60, pattern='Subject: {a}\nMedium: {b}\nMood: {c}').add(
        'slice', 'slice', 700, 0, count=2
    )
    c.add('short', 'display', 1050, 0, 'Short brief').add('metrics', 'stats', 700, 240)
    c.wire('format', 'slice').wire('slice', 'short').wire('format', 'metrics').save()
    c = Example('interleave-drafts', 'Alternating drafts')
    for i, (key, text) in enumerate(
        [('title', 'Tracklist'), ('a', 'Train ride\nOverpass\nRiverwalk'), ('b', 'Slow\nDriving\nQuiet')]
    ):
        c.add(key, 'text', 0, 230 * i, text=text, label=key.title())
    c.add('pad', 'pad', 344, 0, align='center', fill='·', width=32).add('weave', 'interleave', 344, 277)
    c.add('join', 'combine', 688, 0).add('out', 'display', 1032, 0).add('measure', 'stats', 688, 260)
    c.wire('title', 'pad').wire('a', 'weave.a').wire('b', 'weave.b').wire('weave', 'measure').wire(
        'pad', 'join.a'
    ).wire('weave', 'join.b').wire('join', 'out').save()
    c = Example('tag-cleanup', 'Tag cleanup')
    c.add('in', 'text', 0, 0, 'Tags', text='night,  rain, vinyl, DRAFT, water, rain, mist, Vinyl, ')
    previous = 'in'
    for i, (kind, params) in enumerate(
        [
            ('split', {'skipEmpty': True}),
            ('filter', {'pattern': 'DRAFT', 'remove': True}),
            ('dedupe', {}),
            ('sort', {}),
            ('join', {}),
            ('display', {}),
        ],
        1,
    ):
        c.add(kind, kind, (i % 4) * 340, (i // 4) * 300, **params).wire(previous, kind)
        previous = kind
    c.save()
    c = Example('file-diff', 'File diff')
    c.add('a', 'read_text', 0, 0, 'First draft', text='Scene 8\nAt the canal\nSummer').add(
        'b', 'read_text', 0, 260, 'Revision', text='Scene 8\nOn the bridge\nSummer'
    )
    c.add('diff', 'diff', 360, 120).add('out', 'display', 710, 120).wire('a', 'diff.a').wire(
        'b', 'diff.b'
    ).wire('diff', 'out').save()
    c = Example('text-cleanup', 'Text cleanup')
    email = r'[\w.\-]+@[\w.\-]+\.\w+'
    c.add(
        'source',
        'text',
        0,
        70,
        'Contact sheet',
        text='Studio   radio@example.org\n    Booth     desk@example.org',
    )
    c.add('spacing', 'replace', 340, 0, 'Collapse spaces', regex=True, pattern=r' +', replacement=' ').add(
        'hide', 'replace', 680, 0, 'Mask addresses', regex=True, pattern=email, replacement='[address]'
    )
    c.add('collect', 'extract', 340, 260, 'Collect addresses', pattern=email, regex=True).add(
        'stats', 'stats', 1020, 140
    ).add('out', 'display', 680, 260, 'Clean text')
    c.wire('source', 'spacing').wire('spacing', 'hide').wire('source', 'collect').wire(
        'hide', 'stats'
    ).wire('hide', 'out').save()
    c = Example('random-prompt', 'Random prompt parts')
    c.add('words', 'text', 0, 0, 'Palette', text='Indigo   \n\nJade\nGold\nCoral\nInk').add(
        'normal', 'normalize', 335, 0, blank='remove'
    )
    c.add('draw', 'shuffle', 670, 0, pick=3).add('join', 'join', 1005, 0).add(
        'line', 'text', 670, 250, 'Subject', text='Paper lanterns'
    )
    c.add('combined', 'combine', 1340, 0, separator=' · ').add('out', 'display', 1675, 0)
    c.wire('words', 'normal').wire('normal', 'draw').wire('draw', 'join').wire('line', 'combined.a').wire(
        'join', 'combined.b'
    ).wire('combined', 'out').save()
    c = Example('word-counts', 'Word counts')
    c.add(
        'poem',
        'text',
        0,
        80,
        'Draft',
        text='All the blue light on the river, all the light from the night train.\nListen for the rain, listen for the tracks.',
    )
    c.add('wrap', 'wrap', 340, 0, width=36).add('number', 'number', 680, 0).add('out', 'display', 1020, 0)
    c.add('freq', 'wordfreq', 340, 246, minLength=4, top=12).add('report', 'stats', 680, 246)
    c.wire('poem', 'wrap').wire('wrap', 'number').wire('number', 'out').wire('poem', 'freq').wire(
        'poem', 'report'
    ).save()
    c = Example('json-reply', 'JSON reply')
    c.add(
        'input',
        'text',
        0,
        0,
        'Instructions',
        text='Suggest three songs for a rainy night. Return only JSON in the form {"songs":[{"title":"..."}]}.',
    )
    c.add('llm', 'llm', 340, 0, jsonMode=True).add('json', 'jsonfmt', 688, 0).add(
        'get', 'jsonget', 1020, 0, path='songs[].title'
    ).add('out', 'display', 1360, 0)
    c.wire('input', 'llm.user').wire('llm.reply', 'json').wire('json', 'get').wire('get', 'out').save()
    c = Example('color-studio', 'Midnight colour grade')
    c.add('ref', 'image', 0, 0, 'Night skyline', image=skyline).add(
        'grade',
        'postprocessing',
        350,
        0,
        'Neon diffusion',
        bloom=48,
        vibrance=28,
        shadows=18,
        temperature=-8,
    ).add('view', 'display_image', 700, 0, 'After Hours')
    c.wire('ref.image', 'grade.image').wire('grade.image', 'view.image').save()
    for slug, title, inputs in [
        ('compare-style', 'Compare style', 2),
        ('image-to-krea', 'Image to Krea 2', 1),
        ('style-and-content', 'Style & content', 2),
    ]:
        compare = slug == 'compare-style'
        c = Example(slug, title)
        c.add('a', 'image', 0, 0, 'Reference A', required=True).wire('a.image', 'llm.image')
        if inputs == 2:
            c.add('b', 'image', 0, 285, 'Reference B', required=True).wire('b.image', 'llm.image2')
        instruction = (
            'Compare the colour, texture, composition and technique of these two images.'
            if compare
            else 'Write one image prompt. Return only the positive prompt in <prompt> tags. Describe '
            + (
                'the lighting and palette of A applied to the scene and framing of B.'
                if inputs == 2
                else 'the supplied reference in precise visual terms.'
            )
        )
        c.add('ask', 'text', 0, 570 if inputs == 2 else 285, 'Instructions', text=instruction)
        c.add('llm', 'llm', 352, 130, 'Vision model', imageCount=inputs, imageRule='distinct').wire(
            'ask', 'llm.user'
        )
        c.add('out', 'display', 703, 360, 'Comparison' if compare else 'Positive prompt')
        if compare:
            c.wire('llm.reply', 'out')
        else:
            c.add('xml', 'xml', 703, 0, validatePrompts=True).add('krea', 'krea', 1055, 0).add(
                'view', 'display_image', 1410, 0
            )
            c.wire('llm.reply', 'xml').wire('xml.prompt', 'out').wire('xml.prompt', 'krea').wire(
                'krea.image', 'view.image'
            )
        c.save()
    for use_card in (True, False):
        c = Example(
            'illustrate-a-card' if use_card else 'anima-variations',
            'Illustrate a card' if use_card else 'Anima variations',
        )
        if use_card:
            c.add('card', 'read_st_card', 0, 0, image=portrait, stFields=YUNA)
            keys = ['name', 'description', 'personality', 'scenario', 'tags']
            c.add(
                'story',
                'combine',
                355,
                20,
                entries=[dict(id=k, prefix=k.title() + ': ', postfix='') for k in keys],
            )
            for k in keys:
                c.wire('card.' + k, 'story.' + k)
            c.wire('card.image', 'llm.image')
        else:
            c.add('story', 'text', 355, 20, 'Subject', text='A forgotten train platform in the mist')
        tags = ['scene1', 'scene2', 'scene3', 'scene4']
        c.add(
            'llm',
            'llm',
            708,
            0,
            system='Write four distinct positive image prompts for the subject in <scene1>, <scene2>, <scene3>, <scene4> tags. Vary the composition. No extra text.',
            imageRule='all' if use_card else 'optional',
        )
        c.add('xml', 'xml', 1060, 0, tags=tags, validatePrompts=True).add(
            'size', 'size', 1060, 380, width=896, height=1152
        )
        c.wire('story', 'llm.user').wire('llm.reply', 'xml')
        for i, t in enumerate(tags):
            y = i * 410
            c.add(
                'tone' + t,
                'text',
                1410,
                y,
                'Visual treatment',
                text='__style__',
                bank='Anima',
                dynamicPrompts=True,
                lite=False,
            )
            c.add('mix' + t, 'combine', 1760, y, separator=', ', lite=False).wire(
                'tone' + t, 'mix' + t + '.a'
            ).wire('xml.' + t, 'mix' + t + '.b')
            c.add(t, 'anima', 2110, y).add('out' + t, 'display_image', 2460, y, 'Variation ' + str(i + 1))
            c.wire('mix' + t, t).wire('size.width', t + '.width').wire('size.height', t + '.height').wire(
                t + '.image', 'out' + t + '.image'
            )
        c.save()
    c = Example('wildcards-gardener', 'Wildcards gardener')
    c.add('bank', 'wildcards_read', 0, 0, bank='Cinematic').add(
        'notes',
        'text',
        0,
        236,
        'Task',
        text='Add three more rich but concise lighting options. Keep every existing list and all references.',
    )
    c.add('combine', 'combine', 330, 0, separator='\n\nTask: ').add(
        'llm',
        'llm',
        670,
        0,
        maxTokens=4096,
        system='Edit the bank as requested. Keep the exact first line and ## FILE: path ... ## END FILE structure. Each list uses one option per line. No markdown, no deletion commands, no commentary.',
    )
    c.add('write', 'wildcards_write', 1010, 0, bank='Cinematic').add(
        'preview', 'display', 1010, 255, 'Review returned text'
    )
    c.wire('bank', 'combine.a').wire('notes', 'combine.b').wire('combine', 'llm.user').wire(
        'llm.reply', 'write'
    ).wire('llm.reply', 'preview').save()
    assert all(n['kind'] in CAT for n in c.doc['nodes'])


def lists():
    files = {
        'artist': [
            'Hiroshi Yoshida',
            'Katsushika Hokusai',
            'Ohara Koson',
            'Utagawa Hiroshige',
            'Kobayashi Kiyochika',
            'Hasui Kawase',
            'Shōtei Takahashi',
            'Yoshida Hiroshi',
        ],
        'Cinematic/scenes/after-hours': [
            '__subject__ at __places/city__, __light__',
            '__subject__ beside __places/river__, __light__',
            '__subject__ on __places/transit__, __light__',
        ],
        'Cinematic/places/city': [
            'a tiny record store',
            'a hilltop radio station',
            'an all-night flower market',
            'a closed movie theatre',
        ],
        'Cinematic/places/river': ['a row of lanterns', 'the steps to a water taxi', 'an old steel bridge'],
        'Cinematic/places/transit': ['the last bus', 'an empty train platform', 'a ferry to the city'],
        'Cinematic/subject': [
            'a radio host with a portable recorder',
            'a pair of musicians sharing an umbrella',
            'a bicycle courier with a bouquet',
            'a tired stagehand carrying a guitar',
        ],
        'Cinematic/light': [
            '2::neon reflections in __palette__',
            'soft shadows and __palette__ highlights',
            'light spilling from a window, __palette__',
        ],
        'Cinematic/palette': [
            'amber and teal',
            'muted indigo',
            '{ruby|silver} and black',
            'deep green and gold',
        ],
        'Cinematic/lens': [
            '35 mm film grain',
            'creamy bokeh, 85 mm',
            'wide establishing shot, anamorphic flares',
        ],
        'Cinematic/mood': ['quiet anticipation', 'a sense of homecoming', 'restless energy'],
        'Anima/prompt': ['__setting__, __style__, __finish__'],
        'Anima/setting': [
            'overgrown greenhouse',
            'neon skyline at dusk',
            'winter pier',
            'train in the mist',
        ],
        'Anima/style': [
            'cel shading, crisp outlines',
            'brush ink, textured paper',
            'dreamy pastels, soft pencil',
            'watercolour wash, rim lighting',
        ],
        'Anima/finish': [
            'cinematic composition, {film grain|soft glow}',
            'intricate background, vivid lighting',
        ],
        'Krea/prompt': ['A __subject__ by __location__, photographed with __lens__ in __lighting__.'],
        'Krea/subject': ['glass sculpture', 'hand-thrown ceramic cup', 'small folded paper bird'],
        'Krea/location': ['the kitchen window', 'a polished steel shelf', 'the sea'],
        'Krea/lens': ['a vintage tilt-shift lens', 'a 50 mm prime lens'],
        'Krea/lighting': ['diffused light', 'early morning sun', 'soft studio light'],
    }
    check({k: '\n'.join(v) for k, v in files.items()})
    for key, values in files.items():
        path = ROOT / 'starter-banks' / (key + '.txt')
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('\n'.join(values) + '\n', encoding='utf-8')


def sounds():
    """Stereo glass partials with a soft mallet transient and short early reflections."""
    cues = {
        'reply': [(0, 739.99, 0.8), (0.097, 1108.73, 0.55), (0.12, 1479.98, 0.17)],
        'complete': [(0, 554.37, 0.62), (0.09, 830.61, 0.58), (0.19, 1244.51, 0.46)],
        'error': [(0, 493.88, 0.7), (0.135, 369.99, 0.58)],
        'save': [(0, 932.33, 0.56), (0.056, 1244.51, 0.28)],
    }
    rate = 44100
    for name, notes in cues.items():
        length = 0.60 + notes[-1][0]
        rand = random.Random(35)
        channels = [[0.0] * int(rate * length) for _ in range(2)]
        for delay, hz, amp in notes:
            for j in range(int(rate * 0.52)):
                t = j / rate
                attack = 1 - math.exp(-t * 320)
                note = sum(
                    a * math.sin(2 * math.pi * hz * f * t) * math.exp(-t * d)
                    for a, f, d in [(1, 1, 11), (0.18, 2.003, 22), (0.12, 3.982, 36), (0.055, 5.012, 46)]
                )
                note += 0.12 * rand.uniform(-1, 1) * math.exp(-t * 240)
                x = note * amp * attack * min(1, (0.52 - t) * 50)
                for side, offset in enumerate((0, 0.0012)):
                    for echo, gain in [(0, 1), (0.023 + 0.006 * side, 0.15), (0.061 - 0.007 * side, 0.072)]:
                        channels[side][j + int(rate * (delay + offset + echo))] += x * gain
        with wave.open(str(ASSETS / (name + '.wav')), 'wb') as wav:
            wav.setparams((2, 2, rate, 0, 'NONE', 'uncompressed'))
            wav.writeframes(
                b''.join(
                    struct.pack('<hh', *(int(23800 * math.tanh(v)) for v in pair))
                    for pair in zip(*channels)
                )
            )


if __name__ == '__main__':
    starters()
    lists()
    sounds()
    print(
        f'{len(list(EXAMPLES.glob("*.json")))} starters • {len(list((ROOT / "starter-banks").rglob("*.txt")))} lists • 4 cues'
    )
