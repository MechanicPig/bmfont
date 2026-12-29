"""AngelCode BMFont binary v3, with little-endian fields and unpadded blocks.

https://www.angelcode.com/products/bmfont/doc/file_format.html
"""

from collections.abc import Iterable
from enum import IntEnum
from io import BytesIO
from struct import Struct, error as StructError

from .model import Channel, ChannelContent, Font, FontInfo, FontLayout, Glyph

MAGIC = b'BMF'
_VERSION = 3
_HEADER = Struct('<BI')
_INFO = Struct('<hBBH8B')
_COMMON = Struct('<5H5B')
_CHAR = Struct('<I4H3h2B')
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
    if any(len(name) != len(names[0]) for name in names):
        raise ValueError('Binary page names must have equal encoded byte lengths')


def _read_names(block: memoryview[int], count: int, encoding: str) -> list[str]:
    names = bytes(block).split(b'\0', count)
    tail = names.pop()
    if tail or len(names) != count:
        raise ValueError(f'Expected {count} NUL-terminated names')
    _check_name_lengths(names)
    return [name.decode(encoding) for name in names]


def _encode_names(names: Iterable[str], encoding: str) -> bytes:
    encoded: list[bytes] = []
    for name in names:
        data = str.encode(name, encoding)
        if b'\0' in data:
            raise ValueError(f'NUL in binary name {name!r}')
        encoded.append(data)
    _check_name_lengths(encoded)
    encoded.append(b'')
    return b'\0'.join(encoded)


def _read_info(block: memoryview[int], encoding: str) -> FontInfo:
    if len(block) <= _INFO.size:
        raise ValueError('Incomplete info block')
    size, flags, charset, stretch, aa, top, right, bottom, left, dx, dy, outline = (
        _INFO.unpack_from(block)
    )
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
        height_percent=stretch,
        smooth=bool(flags & _SMOOTH),
        aa=aa,
        padding=(top, right, bottom, left),
        spacing=(dx, dy),
        outline=outline,
        fixed_height=bool(flags & _FIXED_HEIGHT),
    )


def _read_common(block: memoryview[int]) -> tuple[FontLayout, int]:
    if len(block) != _COMMON.size:
        raise ValueError(f'Expected a {_COMMON.size}-byte common block, got {len(block)}')
    line_height, base, width, height, count, flags, alpha, red, green, blue = _COMMON.unpack(block)
    if flags & ~_PACKED:
        raise ValueError('Reserved common flags must be zero')
    layout = FontLayout(
        line_height=line_height,
        baseline=base,
        page_width=width,
        page_height=height,
        packed=bool(flags & _PACKED),
        alpha=ChannelContent(alpha),
        red=ChannelContent(red),
        green=ChannelContent(green),
        blue=ChannelContent(blue),
    )
    return layout, count


def _read_id(code: int) -> int:
    return -1 if code == _MISSING_ID else code


def _read_chars(font: Font, block: memoryview[int]) -> None:
    if len(block) % _CHAR.size:
        raise ValueError('Incomplete character record')
    for code, x, y, w, h, dx, dy, advance, page, mask in _CHAR.iter_unpack(block):
        code = _read_id(code)
        if code in font.chars:
            raise ValueError(f'Duplicate character id={code}')
        try:
            channel = Channel(mask)
        except ValueError as error:
            error.add_note(f'chars[{code}].channel')
            raise
        font.chars[code] = Glyph(
            x=x,
            y=y,
            width=w,
            height=h,
            x_offset=dx,
            y_offset=dy,
            x_advance=advance,
            page=page,
            channel=channel,
        )


def _read_kernings(font: Font, block: memoryview[int]) -> None:
    if len(block) % _KERNING.size:
        raise ValueError('Incomplete kerning record')
    for first, second, amount in _KERNING.iter_unpack(block):
        pair = _read_id(first), _read_id(second)
        if pair in font.kernings:
            raise ValueError(f'Duplicate kerning pair {pair}')
        font.kernings[pair] = amount


def decode(data: bytes, encoding: str) -> Font:
    """Read a v3 descriptor without validating editable layout values."""
    blocks = _blocks(data)
    _check_encoding(encoding)
    info = _read_info(blocks[_Block.INFO], encoding)
    layout, count = _read_common(blocks[_Block.COMMON])
    pages = _read_names(blocks[_Block.PAGES], count, encoding)
    font = Font(info, layout, pages=pages)
    _read_chars(font, blocks[_Block.CHARS])
    if _Block.KERNINGS in blocks:
        _read_kernings(font, blocks[_Block.KERNINGS])
    return font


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
        raise ValueError(f'Invalid binary info: {error}') from error
    return fields + _encode_names((info.face,), encoding)


def _encode_common(font: Font) -> bytes:
    layout = font.layout
    try:
        return _COMMON.pack(
            layout.line_height,
            layout.baseline,
            layout.page_width,
            layout.page_height,
            len(font.pages),
            _PACKED if layout.packed else 0,
            layout.alpha.value,
            layout.red.value,
            layout.green.value,
            layout.blue.value,
        )
    except StructError as error:
        raise ValueError(f'Invalid binary common block: {error}') from error


def _write_id(code: int) -> int:
    if code == _MISSING_ID:
        raise ValueError('Use -1 for the reserved missing character ID 0xFFFFFFFF')
    return _MISSING_ID if code == -1 else code


def encode(font: Font, encoding: str) -> bytes:
    """Write canonical v3 blocks without truncating out-of-range model values."""
    _check_encoding(encoding)
    out = BytesIO()
    out.write(MAGIC)
    out.write(bytes([_VERSION]))
    for tag, block in (
        (_Block.INFO, _encode_info(font.info, encoding)),
        (_Block.COMMON, _encode_common(font)),
        (_Block.PAGES, _encode_names(font.pages, encoding)),
    ):
        out.write(_HEADER.pack(tag, len(block)))
        out.write(block)

    out.write(_HEADER.pack(_Block.CHARS, len(font.chars) * _CHAR.size))
    for code, glyph in font.chars.items():
        try:
            out.write(
                _CHAR.pack(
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
        except StructError as error:
            raise ValueError(f'Invalid chars[{code}]: {error}') from error

    if font.kernings:
        out.write(_HEADER.pack(_Block.KERNINGS, len(font.kernings) * _KERNING.size))
        for (first, second), amount in font.kernings.items():
            try:
                out.write(_KERNING.pack(_write_id(first), _write_id(second), amount))
            except StructError as error:
                raise ValueError(f'Invalid kernings[{first}, {second}]: {error}') from error
    return out.getvalue()
