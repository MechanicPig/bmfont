"""Public editing workflows, independent of the descriptor encoding."""

from dataclasses import replace

import pytest

import bmfont


def make_font() -> bmfont.Font:
    return bmfont.Font(
        info=bmfont.FontInfo('Example', 32),
        layout=bmfont.FontLayout(
            line_height=36,
            baseline=28,
            page_width=128,
            page_height=64,
        ),
    )


def test_font_info_defaults() -> None:
    assert bmfont.FontInfo('Example', 32) == bmfont.FontInfo(
        'Example',
        32,
        bold=False,
        italic=False,
        charset='',
        unicode=True,
        height_percent=100,
        smooth=True,
        aa=1,
        padding=(0, 0, 0, 0),
        spacing=(1, 1),
        outline=0,
        fixed_height=False,
    )


def test_layout_defaults_to_white_glyphs_with_alpha_coverage() -> None:
    layout = make_font().layout
    assert layout.packed is False
    assert layout.alpha is bmfont.ChannelContent.GLYPH
    assert layout.red is layout.green is layout.blue is bmfont.ChannelContent.ONE


def test_layout_channels_can_be_overridden_independently() -> None:
    layout = bmfont.FontLayout(
        line_height=36,
        baseline=28,
        page_width=128,
        page_height=64,
        red=bmfont.ChannelContent.ZERO,
    )
    assert layout.red is bmfont.ChannelContent.ZERO
    assert layout.green is layout.blue is bmfont.ChannelContent.ONE
    assert layout.alpha is bmfont.ChannelContent.GLYPH


def test_edit_by_character_id_and_page_index() -> None:
    font = make_font()
    font.pages.append('textures/sheet.png')
    font.pages.append('sheet 2.png')
    code = ord('𠀀')
    font.chars[code] = bmfont.Glyph(
        x=0,
        y=2,
        width=11,
        height=17,
        x_offset=-2,
        y_offset=3,
        x_advance=10,
        page=1,
    )
    glyph = font.chars[code]
    assert glyph.channel is bmfont.Channel.ALL
    assert font.pages[glyph.page] == 'sheet 2.png'
    font.pages.reverse()
    assert font.pages[glyph.page] == 'textures/sheet.png'
    glyph.x_advance += 1
    assert font.chars[code].x_advance == 11


def test_page_order_affects_font_equality() -> None:
    font = make_font()
    font.pages.extend(['a.png', 'b.png'])
    assert font == replace(font, pages=['a.png', 'b.png'])
    assert font != replace(font, pages=['b.png', 'a.png'])


def test_kerning_is_directional_and_zero_is_an_explicit_entry() -> None:
    font = make_font()
    a, v = ord('A'), ord('V')
    font.kernings[a, v] = -2
    font.kernings[v, a] = 0
    assert font.kernings[a, v] == -2
    assert font.kernings[v, a] == 0
    del font.kernings[v, a]
    assert (v, a) not in font.kernings


def test_empty_font_has_no_implicit_or_shared_entries() -> None:
    first, second = make_font(), make_font()
    first.pages.append('page.png')
    first.chars[9] = bmfont.Glyph(
        x=0,
        y=0,
        width=0,
        height=0,
        x_offset=0,
        y_offset=0,
        x_advance=9,
        page=0,
        channel=bmfont.Channel.ALPHA,
    )
    first.kernings[9, 9] = 1
    assert not second.pages and not second.chars and not second.kernings
    assert first.pages[first.chars[9].page] == 'page.png'
    assert first.chars[9].channel is bmfont.Channel.ALPHA


def test_glyph_requires_explicit_page() -> None:
    with pytest.raises(TypeError, match='page'):
        bmfont.Glyph(  # pyright: ignore[reportCallIssue]
            x=0,
            y=0,
            width=1,
            height=1,
            x_offset=0,
            y_offset=0,
            x_advance=1,
            channel=bmfont.Channel.ALL,
        )


def test_short_channel_names_alias_the_full_names() -> None:
    channel = bmfont.Channel
    assert channel.R is channel.RED
    assert channel.G is channel.GREEN
    assert channel.B is channel.BLUE
    assert channel.A is channel.ALPHA
    assert channel.R | channel.A == channel(12)
    assert [item.name for item in channel] == ['BLUE', 'GREEN', 'RED', 'ALPHA']


def test_glyph_channels_combine_as_a_bitmask() -> None:
    mask = bmfont.Channel.RED | bmfont.Channel.ALPHA
    assert mask == bmfont.Channel(12)
    assert bmfont.Channel.RED in mask
    assert bmfont.Channel.BLUE not in mask
    assert mask & bmfont.Channel.ALPHA == bmfont.Channel.ALPHA
    assert bmfont.Channel.ALL.value == 15
    with pytest.raises(ValueError):
        bmfont.Channel(16)


