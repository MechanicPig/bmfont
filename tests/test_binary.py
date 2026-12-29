"""BMFont v3 wire examples independent of the library's struct definitions."""

from io import BytesIO
from struct import error as StructError

import pytest

import bmfont

_HEADER = b'BMF\x03'
# -32, smooth + unicode + bold, 120%, 4x, padding, spacing, outline, UTF-8 name
_INFO = bytes.fromhex('e0ff d0 00 7800 04 01020304 0506 02') + '雪\0'.encode()
_COMMON = bytes.fromhex('2400 1c00 0001 8000 0200 01 00010204')
_PAGES = b'a.png\0b.png\0'
_CHAR = bytes.fromhex('00000200 0800 0900 0a00 0b00 feff 0300 0d00 01 0c')
_MISSING = bytes.fromhex('ffffffff 0000 0000 0000 0000 0000 ffff 0000 00 00')
_PAIRS = bytes.fromhex('00000200 ffffffff feff ffffffff 00000200 0000')


def block(tag: int, payload: bytes) -> bytes:
    return bytes([tag]) + len(payload).to_bytes(4, 'little') + payload


_INFO_BLOCK = block(1, _INFO)
_COMMON_BLOCK = block(2, _COMMON)
_PAGES_BLOCK = block(3, _PAGES)
_CHARS_BLOCK = block(4, _CHAR + _MISSING)
_REQUIRED = _HEADER + _INFO_BLOCK + _COMMON_BLOCK + _PAGES_BLOCK + _CHARS_BLOCK
_BINARY = _REQUIRED + block(5, _PAIRS)


def test_read_and_write_binary_v3() -> None:
    font = bmfont.Font.from_bytes(_BINARY)
    assert font.info == bmfont.FontInfo(
        '雪',
        -32,
        bold=True,
        height_percent=120,
        aa=4,
        padding=(1, 2, 3, 4),
        spacing=(5, 6),
        outline=2,
    )
    assert font.layout == bmfont.FontLayout(
        line_height=36,
        baseline=28,
        page_width=256,
        page_height=128,
        packed=True,
        alpha=bmfont.ChannelContent.GLYPH,
        red=bmfont.ChannelContent.OUTLINE,
        green=bmfont.ChannelContent.GLYPH_AND_OUTLINE,
        blue=bmfont.ChannelContent.ONE,
    )
    assert font.pages == ['a.png', 'b.png']
    assert list(font.chars) == [131072, -1]
    assert font.chars[131072] == bmfont.Glyph(
        x=8,
        y=9,
        width=10,
        height=11,
        x_offset=-2,
        y_offset=3,
        x_advance=13,
        page=1,
        channel=bmfont.Channel.RED | bmfont.Channel.ALPHA,
    )
    assert font.chars[-1].channel == bmfont.Channel(0)
    assert list(font.kernings.items()) == [((131072, -1), -2), ((-1, 131072), 0)]
    assert font.to_bytes(fmt='binary') == _BINARY


def test_edit_and_convert_at_current_stream_position() -> None:
    font = bmfont.Font.read(BytesIO(_REQUIRED), fmt='binary')
    assert not font.kernings
    assert font.to_bytes(fmt='binary') == _REQUIRED
    font.pages = ['左.png', 'abc.png']
    font.chars[-1].x_advance = -7
    font.kernings[65, 86] = -3
    stream = BytesIO()
    stream.write(b'prefix')
    font.write(stream, fmt='binary')
    assert stream.getvalue().startswith(b'prefixBMF\x03')
    stream.seek(6)
    decoded = bmfont.Font.read(stream)
    assert not stream.closed
    assert decoded == font
    assert bmfont.Font.from_bytes(decoded.to_bytes()) == font
    assert bmfont.Font.from_bytes(decoded.to_bytes(fmt='text')) == font


@pytest.mark.parametrize(
    ('flags', 'charset', 'name'),
    [(0x20, 0, 'ANSI'), (0x20, 134, 'GB2312'), (0x20, 42, '42'), (0x60, 204, 'RUSSIAN')],
)
def test_charset_and_style_bits(flags: int, charset: int, name: str) -> None:
    info = _INFO[:2] + bytes([flags, charset]) + _INFO[4:]
    data = _BINARY.replace(_INFO_BLOCK, block(1, info))
    font = bmfont.Font.from_bytes(data)
    assert font.info.charset == name
    assert font.info.italic and not font.info.bold and not font.info.smooth
    assert font.info.unicode == bool(flags & 0x40)
    assert font.to_bytes(fmt='binary') == data


