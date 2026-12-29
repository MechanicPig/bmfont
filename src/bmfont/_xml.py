"""AngelCode BMFont XML records and their mapping to the editable model."""

import re
from collections.abc import Callable, Generator, Iterator
from contextlib import contextmanager
from operator import index
from xml.etree import ElementTree as ET

from .model import Channel, ChannelContent, Font, FontInfo, FontLayout, Glyph

_INVALID_XML = re.compile(r'[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]')


def _integer(value: str) -> int:
    value = value.strip()
    if not value.isascii() or '_' in value:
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


def _take[T](attrs: dict[str, str], name: str, convert: Callable[[str], T] = _integer) -> T:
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
            _take(attrs, 'count')
    for node in section:
        if node.tag != tag:
            raise ValueError(f'Unexpected <{node.tag}> in <{section.tag}>')
        yield node


def _info(node: ET.Element) -> FontInfo:
    with _attributes(node) as attrs:
        return FontInfo(
            face=attrs.pop('face'),
            size=_take(attrs, 'size'),
            bold=_take(attrs, 'bold', _boolean),
            italic=_take(attrs, 'italic', _boolean),
            charset=attrs.pop('charset'),
            unicode=_take(attrs, 'unicode', _boolean),
            height_percent=_take(attrs, 'stretchH'),
            smooth=_take(attrs, 'smooth', _boolean),
            aa=_take(attrs, 'aa'),
            padding=_take(attrs, 'padding', _padding),
            spacing=_take(attrs, 'spacing', _spacing),
            # libGDX's BitmapFontWriter omits outline from its XML output.
            outline=_take(attrs, 'outline') if 'outline' in attrs else 0,
        )


def _layout(node: ET.Element) -> FontLayout:
    with _attributes(node) as attrs:
        _take(attrs, 'pages')
        return FontLayout(
            line_height=_take(attrs, 'lineHeight'),
            baseline=_take(attrs, 'base'),
            page_width=_take(attrs, 'scaleW'),
            page_height=_take(attrs, 'scaleH'),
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
            page = _take(attrs, 'id')
            if page != i:
                raise ValueError(f'Expected id={i}, got {page}')
            font.pages.append(attrs.pop('file'))

    for i, node in enumerate(_iter_records(sections['chars'], 'char')):
        with _attributes(node, i) as attrs:
            code = _take(attrs, 'id')
            if code in font.chars:
                raise ValueError(f'Duplicate character id={code}')
            font.chars[code] = Glyph(
                x=_take(attrs, 'x'),
                y=_take(attrs, 'y'),
                width=_take(attrs, 'width'),
                height=_take(attrs, 'height'),
                x_offset=_take(attrs, 'xoffset'),
                y_offset=_take(attrs, 'yoffset'),
                x_advance=_take(attrs, 'xadvance'),
                page=_take(attrs, 'page'),
                channel=_take(attrs, 'chnl', _channel),
            )

    if 'kernings' in sections:
        for i, node in enumerate(_iter_records(sections['kernings'], 'kerning')):
            with _attributes(node, i) as attrs:
                pair = _take(attrs, 'first'), _take(attrs, 'second')
                if pair in font.kernings:
                    raise ValueError(f'Duplicate kerning pair {pair}')
                font.kernings[pair] = _take(attrs, 'amount')
    return font


def _text(value: str, field: str) -> str:
    # ElementTree escapes markup, but will serialize characters forbidden by XML 1.0.
    if match := _INVALID_XML.search(value):
        raise ValueError(f'Invalid XML character U+{ord(match[0]):04X} in {field}')
    return value


def _decimal(value: int) -> str:
    return str(index(value))


def encode(font: Font) -> bytes:
    """Emit the complete descriptor with derived counts and sequential page IDs."""
    root = ET.Element('font')
    info = font.info
    ET.SubElement(
        root,
        'info',
        face=_text(info.face, 'info.face'),
        size=_decimal(info.size),
        bold=_decimal(info.bold),
        italic=_decimal(info.italic),
        charset=_text(info.charset, 'info.charset'),
        unicode=_decimal(info.unicode),
        stretchH=_decimal(info.height_percent),
        smooth=_decimal(info.smooth),
        aa=_decimal(info.aa),
        padding=','.join(map(_decimal, info.padding)),
        spacing=','.join(map(_decimal, info.spacing)),
        outline=_decimal(info.outline),
    )
    layout = font.layout
    ET.SubElement(
        root,
        'common',
        lineHeight=_decimal(layout.line_height),
        base=_decimal(layout.baseline),
        scaleW=_decimal(layout.page_width),
        scaleH=_decimal(layout.page_height),
        pages=_decimal(len(font.pages)),
        packed=_decimal(layout.packed),
        alphaChnl=_decimal(layout.alpha.value),
        redChnl=_decimal(layout.red.value),
        greenChnl=_decimal(layout.green.value),
        blueChnl=_decimal(layout.blue.value),
    )
    pages = ET.SubElement(root, 'pages')
    for i, name in enumerate(font.pages):
        ET.SubElement(pages, 'page', id=_decimal(i), file=_text(name, f'page[{i}].file'))
    chars = ET.SubElement(root, 'chars', count=_decimal(len(font.chars)))
    for code, glyph in font.chars.items():
        ET.SubElement(
            chars,
            'char',
            id=_decimal(code),
            x=_decimal(glyph.x),
            y=_decimal(glyph.y),
            width=_decimal(glyph.width),
            height=_decimal(glyph.height),
            xoffset=_decimal(glyph.x_offset),
            yoffset=_decimal(glyph.y_offset),
            xadvance=_decimal(glyph.x_advance),
            page=_decimal(glyph.page),
            chnl=_decimal(glyph.channel.value),
        )
    if font.kernings:
        kernings = ET.SubElement(root, 'kernings', count=_decimal(len(font.kernings)))
        for (first, second), amount in font.kernings.items():
            ET.SubElement(
                kernings,
                'kerning',
                first=_decimal(first),
                second=_decimal(second),
                amount=_decimal(amount),
            )
    ET.indent(root)
    return ET.tostring(root, encoding='utf-8', xml_declaration=True)
