"""Public text descriptor examples independent of the XML codec and encoder."""

from io import BytesIO

import pytest

import bmfont

_TEXT = (
    'info face="雪 & Rock = 2" size=-24 bold=0 italic=1 charset="" unicode=1 '
    'stretchH=110 smooth=1 aa=2 padding=1,2,3,4 spacing=2,3 outline=1\n'
    'common lineHeight=32 base=26 scaleW=128 scaleH=64 pages=2 packed=1 '
    'alphaChnl=0 redChnl=1 greenChnl=2 blueChnl=4\n'
    'page id=0 file="a.png"\n'
    'page id=1 file="textures\\new page=二.png"\n'
    'chars count=2\n'
    'char id=131072 x=0 y=1 width=8 height=15 xoffset=-2 yoffset=3 xadvance=9 page=1 chnl=12\n'
    'char id=-1 x=0 y=0 width=0 height=0 xoffset=0 yoffset=-1 xadvance=0 page=0 chnl=0\n'
    'kernings count=2\n'
    'kerning first=131072 second=-1 amount=-2\n'
    'kerning first=-1 second=131072 amount=0\n'
)


def test_text_records_and_quoted_fields() -> None:
    font = bmfont.Font.from_string(_TEXT)
    assert font.info.face == '雪 & Rock = 2'
    assert font.info.charset == ''
    assert font.info.size == -24
    assert font.info.padding == (1, 2, 3, 4)
    assert font.info.spacing == (2, 3)
    assert font.layout.packed
    assert font.layout.green == bmfont.ChannelContent.GLYPH_AND_OUTLINE
    assert font.pages == ['a.png', r'textures\new page=二.png']
    assert list(font.chars) == [131072, -1]
    assert font.chars[131072].channel == bmfont.Channel.RED | bmfont.Channel.ALPHA
    assert font.chars[-1].y_offset == -1
    assert list(font.kernings.items()) == [((131072, -1), -2), ((-1, 131072), 0)]

    data = font.to_bytes(fmt='text')
    lines = data.decode().splitlines()
    assert lines[0].startswith('info face="雪 & Rock = 2" ')
    assert 'charset=""' in lines[0]
    assert r'file="textures\new page=二.png"' in lines[3]
    assert lines[4] == 'chars count=2'
    assert lines[7] == 'kernings count=2'
    assert bmfont.Font.from_bytes(data) == font


@pytest.mark.parametrize('newline', ['\r', '\n', '\r\n'])
def test_bom_blank_lines_column_alignment_and_no_final_newline(newline: str) -> None:
    text = _TEXT.replace('x=0 y=1', 'y=1    x=0').replace('size=-24', 'size = -24')
    text = text.replace('id=131072 ', 'id=131072    \t').replace('xadvance=9', 'xadvance=+9')
    text = newline * 2 + text.rstrip().replace('\n', newline)
    expected = bmfont.Font.from_string(_TEXT)
    assert bmfont.Font.from_bytes(text.encode('utf-8-sig')) == expected
    assert bmfont.Font.from_string('\ufeff' + text) == expected


def test_decoded_legacy_text_can_be_converted_to_utf8() -> None:
    text = _TEXT.replace('雪', 'É').replace('二', '2').replace('charset=""', 'charset="ANSI"')
    data = text.encode('cp1252')
    with pytest.raises(ValueError):
        bmfont.Font.from_bytes(data)
    font = bmfont.Font.from_bytes(data, encoding='cp1252')
    assert bmfont.Font.from_string(data.decode('cp1252')) == font
    assert font.info.charset == 'ANSI'
    assert font.to_bytes(fmt='text').decode().startswith('info face="É & Rock = 2" ')