@pytest.mark.parametrize('fmt', ['xml', 'text'])
def test_fixed_height_is_preserved_or_reported(fmt: bmfont.Format) -> None:
    data = _REQUIRED.replace(_INFO_BLOCK, block(1, _INFO[:2] + b'\xd8' + _INFO[3:]))
    font = bmfont.Font.from_bytes(data)
    assert font.info.fixed_height
    assert font.to_bytes(fmt='binary') == data
    with pytest.raises(ValueError, match='fixed_height'):
        font.to_bytes(fmt=fmt)
    font.info.fixed_height = False
    assert bmfont.Font.from_bytes(font.to_bytes(fmt=fmt)) == font


def test_signed_metrics_and_unsigned_ids_at_the_limits() -> None:
    font = bmfont.Font.from_bytes(_REQUIRED)
    font.info.size = -32768
    font.info.outline = 255
    font.layout.page_width = 65535
    glyph = font.chars.pop(131072)
    glyph.x_offset = 32767
    glyph.x_advance = -32768
    font.chars[0xFFFFFFFE] = glyph
    font.kernings[0xFFFFFFFE, -1] = -32768
    assert bmfont.Font.from_bytes(font.to_bytes(fmt='binary')) == font


def test_binary_requires_bytes_and_does_not_guess_other_formats() -> None:
    with pytest.raises(TypeError, match='bytes'):
        bmfont.Font.from_string('BMF', fmt='binary')  # pyright: ignore[reportArgumentType]
    with pytest.raises(ValueError, match='BMF'):
        bmfont.Font.from_bytes(b'<font/>', fmt='binary')
    with pytest.raises(ValueError):
        bmfont.Font.from_bytes(_BINARY, fmt='xml')


def test_binary_name_lengths_use_the_selected_encoding() -> None:
    font = bmfont.Font.from_bytes(_REQUIRED)
    font.pages = ['雪.png', 'ab.png']
    with pytest.raises(ValueError, match='equal'):
        font.to_bytes(fmt='binary')
    data = font.to_bytes(fmt='binary', encoding='gbk')
    assert b'\xd1\xa9.png\0ab.png\0' in data
    assert bmfont.Font.from_bytes(data, encoding='gbk') == font
    # D1 A9 is also valid UTF-8. The default must not guess a different encoding.
    assert bmfont.Font.from_bytes(data).info.face == '\u0469'
    font.info.face = '字体'
    data = font.to_bytes(fmt='binary', encoding='gbk')
    with pytest.raises(UnicodeDecodeError):
        bmfont.Font.from_bytes(data)


@pytest.mark.parametrize('encoding', ['utf-16', 'utf-16-le', 'utf-8-sig'])
def test_binary_names_require_a_single_nul_terminator(encoding: str) -> None:
    with pytest.raises(ValueError, match='NUL'):
        bmfont.Font.from_bytes(_BINARY, encoding=encoding)
    with pytest.raises(ValueError, match='NUL'):
        bmfont.Font.from_bytes(_BINARY).to_bytes(fmt='binary', encoding=encoding)


@pytest.mark.parametrize(
    'data',
    [
        b'BMF',
        b'BMF\x02',
        b'BMF\x04',
        _HEADER,
        _BINARY[:-1],
        _BINARY + b'\x05',
        _BINARY + block(6, b''),
        _REQUIRED + _CHARS_BLOCK,
        _HEADER + b'\x01\xff\xff\xff\xff',
    ],
)
def test_reject_invalid_header_or_blocks(data: bytes) -> None:
    with pytest.raises(ValueError):
        bmfont.Font.from_bytes(data)


@pytest.mark.parametrize('section', [_INFO_BLOCK, _COMMON_BLOCK, _PAGES_BLOCK, _CHARS_BLOCK])
def test_missing_required_block(section: bytes) -> None:
    with pytest.raises(ValueError, match='Missing'):
        bmfont.Font.from_bytes(_BINARY.replace(section, b''))


