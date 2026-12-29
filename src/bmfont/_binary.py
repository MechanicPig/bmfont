"""AngelCode BMFont binary v3, with little-endian fields and unpadded blocks.

https://www.angelcode.com/products/bmfont/doc/file_format.html
"""

from collections.abc import Iterable
from enum import IntEnum
from io import BytesIO
from struct import Struct, error as StructError

from ._records import add_char, add_kerning
from .model import Channel, ChannelContent, Font, FontInfo, FontLayout, Glyph

MAGIC = b'BMF'
_VERSION = 3
_HEADER = Struct('<BI')
# Each space-separated group corresponds to one line of the unpacking assignment.
_INFO = Struct('<h2B HB 4B 2B B')
_COMMON = Struct('<2H 3H B 4B')
_CHAR = Struct('<I 4H 3h 2B')
_KERNING = Struct('<IIh')


class _Block(IntEnum):
    INFO = 1
    COMMON = 2
    PAGES = 3
    CHARS = 4
    KERNINGS = 5


# The file format numbers bits from the most significant end of the byte.
_SMOOTH = 0x80
_UNICODE = 0x40
_ITALIC = 0x20
_BOLD = 0x10
_FIXED_HEIGHT = 0x08
_PACKED = 0x01
_MISSING_ID = 0xFFFFFFFF

# AngelCode's GetCharSetName in https://svn.code.sf.net/p/bmfont/code/trunk/source/unicode.cpp
_CHARSETS = {
    0: 'ANSI',
    1: 'DEFAULT',
    2: 'SYMBOL',
    77: 'MAC',
    128: 'SHIFTJIS',
    129: 'HANGUL',
    130: 'JOHAB',
    134: 'GB2312',
    136: 'CHINESEBIG5',
    161: 'GREEK',
    162: 'TURKISH',
    163: 'VIETNAMESE',
    177: 'HEBREW',
    178: 'ARABIC',
    186: 'BALTIC',
    204: 'RUSSIAN',
    222: 'THAI',
    238: 'EASTEUROPE',
    255: 'OEM',
}
_CHARSET_IDS = {name: code for code, name in _CHARSETS.items()}


def _blocks(data: bytes) -> dict[_Block, memoryview[int]]:
    if len(data) < 4 or not data.startswith(MAGIC):
        raise ValueError('Expected a BMF header and version byte')
    if data[3] != _VERSION:
        raise ValueError(f'Unsupported BMFont binary version {data[3]}')

    blocks: dict[_Block, memoryview[int]] = {}
    view = memoryview(data)
    pos = 4
    while pos < len(data):
        if len(data) - pos < _HEADER.size:
            raise ValueError(f'Truncated block header at offset {pos}')
        tag, size = _HEADER.unpack_from(view, pos)
        try:
            kind = _Block(tag)
        except ValueError as error:
            raise ValueError(f'Unknown block {tag} at offset {pos}') from error
        if kind in blocks:
            raise ValueError(f'Duplicate {kind.name} block')
        pos += _HEADER.size
        end = pos + size
        if end > len(data):
            raise ValueError(f'Truncated {kind.name} block at offset {pos}')
        blocks[kind] = view[pos:end]
        pos = end

    for kind in (_Block.INFO, _Block.COMMON, _Block.PAGES, _Block.CHARS):
        if kind not in blocks:
            raise ValueError(f'Missing {kind.name} block')
    return blocks


def _check_encoding(encoding: str) -> None:
    if '\0'.encode(encoding) != b'\0':
        raise ValueError(f'Binary names require a single NUL byte as terminator, got {encoding!r}')


def _check_name_lengths(names: list[bytes]) -> None:
    for i, name in enumerate(names):
        if len(name) != len(names[0]):
            raise ValueError(
                f'Binary page names must have equal encoded byte lengths. '
                f'pages[{i}] differs from pages[0]'
            )


def _read_names(block: memoryview[int], count: int, encoding: str) -> list[str]:
    names = bytes(block).split(b'\0', count)
    tail = names.pop()
    if tail or len(names) != count:
        raise ValueError(f'Expected {count} NUL-terminated names')
    _check_name_lengths(names)
    return [name.decode(encoding) for name in names]


