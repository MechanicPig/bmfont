"""Read and write AngelCode BMFont descriptors in memory or on binary streams."""

import sys
from codecs import BOM_UTF8, BOM_UTF16_BE, BOM_UTF16_LE
from typing import Literal, overload

from .model import Font

if sys.version_info >= (3, 14):
    from io import Reader, Writer
else:
    from typing_extensions import Reader, Writer

type Format = Literal['xml', 'text', 'binary']

_BOM = '\ufeff'


def _is_xml(data: bytes | str) -> bool:
    if isinstance(data, str):
        return data.lstrip().startswith('<')
    # Let ElementTree handle XML encoding declarations and UTF-16 byte order.
    prefix = data.removeprefix(BOM_UTF8).lstrip()
    return prefix.startswith((b'<', b'\0', BOM_UTF16_BE, BOM_UTF16_LE))


def load(fp: Reader[bytes], /, *, fmt: Format | None = None, encoding: str | None = None) -> Font:
    """Read from the current position of a binary stream and leave it open."""
    data = fp.read()
    if not isinstance(data, bytes):
        raise TypeError('Expected a binary stream returning bytes')
    return loads(data, fmt=fmt, encoding=encoding)


@overload
def loads(data: bytes, /, *, fmt: Format | None = None, encoding: str | None = None) -> Font: ...


@overload
def loads(
    data: str, /, *, fmt: Literal['xml', 'text'] | None = None, encoding: None = None
) -> Font: ...


def loads(data: bytes | str, /, *, fmt: Format | None = None, encoding: str | None = None) -> Font:
    """Parse a descriptor, detecting its format unless specified.

    An explicit encoding applies to the entire XML or text descriptor and
    only the names in binary v3. Omit it for already decoded strings.
    Call Font.validate() to check the layout.
    """
    if not isinstance(data, (bytes, str)):
        raise TypeError('Expected bytes or str for a BMFont descriptor')
    if fmt is None and isinstance(data, bytes):
        from ._binary import MAGIC

        if data.startswith(MAGIC):
            fmt = 'binary'
    if fmt == 'binary':
        if isinstance(data, str):
            raise TypeError('Binary BMFont descriptors require bytes')
        from ._binary import decode as decode_binary

        return decode_binary(data, 'utf-8' if encoding is None else encoding)

    if encoding is not None:
        if isinstance(data, str):
            raise TypeError('Cannot specify encoding for an already decoded string')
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
    return decoder(data)


def dump(font: Font, fp: Writer[bytes], /, *, fmt: Format = 'xml', encoding: str = 'utf-8') -> None:
    """Validate and encode before writing to a caller-owned binary stream."""
    fp.write(dumps(font, fmt=fmt, encoding=encoding))


def dumps(font: Font, /, *, fmt: Format = 'xml', encoding: str = 'utf-8') -> bytes:
    """Validate and serialize as XML, text or binary v3."""
    font.validate()
    if fmt == 'xml':
        from ._xml import encode as encoder
    elif fmt == 'text':
        from ._text import encode as encoder
    elif fmt == 'binary':
        from ._binary import encode as encoder
    else:
        raise ValueError(f'Unknown BMFont format: {fmt!r}')
    return encoder(font, encoding)
