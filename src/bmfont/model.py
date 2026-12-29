"""The standard sections of an AngelCode BMFont descriptor, independent of its encoding."""

from dataclasses import KW_ONLY, dataclass, field
from enum import Enum, Flag


class Channel(Flag):
    """Texture channel mask for a glyph (char.chnl)."""

    BLUE = 1
    GREEN = 2
    RED = 4
    ALPHA = 8
    ALL = BLUE | GREEN | RED | ALPHA


class ChannelContent(Enum):
    """The data stored in one texture channel (common.*Chnl)."""

    GLYPH = 0
    OUTLINE = 1
    GLYPH_AND_OUTLINE = 2
    ZERO = 3
    ONE = 4


@dataclass
class FontInfo:
    """Source font and generation settings.

    height_percent is 100 for the original height. Padding is ordered top,
    right, bottom, left. Spacing is horizontal, vertical.
    """

    face: str
    size: int
    _: KW_ONLY
    bold: bool = False
    italic: bool = False
    charset: str = ''
    unicode: bool = True
    height_percent: int = 100
    smooth: bool = True
    aa: int = 1
    padding: tuple[int, int, int, int] = (0, 0, 0, 0)
    spacing: tuple[int, int] = (1, 1)
    outline: int = 0


@dataclass(kw_only=True)
class FontLayout:
    """Line metrics, texture dimensions and channel contents from the common section.

    The baseline is measured in pixels from the top of the line.
    """

    line_height: int
    baseline: int
    page_width: int
    page_height: int
    packed: bool = False
    alpha: ChannelContent
    red: ChannelContent
    green: ChannelContent
    blue: ChannelContent


@dataclass(kw_only=True)
class Glyph:
    """A texture rectangle and the positioning information for one character ID.

    Coordinates start at the top left of the page. Offsets and advance are signed.
    The page number is a zero-based index into Font.pages.
    """

    x: int
    y: int
    width: int
    height: int
    x_offset: int
    y_offset: int
    x_advance: int
    page: int
    channel: Channel = Channel.ALL


@dataclass
class Font:
    """One editable descriptor. Page numbers are indices into the filename list.

    Editing the list does not update glyph references. Character IDs and kerning
    pairs are dictionary keys. Supplied containers are retained by reference.
    """

    info: FontInfo
    layout: FontLayout
    _: KW_ONLY
    pages: list[str] = field(default_factory=list)
    chars: dict[int, Glyph] = field(default_factory=dict)
    kernings: dict[tuple[int, int], int] = field(default_factory=dict)