@pytest.mark.parametrize(
    ('orig', 'replacement'),
    [
        (_INFO_BLOCK, block(1, _INFO[:13])),
        (_INFO_BLOCK, block(1, _INFO[:-1])),
        (_INFO_BLOCK, block(1, _INFO + b'\0')),
        (_INFO_BLOCK, block(1, _INFO[:14] + b'\xff\0')),
        (_INFO_BLOCK, block(1, _INFO[:2] + b'\xc1' + _INFO[3:])),
        (_COMMON_BLOCK, block(2, _COMMON[:-1])),
        (_COMMON_BLOCK, block(2, _COMMON[:-1] + b'\x05')),
        (_COMMON_BLOCK, block(2, _COMMON[:10] + b'\x02' + _COMMON[11:])),
        (_PAGES_BLOCK, block(3, b'a.png\0b.png')),
        (_PAGES_BLOCK, block(3, b'a.png\0')),
        (_PAGES_BLOCK, block(3, b'a.png\0bb.png\0')),
        (_PAGES_BLOCK, block(3, b'a\0\xff\0')),
        (_CHARS_BLOCK, block(4, _CHAR[:-1])),
        (_CHARS_BLOCK, block(4, _CHAR[:-1] + b'\x10')),
        (block(5, _PAIRS), block(5, _PAIRS[:-1])),
    ],
)
def test_bad_record_in_complete_block(orig: bytes, replacement: bytes) -> None:
    with pytest.raises(ValueError):
        bmfont.Font.from_bytes(_BINARY.replace(orig, replacement))


