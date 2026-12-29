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
    data = dumps(font)
    offset = 0
    size = len(data)
    while offset < len(data):
        # On a short write, limit subsequent copies to what the writer accepted.
        chunk = data[offset : offset + size]
        written = fp.write(chunk)
        if written is None or written <= 0 or written > len(chunk):
            raise OSError(f'Invalid byte count returned by write(): {written!r}')
        offset += written
        size = written


def dumps(font: Font, /) -> bytes:
    """Validate the current font and serialize its descriptor as UTF-8 XML."""
    font.validate()
    return _xml.encode(font)
