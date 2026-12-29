"""Read and write editable BMFont descriptors on caller-owned streams."""

from io import Reader, Writer
from typing import Literal, Self

from ._codec import decode, encode
from .model import FontData, Format


class Font(FontData):
    """One editable descriptor. Page numbers are indices into the filename list.

    Editing the list does not update glyph references. Character IDs and kerning
    pairs are dictionary keys. Supplied containers are retained by reference.
    """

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
        if not isinstance(data, bytes):
            raise TypeError('Expected bytes for a BMFont descriptor')
        return decode(cls, data, fmt, encoding)

    @classmethod
    def from_string(cls, text: str, /, *, fmt: Literal['xml', 'text'] | None = None) -> Self:
        """Parse an already decoded XML or text descriptor."""
        if not isinstance(text, str):
            raise TypeError('Expected str for a decoded BMFont descriptor')
        return decode(cls, text, fmt, None)

    def write(self, fp: Writer[bytes], /, *, fmt: Format = 'xml', encoding: str = 'utf-8') -> None:
        """Validate and encode before writing to a caller-owned binary stream."""
        fp.write(self.to_bytes(fmt=fmt, encoding=encoding))

    def to_bytes(self, *, fmt: Format = 'xml', encoding: str = 'utf-8') -> bytes:
        """Validate and serialize as XML, text or binary v3."""
        self.validate()
        return encode(self, fmt, encoding)
