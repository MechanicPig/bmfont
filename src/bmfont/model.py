"""Editable AngelCode BMFont descriptors and their component models."""

from dataclasses import KW_ONLY, dataclass, field
from enum import Enum, Flag
from io import Reader, Writer
from typing import Literal, Self

type Format = Literal['xml', 'text', 'binary']


class Channel(Flag):
    """Texture channel mask for a glyph (char.chnl)."""

    BLUE = 1
    GREEN = 2
    RED = 4
    ALPHA = 8
    ALL = BLUE | GREEN | RED | ALPHA

    B = BLUE
    G = GREEN
    R = RED
    A = ALPHA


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
    right, bottom, left. Spacing is horizontal, vertical. Only the binary
    descriptor has a fixed_height flag.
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
    fixed_height: bool = False

    def validate(self) -> None:
        """Check generation settings independently of the generated textures."""
        if self.height_percent <= 0:
            raise ValueError(f'height_percent must be positive, got {self.height_percent}')
        if self.aa < 1:
            raise ValueError(f'aa must be at least 1, got {self.aa}')
        if len(self.padding) != 4 or min(self.padding) < 0:
            raise ValueError(f'padding needs four nonnegative values, got {self.padding}')
        if len(self.spacing) != 2 or min(self.spacing) < 0:
            raise ValueError(f'spacing needs two nonnegative values, got {self.spacing}')
        if self.outline < 0:
            raise ValueError(f'outline must be nonnegative, got {self.outline}')


@dataclass(kw_only=True)
class FontLayout:
    """Line metrics, texture dimensions and channel contents from the common section.

    The baseline is measured in pixels from the top of the line. The default
    texture has white RGB channels and stores glyph coverage in alpha.
    """

    line_height: int
    baseline: int
    page_width: int
    page_height: int
    packed: bool = False
    alpha: ChannelContent = ChannelContent.GLYPH
    red: ChannelContent = ChannelContent.ONE
    green: ChannelContent = ChannelContent.ONE
    blue: ChannelContent = ChannelContent.ONE

    def validate(self) -> None:
        """Check line metrics and page dimensions, allowing a layout without pages."""
        if self.line_height <= 0:
            raise ValueError(f'line_height must be positive, got {self.line_height}')
        if self.baseline < 0:
            raise ValueError(f'baseline must be nonnegative, got {self.baseline}')
        if self.page_width < 0:
            raise ValueError(f'page_width must be nonnegative, got {self.page_width}')
        if self.page_height < 0:
            raise ValueError(f'page_height must be nonnegative, got {self.page_height}')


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

    def validate(self, layout: FontLayout | None = None) -> None:
        """Check the rectangle and page index for negative values.

        With a layout, also check that the rectangle fits on a page.
        Font.validate() checks that the referenced page exists.
        """
        if self.page < 0:
            raise ValueError(f'page={self.page} must be nonnegative')
        if self.x < 0 or self.y < 0:
            raise ValueError(f'Coordinates must be nonnegative, got x={self.x}, y={self.y}')
        if self.width < 0 or self.height < 0:
            raise ValueError(
                f'Dimensions must be nonnegative, got width={self.width}, height={self.height}'
            )
        if layout is None:
            return
        if self.x + self.width > layout.page_width:
            raise ValueError(
                f'Invalid x={self.x}, width={self.width} for page width {layout.page_width}'
            )
        if self.y + self.height > layout.page_height:
            raise ValueError(
                f'Invalid y={self.y}, height={self.height} for page height {layout.page_height}'
            )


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

    @classmethod
    def read(
        cls, fp: Reader[bytes], /, *, fmt: Format | None = None, encoding: str | None = None
    ) -> Self:
        """Read from the current position of a binary stream and leave it open."""
        return cls.from_bytes(fp.read(), fmt=fmt, encoding=encoding)

    @classmethod
    def from_bytes(
        cls, data: bytes, /, *, fmt: Format | None = None, encoding: str | None = None
    ) -> Self:
        """Parse a descriptor, detecting its format unless specified.

        An explicit encoding applies to the entire XML or text descriptor and
        only the names in binary v3. Call validate() to check the layout.
        """
        from . import _codec

        if not isinstance(data, bytes):
            raise TypeError('Expected bytes for a BMFont descriptor')
        return _codec.decode(cls, data, fmt, encoding)

    @classmethod
    def from_string(cls, text: str, /, *, fmt: Literal['xml', 'text'] | None = None) -> Self:
        """Parse an already decoded XML or text descriptor."""
        from . import _codec

        if not isinstance(text, str):
            raise TypeError('Expected str for a decoded BMFont descriptor')
        return _codec.decode(cls, text, fmt, None)

    def write(self, fp: Writer[bytes], /, *, fmt: Format = 'xml', encoding: str = 'utf-8') -> None:
        """Validate and encode before writing to a caller-owned binary stream."""
        fp.write(self.to_bytes(fmt=fmt, encoding=encoding))

    def to_bytes(self, *, fmt: Format = 'xml', encoding: str = 'utf-8') -> bytes:
        """Validate and serialize as XML, text or binary v3."""
        from . import _codec

        self.validate()
        return _codec.encode(self, fmt, encoding)

    def validate(self) -> None:
        """Check generation settings, layout metrics and glyph placement.

        Raise ValueError on the first inconsistency, with a note identifying
        the character ID for glyph errors. Leave the font and textures untouched.
        """
        self.info.validate()
        layout = self.layout
        layout.validate()
        page_count = len(self.pages)
        if page_count and (layout.page_width == 0 or layout.page_height == 0):
            raise ValueError(
                f'Pages require positive dimensions, got page_width={layout.page_width}, '
                f'page_height={layout.page_height}'
            )

        for code, glyph in self.chars.items():
            try:
                if glyph.page >= page_count:
                    raise ValueError(f'page={glyph.page} out of range for {page_count} pages')
                glyph.validate(layout)
            except ValueError as error:
                error.add_note(f'chars[{code}]')
                raise
