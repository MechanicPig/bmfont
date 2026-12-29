"""Detect and dispatch BMFont descriptor formats."""

from codecs import BOM_UTF8, BOM_UTF16_BE, BOM_UTF16_LE

from .model import FontData, Format

_BOM = '\ufeff'


def _is_xml(data: bytes | str) -> bool:
    if isinstance(data, str):
        return data.lstrip().startswith('<')
    # Let ElementTree handle XML encoding declarations and UTF-16 byte order.
    prefix = data.removeprefix(BOM_UTF8).lstrip()
    return prefix.startswith((b'<', b'\0', BOM_UTF16_BE, BOM_UTF16_LE))


def decode[F: FontData](
    cls: type[F], data: bytes | str, fmt: Format | None, encoding: str | None
) -> F:
    if fmt is None and isinstance(data, bytes):
        from ._binary import MAGIC

        if data.startswith(MAGIC):
            fmt = 'binary'
    if fmt == 'binary':
        from ._binary import decode as decode_binary

        if isinstance(data, str):
            raise TypeError('Binary BMFont descriptors require bytes')
        return decode_binary(cls, data, 'utf-8' if encoding is None else encoding)

    if isinstance(data, bytes) and encoding is not None:
        data = data.decode(encoding)
    if isinstance(data, str):
        data = data.removeprefix(_BOM)
    if fmt is None:
        fmt = 'xml' if _is_xml(data) else 'text'
    if fmt == 'xml':
        from ._xml import decode as decoder
    elif fmt == 'text':
        from ._text import decode as decoder
    else:
        raise ValueError(f'Unknown BMFont format: {fmt!r}')
    return decoder(cls, data)


def encode(font: FontData, fmt: Format, encoding: str) -> bytes:
    if fmt == 'xml':
        from ._xml import encode as encoder
    elif fmt == 'text':
        from ._text import encode as encoder
    elif fmt == 'binary':
        from ._binary import encode as encoder
    else:
        raise ValueError(f'Unknown BMFont format: {fmt!r}')
    return encoder(font, encoding)
