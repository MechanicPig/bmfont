"""AngelCode BMFont binary v3, with little-endian fields and unpadded blocks.

https://www.angelcode.com/products/bmfont/doc/file_format.html
"""

from collections.abc import Iterable
from enum import IntEnum
from io import BytesIO
from struct import Struct, error as StructError, pack

from .model import Channel, ChannelContent, Font, FontInfo, FontLayout, Glyph

MAGIC = b'BMF'
_VERSION = 3


class _Record:
    """A little-endian record with a name for each integer field."""

    def __init__(self, **fields: str) -> None:
        self.struct = Struct('<' + ''.join(fields.values()))
        self._fields = fields

    def pack(self, *values: int) -> bytes:
        try:
            return self.struct.pack(*values)
        except StructError as error:
            # Let struct identify the bad field only when the whole record fails.
            for (name, fmt), value in zip(self._fields.items(), values, strict=True):
                try:
                    pack('<' + fmt, value)
                except StructError as cause:
                    raise ValueError(f'{name}={value}: {cause}') from cause
            raise ValueError(str(error)) from error


_HEADER = _Record(tag='B', size='I')
_INFO = _Record(
    size='h',
    flags='B',
    charset='B',
    height_percent='H',
    aa='B',
    padding_top='B',
    padding_right='B',
    padding_bottom='B',
    padding_left='B',
    spacing_horizontal='B',
    spacing_vertical='B',
    outline='B',
)
_COMMON = _Record(
    line_height='H',
    baseline='H',
    page_width='H',
    page_height='H',
    pages='H',
    flags='B',
    alpha='B',
    red='B',
    green='B',
    blue='B',
)
_CHAR = _Record(
    id='I',
    x='H',
    y='H',
    width='H',
    height='H',
    x_offset='h',
    y_offset='h',
    x_advance='h',
    page='B',
    channel='B',
)
_KERNING = _Record(first='I', second='I', amount='h')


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
        if len(data) - pos < _HEADER.struct.size:
            raise ValueError(f'Truncated block header at offset {pos}')
        tag, size = _HEADER.struct.unpack_from(view, pos)
        try:
            kind = _Block(tag)
        except ValueError as error:
            raise ValueError(f'Unknown block {tag} at offset {pos}') from error
        if kind in blocks:
            raise ValueError(f'Duplicate {kind.name} block')
        pos += _HEADER.struct.size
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
    if len(block) <= _INFO.struct.size:
        raise ValueError('Incomplete info block')
    size, flags, charset, stretch, aa, top, right, bottom, left, dx, dy, outline = (
        _INFO.struct.unpack_from(block)
    )
    if flags & 0x07:
        raise ValueError('Reserved info flags must be zero')
    (face,) = _read_names(block[_INFO.struct.size :], 1, encoding)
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


def _channel_content(name: str, value: int) -> ChannelContent:
    try:
        return ChannelContent(value)
    except ValueError as error:
        raise ValueError(f'Invalid layout.{name}={value}') from error


def _read_common(block: memoryview[int]) -> tuple[FontLayout, int]:
    if len(block) != _COMMON.struct.size:
        raise ValueError(f'Expected a {_COMMON.struct.size}-byte common block, got {len(block)}')
    line_height, base, width, height, count, flags, alpha, red, green, blue = _COMMON.struct.unpack(
        block
    )
    if flags & ~_PACKED:
        raise ValueError('Reserved common flags must be zero')
    layout = FontLayout(
        line_height=line_height,
        baseline=base,
        page_width=width,
        page_height=height,
        packed=bool(flags & _PACKED),
        alpha=_channel_content('alpha', alpha),
        red=_channel_content('red', red),
        green=_channel_content('green', green),
        blue=_channel_content('blue', blue),
    )
    return layout, count


def _read_id(code: int) -> int:
    return -1 if code == _MISSING_ID else code


def _read_chars(font: Font, block: memoryview[int]) -> None:
    if len(block) % _CHAR.struct.size:
        raise ValueError('Incomplete character record')
    for code, x, y, w, h, dx, dy, advance, page, mask in _CHAR.struct.iter_unpack(block):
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
    if len(block) % _KERNING.struct.size:
        raise ValueError('Incomplete kerning record')
    for first, second, amount in _KERNING.struct.iter_unpack(block):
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
    try:
        return fields + _encode_name(info.face, encoding)
    except ValueError as error:
        error.add_note('info.face')
        raise


def _encode_common(font: Font) -> bytes:
    layout = font.layout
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


def encode(font: Font, encoding: str) -> bytes:
    """Write canonical v3 blocks without truncating out-of-range model values."""
    _check_encoding(encoding)
    out = BytesIO()
    write = out.write
    write(MAGIC)
    write(bytes([_VERSION]))
    for tag, block in (
        (_Block.INFO, _encode_info(font.info, encoding)),
        (_Block.COMMON, _encode_common(font)),
        (_Block.PAGES, _encode_pages(font.pages, encoding)),
    ):
        write(_HEADER.pack(tag, len(block)))
        write(block)

    write(_HEADER.pack(_Block.CHARS, len(font.chars) * _CHAR.struct.size))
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
        except ValueError as error:
            error.add_note(f'chars[{code}]')
            raise

    if font.kernings:
        write(_HEADER.pack(_Block.KERNINGS, len(font.kernings) * _KERNING.struct.size))
        pack_kerning = _KERNING.pack
        for (first, second), amount in font.kernings.items():
            try:
                write(pack_kerning(_write_id(first), _write_id(second), amount))
            except ValueError as error:
                error.add_note(f'kernings[{first}, {second}]')
                raise
    return out.getvalue()
