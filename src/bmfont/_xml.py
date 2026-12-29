"""AngelCode BMFont XML records and their mapping to the editable model."""

import re
from collections.abc import Callable, Generator, Iterator
from contextlib import contextmanager
from xml.etree import ElementTree as ET

from .model import Channel, ChannelContent, Font, FontInfo, FontLayout, Glyph

_INTEGER = re.compile(r'[+-]?[0-9]+')
_INVALID_XML = re.compile(r'[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]')


def _integer(value: str) -> int:
    if not _INTEGER.fullmatch(value.strip()):
        raise ValueError('expected a decimal integer')
    return int(value)


def _boolean(value: str) -> bool:
    if value not in ('0', '1'):
        raise ValueError('expected 0 or 1')
    return value == '1'


def _padding(value: str) -> tuple[int, int, int, int]:
    top, right, bottom, left = map(_integer, value.split(','))
    return top, right, bottom, left


def _spacing(value: str) -> tuple[int, int]:
    horizontal, vertical = map(_integer, value.split(','))
    return horizontal, vertical


def _content(value: str) -> ChannelContent:
    return ChannelContent(_integer(value))


def _channel(value: str) -> Channel:
    mask = _integer(value)
    # Flag interprets negative numbers as complements and would change the value.
    if mask < 0:
        raise ValueError('expected a nonnegative channel mask')
    return Channel(mask)


def _take[T](attrs: dict[str, str], name: str, convert: Callable[[str], T]) -> T:
    value = attrs.pop(name)
    try:
        return convert(value)
    except ValueError as error:
        raise ValueError(f'Invalid {name}={value!r}: {error}') from error


@contextmanager
def _attributes(node: ET.Element, index: int | None = None) -> Generator[dict[str, str]]:
    """Consume the private tree's attributes so any unmodelled fields remain visible."""
    path = node.tag if index is None else f'{node.tag}[{index}]'
    if node.text and node.text.strip():
        raise ValueError(f'Unexpected text in {path}')
    if node.tail and node.tail.strip():
        raise ValueError(f'Unexpected text after {path}')
    if len(node) and node.tag not in ('font', 'pages', 'chars', 'kernings'):
        raise ValueError(f'Unexpected <{node[0].tag}> in {path}')
    try:
        yield node.attrib
    except KeyError as error:
        raise ValueError(f'Missing {path}.{error.args[0]}') from error
    except ValueError as error:
        raise ValueError(f'{path}: {error}') from error
    if node.attrib:
        raise ValueError(f'Unknown attribute {path}.{next(iter(node.attrib))}')


def _sections(root: ET.Element) -> dict[str, ET.Element]:
    if root.tag != 'font':
        raise ValueError(f'Expected <font>, got <{root.tag}>')
    required = ('info', 'common', 'pages', 'chars')
    sections: dict[str, ET.Element] = {}
    with _attributes(root):
        for node in root:
            if node.tag not in required and node.tag != 'kernings':
                raise ValueError(f'Unknown section <{node.tag}> in <font>')
            if node.tag in sections:
                raise ValueError(f'Duplicate <{node.tag}> section')
            sections[node.tag] = node
    for tag in required:
        if tag not in sections:
            raise ValueError(f'Missing <{tag}> section')
    return sections


def _iter_records(section: ET.Element, tag: str) -> Iterator[ET.Element]:
    with _attributes(section) as attrs:
        if tag != 'page':
            # Counts can be stale. Check their syntax and consume every actual record.
            _take(attrs, 'count', _integer)
    for node in section:
        if node.tag != tag:
            raise ValueError(f'Unexpected <{node.tag}> in <{section.tag}>')
        yield node


def _info(node: ET.Element) -> FontInfo:
    with _attributes(node) as attrs:
        return FontInfo(
            face=attrs.pop('face'),
            size=_take(attrs, 'size', _integer),
            bold=_take(attrs, 'bold', _boolean),
            italic=_take(attrs, 'italic', _boolean),
            charset=attrs.pop('charset'),
            unicode=_take(attrs, 'unicode', _boolean),
            height_percent=_take(attrs, 'stretchH', _integer),
            smooth=_take(attrs, 'smooth', _boolean),
            aa=_take(attrs, 'aa', _integer),
            padding=_take(attrs, 'padding', _padding),
            spacing=_take(attrs, 'spacing', _spacing),
            # libGDX's BitmapFontWriter omits outline from its XML output.
            outline=_take(attrs, 'outline', _integer) if 'outline' in attrs else 0,
        )