def test_channel_and_channel_content_use_separate_vocabularies() -> None:
    assert bmfont.ChannelContent(0) is bmfont.ChannelContent.GLYPH
    assert bmfont.ChannelContent(4) is bmfont.ChannelContent.ONE
    assert bmfont.Channel(4) is bmfont.Channel.RED


@pytest.mark.parametrize(
    ('field', 'value'),
    [
        ('height_percent', 0),
        ('aa', 0),
        ('padding', (0, 0, -1, 0)),
        ('padding', (0, 0)),
        ('spacing', (0, -1)),
        ('spacing', ()),
        ('outline', -1),
    ],
)
def test_validate_reports_invalid_generation_settings(field: str, value: object) -> None:
    font = make_font()
    setattr(font.info, field, value)
    with pytest.raises(ValueError, match=field):
        font.info.validate()
    with pytest.raises(ValueError, match=field):
        font.validate()


def test_supersampling_is_not_limited_to_the_generator_presets() -> None:
    assert bmfont.FontInfo('Example', 32, aa=8).validate() is None


@pytest.mark.parametrize(
    ('field', 'value'),
    [
        ('line_height', 0),
        ('baseline', -1),
        ('page_width', -1),
        ('page_height', -1),
    ],
)
def test_validate_reports_invalid_layout(field: str, value: int) -> None:
    font = make_font()
    setattr(font.layout, field, value)
    with pytest.raises(ValueError, match=field):
        font.layout.validate()
    with pytest.raises(ValueError, match=field):
        font.validate()


@pytest.mark.parametrize('field', ['page_width', 'page_height'])
def test_zero_dimension_requires_an_empty_page_list(field: str) -> None:
    font = make_font()
    setattr(font.layout, field, 0)
    assert font.layout.validate() is None
    assert font.validate() is None
    font.pages.append('page.png')
    with pytest.raises(ValueError, match=f'{field}=0'):
        font.validate()


@pytest.fixture
def font_with_glyph() -> bmfont.Font:
    font = make_font()
    font.pages.append('sheet.png')
    font.chars[65] = bmfont.Glyph(
        x=120, y=48, width=8, height=16, x_offset=-2, y_offset=-1, x_advance=0, page=0
    )
    return font


@pytest.mark.parametrize('field', ['x', 'y', 'width', 'height', 'page'])
def test_negative_glyph_fields_are_invalid_without_a_layout(
    font_with_glyph: bmfont.Font, field: str
) -> None:
    glyph = font_with_glyph.chars[65]
    setattr(glyph, field, -1)
    with pytest.raises(ValueError, match=f'{field}=-1'):
        glyph.validate()
    with pytest.raises(ValueError, match=f'{field}=-1'):
        glyph.validate(font_with_glyph.layout)
    with pytest.raises(ValueError, match=f'{field}=-1') as exc:
        font_with_glyph.validate()
    assert 'chars[65]' in exc.value.__notes__


@pytest.mark.parametrize('field, value', [('width', 9), ('height', 17)])
def test_validate_identifies_out_of_bounds_glyph(
    font_with_glyph: bmfont.Font, field: str, value: int
) -> None:
    glyph = font_with_glyph.chars[65]
    setattr(glyph, field, value)
    assert glyph.validate() is None
    with pytest.raises(ValueError, match=f'{field}={value}'):
        glyph.validate(font_with_glyph.layout)
    with pytest.raises(ValueError, match=f'{field}={value}') as exc:
        font_with_glyph.validate()
    assert 'chars[65]' in exc.value.__notes__


def test_validate_allows_repair_and_rechecks_current_pages(font_with_glyph: bmfont.Font) -> None:
    font = font_with_glyph
    glyph = font.chars[65]
    glyph.page = 1
    assert glyph.validate() is None
    assert glyph.validate(font.layout) is None
    with pytest.raises(ValueError, match='page=1') as exc:
        font.validate()
    assert 'chars[65]' in exc.value.__notes__
    assert glyph.page == 1
    glyph.page = 0
    assert font.validate() is None
    font.pages.clear()
    with pytest.raises(ValueError, match='page=0'):
        font.validate()


def test_validate_accepts_signed_metrics_empty_glyphs_and_large_ids(
    font_with_glyph: bmfont.Font,
) -> None:
    font = font_with_glyph
    font.info.size = -32
    font.layout.baseline = font.layout.line_height
    font.chars[0x110000] = replace(font.chars[65], width=0, height=0, x_advance=-1)
    font.kernings[65, 0x110000] = -3
    assert font.validate() is None
