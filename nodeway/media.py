"""Image transport is base64; transient decoded pixels never enter a workflow file."""

from __future__ import annotations

import base64
import json
import math
import re
from io import BytesIO

from PIL import Image, ImageEnhance, ImageFilter, ImageOps, PngImagePlugin

from .catalog import GRADES

MAX_BYTES = 13_000_000


def pack(raw):
    if len(raw) > MAX_BYTES:
        raise ValueError('Picture exceeds 13 MB. Choose a smaller image.')
    return base64.b64encode(raw).decode('ascii')


def unpack(data):
    if not data:
        raise ValueError('Choose an image or connect an image output first.')
    raw = base64.b64decode(data, validate=True)
    if len(raw) > MAX_BYTES:
        raise ValueError('Image exceeds 13 MB.')
    return raw


def open_image(raw):
    pic = Image.open(BytesIO(raw), formats=('PNG', 'JPEG', 'WEBP', 'BMP', 'GIF'))
    if pic.width * pic.height > 25_000_000 or max(pic.size) > 24576:
        raise ValueError('For this operation use an image under 25 megapixels.')
    pic.load()
    return pic


def pixels(data):
    pic = ImageOps.exif_transpose(open_image(unpack(data)))
    mode = 'RGBA' if 'A' in pic.getbands() or 'transparency' in pic.info else 'RGB'
    if pic.mode != mode:
        pic = pic.convert(mode)
    pic.info.clear()
    return pic


def png(pic, records=None):
    buf = BytesIO()
    info = PngImagePlugin.PngInfo()
    for k, v in (records or {}).items():
        info.add_text(k, v)
    pic.save(buf, 'PNG', pnginfo=info, compress_level=4)
    return buf.getvalue()


def png_file(data):
    raw = unpack(data)
    if raw.startswith(b'\x89PNG\r\n\x1a\n'):
        open_image(raw)
        return raw
    return png(pixels(data))


def shrink(data, mode='longest', limit=1536, mp=1.0):
    pic = pixels(data)
    ratio = (
        math.sqrt(mp * 1e6 / (pic.width * pic.height))
        if mode == 'megapixels'
        else limit / (min if mode == 'shortest' else max)(pic.size)
    )
    if ratio < 1:
        pic = pic.resize(tuple(max(1, round(x * ratio)) for x in pic.size), Image.Resampling.LANCZOS)
    return pack(png(pic))


def grade(data, settings, preview=0):
    if not preview and not any(settings.get(k) for k in (*GRADES, 'rotate', 'flipX', 'flipY')):
        if not data:
            raise ValueError('Connect a picture first.')
        return data
    pic = pixels(data)
    if preview:
        pic.thumbnail((preview, preview), Image.Resampling.LANCZOS)
    if pic.width * pic.height > 16_000_000:
        raise ValueError('Resize the source to 16 MP or less before adjusting it.')
    if settings.get('rotate'):
        pic = pic.rotate(-settings['rotate'], expand=True)
    if settings.get('flipX'):
        pic = ImageOps.mirror(pic)
    if settings.get('flipY'):
        pic = ImageOps.flip(pic)
    alpha = pic.getchannel('A') if pic.mode == 'RGBA' else None
    p = pic.convert('RGB')

    def val(k):
        return settings.get(k, 0) / 100

    for key, tool in [
        ('brightness', ImageEnhance.Brightness),
        ('contrast', ImageEnhance.Contrast),
        ('saturation', ImageEnhance.Color),
    ]:
        if val(key):
            p = tool(p).enhance(1 + val(key))
    if val('shadows') or val('highlights') or val('temperature'):
        lut = []
        for channel in (1, 0, -1):
            for x in range(256):
                level = x / 255
                point = (
                    x
                    + 68 * (val('shadows') * (1 - level) ** 3 + val('highlights') * level**3)
                    + channel * val('temperature') * 38
                )
                lut.append(min(255, max(0, round(point))))
        p = p.point(lut)
    if val('hue') or val('vibrance'):
        h, s, v = p.convert('HSV').split()
        h = h.point([(t + round(val('hue') * 255 / 3.6)) % 256 for t in range(256)])
        s = s.point([round(t + val('vibrance') * t * (1 - t / 255)) for t in range(256)])
        p = Image.merge('HSV', (h, s, v)).convert('RGB')
    radius = max(1, max(p.size) / 110)
    if val('hdr'):
        p = p.filter(ImageFilter.UnsharpMask(radius, round(val('hdr') * 85), 3))
    if val('bloom'):
        from PIL import ImageChops

        light = p.point(lambda x: max(0, (x - 145) * 2)).filter(ImageFilter.GaussianBlur(radius))
        p = Image.blend(p, ImageChops.screen(p, light), val('bloom'))
    if val('sharpness'):
        p = ImageEnhance.Sharpness(p).enhance(1 + val('sharpness'))
    if alpha is not None:
        p.putalpha(alpha)
    return pack(png(p))


def metadata(data):
    pic = open_image(unpack(data))
    info = {k: v for k, v in pic.info.items() if isinstance(v, str)}
    exif = pic.getexif()
    for code in (270, 37510, 40092):
        comment = exif.get(code)
        if isinstance(comment, bytes):
            comment = comment.removeprefix(b'ASCII\0\0\0').decode('utf-8', 'replace')
        if comment:
            info[f'EXIF {code}'] = str(comment)
    parameters = info.get('parameters') or info.get('EXIF 37510', '')
    front = re.split(r'\nSteps: ', parameters, maxsplit=1)[0]
    prompt, _, negative = front.partition('\nNegative prompt: ')
    if not prompt and 'prompt' in info:
        try:
            graph = json.loads(info['prompt'])
            for step in graph.values():
                ports = step.get('inputs', {})
                if 'positive' in ports and 'negative' in ports:

                    def source(key):
                        return str(graph[str(ports[key][0])]['inputs'].get('text', ''))

                    prompt, negative = source('positive'), source('negative')
                    break
        except (IndexError, KeyError, TypeError, AttributeError, ValueError):
            pass
    if not prompt and 'workflow' in info:
        try:
            nodes = json.loads(info['workflow'])['nodes']
            texts = [str(n['widgets_values'][0]) for n in nodes if n.get('type') == 'CLIPTextEncode']
            prompt, negative = (texts + ['', ''])[:2]
        except (IndexError, KeyError, ValueError, TypeError, AttributeError):
            pass
    return dict(
        prompt=prompt,
        negative=negative,
        metadata=json.dumps({'size': pic.size, 'format': pic.format, **info}, indent=2, ensure_ascii=False),
    )
