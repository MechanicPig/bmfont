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

    def validate(self) -> None:
        """Check generation settings, layout metrics and glyph placement.

        Raise ValueError on the first inconsistency. This checks the current
        in-memory values without changing them or opening any texture files.
        """
        info = self.info
        if info.height_percent <= 0:
            raise ValueError(f'info.height_percent must be positive, got {info.height_percent}')
        if info.aa < 1:
            raise ValueError(f'info.aa must be at least 1, got {info.aa}')
        if len(info.padding) != 4 or min(info.padding) < 0:
            raise ValueError(f'info.padding needs four nonnegative values, got {info.padding}')
        if len(info.spacing) != 2 or min(info.spacing) < 0:
            raise ValueError(f'info.spacing needs two nonnegative values, got {info.spacing}')
        if info.outline < 0:
            raise ValueError(f'info.outline must be nonnegative, got {info.outline}')

        layout = self.layout
        if layout.line_height <= 0:
            raise ValueError(f'layout.line_height must be positive, got {layout.line_height}')
        if not 0 <= layout.baseline <= layout.line_height:
            raise ValueError(
                f'layout.baseline must be between 0 and {layout.line_height}, got {layout.baseline}'
            )
        min_size = 1 if self.pages else 0
        if layout.page_width < min_size:
            raise ValueError(
                f'layout.page_width must be at least {min_size}, got {layout.page_width}'
            )
        if layout.page_height < min_size:
            raise ValueError(
                f'layout.page_height must be at least {min_size}, got {layout.page_height}'
            )

        for code, glyph in self.chars.items():
            if not 0 <= glyph.page < len(self.pages):
                raise ValueError(
                    f'chars[{code}].page={glyph.page} out of range for {len(self.pages)} pages'
                )
            if glyph.x < 0 or glyph.width < 0 or glyph.x + glyph.width > layout.page_width:
                raise ValueError(
                    f'chars[{code}] x={glyph.x}, width={glyph.width} '
                    f'outside page width {layout.page_width}'
                )
            if glyph.y < 0 or glyph.height < 0 or glyph.y + glyph.height > layout.page_height:
                raise ValueError(
                    f'chars[{code}] y={glyph.y}, height={glyph.height} '
                    f'outside page height {layout.page_height}'
                )
