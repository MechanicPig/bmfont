"""Public editing workflows, independent of the descriptor encoding."""

from dataclasses import asdict, replace

import pytest

import bmfont


def make_font() -> bmfont.Font:
    return bmfont.Font(
        bmfont.Info('Example', 32),
        bmfont.Common(
            line_height=36,
            base=28,
            scale_width=128,
            scale_height=64,
            alpha_channel=bmfont.ChannelContent.GLYPH,
            red_channel=bmfont.ChannelContent.ONE,
            green_channel=bmfont.ChannelContent.ONE,
            blue_channel=bmfont.ChannelContent.ONE,
        ),
    )


def test_info_defaults_for_new_fonts() -> None:
    assert bmfont.Info('Example', 32) == bmfont.Info(
        'Example',
        32,
        bold=False,
        italic=False,
        charset='',
        unicode=True,
        stretch_height=100,
        smooth=True,
        aa=1,
        padding=(0, 0, 0, 0),
        spacing=(1, 1),
        outline=0,
    )


@pytest.mark.parametrize('field', ['alpha_channel', 'red_channel', 'green_channel', 'blue_channel'])
def test_unpacked_font_still_requires_each_channel_content(field: str) -> None:
    common = make_font().common
    assert common.packed is False
    attrs = asdict(common)
    del attrs[field]
    with pytest.raises(TypeError, match=field):
        bmfont.Common(**attrs)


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
