"""Compose a 2048 × 2048 guide using real screenshots taken by capture.py."""

from __future__ import annotations

import argparse
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

BASE = Path(__file__).resolve().parents[1]
ASSETS = BASE / 'assets'
OUT = BASE / 'docs'
WHITE = '#f5f5f5'
TEXT = '#d1d1d1'
MUTED = '#a6a6a6'
BLUE = '#64dfff'
MINT = '#6de5bf'
GOLD = '#ffd281'
VIOLET = '#cfa5ff'
PINK = '#ffa3c4'
S = 2048


@lru_cache(None)
def face(px, bold=False):
    return ImageFont.truetype(str(ASSETS / ('Inter-Bold.ttf' if bold else 'Inter-Regular.ttf')), px)


class FieldGuide:
    def __init__(self, captures):
        self.sources = captures
        self.canvas = Image.new('RGB', (S, S), '#141414')
        self.draw = ImageDraw.Draw(self.canvas)

    def image(self, name):
        return Image.open((OUT if name in ('chat', 'editor') else self.sources) / (name + '.png')).convert(
            'RGB'
        )

    def text(self, xy, text, size=25, colour=WHITE, bold=False, anchor='lt'):
        self.draw.text(xy, text, font=face(size, bold), fill=colour, anchor=anchor)

    def paragraph(self, x, y, width, text, size=25, leading=34, limit=3):
        f = face(size)
        lines = []
        current = ''
        for word in text.split():
            test = (current + ' ' + word).strip()
            if current and f.getlength(test) > width:
                lines.append(current)
                current = word
            else:
                current = test
        if current:
            lines.append(current)
        if len(lines) > limit:
            raise ValueError('Comment exceeds the grid: ' + text)
        for i, line in enumerate(lines):
            self.text((x, y + i * leading), line, size, TEXT)

    def rule(self, x, y, w, colour='#474747'):
        self.draw.line((x, y, x + w, y), fill=colour, width=2)

    def put(self, image, x, y, w, h, radius=12):
        mask = Image.new('L', (w, h))
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius, fill=255)
        self.canvas.paste(ImageOps.fit(image, (w, h), method=Image.Resampling.LANCZOS), (x, y), mask)
        self.draw.rounded_rectangle((x, y, x + w - 1, y + h - 1), radius, outline='#555555', width=2)

    def number(self, x, y, n, on_screen=False):
        r = 20 if on_screen else 19
        if on_screen:
            self.draw.ellipse((x - r - 4, y - r - 4, x + r + 4, y + r + 4), fill='#0d1e24')
        self.draw.ellipse(
            (x - r, y - r, x + r, y + r), fill=BLUE if on_screen else '#18353e', outline=BLUE, width=2
        )
        self.text((x, y - 1), str(n), 23, '#0a1720' if on_screen else BLUE, True, 'mm')

    def key(self, x, y, name):
        width = round(face(21, True).getlength(name)) + 34
        self.draw.rounded_rectangle(
            (x - width, y, x, y + 40), 8, fill='#292929', outline='#626262', width=2
        )
        self.text((x - width / 2, y + 19), name, 21, WHITE, True, 'mm')

    def banner(self):
        cover = ImageOps.fit(
            Image.open(ASSETS / 'afterhours.jpg'),
            (2048, 183),
            centering=(0.5, 0.67),
            method=Image.Resampling.LANCZOS,
        )
        shade = Image.new('L', (2048, 1))
        shade.putdata(
            [
                int(175 * min(1, max(0.05, (x - 400) / 700)) * min(1, max(0.19, (2080 - x) / 680)))
                for x in range(S)
            ]
        )
        self.canvas.paste(cover, (0, 0), shade.resize((2048, 183)))
        self.rule(0, 182, S, '#454545')
        mark = (
            Image.open(self.sources / 'logo.png')
            .convert('RGBA')
            .resize((126, 126), Image.Resampling.LANCZOS)
        )
        self.canvas.paste(mark, (53, 28), mark)
        self.text((199, 40), 'NodeWay', 72, WHITE, True)
        self.text((575, 49), '2.0', 34, BLUE, True)
        self.text(
            (203, 124), 'DESKTOP FIELD GUIDE     /     5 VIEWS     /     19 STARTERS', 20, '#dedede', True
        )
        self.key(1508, 43, 'F1')
        self.text((1534, 53), 'Click a control for an explanation', 25, WHITE, True)
        self.key(1508, 100, 'Ctrl + S')
        self.text((1534, 109), 'Save the active workflow or bank', 25, WHITE)

    def topic(self, x, y, w, idx, name, detail, colour):
        self.text((x, y + 7), f'{idx:02d}', 31, colour, True)
        self.text((x + 63, y), name, 42, WHITE, True)
        end = x + 63 + face(42, True).getlength(name)
        if detail:
            self.text((end + 25, y + 12), detail, 24, colour, True)
        self.key(x + w, y + 1, f'Ctrl + {idx}')

    def chat(self):
        x, y, w, h = 61, 223, 1166, 707
        self.put(self.image('chat'), x, y, w, h)
        self.topic(1277, 224, 708, 1, 'Chat', 'A conversation with memory', BLUE)
        notes = [
            (
                (226, 274),
                'Choose a workflow',
                'Chat with a Character includes Yuna. Choose Simple Chat for an assistant without a card.',
            ),
            (
                (1542, 697),
                'Bring your own character',
                'Load a PNG or JSON card. Edit individual fields, the greeting and the system template separately.',
            ),
            (
                (1441, 949),
                'Connect a model',
                'Set an HTTPS API base, model ID and optional key. Try Local text chat for an offline echo instead.',
            ),
            (
                (1044, 111),
                'Check what leaves the device',
                'Context previews the draft and selected replies. Enter sends; Shift + Enter adds a line.',
            ),
            (
                (1004, 581),
                'Keep more than one reply',
                'Retry adds a version. Switch with the arrows, fork a thread with ••• or export it as Markdown.',
            ),
        ]
        for i, (pt, title, body) in enumerate(notes, 1):
            self.number(x + round(pt[0] * w / 1600), min(y + h - 24, y + round(pt[1] * h / 970)), i, True)
            top = 311 + (i - 1) * 128
            self.number(1296, top + 12, i)
            self.text((1335, top), title, 28, WHITE, True)
            self.paragraph(1335, top + 43, 648, body, 24, 31)

    def tiles(self):
        self.rule(62, 965, 1923)
        self.rule(62, 1451, 1923)
        self.draw.line((1024, 994, 1024, 1908), fill='#383838', width=2)
        lite = self.image('lite-guide')
        editor = self.image('editor')
        banks = self.image('bank-guide')
        viewer = self.image('viewer')
        # Crops are grouped at readable scales rather than fitting four entire desktops.
        quick = Image.new('RGB', (1550, 402), '#1e1e1e')
        quick.paste(lite.crop((8, 110, 790, 512)), (0, 0))
        quick.paste(lite.crop((821, 554, 1589, 956)), (782, 0))
        graph = Image.new('RGB', (1197, 311), '#1a1a1a')
        graph.paste(editor.crop((14, 198, 900, 509)), (0, 0))
        wheel = (
            Image.open(self.sources / 'wheel.png')
            .convert('RGBA')
            .resize((309, 309), Image.Resampling.LANCZOS)
        )
        graph.paste(wheel, (888, 1), wheel)
        map_view = Image.new('RGB', (1060, 276), '#1e1e1e')
        map_view.paste(banks.crop((366, 453, 1020, 729)), (0, 0))
        map_view.paste(banks.crop((1173, 117, 1579, 393)), (654, 0))
        gallery = Image.new('RGB', (1080, 281), '#181818')
        gallery.paste(viewer.crop((0, 0, 1080, 53)), (0, 0))
        gallery.paste(viewer.crop((0, 177, 1080, 405)), (0, 53))
        topics = [
            (
                62,
                1004,
                2,
                'Lite',
                'Run a form',
                GOLD,
                quick,
                'Open Prompt builder. Edit a source, press Run and copy the assembled prompt. Show in Lite exposes a step from the same graph, not a second workflow.',
            ),
            (
                1064,
                1004,
                3,
                'Editor',
                'Build the graph',
                BLUE,
                graph,
                'Right-click for the wheel or press Ctrl + K to search 56 nodes. Drag from an output to a matching input. Chat runs only the reply path; Run evaluates the whole graph.',
            ),
            (
                62,
                1489,
                4,
                'Wildcards',
                'Test a prompt tree',
                MINT,
                map_view,
                'In Cinematic, draw __scenes/after-hours__. Each line is a choice; {rain|mist} adds variation. Set a seed to repeat it. Validate links, review changes and save the bank.',
            ),
            (
                1064,
                1489,
                5,
                'Gallery',
                'Keep the result',
                VIOLET,
                gallery,
                'Run Midnight colour grade offline and open the full image. Save PNG keeps a preview after exit. Use Tasks (Ctrl + J) to inspect a run, stop it or view its pictures.',
            ),
        ]
        for x, y, i, name, detail, colour, image, comment in topics:
            self.topic(x, y, 920, i, name, detail, colour)
            self.put(image, x, y + 68, 920, 239)
            self.paragraph(x, y + 332, 920, comment, 24, 32)

    def footer(self):
        self.draw.rectangle((0, 1942, S, S), fill='#202020')
        self.rule(0, 1942, 2048)
        self.text((62, 1983), 'BEFORE YOU RUN', 21, GOLD, True)
        self.text(
            (308, 1981),
            'Remote requests share connected inputs and may incur charges. AI Horde uses community workers. Keep sensitive data local.',
            24,
            WHITE,
        )

    def build(self):
        self.banner()
        self.chat()
        self.tiles()
        self.footer()
        self.canvas.save(OUT / 'guide.png', optimize=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('captures', type=Path, help='Folder passed to capture.py --extras')
    FieldGuide(parser.parse_args().captures).build()
