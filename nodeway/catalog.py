"""One schema drives the inspector, palette, help lens, type checker and graph."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Field:
    key: str
    title: str
    default: Any
    style: str = 'line'
    choices: tuple = ()
    low: float = 0
    high: float = 100
    hint: str = ''


def line(key, title, default='', hint=''):
    return Field(key, title, default, hint=hint)


def area(key, title, default='', hint=''):
    return Field(key, title, default, 'area', hint=hint)


def pick(key, title, *choices):
    return Field(key, title, choices[0], 'pick', choices)


def flag(key, title, default=False):
    return Field(key, title, default, 'check')


def num(key, title, value, low, high):
    return Field(key, title, value, 'number', low=low, high=high)


def sep(value=', '):
    return Field(
        'separator',
        'Separator',
        value,
        'escaped',
        hint=r'Use \n for a new line, \t for a tab or \\ for a backslash.',
    )


@dataclass(frozen=True)
class Spec:
    group: str
    title: str
    icon: str
    help: str
    inputs: dict[str, str]
    outputs: dict[str, str]
    fields: tuple[Field, ...]


GROUPS = {
    'Compose': ('text', '#61dafa'),
    'Text tools': ('edit', '#f1bf63'),
    'Lines': ('list', '#81dba3'),
    'Utilities': ('chart', '#ff9881'),
    'Chat & data': ('chat', '#83b7ff'),
    'Images': ('image', '#c698ff'),
    'Generation': ('spark', '#fa90bc'),
    'Cards & banks': ('cards', '#54dfc6'),
}
TYPES = {
    'text': '#70dcff',
    'image': '#e6a0ff',
    'history': '#ffc475',
    'number': '#86e69c',
    'lora': '#ff93ba',
}
CARD = {
    'name': 'Name',
    'description': 'Description',
    'personality': 'Personality',
    'scenario': 'Scenario',
    'first_mes': 'First message',
    'mes_example': 'Example dialogue',
    'system_prompt': 'System prompt',
    'post_history_instructions': 'Post-history instructions',
    'alternate_greetings': 'Alternate greetings',
    'tags': 'Tags',
    'creator_notes': 'Creator notes',
    'creator': 'Creator',
    'character_version': 'Character version',
    'nickname': 'Nickname',
    'group_only_greetings': 'Group greetings',
    'character_book': 'Character book',
    'extensions': 'Extensions',
}
PORT_TITLES = {
    **CARD,
    'post_history_instructions': 'Post-history',
    'group_only_greetings': 'Group greetings',
    'alternate_greetings': 'Alternates',
    'mes_example': 'Examples',
    'character_version': 'Version',
    'logprobs': 'Logprobs',
    'lora': 'LoRA',
    'noSpaces': 'No spaces',
    'reading': 'Minutes',
}
MODELS = {'anima': 'Anima-Turbo-v1.1', 'krea': 'Krea2-Turbo_fp8', 'moss': 'MOSS-Image-SFT'}
NETWORK = {'llm', 'text_completion', *MODELS}
GRADES = {
    'brightness': 'Brightness',
    'contrast': 'Contrast',
    'highlights': 'Highlights',
    'shadows': 'Shadows',
    'saturation': 'Saturation',
    'vibrance': 'Vibrance',
    'hue': 'Hue',
    'temperature': 'Warmth',
    'hdr': 'Local contrast',
    'bloom': 'Bloom',
    'sharpness': 'Sharpness',
}
CAT: dict[str, Spec] = {}


def port_dict(spec):
    return {p.split(':')[0]: p.split(':')[1] if ':' in p else 'text' for p in spec.split()}


def add(kind, title, icon, help_text, inputs='text', outputs='text', fields=()):
    CAT[kind] = Spec(group, title, icon, help_text, port_dict(inputs), port_dict(outputs), tuple(fields))


group = 'Compose'
BANK = Field('bank', 'Bank • blank = wildcards root', '', 'bank')
SEED = line('seed', 'Seed • blank = random')
SKIP = flag('skipEmpty', 'Skip blank lines')
FOLD = flag('ignoreCase', 'Ignore letter case', True)
TRIM = flag('trim', 'Trim each part', True)
DYNAMIC = (flag('dynamicPrompts', 'Expand choices and __wildcards__'), BANK, SEED)
add(
    'text',
    'Text Input',
    'text',
    'Write a starting value. Turn on expansion to draw a different word from {rain|sun} or __weather__.',
    '',
    fields=(area('text', 'Text'), *DYNAMIC),
)
add(
    'read_text',
    'Read Text',
    'open',
    'Bring a UTF-8 file into this copy. Future edits do not change the file.',
    '',
    fields=(area('text', 'Embedded document'), *DYNAMIC),
)
add(
    'save_text',
    'Save Text',
    'save',
    'Keep a new copy in exports after every step succeeds. It never replaces an old file.',
)
add(
    'combine',
    'Combine',
    'join',
    'Join several values in row order. Give each row its own beginning and ending.',
    'a b',
    fields=(
        Field(
            'entries',
            'Rows • one input per row',
            [{'id': k, 'prefix': '', 'postfix': ''} for k in 'ab'],
            'rows',
        ),
        sep('\n'),
        SKIP,
    ),
)
add(
    'template',
    'Fill Template',
    'braces',
    'Put each input wherever its letter appears, like Dear {a}.',
    'a b c d',
    fields=(area('pattern', 'Template • {a} {b} {c} {d}', '{a} — {b}'),),
)
add(
    'xml',
    'XML Parser',
    'code',
    'Take the text inside each named tag. Give each part its own output, such as scene1.',
    'text',
    'prompt',
    (
        Field('tags', 'Output tags • comma separated', ['prompt'], 'tags'),
        flag('validatePrompts', 'Require distinct positive image prompts'),
    ),
)
add(
    'display',
    'Text Display',
    'display',
    'Read, select and copy the result without writing a file.',
    outputs='',
)
add(
    'wrap',
    'Wrap Text',
    'list',
    'Fold long lines at word boundaries to fit a page.',
    fields=(
        num('width', 'Columns', 72, 10, 500),
        flag('reflow', 'Reflow paragraphs'),
        flag('breakWords', 'Break long words'),
    ),
)

group = 'Text tools'
MATCH = (
    line('pattern', 'Find'),
    flag('regex', 'Use a regular expression'),
    flag('ignoreCase', 'Ignore letter case'),
    flag('whole', 'Whole words only'),
    flag('multiline', 'Match ^ and $ on each line', True),
)
add(
    'replace',
    'Replace Text',
    'edit',
    'Swap a word or pattern for new text. Leave the replacement empty to remove it.',
    outputs='text replaced:number',
    fields=(*MATCH, area('replacement', 'Replace with'), num('limit', 'Limit • 0 = all', 0, 0, 1000000)),
)
add(
    'extract',
    'Extract Matches',
    'search',
    'Collect only the matching pieces, like every email address.',
    outputs='text found:number',
    fields=(
        *MATCH,
        num('groupIndex', 'Capture group • 0 = whole', 0, 0, 100),
        sep('\n'),
        flag('unique', 'Only once per match'),
    ),
)
add(
    'split',
    'Split Text',
    'split',
    'Turn a separated list into individual lines.',
    outputs='text parts:number',
    fields=(sep(','), TRIM, SKIP),
)
add(
    'filter',
    'Filter Lines',
    'filter',
    'Keep or discard a whole row if it contains the search term.',
    outputs='text kept:number',
    fields=(*MATCH, flag('remove', 'Remove matching lines')),
)
add(
    'normalize',
    'Normalize Text',
    'list',
    'Tidy uneven spaces and line endings without changing the words.',
    fields=(
        flag('lineEndings', 'Fix line endings', True),
        flag('trim', 'Trim trailing spaces', True),
        flag('collapse', 'Collapse runs of spaces'),
        flag('tabs', 'Expand tabs'),
        num('tabSize', 'Tab width', 4, 1, 16),
        flag('strip', 'Trim document edges'),
        flag('endNewline', 'Ensure a final newline'),
        pick('blank', 'Empty lines', 'keep', 'collapse', 'remove'),
    ),
)
add(
    'case',
    'Change Case',
    'text',
    'Switch between upper, lower, title and sentence case.',
    fields=(pick('mode', 'Case', 'upper', 'lower', 'title', 'sentence'),),
)
add(
    'truncate',
    'Truncate Text',
    'cut',
    'Keep the beginning of a long passage. Add a marker only if it was shortened.',
    fields=(
        num('limit', 'Maximum', 100, 1, 1000000),
        pick('unit', 'Count', 'words', 'characters'),
        line('suffix', 'If shortened', '…'),
    ),
)
add(
    'escape',
    'Escape Text',
    'code',
    'Make special characters safe in XML, JSON or a URL, or decode them again.',
    outputs='text count:number',
    fields=(
        pick('mode', 'Format', 'xml', 'json', 'url'),
        flag('decode', 'Decode instead'),
        flag('quotes', 'Include XML quotes', True),
    ),
)

group = 'Lines'
add(
    'sort',
    'Sort Lines',
    'sort',
    'Arrange rows alphabetically, by number or by length.',
    fields=(
        pick('order', 'Order', 'az', 'za', 'short', 'long'),
        FOLD,
        flag('natural', 'Natural order • 2 before 10', True),
        flag('unique', 'Unique lines'),
        SKIP,
    ),
)
add(
    'slice',
    'Slice Lines',
    'cut',
    'Take the first or last lines, skip a few or take every nth row.',
    outputs='text kept:number',
    fields=(
        pick('mode', 'Keep', 'first', 'last', 'skip', 'every'),
        num('count', 'Lines', 3, 1, 1000000),
        SKIP,
    ),
)
add(
    'indent',
    'Indent Lines',
    'list',
    'Add leading spaces to rows or take them back off.',
    fields=(num('spaces', 'Spaces', 4, 1, 64), flag('remove', 'Remove indentation'), SKIP),
)
add(
    'number',
    'Number Lines',
    'list',
    'Give each line a reference number for easy review.',
    fields=(num('start', 'Start at', 1, 0, 1000000), sep('. '), flag('align', 'Align numbers', True), SKIP),
)
add(
    'join',
    'Join Lines',
    'join',
    'Make one list, with your chosen text between entries.',
    outputs='text count:number',
    fields=(sep(), SKIP, flag('trim', 'Trim each line')),
)
add(
    'dedupe',
    'Dedupe Lines',
    'layers',
    'Keep only the first copy of each row, in its original place.',
    outputs='text kept:number count:number',
    fields=(FOLD, SKIP, flag('trim', 'Ignore edge spaces')),
)
add(
    'shuffle',
    'Shuffle Lines',
    'shuffle',
    'Mix the rows or draw a few without replacement. A seed repeats the draw.',
    fields=(
        SEED,
        num('pick', 'Pick • 0 = all', 0, 0, 1000000),
        flag('unique', 'Ignore repeated rows'),
        SKIP,
    ),
)
add(
    'reverse',
    'Reverse Lines',
    'swap',
    'Put the last line first without changing the words.',
    outputs='text count:number',
    fields=(SKIP,),
)

group = 'Utilities'
add(
    'stats',
    'Text Statistics',
    'chart',
    'Count words, unique words, characters, sentences and reading time.',
    outputs='text words:number distinct:number characters:number noSpaces:number lines:number sentences:number paragraphs:number reading:number',
)
add(
    'wordfreq',
    'Word Frequency',
    'chart',
    'Find the most common words in a draft.',
    outputs='text count:number',
    fields=(
        FOLD,
        num('minLength', 'Minimum letters', 1, 1, 1000),
        num('top', 'Top • 0 = all', 20, 0, 100000),
        pick('order', 'Order', 'count', 'az'),
    ),
)
add(
    'diff',
    'Compare Texts',
    'swap',
    'Compare two drafts. A minus means removed and a plus means added.',
    'a b',
    'text changed:number',
    (num('context', 'Nearby lines', 3, 0, 100),),
)
add(
    'listfilter',
    'Filter By List',
    'filter',
    'Keep lines also on the second list, or use it as a blocklist.',
    'text list',
    'text kept:number',
    (pick('mode', 'Keep', 'shared', 'except'), FOLD, TRIM, SKIP),
)
add(
    'repeat',
    'Repeat Text',
    'copy',
    'Make several copies separated by text you choose.',
    outputs='text count:number',
    fields=(num('times', 'Copies', 2, 1, 1000), sep('\n')),
)
add(
    'pad',
    'Pad Lines',
    'list',
    'Fill the remaining width with one character to align a column.',
    outputs='text count:number',
    fields=(
        num('width', 'Width', 24, 1, 2000),
        line('fill', 'Fill character', ' '),
        pick('align', 'Padding', 'end', 'start', 'center'),
    ),
)
add(
    'interleave',
    'Interleave Lines',
    'join',
    'Weave A and B one row at a time. Extra lines go at the end.',
    'a b',
    outputs='text count:number',
    fields=(SKIP,),
)
add(
    'hash',
    'Hash Text',
    'fingerprint',
    'Get a checksum to compare UTF-8 documents. Not for passwords.',
    outputs='text count:number',
    fields=(pick('algorithm', 'Checksum', 'sha256', 'sha1', 'md5'), flag('upper', 'Uppercase digits')),
)

group = 'Chat & data'
add('chat_input', 'Chat Input', 'chat', 'Pass just your latest message, not the whole conversation.', '')
add(
    'history',
    'Chat History',
    'history',
    'Keep selected replies in order. A limit counts user turns, not individual lines.',
    'greeting post',
    'history:history',
    (
        num('turns', 'Recent user turns • 0 = all', 0, 0, 5000),
        area('postMessage', 'After history'),
        pick('postRole', 'Post role', 'system', 'user', 'assistant'),
    ),
)
MODEL = (
    line('model', 'Model ID • blank = app default'),
    num('maxTokens', 'Output tokens • 0 = omit', 1200, 0, 1000000),
    line('temperature', 'Temperature • 0–2 or blank'),
    line('topP', 'Top P • 0–1 or blank'),
    line('seed', 'Request seed • optional integer'),
    area('stops', 'Stop sequences • up to four lines'),
    line('frequencyPenalty', 'Frequency penalty • −2 to 2'),
    line('presencePenalty', 'Presence penalty • −2 to 2'),
)
add(
    'llm',
    'LLM Request',
    'spark',
    'Ask a chat model. Only connected values and local request fields are sent after confirmation.',
    'system history:history user image:image prefill',
    'reply thinking',
    (
        *MODEL,
        area('system', 'System • when unwired'),
        area('prefill', 'Assistant prefill'),
        pick('tokenField', 'Token field', 'max_tokens', 'max_completion_tokens'),
        pick('reasoning', 'Reasoning', 'default', 'minimal', 'low', 'medium', 'high'),
        flag('jsonMode', 'JSON object response'),
        flag('stream', 'Stream the reply'),
        num('imageCount', 'Image inputs', 1, 1, 5),
        pick('imageRule', 'Image check', 'optional', 'all', 'distinct'),
        flag('imagesFirst', 'Images before text'),
        num('visionSize', 'Vision long side', 1536, 128, 4096),
    ),
)
add(
    'text_completion',
    'Text Completion',
    'text',
    'Continue a raw prompt with a compatible completions model, without a chat template.',
    'prompt suffix',
    'text logprobs',
    (
        *MODEL,
        area('suffix', 'Suffix • when unwired'),
        flag('echo', 'Include prompt in reply'),
        num('bestOf', 'Best of • may cost more', 1, 1, 16),
        num('logprobs', 'Log probabilities • −1 = off', -1, -1, 5),
        line('topK', 'Top K • optional'),
        line('minP', 'Min P • optional'),
        line('repetitionPenalty', 'Repetition penalty • optional'),
    ),
)
add(
    'return',
    'Return Chat Response',
    'send',
    'Send one text result back to this thread. Chat runs just the steps leading here.',
    outputs='',
)
add(
    'jsonfmt',
    'Format JSON',
    'braces',
    'Check JSON and reprint it neatly, or fit it on one line.',
    outputs='text items:number',
    fields=(
        pick('indent', 'Spaces • 0 = compact', 2, 4, 0),
        flag('sortKeys', 'Sort object keys'),
    ),
)
add(
    'jsonget',
    'JSON Extract',
    'braces',
    'Read nested values. For example, scenes[].title lists every title.',
    outputs='text found:number',
    fields=(
        line('path', 'Key path', 'items[].name'),
        pick('missing', 'Missing keys', 'stop', 'empty'),
        flag('jsonArrayLines', 'List the final array one item per line'),
        sep('\n'),
    ),
)
add(
    'mdtext',
    'Markdown to Text',
    'text',
    'Remove Markdown symbols for plain text. Links can keep their addresses.',
    outputs='text marks:number',
    fields=(flag('urls', 'Keep link addresses'), flag('bullets', 'Keep list bullets', True)),
)

group = 'Images'
add(
    'image',
    'Image Input',
    'image',
    'Choose or paste a picture. Resizing creates a smaller copy and removes embedded data.',
    '',
    'image:image caption',
    (
        Field('image', 'Source image', '', 'picture'),
        area('caption', 'Caption'),
        flag('required', 'Require a picture'),
        flag('resize', 'Resize down'),
        pick('resizeMode', 'Limit', 'longest', 'shortest', 'megapixels'),
        num('resizePixels', 'Pixels', 1536, 32, 8192),
        num('resizeMP', 'Megapixels', 1.0, 0.05, 16.0),
    ),
)
DIM = (num('width', 'Width', 1024, 64, 4096), num('height', 'Height', 1024, 64, 4096))
add(
    'size',
    'Size Pick',
    'size',
    'Choose one pair of dimensions to share between image generators.',
    '',
    'width:number height:number',
    DIM,
)
add(
    'postprocessing',
    'Postprocessing',
    'sliders',
    'Adjust colour, glow, detail and orientation locally. The original stays untouched.',
    'image:image',
    'image:image',
    (
        pick('rotate', 'Clockwise', 0, 90, 180, 270),
        flag('flipX', 'Flip horizontally'),
        flag('flipY', 'Flip vertically'),
        *(
            Field(
                k,
                v,
                0,
                'slider',
                low=0 if k in ('hdr', 'bloom') else -180 if k == 'hue' else -100,
                high=180 if k == 'hue' else 100,
            )
            for k, v in GRADES.items()
        ),
    ),
)
add(
    'read_metadata',
    'Read Metadata',
    'search',
    'Read embedded text and generation settings without changing the image.',
    'image:image',
    'prompt negative metadata',
)
add(
    'strip_metadata',
    'Remove Metadata',
    'cut',
    'Copy only visible pixels into a fresh PNG. This also removes card definitions.',
    'image:image',
    'image:image',
)
add(
    'display_image',
    'Display Image',
    'display',
    'Preview a picture in Gallery without saving it.',
    'image:image',
    '',
)
add(
    'save_image',
    'Save Image',
    'save',
    'Save a new PNG in images once the workflow succeeds.',
    'image:image',
    'image:image',
)

group = 'Generation'
add(
    'lora',
    'LoRA',
    'layers',
    'Suggest an adapter and optional trigger words to a compatible image worker.',
    '',
    'lora:lora',
    (
        line('name', 'LoRA name or ID'),
        flag('isVersion', 'Use version ID'),
        line('trigger', 'Trigger words'),
        num('model', 'Model strength', 1.0, -5, 5),
        num('clip', 'CLIP strength', 1.0, -5, 5),
        flag('enabled', 'Enabled', True),
    ),
)
for kind, title in [('anima', 'Anima Turbo'), ('krea', 'Krea 2 Turbo'), ('moss', 'MOSS-SFT')]:
    add(
        kind,
        title,
        'spark',
        'Request one image through AI Horde. Prompts go to outside workers; anonymous results are shared.',
        'text negative width:number height:number ' + ' '.join(f'lora{i}:lora' for i in range(1, 6)),
        'image:image seed',
        (
            *DIM,
            num('steps', 'Steps', 25 if kind == 'moss' else 8, 1, 150),
            num('cfg', 'Guidance', 2.5 if kind == 'moss' else 1.0, 0.0, 30.0),
            SEED,
            line('sampler', 'Sampler', 'er_sde'),
            flag('slow', 'Allow slower workers', True),
            flag('extraSlow', 'Allow extra slow workers'),
            flag('trusted', 'Trusted workers only'),
            flag('replaceUnsafe', 'Allow service prompt replacement', True),
            flag('downgrade', 'Allow downgrade', True),
            flag('anonymous', 'Use public anonymous queue', kind == 'moss'),
            flag('metadata', 'Write prompts and settings to PNG'),
        ),
    )

group = 'Cards & banks'
ST = (
    Field('image', 'Portrait', '', 'picture'),
    Field('stFields', 'Card definitions', {}, 'card'),
    flag('expanded', 'Show all 17 fields on canvas'),
)
add(
    'read_st_card',
    'Read ST Card',
    'cards',
    'Read a SillyTavern PNG or JSON. Each field has its own output so only the details you wire are used.',
    'image:image',
    ' '.join(CARD) + ' image:image',
    ST,
)
add(
    'write_st_card',
    'Write ST Card',
    'cards',
    'Embed the portrait and separate definitions as a new V2 + V3 PNG. Wires override local fields.',
    'image:image ' + ' '.join(CARD),
    'image:image',
    ST,
)
ROLE_PATTERN = """Play {name}. Stay in character and never write dialogue for {{user}}.

