"""Type inference for client code. Checked by Pyright only."""

# pyright: reportUnnecessaryTypeIgnoreComment=error

from typing import assert_type

import bmfont


def edit(font: bmfont.Font) -> None:
    assert_type(font.validate(), None)
    assert_type(font.info, bmfont.FontInfo)
    assert_type(font.layout, bmfont.FontLayout)
    assert_type(font.pages, list[str])
    glyph = assert_type(font.chars[ord('A')], bmfont.Glyph)
    assert_type(glyph.page, int)
    assert_type(glyph.channel, bmfont.Channel)
    assert_type(font.pages[glyph.page], str)
    assert_type(font.info.charset, str)
    assert_type(font.info.height_percent, int)
    assert_type(font.layout.baseline, int)
    assert_type(font.layout.page_width, int)
    assert_type(font.layout.page_height, int)
    assert_type(font.layout.packed, bool)
    assert_type(font.layout.alpha, bmfont.ChannelContent)
    assert_type(font.kernings.get((ord('A'), ord('V')), 0), int)
    font.layout.alpha = bmfont.ChannelContent.GLYPH
    glyph.channel = bmfont.Channel.RED | bmfont.Channel.ALPHA
    assert_type(glyph.channel & bmfont.Channel.ALPHA, bmfont.Channel)
    assert_type(bmfont.Channel.RED in glyph.channel, bool)
    glyph.channel = bmfont.ChannelContent.GLYPH  # pyright: ignore[reportAttributeAccessIssue]
    font.chars['A'] = glyph  # pyright: ignore[reportArgumentType]