def test_counts_are_advisory_and_missing_outline_defaults_to_zero() -> None:
    text = (
        _TEXT.replace(' outline=1', '').replace('count=2', 'count=0').replace('pages=2', 'pages=9')
    )
    font = bmfont.Font.from_string(text)
    assert font.info.outline == 0
    assert len(font.pages) == len(font.chars) == len(font.kernings) == 2
    del font.chars[-1]
    font.kernings.clear()
    data = font.to_bytes(fmt='text')
    assert b'outline=0' in data
    assert b'pages=2' in data
    assert b'chars count=1' in data
    assert b'kerning' not in data
    assert bmfont.Font.from_bytes(data) == font


def test_page_reference_can_be_repaired_before_writing() -> None:
    font = bmfont.Font.from_string(_TEXT.replace('page=1', 'page=9'))
    stream = BytesIO()
    with pytest.raises(ValueError, match='page=9'):
        font.write(stream, fmt='text')
    assert not stream.getvalue()
    font.chars[131072].page = 1
    font.write(stream, fmt='text')
    stream.seek(0)
    assert bmfont.Font.read(stream, fmt='text') == font


@pytest.mark.parametrize(
    ('before', 'after', 'message'),
    [
        ('info ', 'common ', 'info.*line 1'),
        ('common ', 'info ', 'common.*line 2'),
        ('face="雪 & Rock = 2"', 'face="unterminated', 'line 1'),
        ('size=-24', 'size=-24 size=24', 'size.*line 1'),
        ('charset=""', 'charset=""oops', 'line 1'),
        ('outline=1', 'outline=""', 'line 1.*outline'),
        ('unicode=1', 'unicode=2', 'line 1.*unicode'),
        ('aa=2', 'aa=2_0', 'line 1.*aa'),
        ('aa=2', 'aa=２', 'line 1.*aa'),
        ('padding=1,2,3,4', 'padding=1,2,3', 'line 1.*padding'),
        ('blueChnl=4', '', 'line 2.*blueChnl'),
        ('id=1 file', 'id=0 file', 'line 4.*id=1.*0'),
        ('id=1 file', 'id=3 file', 'line 4.*id=1.*3'),
        ('file="a.png"', '', 'line 3.*file'),
        ('a.png', 'a\0png', 'line 3'),
        ('chars count=2', 'chars count=2\nchars count=2', 'line 6.*chars'),
        ('chars count=2', 'chars count=bad', 'line 5.*count'),
        ('chars count=2', '', 'line 6.*char'),
        ('char id=131072', 'glyph id=131072', 'line 6.*glyph'),
        ('xoffset=-2', 'xoffset=-2 typo=0', 'line 6.*typo'),
        ('chnl=12', 'chnl=-1', 'line 6.*chnl'),
        ('chnl=12', 'chnl=12 junk', 'line 6'),
        ('xadvance=9', '', 'line 6.*xadvance'),
        ('char id=-1', 'char id=131072', 'line 7.*Duplicate.*131072'),
        ('kernings count=2', '', 'line 9.*kerning'),
        ('first=-1 second=131072', 'first=131072 second=-1', 'line 10.*Duplicate.*131072.*-1'),
        (
            'first=-1 second=131072 amount=0',
            'first=131072 second=-1 amount=bad',
            'line 10.*amount',
        ),
    ],
)
def test_malformed_text_reports_the_source_line(before: str, after: str, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        bmfont.Font.from_string(_TEXT.replace(before, after, 1))


@pytest.mark.parametrize('text', ['', 'info', _TEXT.partition('chars count=')[0]])
def test_incomplete_descriptor(text: str) -> None:
    with pytest.raises(ValueError):
        bmfont.Font.from_string(text, fmt='text')


@pytest.mark.parametrize('bad', ['"', '\r', '\n', '\0', '\ud800'])
def test_unrepresentable_names_fail_before_writing(bad: str) -> None:
    font = bmfont.Font.from_string(_TEXT)
    font.pages[1] += bad
    stream = BytesIO(b'unchanged')
    with pytest.raises(ValueError, match=r'page\[1\]\.file'):
        font.write(stream, fmt='text')
    assert stream.getvalue() == b'unchanged'
