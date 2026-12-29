"""XML compatibility, stream handling and conversion between descriptor formats."""

from dataclasses import dataclass, field, replace
from enum import Enum
from io import BytesIO
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pytest

import bmfont

_XML = """<?xml version="1.0" encoding="UTF-8"?>
<font>
  <info face="雪 &amp; 山" size="-32" bold="1" italic="0" charset="" unicode="1"
        stretchH="120" smooth="0" aa="4" padding="1,2,3,4" spacing="5,6" outline="2"/>
  <common lineHeight="36" base="28" scaleW="256" scaleH="128" pages="2" packed="1"
          alphaChnl="0" redChnl="1" greenChnl="2" blueChnl="4"/>
  <pages>
    <page id="0" file="textures/第一页.png"/>
    <page id="1" file="two &amp; three.png"/>
  </pages>
  <chars count="2">
    <char id="131072" x="8" y="9" width="10" height="11" xoffset="-2" yoffset="3"
          xadvance="13" page="1" chnl="12"/>
    <char id="-1" x="0" y="0" width="0" height="0" xoffset="0" yoffset="-1"
          xadvance="0" page="0" chnl="0"/>
  </chars>
  <kernings count="2">
    <kerning first="131072" second="-1" amount="-2"/>
    <kerning first="-1" second="131072" amount="0"/>
  </kernings>
</font>"""


