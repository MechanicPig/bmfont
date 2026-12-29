"""Read and write AngelCode BMFont XML descriptors."""

import re
from codecs import BOM_UTF8, lookup
from collections.abc import Iterator
from contextlib import AbstractContextManager
from xml.etree import ElementTree as ET

from ._attrs import (
    attributes,
    char_attrs,
    check_count,
    common_attrs,
    info_attrs,
    kerning_attrs,
    page_attrs,
    read_char,
    read_info,
    read_kerning,
    read_layout,
    read_page,
)
from ._records import add_char, add_kerning, add_page
from .model import FontData, Glyph

_INVALID_XML = re.compile(r'[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]')


def _node_attrs(
    node: ET.Element, index: int | None = None
) -> AbstractContextManager[dict[str, str]]:
    path = node.tag if index is None else f'{node.tag}[{index}]'
    if node.text and node.text.strip():
        raise ValueError(f'Unexpected text in {path}')
    if node.tail and node.tail.strip():
        raise ValueError(f'Unexpected text after {path}')
    if len(node) and node.tag not in ('font', 'pages', 'chars', 'kernings'):
        raise ValueError(f'Unexpected <{node[0].tag}> in {path}')
    return attributes(path, node.attrib)


def _sections(root: ET.Element) -> dict[str, ET.Element]:
    if root.tag != 'font':
        raise ValueError(f'Expected <font>, got <{root.tag}>')
    required = ('info', 'common', 'pages', 'chars')
    sections: dict[str, ET.Element] = {}
    with _node_attrs(root):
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
    with _node_attrs(section) as attrs:
        if tag != 'page':
            check_count(attrs)
    for node in section:
        if node.tag != tag:
            raise ValueError(f'Unexpected <{node.tag}> in <{section.tag}>')
        yield node


def decode[F: FontData](cls: type[F], data: bytes | str) -> F:
    """Read the declared values without forcing a possibly broken layout to validate."""
    try:
        root = ET.fromstring(data)
    except (ET.ParseError, LookupError, ValueError) as error:
        raise ValueError(f'Invalid BMFont XML: {error}') from error

    sections = _sections(root)
    with _node_attrs(sections['info']) as attrs:
        info = read_info(attrs)
    with _node_attrs(sections['common']) as attrs:
        layout = read_layout(attrs)

    pages: list[str] = []
    chars: dict[int, Glyph] = {}
    kernings: dict[tuple[int, int], int] = {}
    for i, node in enumerate(_iter_records(sections['pages'], 'page')):
        with _node_attrs(node, i) as attrs:
            page_id, filename = read_page(attrs)
            add_page(pages, page_id, filename)
    for i, node in enumerate(_iter_records(sections['chars'], 'char')):
        with _node_attrs(node, i) as attrs:
            code, glyph = read_char(attrs)
            add_char(chars, code, glyph)
    if 'kernings' in sections:
        for i, node in enumerate(_iter_records(sections['kernings'], 'kerning')):
            with _node_attrs(node, i) as attrs:
                pair, amount = read_kerning(attrs)
                add_kerning(kernings, pair, amount)
    return cls(info, layout, pages=pages, chars=chars, kernings=kernings)


def _string(value: str, field: str) -> str:
    # ElementTree escapes markup, but will serialize characters forbidden by XML 1.0.
    if match := _INVALID_XML.search(value):
        raise ValueError(f'Invalid XML character U+{ord(match[0]):04X} in {field}')
    return value


def encode(font: FontData, encoding: str) -> bytes:
    """Emit the complete descriptor with derived counts and sequential page IDs."""
    encoding = lookup(encoding).name
    root = ET.Element('font')
    ET.SubElement(root, 'info', info_attrs(font.info, _string))
    ET.SubElement(root, 'common', common_attrs(font.layout, len(font.pages)))
    pages = ET.SubElement(root, 'pages')
    for page_id, filename in enumerate(font.pages):
        ET.SubElement(pages, 'page', page_attrs(page_id, filename, _string))
    chars = ET.SubElement(root, 'chars', count=str(len(font.chars)))
    for code, glyph in font.chars.items():
        ET.SubElement(chars, 'char', char_attrs(code, glyph))
    if font.kernings:
        kernings = ET.SubElement(root, 'kernings', count=str(len(font.kernings)))
        for pair, amount in font.kernings.items():
            ET.SubElement(kernings, 'kerning', kerning_attrs(pair, amount))
    ET.indent(root)
    if encoding == 'utf-8-sig':
        # The BOM is separate from the encoding name in the XML declaration.
        return BOM_UTF8 + ET.tostring(root, encoding='utf-8', xml_declaration=True)
    return ET.tostring(root, encoding=encoding, xml_declaration=True)
