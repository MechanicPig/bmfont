"""Read and write complete BMFont descriptors on caller-owned binary streams."""

from codecs import BOM_UTF8, BOM_UTF16_BE, BOM_UTF16_LE
from io import Reader, Writer
from typing import Literal

from . import _binary, _text, _xml
from .model import Font

_BOM = '\ufeff'

type Format = Literal['xml', 'text', 'binary']


def _detect(data: bytes | str) -> Format:
    if isinstance(data, str):
        return 'xml' if data.lstrip().startswith('<') else 'text'
    if data.startswith(_binary.MAGIC):
        return 'binary'
    # Let ElementTree handle XML encoding declarations and UTF-16 byte order.
    prefix = data.removeprefix(BOM_UTF8).lstrip()
    return 'xml' if prefix.startswith((b'<', b'\0', BOM_UTF16_BE, BOM_UTF16_LE)) else 'text'


def load(fp: Reader[bytes], /, *, fmt: Format | None = None) -> Font:
    """Read from the current position, detecting the format unless specified."""
    return loads(fp.read(), fmt=fmt)


def loads(data: bytes | str, /, *, fmt: Format | None = None) -> Font:
    """Parse a descriptor, leaving layout validation to Font.validate(). Binary requires bytes."""
    if isinstance(data, str):
        data = data.removeprefix(_BOM)
    if fmt is None:
        fmt = _detect(data)
    if fmt == 'xml':
        return _xml.decode(data)
    if fmt == 'text':
        return _text.decode(data)
    if fmt == 'binary':
        if isinstance(data, str):
            raise TypeError('Binary BMFont descriptors require bytes')
        return _binary.decode(data)
    raise ValueError(f'Unknown BMFont format: {fmt!r}')


def dump(font: Font, fp: Writer[bytes], /, *, fmt: Format = 'xml') -> None:
    """Validate and encode before writing. Leave the stream open."""
    fp.write(dumps(font, fmt=fmt))


def dumps(font: Font, /, *, fmt: Format = 'xml') -> bytes:
    """Validate and serialize as UTF-8 XML, UTF-8 text or BMFont binary v3."""
    font.validate()
    if fmt == 'xml':
        return _xml.encode(font)
    if fmt == 'text':
        return _text.encode(font)
    if fmt == 'binary':
        return _binary.encode(font)
    raise ValueError(f'Unknown BMFont format: {fmt!r}')
