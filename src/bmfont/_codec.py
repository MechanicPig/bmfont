"""Detect and dispatch BMFont descriptor formats."""

from codecs import BOM_UTF8, BOM_UTF16_BE, BOM_UTF16_LE

from . import _binary, _text, _xml
from .model import Font, Format

_BOM = '\ufeff'


def _is_xml(data: bytes | str) -> bool:
    if isinstance(data, str):
        return data.lstrip().startswith('<')
    # Let ElementTree handle XML encoding declarations and UTF-16 byte order.
    prefix = data.removeprefix(BOM_UTF8).lstrip()
    return prefix.startswith((b'<', b'\0', BOM_UTF16_BE, BOM_UTF16_LE))


def decode[F: Font](cls: type[F], data: bytes | str, fmt: Format | None, encoding: str | None) -> F:
    if fmt is None and isinstance(data, bytes) and data.startswith(_binary.MAGIC):
        fmt = 'binary'
    if fmt == 'binary':
        if isinstance(data, str):
            raise TypeError('Binary BMFont descriptors require bytes')
        return _binary.decode(cls, data, 'utf-8' if encoding is None else encoding)

    if isinstance(data, bytes) and encoding is not None:
        data = data.decode(encoding)
    if isinstance(data, str):
        data = data.removeprefix(_BOM)
    if fmt is None:
        fmt = 'xml' if _is_xml(data) else 'text'
    if fmt == 'xml':
        return _xml.decode(cls, data)
    if fmt == 'text':
        return _text.decode(cls, data)
    raise ValueError(f'Unknown BMFont format: {fmt!r}')


def encode(font: Font, fmt: Format, encoding: str) -> bytes:
    if fmt == 'xml':
        return _xml.encode(font, encoding)
    if fmt == 'text':
        return _text.encode(font, encoding)
    if fmt == 'binary':
        return _binary.encode(font, encoding)
    raise ValueError(f'Unknown BMFont format: {fmt!r}')