{description}

Personality: {personality}
Scene: {scenario}
Dialogue examples:
{mes_example}

{system_prompt}"""
add(
    'character',
    'Character Prompt',
    'person',
    'Format only the card fields you selected. The greeting starts the thread; post instructions follow the conversation.',
    ' '.join(CARD),
    'system greeting post',
    (
        area('pattern', 'System template • {field} inserts a wired field', ROLE_PATTERN),
        line('userName', 'Your name', 'Listener'),
        num('greetingIndex', 'Opening • 0 = first, 1+ = alternate', 0, 0, 500),
        flag('usePost', 'Use wired post-history instructions', True),
        flag('expanded', 'Show all 17 fields on canvas'),
    ),
)
add(
    'wildcards_read',
    'Read Wildcards Bank',
    'tree',
    'Turn all lists in a bank into one labelled document for review.',
    '',
    'text files:number',
    (BANK,),
)
add(
    'wildcards_write',
    'Write Wildcards Bank',
    'tree',
    'Prepare a bank update. Nothing changes until you review and approve the differences.',
    'text',
    'report files:number deleted:number',
    (BANK, flag('allowDelete', 'Allow explicit deletion markers')),
)


def defaults(kind):
    return {f.key: deepcopy(f.default) for f in CAT[kind].fields}


def ports(node, output=False, compact=False):
    kind = node['kind']
    spec = CAT[kind]
    result = dict(spec.outputs if output else spec.inputs)
    if kind == 'combine' and not output:
        return {r['id']: 'text' for r in node['entries']}
    if kind == 'xml' and output:
        return dict.fromkeys(node['tags'], 'text')
    if kind == 'llm' and not output:
        result.update({f'image{i}': 'image' for i in range(2, node['imageCount'] + 1)})
    if compact and kind in ('read_st_card', 'write_st_card', 'character') and not node['expanded']:
        result = {k: v for k, v in result.items() if k not in CARD or k in list(CARD)[:10]}
    return result


def port_title(key):
    return PORT_TITLES.get(key, key.replace('_', ' ').capitalize())
