"""Type inference for client code. Checked by Pyright only."""

# pyright: reportUnnecessaryTypeIgnoreComment=error

from dataclasses import replace
from io import BytesIO, StringIO
from typing import assert_type

import bmfont


def read_and_write(data: bytes, text: str) -> None:
    font = assert_type(bmfont.load(BytesIO(data)), bmfont.Font)
    assert_type(bmfont.loads(data), bmfont.Font)
    assert_type(bmfont.loads(text), bmfont.Font)
    assert_type(bmfont.dump(font, BytesIO()), None)
    assert_type(bmfont.dumps(font), bytes)
    fmt: bmfont.Format = 'text'
    assert_type(bmfont.load(BytesIO(data), fmt=fmt), bmfont.Font)
    assert_type(bmfont.loads(text, fmt=fmt), bmfont.Font)
    assert_type(bmfont.dump(font, BytesIO(), fmt=fmt), None)
    assert_type(bmfont.dumps(font, fmt=fmt), bytes)
    assert_type(bmfont.load(BytesIO(data), encoding='gbk'), bmfont.Font)
    assert_type(bmfont.loads(data, fmt='binary', encoding='gbk'), bmfont.Font)
    assert_type(bmfont.dump(font, BytesIO(), encoding='gbk'), None)
    assert_type(bmfont.dumps(font, fmt='binary', encoding='gbk'), bytes)
    assert_type(replace(font, pages=['sheet.png']), bmfont.Font)
    bmfont.load(StringIO(text))  # pyright: ignore[reportArgumentType]
    bmfont.loads(text, fmt='binary')  # pyright: ignore[reportCallIssue, reportArgumentType]
    bmfont.loads(text, encoding='gbk')  # pyright: ignore[reportCallIssue, reportArgumentType]
    bmfont.dump(font, StringIO())  # pyright: ignore[reportArgumentType]


def edit(font: bmfont.Font) -> None:
    assert_type(font.validate(), None)
    assert_type(font.info, bmfont.FontInfo)
    assert_type(font.layout, bmfont.FontLayout)
    assert_type(font.info.validate(), None)
    assert_type(font.layout.validate(), None)
    assert_type(font.pages, list[str])
    glyph = assert_type(font.chars[ord('A')], bmfont.Glyph)
    assert_type(glyph.validate(), None)
    assert_type(glyph.validate(font.layout), None)
    assert_type(glyph.page, int)
    assert_type(glyph.channel, bmfont.Channel)
    assert_type(font.pages[glyph.page], str)
    assert_type(font.info.charset, str)
    assert_type(font.info.fixed_height, bool)
    assert_type(font.info.height_percent, int)
    assert_type(font.layout.baseline, int)
    assert_type(font.layout.page_width, int)
    assert_type(font.layout.page_height, int)
    assert_type(font.layout.packed, bool)
    assert_type(font.layout.alpha, bmfont.ChannelContent)
    assert_type(font.kernings.get((ord('A'), ord('V')), 0), int)
    font.layout.alpha = bmfont.ChannelContent.GLYPH
    glyph.channel = bmfont.Channel.RED | bmfont.Channel.ALPHA
    assert_type(bmfont.Channel.R | bmfont.Channel.A, bmfont.Channel)
    assert_type(glyph.channel & bmfont.Channel.ALPHA, bmfont.Channel)
    assert_type(bmfont.Channel.RED in glyph.channel, bool)
    glyph.channel = bmfont.ChannelContent.GLYPH  # pyright: ignore[reportAttributeAccessIssue]
    font.chars['A'] = glyph  # pyright: ignore[reportArgumentType]
