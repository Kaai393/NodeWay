"""Small, non-navigable Markdown subset for chat. Never pass provider HTML to Qt."""

from __future__ import annotations

import re
from html import escape

from markdown_it import MarkdownIt

MARKS = re.compile(r'[*`_~]|^\s*(?:[-+>] |#{1,6} |\d+\. )|\]\(', re.M)
PARSER = MarkdownIt('commonmark', {'html': False, 'linkify': False}).enable('strikethrough')


def literal(s):
    # Very long identifiers and URLs still wrap on a narrow panel.
    text = re.sub(r'([^\s]{32})(?=\S)', r'\1' + '\u200b', s)
    return escape(text, quote=True).replace('\n', '<br>')


def readable(s):
    """Emit only literal text and a fixed set of presentation tags, without resources."""
    blocks = []
    lead = ''
    number = None
    heading = False
    for block in PARSER.parse(s):
        kind = block.type
        if kind == 'ordered_list_open':
            number = block.attrGet('start') or 1
        if kind == 'ordered_list_close':
            number = None
        if kind == 'list_item_open':
            if number is None:
                lead = '• '
            else:
                lead = f'{number}. '
                number += 1
        if kind == 'blockquote_open':
            lead = '│  '
        if kind == 'heading_open':
            heading = True
        if kind in ('fence', 'code_block'):
            code = literal(block.content.rstrip('\n')).replace('  ', '&nbsp; ')
            blocks.append('<span style="font-family:monospace; color:#bdefff;">' + code + '</span>')
        if kind != 'inline':
            continue
        parts = [lead]
        lead = ''
        for token in block.children or []:
            if token.type == 'text':
                parts.append(literal(token.content))
            elif token.type in ('hardbreak', 'softbreak'):
                parts.append('<br>')
            elif token.type == 'code_inline':
                parts.append('<tt>' + literal(token.content) + '</tt>')
            elif token.type == 'image':
                parts.append('[Image: ' + literal(token.content) + ']')
            elif token.tag in ('em', 'strong', 's'):
                parts.append('<' + ('/' if token.nesting < 0 else '') + token.tag + '>')
        line = ''.join(parts)
        blocks.append('<b>' + line + '</b>' if heading else line)
        heading = False
    return '<br>'.join(blocks)