def _encode_name(name: str, encoding: str) -> bytes:
    data = str.encode(name, encoding)
    if b'\0' in data:
        raise ValueError('NUL in binary name')
    return data + b'\0'


def _read_info(block: memoryview[int], encoding: str) -> FontInfo:
    if len(block) <= _INFO.size:
        raise ValueError('Incomplete info block')
    (
        size, flags, charset,
        height_percent, aa,
        top, right, bottom, left,
        spacing_x, spacing_y,
        outline,
    ) = _INFO.unpack_from(block)  # fmt: skip
    if flags & 0x07:
        raise ValueError('Reserved info flags must be zero')
    (face,) = _read_names(block[_INFO.size :], 1, encoding)
    unicode = bool(flags & _UNICODE)
    return FontInfo(
        face=face,
        size=size,
        bold=bool(flags & _BOLD),
        italic=bool(flags & _ITALIC),
        unicode=unicode,
        charset='' if unicode and charset == 0 else _CHARSETS.get(charset, str(charset)),
        height_percent=height_percent,
        smooth=bool(flags & _SMOOTH),
        aa=aa,
        padding=(top, right, bottom, left),
        spacing=(spacing_x, spacing_y),
        outline=outline,
        fixed_height=bool(flags & _FIXED_HEIGHT),
    )


def _channel_content(name: str, value: int) -> ChannelContent:
    try:
        return ChannelContent(value)
    except ValueError as error:
        raise ValueError(f'Invalid layout.{name}={value}') from error


def _read_common(block: memoryview[int]) -> tuple[FontLayout, int]:
    if len(block) != _COMMON.size:
        raise ValueError(f'Expected a {_COMMON.size}-byte common block, got {len(block)}')
    (
        line_height, baseline,
        page_width, page_height, page_count,
        flags,
        alpha, red, green, blue,
    ) = _COMMON.unpack(block)  # fmt: skip
    if flags & ~_PACKED:
        raise ValueError('Reserved common flags must be zero')
    layout = FontLayout(
        line_height=line_height,
        baseline=baseline,
        page_width=page_width,
        page_height=page_height,
        packed=bool(flags & _PACKED),
        alpha=_channel_content('alpha', alpha),
        red=_channel_content('red', red),
        green=_channel_content('green', green),
        blue=_channel_content('blue', blue),
    )
    return layout, page_count


def _read_id(code: int) -> int:
    return -1 if code == _MISSING_ID else code


def _read_chars(block: memoryview[int]) -> dict[int, Glyph]:
    if len(block) % _CHAR.size:
        raise ValueError('Incomplete character record')
    chars: dict[int, Glyph] = {}
    for record in _CHAR.iter_unpack(block):
        (
            raw_id,
            x, y, width, height,
            x_offset, y_offset, x_advance,
            page, mask,
        ) = record  # fmt: skip
        code = _read_id(raw_id)
        try:
            channel = Channel(mask)
        except ValueError as error:
            error.add_note(f'chars[{code}].channel')
            raise
        glyph = Glyph(
            x=x,
            y=y,
            width=width,
            height=height,
            x_offset=x_offset,
            y_offset=y_offset,
            x_advance=x_advance,
            page=page,
            channel=channel,
        )
        add_char(chars, code, glyph)
    return chars


def _read_kernings(block: memoryview[int]) -> dict[tuple[int, int], int]:
    if len(block) % _KERNING.size:
        raise ValueError('Incomplete kerning record')
    kernings: dict[tuple[int, int], int] = {}
    for first, second, amount in _KERNING.iter_unpack(block):
        pair = _read_id(first), _read_id(second)
        add_kerning(kernings, pair, amount)
    return kernings


def decode(data: bytes, encoding: str) -> Font:
    """Read a v3 descriptor without validating editable layout values."""
    blocks = _blocks(data)
    _check_encoding(encoding)
    info = _read_info(blocks[_Block.INFO], encoding)
    layout, count = _read_common(blocks[_Block.COMMON])
    pages = _read_names(blocks[_Block.PAGES], count, encoding)
    chars = _read_chars(blocks[_Block.CHARS])
    kernings = _read_kernings(blocks[_Block.KERNINGS]) if _Block.KERNINGS in blocks else {}
    return Font(info, layout, pages=pages, chars=chars, kernings=kernings)


