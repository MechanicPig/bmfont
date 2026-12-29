"""Insert decoded BMFont records while checking page order and key uniqueness."""

from .model import Glyph


def add_page(pages: list[str], page_id: int, filename: str) -> None:
    if page_id != len(pages):
        raise ValueError(f'Expected id={len(pages)}, got {page_id}')
    pages.append(filename)


def add_char(chars: dict[int, Glyph], code: int, glyph: Glyph) -> None:
    if code in chars:
        raise ValueError(f'Duplicate character id={code}')
    chars[code] = glyph


def add_kerning(kernings: dict[tuple[int, int], int], pair: tuple[int, int], amount: int) -> None:
    if pair in kernings:
        raise ValueError(f'Duplicate kerning pair {pair}')
    kernings[pair] = amount
