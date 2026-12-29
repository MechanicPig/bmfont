"""AngelCode's line-oriented text format. Backslashes in quoted names are literal."""

import re
from codecs import iterencode
from collections.abc import Callable, Iterator
from io import BytesIO, StringIO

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

_FIELD = re.compile(r'(\w+)[ \t]*=[ \t]*("[^"]*"|[^ \t"=]+)(?:[ \t]+|$)', re.ASCII)
_UNQUOTABLE = re.compile(r'["\r\n\0\ud800-\udfff]')
type _Rows = Iterator[tuple[int, str, dict[str, str]]]


def _iter_rows(text: str) -> _Rows:
    for lineno, line in enumerate(StringIO(text, newline=None), 1):
        line = line.strip()
        if not line:
            continue
        if '\0' in line:
            raise ValueError(f'Unexpected NUL on line {lineno}')
        parts = line.split(maxsplit=1)
        fields = parts[1] if len(parts) > 1 else ''
        attrs: dict[str, str] = {}
        pos = 0
        while pos < len(fields):
            match = _FIELD.match(fields, pos)
            if match is None:
                raise ValueError(
                    f'Invalid attribute on line {lineno} at {fields[pos : pos + 32]!r}'
                )
            name, value = match.groups()
            if name in attrs:
                raise ValueError(f'Duplicate attribute {name} on line {lineno}')
            attrs[name] = value[1:-1] if value.startswith('"') else value
            pos = match.end()
        yield lineno, parts[0], attrs


def _header[T](rows: _Rows, expected: str, parse: Callable[[dict[str, str]], T]) -> T:
    try:
        lineno, tag, attrs = next(rows)
    except StopIteration:
        raise ValueError(f'Missing {expected} record') from None
    if tag != expected:
        raise ValueError(f'Expected {expected} on line {lineno}, got {tag}')
    with attributes(f'line {lineno}: {tag}', attrs):
        return parse(attrs)


def decode[F: FontData](cls: type[F], data: bytes | str) -> F:
    """Read the two headers, pages, characters and optional kerning pairs in order."""
    text = data.decode('utf-8-sig') if isinstance(data, bytes) else data
    rows = _iter_rows(text)
    info = _header(rows, 'info', read_info)
    layout = _header(rows, 'common', read_layout)

    pages: list[str] = []
    chars: dict[int, Glyph] = {}
    kernings: dict[tuple[int, int], int] = {}
    section = 'pages'
    for lineno, tag, attrs in rows:
        with attributes(f'line {lineno}: {tag}', attrs):
            match section, tag:
                case 'pages', 'page':
                    page_id, filename = read_page(attrs)
                    add_page(pages, page_id, filename)
                case ('pages', 'chars') | ('chars', 'kernings'):
                    check_count(attrs)
                    section = tag
                case 'chars', 'char':
                    code, glyph = read_char(attrs)
                    add_char(chars, code, glyph)
                case 'kernings', 'kerning':
                    pair, amount = read_kerning(attrs)
                    add_kerning(kernings, pair, amount)
                case _:
                    raise ValueError(f'Unexpected record in {section} section')
    if section == 'pages':
        raise ValueError('Missing chars record')
    return cls(info, layout, pages=pages, chars=chars, kernings=kernings)


def _quote(value: str, field: str) -> str:
    # The format has no escape syntax for embedded quotes or line breaks.
    if match := _UNQUOTABLE.search(value):
        raise ValueError(f'Cannot represent U+{ord(match[0]):04X} in {field} in BMFont text')
    return f'"{value}"'


def _line(tag: str, attrs: dict[str, str]) -> str:
    fields = ' '.join(f'{name}={value}' for name, value in attrs.items())
    return f'{tag} {fields}\r\n'


def _iter_lines(font: FontData) -> Iterator[str]:
    yield _line('info', info_attrs(font.info, _quote))
    yield _line('common', common_attrs(font.layout, len(font.pages)))
    for page_id, filename in enumerate(font.pages):
        yield _line('page', page_attrs(page_id, filename, _quote))
    yield _line('chars', {'count': str(len(font.chars))})
    for code, glyph in font.chars.items():
        yield _line('char', char_attrs(code, glyph))
    if font.kernings:
        yield _line('kernings', {'count': str(len(font.kernings))})
        for pair, amount in font.kernings.items():
            yield _line('kerning', kerning_attrs(pair, amount))


def encode(font: FontData, encoding: str) -> bytes:
    """Use a single encoder across records, including for encodings with a BOM."""
    out = BytesIO()
    out.writelines(iterencode(_iter_lines(font), encoding))
    return out.getvalue()