def test_decode_all_sections_and_preserve_record_order() -> None:
    font = bmfont.Font.from_string(_XML)
    assert font.info == bmfont.FontInfo(
        '雪 & 山',
        -32,
        bold=True,
        smooth=False,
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
    assert font.pages == ['textures/第一页.png', 'two & three.png']
    assert list(font.chars) == [ord('𠀀'), -1]
    assert font.chars[ord('𠀀')] == bmfont.Glyph(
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


def test_missing_outline_reads_as_zero_and_is_written_explicitly() -> None:
    font = bmfont.Font.from_string(_XML.replace(' outline="2"', ''))
    assert font.info.outline == 0
    data = font.to_bytes()
    info = ET.fromstring(data).find('info')
    assert info is not None and info.get('outline') == '0'
    assert bmfont.Font.from_bytes(data) == font


def test_output_has_standard_element_and_attribute_names_and_values() -> None:
    font = bmfont.Font.from_string(_XML)
    data = font.to_bytes()
    assert '雪 &amp; 山' in data.decode('utf-8')
    actual = ET.fromstring(data)
    expected = ET.fromstring(_XML)
    for node, ref in zip(actual.iter(), expected.iter(), strict=True):
        assert node.tag == ref.tag
        assert node.attrib == ref.attrib
    assert bmfont.Font.from_bytes(data) == font


def test_integer_subclasses_roundtrip_as_decimal_values() -> None:
    class Size(int, Enum):
        LARGE = 32

    font = bmfont.Font.from_string(_XML)
    font.info.size = Size.LARGE
    font.info.padding = (True, 2, 3, 4)
    font.chars[-1].x = False
    assert bmfont.Font.from_bytes(font.to_bytes()) == font


@pytest.mark.parametrize('fmt', ['xml', 'text', 'binary'])
def test_string_fields_use_the_value_instead_of_display_text(fmt: bmfont.Format) -> None:
    class Name(str, Enum):
        FACE = 'Snow'
        CHARSET = 'ANSI'
        PAGE = 'cover.png'

    class Label(str):
        def __str__(self) -> str:
            return '<display "label">'

    font = bmfont.Font.from_string(_XML)
    font.info.face = Name.FACE
    font.info.unicode = False
    font.info.charset = Name.CHARSET
    font.pages = [Name.PAGE, Label('other.png')]
    result = bmfont.Font.from_bytes(font.to_bytes(fmt=fmt))
    assert result.info.face == 'Snow'
    assert result.info.charset == 'ANSI'
    assert result.pages == ['cover.png', 'other.png']


def test_encoded_and_decoded_inputs_respect_their_own_encoding() -> None:
    xml = _XML.replace('UTF-8', 'UTF-16')
    expected = bmfont.Font.from_string(_XML)
    assert bmfont.Font.from_bytes(xml.encode('utf-16')) == expected
    assert bmfont.Font.from_string(xml) == expected
    assert bmfont.Font.from_bytes(_XML.encode('utf-8-sig')) == expected


@pytest.mark.parametrize('fmt', ['xml', 'text', 'binary'])
def test_explicit_encoding_applies_to_names_without_changing_charset(fmt: bmfont.Format) -> None:
    font = bmfont.Font.from_string(_XML)
    font.pages = ['字体0.png', '字体1.png']
    stream = BytesIO()
    font.write(stream, fmt=fmt, encoding='gbk')
    data = stream.getvalue()
    assert '雪'.encode('gbk') in data
    assert '字体1.png'.encode('gbk') in data
    assert bmfont.Font.from_bytes(data, fmt=fmt, encoding='gbk') == font
    stream.seek(0)
    assert bmfont.Font.read(stream, encoding='gbk') == font
    assert font.to_bytes(fmt=fmt, encoding='gbk') == data


@pytest.mark.parametrize('fmt', ['xml', 'text'])
@pytest.mark.parametrize('encoding', ['utf-8-sig', 'utf-16'])
def test_bom_occurs_only_at_the_start(fmt: bmfont.Format, encoding: str) -> None:
    font = bmfont.Font.from_string(_XML)
    data = font.to_bytes(fmt=fmt, encoding=encoding)
    bom = ''.encode(encoding)
    assert data.startswith(bom)
    assert data.count(bom) == 1
    assert bmfont.Font.from_bytes(data, encoding=encoding) == font
    if fmt == 'xml' or encoding == 'utf-8-sig':
        assert bmfont.Font.from_bytes(data) == font


def test_encoding_overrides_xml_declaration_for_bytes_only() -> None:
    assert bmfont.Font.from_bytes(_XML.encode('gbk'), encoding='gbk') == bmfont.Font.from_string(
        _XML
    )
    with pytest.raises(TypeError, match='encoding'):
        bmfont.Font.from_string(_XML, encoding='gbk')  # pyright: ignore[reportCallIssue]


@pytest.mark.parametrize('fmt', ['text', 'binary'])
def test_unencodable_name_leaves_stream_unchanged(fmt: bmfont.Format) -> None:
    font = bmfont.Font.from_string(_XML)
    font.info.face = 'Example'
    font.pages = ['a.png', '雪.png']
    target = BytesIO(b'unchanged')
    with pytest.raises(UnicodeEncodeError):
        font.write(target, fmt=fmt, encoding='ascii')
    assert target.getvalue() == b'unchanged'


def test_edit_and_roundtrip_inside_a_zip_stream() -> None:
    buffer = BytesIO()
    font = bmfont.Font.from_string(_XML)
    font.info.face = 'A "face" <&> 𠀀'
    font.info.unicode = False
    font.info.charset = 'ANSI'
    font.pages[1] = 'sheet\t&\n"name".png'
    font.chars[131072].x_advance = 14
    with ZipFile(buffer, 'w') as archive, archive.open('font.fnt', 'w') as stream:
        assert font.write(stream) is None
        assert not stream.closed
    with ZipFile(buffer) as archive, archive.open('font.fnt') as stream:
        assert bmfont.Font.read(stream) == font
        assert not stream.closed


def test_counts_are_derived_from_actual_records() -> None:
    xml = _XML.replace('pages="2"', 'pages="0"').replace('count="2"', 'count="1"')
    font = bmfont.Font.from_string(xml)
    assert len(font.pages) == len(font.chars) == len(font.kernings) == 2
    font.pages.append('another.png')
    del font.chars[-1]
    font.kernings.clear()
    root = ET.fromstring(font.to_bytes())
    assert root[1].get('pages') == '3'
    assert [node.get('id') for node in root.findall('pages/page')] == ['0', '1', '2']
    assert root[3].get('count') == '1'
    assert root.find('kernings') is None


@pytest.mark.parametrize('fmt', ['xml', 'text', 'binary'])
def test_distinct_pages_can_reference_the_same_file(fmt: bmfont.Format) -> None:
    font = replace(bmfont.Font.from_string(_XML), pages=['sheet.png', 'sheet.png'])
    assert bmfont.Font.from_bytes(font.to_bytes(fmt=fmt)) == font


@pytest.mark.parametrize('fmt', ['xml', 'text', 'binary'])
def test_empty_descriptor_roundtrips_without_implicit_pages(fmt: bmfont.Format) -> None:
    font = bmfont.Font.from_string(_XML)
    font.pages.clear()
    font.chars.clear()
    font.kernings.clear()
    font.layout.page_width = font.layout.page_height = 0
    assert bmfont.Font.from_bytes(font.to_bytes(fmt=fmt)) == font


def test_convert_between_xml_and_text() -> None:
    font = bmfont.Font.from_string(_XML, fmt='xml')
    text = font.to_bytes(fmt='text')
    assert text.startswith('info face="雪 & 山"'.encode())
    assert b'file="two & three.png"' in text
    with ZipFile(BytesIO(), 'w') as archive:
        with archive.open('font.fnt', 'w') as stream:
            font.write(stream, fmt='text')
        with archive.open('font.fnt') as stream:
            converted = bmfont.Font.read(stream)
            assert not stream.closed
    assert converted == font
    assert list(converted.chars) == list(font.chars)
    assert list(converted.kernings) == list(font.kernings)
    assert converted.to_bytes() == font.to_bytes(fmt='xml')


@pytest.mark.parametrize('fmt', ['xml', 'text', 'binary'])
def test_subclass_receives_the_complete_descriptor(fmt: bmfont.Format) -> None:
    @dataclass
    class CustomFont(bmfont.Font):
        counts: tuple[int, int, int] = field(init=False)

        def __post_init__(self) -> None:
            self.counts = len(self.pages), len(self.chars), len(self.kernings)

    font = replace(
        bmfont.Font.from_string(_XML),
        pages=['a.png', 'b.png', 'c.png'],
        kernings={(-1, 131072): -3},
    )
    data = font.to_bytes(fmt=fmt)
    parsed = CustomFont.from_bytes(data)
    assert isinstance(parsed, CustomFont)
    assert parsed.counts == (3, 2, 1)
    assert parsed.to_bytes(fmt=fmt) == data
    assert CustomFont.read(BytesIO(data)) == parsed
    if fmt != 'binary':
        assert CustomFont.from_string(data.decode()) == parsed


def test_write_applies_subclass_validation_after_editing() -> None:
    class SinglePageFont(bmfont.Font):
        def validate(self) -> None:
            super().validate()
            if len(self.pages) != 1:
                raise ValueError('Expected one page')

    font = SinglePageFont.from_string(_XML)
    with pytest.raises(ValueError, match='Expected one page'):
        font.to_bytes()
    font.pages.pop()
    font.chars[131072].page = 0
    assert SinglePageFont.from_bytes(font.to_bytes()) == font


def test_bytes_and_string_constructors_reject_the_wrong_input_type() -> None:
    with pytest.raises(TypeError, match='bytes'):
        bmfont.Font.from_bytes(_XML)  # pyright: ignore[reportArgumentType]
    with pytest.raises(TypeError, match='str'):
        bmfont.Font.from_string(_XML.encode())  # pyright: ignore[reportArgumentType]


def test_explicit_format_disables_detection() -> None:
    text = bmfont.Font.from_string(_XML).to_bytes(fmt='text')
    with pytest.raises(ValueError):
        bmfont.Font.from_bytes(text, fmt='xml')
    with pytest.raises(ValueError):
        bmfont.Font.from_string(_XML, fmt='text')


def test_unknown_format_fails_without_writing() -> None:
    with pytest.raises(ValueError, match='other'):
        bmfont.Font.from_string(_XML, fmt='other')  # pyright: ignore[reportArgumentType]
    stream = BytesIO()
    with pytest.raises(ValueError, match='other'):
        bmfont.Font.from_string(_XML).write(stream, fmt='other')  # pyright: ignore[reportArgumentType]
    assert not stream.getvalue()


def test_streams_start_at_their_current_positions_and_remain_open_on_error() -> None:
    prefix = b'header'
    stream = BytesIO()
    stream.write(prefix)
    font = bmfont.Font.from_string(_XML)
    font.write(stream)
    assert stream.getvalue() == prefix + font.to_bytes()
    stream.seek(len(prefix))
    assert bmfont.Font.read(stream) == font
    with pytest.raises(ValueError):
        bmfont.Font.read(stream)
    assert not stream.closed


@pytest.mark.parametrize(
    ('before', 'after', 'message'),
    [
        ('<font>', '<other>', 'XML'),
        ('<font>', '<font ext="1">', 'font.ext'),
        ('</font>', '<extra/></font>', 'extra'),
        ('</font>', '<info/></font>', 'Duplicate.*info'),
        ('<pages>', '<pages>unexpected', 'text.*pages'),
        ('</pages>', '<image/></pages>', 'image.*pages'),
        ('<chars count="2">', '<chars>', 'chars.count'),
        ('count="2"', 'count="many"', 'count'),
        ('outline="2"', 'outline=""', 'info.*outline'),
        ('outline="2"', 'outline="bad"', 'info.*outline'),
        ('aa="4"', '', 'info.aa'),
        ('bold="1"', 'bold="2"', 'info.*bold'),
        ('padding="1,2,3,4"', 'padding="1,2"', 'info.*padding'),
        ('spacing="5,6"', 'spacing="5,6,7"', 'info.*spacing'),
        ('aa="4"', 'aa="4_0"', 'info.*aa'),
        ('aa="4"', 'aa="４"', 'info.*aa'),
        ('base="28"', 'base="unknown"', 'common.*base'),
        ('alphaChnl="0"', '', 'common.*alphaChnl'),
        ('redChnl="1"', 'redChnl="5"', 'common.*redChnl'),
        ('id="1" file', 'id="0" file', r'page\[1\].*id=1.*0'),
        ('id="0" file', 'id="1" file', r'page\[0\].*id=0.*1'),
        ('id="1" file', 'id="3" file', r'page\[1\].*id=1.*3'),
        ('file="two &amp; three.png"', '', r'page\[1\]\.file'),
        ('id="1" file="two &amp; three.png"', 'id="0"', r'page\[1\]\.file'),
        ('id="-1"', 'id="131072"', r'char\[1\].*Duplicate.*131072'),
        ('xadvance="13"', '', r'char\[0\].xadvance'),
        ('page="1"', '', r'char\[0\].page'),
        ('chnl="12"', '', r'char\[0\].chnl'),
        ('chnl="12"', 'chnl="16"', r'char\[0\].*chnl'),
        ('chnl="12"', 'chnl="-1"', r'char\[0\].*chnl'),
        ('chnl="12"', 'chnl="12" extra="1"', r'char\[0\].extra'),
        ('chnl="12"/>', 'chnl="12"><extra/></char>', 'extra.*char'),
        (
            'first="-1" second="131072"',
            'first="131072" second="-1"',
            r'kerning\[1\].*Duplicate.*131072.*-1',
        ),
        ('amount="-2"', 'amount="bad"', r'kerning\[0\].*amount'),
    ],
)
def test_rejects_ambiguous_or_malformed_records(before: str, after: str, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        bmfont.Font.from_string(_XML.replace(before, after, 1))


@pytest.mark.parametrize('tag', ['info', 'common', 'pages', 'chars'])
def test_missing_section_reports_its_name(tag: str) -> None:
    root = ET.fromstring(_XML)
    node = root.find(tag)
    assert node is not None
    root.remove(node)
    with pytest.raises(ValueError, match=tag):
        bmfont.Font.from_bytes(ET.tostring(root))


@pytest.mark.parametrize(
    'data', [b'<document/>', b'<font>', b'<?xml version="1.0" encoding="bad-charset"?><font/>']
)
def test_bad_document_raises_value_error(data: bytes) -> None:
    with pytest.raises(ValueError):
        bmfont.Font.from_bytes(data)


def test_baseline_can_exceed_the_line_advance() -> None:
    font = bmfont.Font.from_string(_XML.replace('base="28"', 'base="40"'))
    assert font.layout.validate() is None
    assert bmfont.Font.from_bytes(font.to_bytes()).layout.baseline == 40


def test_reads_invalid_layout_for_repair_and_checks_before_writing() -> None:
    font = bmfont.Font.from_string(_XML.replace('page="1"', 'page="9"'))
    target = BytesIO(b'unchanged')
    with pytest.raises(ValueError, match='page=9') as exc:
        font.write(target)
    assert 'chars[131072]' in exc.value.__notes__
    assert target.getvalue() == b'unchanged'
    font.chars[131072].page = 1
    font.write(target)
    assert bmfont.Font.from_bytes(target.getvalue()) == font


@pytest.mark.parametrize('bad', ['\0', '\ud800', '\ufffe'])
def test_rejects_invalid_xml_characters_before_writing(bad: str) -> None:
    font = bmfont.Font.from_string(_XML)
    font.pages[1] += bad
    target = BytesIO()
    with pytest.raises(ValueError, match=r'page\[1\].file'):
        font.write(target)
    assert not target.getvalue()


def test_io_errors_propagate() -> None:
    class BrokenStream:
        def read(self, size: int = -1) -> bytes:
            raise OSError('read error')

        def write(self, data: bytes) -> int:
            raise OSError('write error')

    stream = BrokenStream()
    with pytest.raises(OSError, match='read error'):
        bmfont.Font.read(stream)
    with pytest.raises(OSError, match='write error'):
        bmfont.Font.from_string(_XML).write(stream)
