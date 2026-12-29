"""Type inference for client code. Checked by Pyright only."""

# pyright: reportUnnecessaryTypeIgnoreComment=error

from typing import assert_type

import bmfont


def edit(font: bmfont.Font) -> None:
    assert_type(font.pages, list[str])
    glyph = assert_type(font.chars[ord('A')], bmfont.Glyph)
    if glyph.page is not None:
        assert_type(font.pages[glyph.page], str)
    assert_type(font.kernings.get((ord('A'), ord('V')), 0), int)
    font.common.alpha_channel = bmfont.ChannelContent.GLYPH
    glyph.channel = bmfont.Channel.ALPHA
    glyph.channel = bmfont.ChannelContent.GLYPH  # pyright: ignore[reportAttributeAccessIssue]
    font.chars['A'] = glyph  # pyright: ignore[reportArgumentType]