@pytest.mark.parametrize(
    ('orig', 'replacement', 'message'),
    [
        (_CHARS_BLOCK, block(4, _CHAR * 2), 'Duplicate character id=131072'),
        (_CHARS_BLOCK, block(4, _MISSING * 2), 'Duplicate character id=-1'),
        (block(5, _PAIRS), block(5, _PAIRS * 2), r'Duplicate kerning pair \(131072, -1\)'),
    ],
)
def test_duplicate_records_report_decoded_ids(
    orig: bytes, replacement: bytes, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        bmfont.Font.from_bytes(_BINARY.replace(orig, replacement))


def test_invalid_channel_is_reported_before_duplicate_character() -> None:
    invalid = _MISSING[:-1] + b'\x10'
    data = _BINARY.replace(_CHARS_BLOCK, block(4, _MISSING + invalid))
    with pytest.raises(ValueError, match=r'chars\[-1\]\.channel'):
        bmfont.Font.from_bytes(data)


@pytest.mark.parametrize('index, name', list(enumerate(('alpha', 'red', 'green', 'blue'))))
def test_invalid_channel_content_reports_the_channel(index: int, name: str) -> None:
    common = bytearray(_COMMON)
    common[11 + index] = 5
    data = _BINARY.replace(_COMMON_BLOCK, block(2, bytes(common)))
    with pytest.raises(ValueError, match=rf'layout\.{name}=5'):
        bmfont.Font.from_bytes(data)


@pytest.mark.parametrize(
    ('field', 'value'),
    [
        ('size', 32768),
        ('height_percent', 65536),
        ('aa', 256),
        ('charset', '256'),
        ('outline', 256),
        ('padding', (0, 0, 256, 0)),
        ('spacing', (0, 256)),
    ],
)
def test_binary_info_overflow_includes_record_before_writing(field: str, value: object) -> None:
    font = bmfont.Font.from_bytes(_BINARY)
    setattr(font.info, field, value)
    font.validate()
    target = BytesIO(b'unchanged')
    with pytest.raises(StructError) as exc:
        font.write(target, fmt='binary')
    assert any(repr(font.info) in note for note in exc.value.__notes__)
    assert target.getvalue() == b'unchanged'


@pytest.mark.parametrize('field', ['page_width', 'pages'])
def test_common_overflow_includes_layout_and_page_count(field: str) -> None:
    font = bmfont.Font.from_bytes(_BINARY)
    if field == 'pages':
        font.pages = ['a.png'] * 65536
    else:
        font.layout.page_width = 65536
    with pytest.raises(StructError) as exc:
        font.to_bytes(fmt='binary')
    notes = '\n'.join(exc.value.__notes__)
    assert repr(font.layout) in notes
    assert f'pages = {len(font.pages)}' in notes


@pytest.mark.parametrize(
    ('field', 'value'),
    [('x_offset', -32769), ('y_offset', 32768), ('x_advance', 32768)],
)
def test_signed_overflow_includes_character_id_and_glyph(field: str, value: int) -> None:
    font = bmfont.Font.from_bytes(_BINARY)
    glyph = font.chars[-1]
    setattr(glyph, field, value)
    target = BytesIO(b'unchanged')
    with pytest.raises(StructError) as exc:
        font.write(target, fmt='binary')
    assert any('chars[-1]' in note and repr(glyph) in note for note in exc.value.__notes__)
    assert target.getvalue() == b'unchanged'


@pytest.mark.parametrize('second, amount', [(86, -32769), (1 << 32, 1)])
def test_kerning_overflow_includes_pair_and_amount(second: int, amount: int) -> None:
    font = bmfont.Font.from_bytes(_BINARY)
    font.kernings[65, second] = amount
    with pytest.raises(StructError) as exc:
        font.to_bytes(fmt='binary')
    assert f'kernings[65, {second}] = {amount}' in exc.value.__notes__


def test_name_encoding_errors_identify_the_source() -> None:
    font = bmfont.Font.from_bytes(_REQUIRED)
    with pytest.raises(UnicodeEncodeError) as exc:
        font.to_bytes(fmt='binary', encoding='ascii')
    assert 'info.face' in exc.value.__notes__
    font.info.face = 'Example'
    font.pages[1] = '雪.png'
    with pytest.raises(UnicodeEncodeError) as exc:
        font.to_bytes(fmt='binary', encoding='ascii')
    assert 'pages[1]' in exc.value.__notes__


def test_binary_page_reference_can_be_repaired() -> None:
    data = _BINARY.replace(_CHARS_BLOCK, block(4, _CHAR[:-2] + b'\x02\x0c' + _MISSING))
    font = bmfont.Font.from_bytes(data)
    assert font.chars[131072].page == 2
    with pytest.raises(ValueError, match='page=2'):
        font.to_bytes(fmt='binary')
    font.chars[131072].page = 1
    assert font.to_bytes(fmt='binary') == _BINARY


@pytest.mark.parametrize(
    ('field', 'value'),
    [
        ('charset', 'unknown'),
        ('face', 'a\0b'),
        ('pages', ['x.png', '左.png']),
        ('pages', ['x.png', '\0.png']),
    ],
)
def test_nonrepresentable_names_fail_before_writing(field: str, value: object) -> None:
    font = bmfont.Font.from_bytes(_BINARY)
    setattr(font if field == 'pages' else font.info, field, value)
    font.validate()
    stream = BytesIO(b'unchanged')
    with pytest.raises(ValueError):
        font.write(stream, fmt='binary')
    assert stream.getvalue() == b'unchanged'


def test_page_index_has_a_narrower_range_than_page_count() -> None:
    font = bmfont.Font.from_bytes(_BINARY)
    font.pages = [f'{i:03}.png' for i in range(257)]
    font.chars[-1].page = 255
    assert bmfont.Font.from_bytes(font.to_bytes(fmt='binary')) == font
    font.chars[-1].page = 256
    font.validate()
    with pytest.raises(StructError, match='chars'):
        font.to_bytes(fmt='binary')


@pytest.mark.parametrize('code', [-2, 1 << 32])
def test_out_of_range_character_ids_cannot_wrap(code: int) -> None:
    font = bmfont.Font.from_bytes(_BINARY)
    font.chars[code] = font.chars[131072]
    with pytest.raises(StructError) as exc:
        font.to_bytes(fmt='binary')
    assert any(f'chars[{code}]' in note for note in exc.value.__notes__)


def test_reserved_id_cannot_alias_the_missing_character() -> None:
    font = bmfont.Font.from_bytes(_BINARY)
    font.chars[0xFFFFFFFF] = font.chars[131072]
    with pytest.raises(ValueError, match='reserved'):
        font.to_bytes(fmt='binary')
