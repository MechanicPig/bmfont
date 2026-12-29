"""Map the fields shared by AngelCode text and XML records to the font model."""

import operator as op
from collections.abc import Callable, Generator, Iterable, Iterator, Mapping
from contextlib import contextmanager

from .model import Channel, ChannelContent, FontInfo, FontLayout, Glyph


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
def attributes(path: str, attrs: dict[str, str]) -> Generator[dict[str, str]]:
    """Consume one record, reporting missing, malformed or unused fields at its source."""
    try:
        yield attrs
    except KeyError as error:
        raise ValueError(f'Missing {path}.{error.args[0]}') from error
    except ValueError as error:
        raise ValueError(f'{path}: {error}') from error
    if attrs:
        raise ValueError(f'Unknown attribute {path}.{next(iter(attrs))}')


def check_count(attrs: dict[str, str]) -> None:
    # Counts can be stale. Check the syntax and consume every actual record.
    _take(attrs, 'count')


def read_info(attrs: dict[str, str]) -> FontInfo:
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
        # libGDX's BitmapFontWriter omits outline from its output.
        outline=_take(attrs, 'outline') if 'outline' in attrs else 0,
    )


def read_layout(attrs: dict[str, str]) -> FontLayout:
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


def add_page(pages: list[str], attrs: dict[str, str]) -> None:
    page = _take(attrs, 'id')
    if page != len(pages):
        raise ValueError(f'Expected id={len(pages)}, got {page}')
    pages.append(attrs.pop('file'))


def add_char(chars: dict[int, Glyph], attrs: dict[str, str]) -> None:
    code = _take(attrs, 'id')
    if code in chars:
        raise ValueError(f'Duplicate character id={code}')
    chars[code] = Glyph(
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


def add_kerning(kernings: dict[tuple[int, int], int], attrs: dict[str, str]) -> None:
    pair = _take(attrs, 'first'), _take(attrs, 'second')
    if pair in kernings:
        raise ValueError(f'Duplicate kerning pair {pair}')
    kernings[pair] = _take(attrs, 'amount')


def _decimal(value: int) -> str:
    return str(op.index(value))


# The text writer quotes the value, while XML only checks it. The field path identifies errors.
type _RenderString = Callable[[str, str], str]


def info_attrs(info: FontInfo, render_string: _RenderString) -> dict[str, str]:
    if info.fixed_height:
        raise ValueError('Only binary BMFont can represent fixed_height=True')
    # str subclasses (notably mixed-in enums) may override their display text.
    return dict(
        face=render_string(str.__str__(info.face), 'info.face'),
        size=_decimal(info.size),
        bold=_decimal(info.bold),
        italic=_decimal(info.italic),
        charset=render_string(str.__str__(info.charset), 'info.charset'),
        unicode=_decimal(info.unicode),
        stretchH=_decimal(info.height_percent),
        smooth=_decimal(info.smooth),
        aa=_decimal(info.aa),
        padding=','.join(map(_decimal, info.padding)),
        spacing=','.join(map(_decimal, info.spacing)),
        outline=_decimal(info.outline),
    )


def common_attrs(layout: FontLayout, page_count: int) -> dict[str, str]:
    return dict(
        lineHeight=_decimal(layout.line_height),
        base=_decimal(layout.baseline),
        scaleW=_decimal(layout.page_width),
        scaleH=_decimal(layout.page_height),
        pages=_decimal(page_count),
        packed=_decimal(layout.packed),
        alphaChnl=_decimal(layout.alpha.value),
        redChnl=_decimal(layout.red.value),
        greenChnl=_decimal(layout.green.value),
        blueChnl=_decimal(layout.blue.value),
    )


def iter_page_attrs(pages: Iterable[str], render_string: _RenderString) -> Iterator[dict[str, str]]:
    """Yield one page record per filename, using its position as the page ID."""
    for i, name in enumerate(pages):
        yield {'id': _decimal(i), 'file': render_string(str.__str__(name), f'page[{i}].file')}


def iter_char_attrs(chars: Mapping[int, Glyph]) -> Iterator[dict[str, str]]:
    """Yield one char record combining each character ID with its glyph fields."""
    for code, glyph in chars.items():
        yield dict(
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


def iter_kerning_attrs(kernings: Mapping[tuple[int, int], int]) -> Iterator[dict[str, str]]:
    """Yield first, second and amount for each declared kerning pair."""
    for (first, second), amount in kernings.items():
        yield {'first': _decimal(first), 'second': _decimal(second), 'amount': _decimal(amount)}