def _charset_id(name: str) -> int:
    if not name:
        return 0
    if name.isascii() and name.isdecimal():
        return int(name)
    try:
        return _CHARSET_IDS[name]
    except KeyError:
        raise ValueError(f'Unknown binary charset {name!r}') from None


def _encode_info(info: FontInfo, encoding: str) -> bytes:
    flags = (
        (_SMOOTH if info.smooth else 0)
        | (_UNICODE if info.unicode else 0)
        | (_ITALIC if info.italic else 0)
        | (_BOLD if info.bold else 0)
        | (_FIXED_HEIGHT if info.fixed_height else 0)
    )
    try:
        fields = _INFO.pack(
            info.size,
            flags,
            _charset_id(info.charset),
            info.height_percent,
            info.aa,
            *info.padding,
            *info.spacing,
            info.outline,
        )
    except StructError as error:
        error.add_note(f'info = {info!r}')
        raise
    try:
        return fields + _encode_name(info.face, encoding)
    except ValueError as error:
        error.add_note('info.face')
        raise


def _encode_common(layout: FontLayout, page_count: int) -> bytes:
    try:
        return _COMMON.pack(
            layout.line_height,
            layout.baseline,
            layout.page_width,
            layout.page_height,
            page_count,
            _PACKED if layout.packed else 0,
            layout.alpha.value,
            layout.red.value,
            layout.green.value,
            layout.blue.value,
        )
    except StructError as error:
        error.add_note(f'layout = {layout!r}, pages = {page_count}')
        raise


def _encode_pages(pages: Iterable[str], encoding: str) -> bytes:
    names: list[bytes] = []
    for i, name in enumerate(pages):
        try:
            names.append(_encode_name(name, encoding))
        except ValueError as error:
            error.add_note(f'pages[{i}]')
            raise
    _check_name_lengths(names)
    return b''.join(names)


def _write_id(code: int) -> int:
    if code == _MISSING_ID:
        raise ValueError('Use -1 for the reserved missing character ID 0xFFFFFFFF')
    return _MISSING_ID if code == -1 else code


def _block_header(kind: _Block, size: int) -> bytes:
    try:
        return _HEADER.pack(kind, size)
    except StructError as error:
        error.add_note(f'{kind.name} block, size = {size}')
        raise


def encode(font: Font, encoding: str) -> bytes:
    """Write canonical v3 blocks without truncating out-of-range model values."""
    _check_encoding(encoding)
    out = BytesIO()
    write = out.write
    write(MAGIC)
    write(bytes([_VERSION]))
    for tag, block in (
        (_Block.INFO, _encode_info(font.info, encoding)),
        (_Block.COMMON, _encode_common(font.layout, len(font.pages))),
        (_Block.PAGES, _encode_pages(font.pages, encoding)),
    ):
        write(_block_header(tag, len(block)))
        write(block)

    write(_block_header(_Block.CHARS, len(font.chars) * _CHAR.size))
    pack_char = _CHAR.pack
    for code, glyph in font.chars.items():
        try:
            write(
                pack_char(
                    _write_id(code),
                    glyph.x,
                    glyph.y,
                    glyph.width,
                    glyph.height,
                    glyph.x_offset,
                    glyph.y_offset,
                    glyph.x_advance,
                    glyph.page,
                    glyph.channel.value,
                )
            )
        except (StructError, ValueError) as error:
            error.add_note(f'chars[{code}] = {glyph!r}')
            raise

    if font.kernings:
        write(_block_header(_Block.KERNINGS, len(font.kernings) * _KERNING.size))
        pack_kerning = _KERNING.pack
        for (first, second), amount in font.kernings.items():
            try:
                write(pack_kerning(_write_id(first), _write_id(second), amount))
            except (StructError, ValueError) as error:
                error.add_note(f'kernings[{first}, {second}] = {amount!r}')
                raise
    return out.getvalue()
