"""Read and write complete BMFont descriptors on caller-owned binary streams."""

from codecs import BOM_UTF8, BOM_UTF16_BE, BOM_UTF16_LE
from io import Reader, Writer
from typing import Literal

from . import _binary, _text, _xml
from .model import Font

_BOM = '\ufeff'

type Format = Literal['xml', 'text', 'binary']


def _is_xml(data: bytes | str) -> bool:
    if isinstance(data, str):
        return data.lstrip().startswith('<')
    # Let ElementTree handle XML encoding declarations and UTF-16 byte order.
    prefix = data.removeprefix(BOM_UTF8).lstrip()
    return prefix.startswith((b'<', b'\0', BOM_UTF16_BE, BOM_UTF16_LE))


def load(fp: Reader[bytes], /, *, fmt: Format | None = None, encoding: str | None = None) -> Font:
    """Read from the current position, detecting the format unless specified."""
    return loads(fp.read(), fmt=fmt, encoding=encoding)


def loads(data: bytes | str, /, *, fmt: Format | None = None, encoding: str | None = None) -> Font:
    """Parse a descriptor, leaving layout validation to Font.validate().

    An explicit encoding decodes text or XML bytes before parsing. For binary
    descriptors it applies only to the font name and page filenames.
    """
    if fmt is None and isinstance(data, bytes) and data.startswith(_binary.MAGIC):
        fmt = 'binary'
    if fmt == 'binary':
        if isinstance(data, str):
            raise TypeError('Binary BMFont descriptors require bytes')
        return _binary.decode(data, 'utf-8' if encoding is None else encoding)

    if encoding is not None:
        if isinstance(data, str):
            raise TypeError('Cannot specify encoding for an already decoded string')
        data = data.decode(encoding)
    if isinstance(data, str):
        data = data.removeprefix(_BOM)
    if fmt is None:
        fmt = 'xml' if _is_xml(data) else 'text'
    if fmt == 'xml':
        return _xml.decode(data)
    if fmt == 'text':
        return _text.decode(data)
    raise ValueError(f'Unknown BMFont format: {fmt!r}')


def dump(font: Font, fp: Writer[bytes], /, *, fmt: Format = 'xml', encoding: str = 'utf-8') -> None:
    """Validate and encode before writing. Leave the stream open."""
    fp.write(dumps(font, fmt=fmt, encoding=encoding))


def dumps(font: Font, /, *, fmt: Format = 'xml', encoding: str = 'utf-8') -> bytes:
    """Serialize as XML, text or binary v3. Binary uses encoding only for names."""
    font.validate()
    if fmt == 'xml':
        return _xml.encode(font, encoding)
    if fmt == 'text':
        return _text.encode(font, encoding)
    if fmt == 'binary':
        return _binary.encode(font, encoding)
    raise ValueError(f'Unknown BMFont format: {fmt!r}')
