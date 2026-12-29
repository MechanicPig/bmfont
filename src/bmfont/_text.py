"""AngelCode's line-oriented text format. Backslashes in quoted names are literal."""

import re
from codecs import iterencode
from collections.abc import Callable, Iterator
from io import BytesIO, StringIO

from . import _records
from .model import Font, Glyph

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
    with _records.attributes(f'line {lineno}: {tag}', attrs):
        return parse(attrs)


def decode[F: Font](cls: type[F], data: bytes | str) -> F:
    """Read the two headers, pages, characters and optional kerning pairs in order."""
    text = data.decode('utf-8-sig') if isinstance(data, bytes) else data
    rows = _iter_rows(text)
    info = _header(rows, 'info', _records.read_info)
    layout = _header(rows, 'common', _records.read_layout)

    pages: list[str] = []
    chars: dict[int, Glyph] = {}
    kernings: dict[tuple[int, int], int] = {}
    section = 'pages'
    for lineno, tag, attrs in rows:
        with _records.attributes(f'line {lineno}: {tag}', attrs):
            match section, tag:
                case 'pages', 'page':
                    _records.add_page(pages, attrs)
                case ('pages', 'chars') | ('chars', 'kernings'):
                    _records.check_count(attrs)
                    section = tag
                case 'chars', 'char':
                    _records.add_char(chars, attrs)
                case 'kernings', 'kerning':
                    _records.add_kerning(kernings, attrs)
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


def _iter_lines(font: Font) -> Iterator[str]:
    yield _line('info', _records.info_attrs(font.info, _quote))
    yield _line('common', _records.common_attrs(font))
    for attrs in _records.iter_pages(font, _quote):
        yield _line('page', attrs)
    yield _line('chars', {'count': str(len(font.chars))})
    for attrs in _records.iter_chars(font):
        yield _line('char', attrs)
    if font.kernings:
        yield _line('kernings', {'count': str(len(font.kernings))})
        for attrs in _records.iter_kernings(font):
            yield _line('kerning', attrs)


def encode(font: Font, encoding: str) -> bytes:
    """Use a single encoder across records, including for encodings with a BOM."""
    out = BytesIO()
    out.writelines(iterencode(_iter_lines(font), encoding))
    return out.getvalue()
