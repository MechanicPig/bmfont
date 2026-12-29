"""The standard sections of an AngelCode BMFont descriptor, independent of its encoding."""

from dataclasses import KW_ONLY, dataclass, field
from enum import Enum, Flag


class Channel(Flag):
    """Texture channels used by a glyph (char.chnl)."""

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
class Info:
    """Source font and generation settings. None means the attribute was omitted.

    Padding is ordered top, right, bottom, left. Spacing is horizontal, vertical.
    """

    face: str
    size: int
    _: KW_ONLY
    bold: bool | None = None
    italic: bool | None = None
    charset: str | None = None
    unicode: bool | None = None
    stretch_height: int | None = None
    smooth: bool | None = None
    aa: int | None = None
    padding: tuple[int, int, int, int] | None = None
    spacing: tuple[int, int] | None = None
    outline: int | None = None


@dataclass(kw_only=True)
class Common:
    """Line metrics, texture dimensions and channel contents shared by all glyphs.

    base is the baseline distance from the top of the line, in pixels.
    """

    line_height: int
    base: int
    scale_width: int
    scale_height: int
    packed: bool | None = None
    alpha_channel: ChannelContent | None = None
    red_channel: ChannelContent | None = None
    green_channel: ChannelContent | None = None
    blue_channel: ChannelContent | None = None


@dataclass(kw_only=True)
class Glyph:
    """A texture rectangle and the positioning information for one character ID.

    Coordinates start at the top left of the page. Offsets and advance are signed.
    page is a zero-based index into Font.pages. An omitted page stays None.
    """

    x: int
    y: int
    width: int
    height: int
    x_offset: int
    y_offset: int
    x_advance: int
    page: int | None = None
    channel: Channel | None = None


@dataclass
class Font:
    """One editable descriptor. Page numbers are indices into the filename list.

    Editing the list does not update glyph references. Character IDs and kerning
    pairs are dictionary keys. Supplied containers are retained by reference.
    """

    info: Info
    common: Common
    _: KW_ONLY
    pages: list[str] = field(default_factory=list)
    chars: dict[int, Glyph] = field(default_factory=dict)
    kernings: dict[tuple[int, int], int] = field(default_factory=dict)
