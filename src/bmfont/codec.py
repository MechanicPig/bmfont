"""Read and write complete BMFont descriptors on caller-owned binary streams."""

from io import Reader, Writer

from . import _xml
from .model import Font


def load(fp: Reader[bytes], /) -> Font:
    """Read an XML descriptor from the current position, leaving the stream open."""
    return loads(fp.read())


def loads(data: bytes | str, /) -> Font:
    """Parse XML bytes or decoded text. Call Font.validate() to check the layout."""
    return _xml.decode(data)


def dump(font: Font, fp: Writer[bytes], /) -> None:
    """Validate and encode before writing UTF-8 XML. Leave the stream open."""
    fp.write(dumps(font))


def dumps(font: Font, /) -> bytes:
    """Validate the current font and serialize its descriptor as UTF-8 XML."""
    font.validate()
    return _xml.encode(font)