def _layout(node: ET.Element) -> FontLayout:
    with _attributes(node) as attrs:
        _take(attrs, 'pages', _integer)
        return FontLayout(
            line_height=_take(attrs, 'lineHeight', _integer),
            baseline=_take(attrs, 'base', _integer),
            page_width=_take(attrs, 'scaleW', _integer),
            page_height=_take(attrs, 'scaleH', _integer),
            packed=_take(attrs, 'packed', _boolean),
            alpha=_take(attrs, 'alphaChnl', _content),
            red=_take(attrs, 'redChnl', _content),
            green=_take(attrs, 'greenChnl', _content),
            blue=_take(attrs, 'blueChnl', _content),
        )


def decode(data: bytes | str) -> Font:
    """Read the declared values without forcing a possibly broken layout to validate."""
    try:
        root = ET.fromstring(data)
    except (ET.ParseError, LookupError, ValueError) as error:
        raise ValueError(f'Invalid BMFont XML: {error}') from error

    sections = _sections(root)
    font = Font(_info(sections['info']), _layout(sections['common']))
    for i, node in enumerate(_iter_records(sections['pages'], 'page')):
        with _attributes(node, i) as attrs:
            page = _take(attrs, 'id', _integer)
            if page != i:
                raise ValueError(f'Expected id={i}, got {page}')
            font.pages.append(attrs.pop('file'))

    for i, node in enumerate(_iter_records(sections['chars'], 'char')):
        with _attributes(node, i) as attrs:
            code = _take(attrs, 'id', _integer)
            if code in font.chars:
                raise ValueError(f'Duplicate character id={code}')
            font.chars[code] = Glyph(
                x=_take(attrs, 'x', _integer),
                y=_take(attrs, 'y', _integer),
                width=_take(attrs, 'width', _integer),
                height=_take(attrs, 'height', _integer),
                x_offset=_take(attrs, 'xoffset', _integer),
                y_offset=_take(attrs, 'yoffset', _integer),
                x_advance=_take(attrs, 'xadvance', _integer),
                page=_take(attrs, 'page', _integer),
                channel=_take(attrs, 'chnl', _channel),
            )

    if 'kernings' in sections:
        for i, node in enumerate(_iter_records(sections['kernings'], 'kerning')):
            with _attributes(node, i) as attrs:
                pair = _take(attrs, 'first', _integer), _take(attrs, 'second', _integer)
                if pair in font.kernings:
                    raise ValueError(f'Duplicate kerning pair {pair}')
                font.kernings[pair] = _take(attrs, 'amount', _integer)
    return font


def _text(value: str, field: str) -> str:
    # ElementTree escapes markup, but will serialize characters forbidden by XML 1.0.
    if match := _INVALID_XML.search(value):
        raise ValueError(f'Invalid XML character U+{ord(match[0]):04X} in {field}')
    return value


def encode(font: Font) -> bytes:
    """Emit the complete descriptor with derived counts and sequential page IDs."""
    root = ET.Element('font')
    info = font.info
    ET.SubElement(
        root,
        'info',
        face=_text(info.face, 'info.face'),
        size=str(info.size),
        bold=str(int(info.bold)),
        italic=str(int(info.italic)),
        charset=_text(info.charset, 'info.charset'),
        unicode=str(int(info.unicode)),
        stretchH=str(info.height_percent),
        smooth=str(int(info.smooth)),
        aa=str(info.aa),
        padding=','.join(map(str, info.padding)),
        spacing=','.join(map(str, info.spacing)),
        outline=str(info.outline),
    )
    layout = font.layout
    ET.SubElement(
        root,
        'common',
        lineHeight=str(layout.line_height),
        base=str(layout.baseline),
        scaleW=str(layout.page_width),
        scaleH=str(layout.page_height),
        pages=str(len(font.pages)),
        packed=str(int(layout.packed)),
        alphaChnl=str(layout.alpha.value),
        redChnl=str(layout.red.value),
        greenChnl=str(layout.green.value),
        blueChnl=str(layout.blue.value),
    )
    pages = ET.SubElement(root, 'pages')
    for i, name in enumerate(font.pages):
        ET.SubElement(pages, 'page', id=str(i), file=_text(name, f'page[{i}].file'))
    chars = ET.SubElement(root, 'chars', count=str(len(font.chars)))
    for code, glyph in font.chars.items():
        ET.SubElement(
            chars,
            'char',
            id=str(code),
            x=str(glyph.x),
            y=str(glyph.y),
            width=str(glyph.width),
            height=str(glyph.height),
            xoffset=str(glyph.x_offset),
            yoffset=str(glyph.y_offset),
            xadvance=str(glyph.x_advance),
            page=str(glyph.page),
            chnl=str(glyph.channel.value),
        )
    if font.kernings:
        kernings = ET.SubElement(root, 'kernings', count=str(len(font.kernings)))
        for (first, second), amount in font.kernings.items():
            ET.SubElement(
                kernings, 'kerning', first=str(first), second=str(second), amount=str(amount)
            )
    ET.indent(root)
    return ET.tostring(root, encoding='utf-8', xml_declaration=True)
