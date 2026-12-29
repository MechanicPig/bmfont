# bmfont

Read, edit, and convert [AngelCode BMFont](https://www.angelcode.com/products/bmfont/doc/file_format.html)
descriptors (`.fnt`) in **text, XML, and binary v3** formats. You can adjust glyph
metrics, change kerning pairs, and inspect character coverage without opening
the texture images.

## Installation

`bmfont` requires Python 3.12 or later. On Python 3.12 and 3.13, pip also installs
`typing_extensions`. Python 3.14 and later need only the standard library.

```sh
python -m pip install bmfont
```

## Edit a font

This example sets the kerning adjustment for the pair `AV` to `-2` pixels in a
Unicode font and saves a new XML descriptor. The texture files stay unchanged.

```python
from pathlib import Path

import bmfont

with open('font.fnt', 'rb') as source:
    font = bmfont.load(source)

font.kernings[ord('A'), ord('V')] = -2
Path('adjusted.fnt').write_bytes(bmfont.dumps(font, fmt='xml'))
```

Character IDs are the keys of `font.chars`. Each glyph's `page` is an index into
`font.pages`, the list of texture filenames. Here's how to locate A on its texture.

```python
glyph = font.chars[ord('A')]
print(font.pages[glyph.page], glyph.x, glyph.y, glyph.width, glyph.height)
```

## Reading and writing

| Operation | Binary stream | In memory |
|---|---|---|
| Read | `bmfont.load(fp)` | `bmfont.loads(data)` |
| Write | `bmfont.dump(font, fp)` | `bmfont.dumps(font)` |

Reading detects the format automatically. `loads()` accepts bytes for all three
formats and decoded strings for text and XML. Writing defaults to XML. Pass
`fmt='text'` or `fmt='binary'` to convert to another format. `dumps()` always
returns bytes.

Call `font.validate()` to check page references and glyph bounds after loading.
You can repair layout errors before writing. Both write functions validate the
font automatically.

See the [API guide (in Chinese)](https://github.com/MechanicPig/bmfont/blob/main/docs/api.md)
for construction examples, encoding options, and format-specific constraints.

## License

[MIT License](https://github.com/MechanicPig/bmfont/blob/main/LICENSE)
