# bmfont 的数据模型和公开接口

`bmfont` 提供可编辑的 [Python 数据模型](../src/bmfont/model.py)和[描述文件读写接口](#描述文件读写)，支持 [AngelCode BMFont](https://www.angelcode.com/products/bmfont/doc/file_format.html) 的文本、XML 和[二进制 v3](#二进制-v3) 格式。字体描述可以独立于贴图存在，构造和编辑模型都不打开图像。

格式说明列举了各标签的字段，没有为缺失的属性指定通用默认值。本库按[官方生成器](https://svn.code.sf.net/p/bmfont/code/trunk/source/fontgen.cpp)输出的完整字段集建模。Python 构造器的默认值与[读取规则](#读取规则)分别定义。

## 构造和编辑

```python
from dataclasses import replace

import bmfont

font = bmfont.Font(
    info=bmfont.FontInfo('Example', 32),
    layout=bmfont.FontLayout(
        line_height=36,
        baseline=28,
        page_width=256,
        page_height=128,
    ),
    pages=['sheet.png'],
)
font.chars[ord('A')] = bmfont.Glyph(
    x=0,
    y=0,
    width=16,
    height=24,
    x_offset=-1,
    y_offset=4,
    x_advance=17,
    page=0,
)
font.chars[ord('V')] = replace(font.chars[ord('A')], x=16, x_offset=0, x_advance=16)
font.chars[ord('A')].x_advance += 1
font.kernings[ord('A'), ord('V')] = -2
filename = font.pages[font.chars[ord('A')].page]
```

`Font`、`FontInfo`、`FontLayout`、`Glyph` 都是可变数据类，按字段值判等，不可哈希。构造器接受类型标注对应的 Python 值。给属性赋值没有隐式解析、补全或联动。每个字体默认有独立的空列表和空字典，显式传入的容器和对象按引用保存。

| Font 字段 | 类型 | 语义 |
|---|---|---|
| `info` | `FontInfo` | 源字体和生成设置，对应 `info` 记录 |
| `layout` | `FontLayout` | 行高、基线、页面尺寸和通道用途，对应 `common` 记录 |
| `pages` | `list[str]` | 按页号排列的贴图文件名，保留原始路径字符串 |
| `chars` | `dict[int, Glyph]` | 字符 ID 到字形矩形、排版数据和贴图引用 |
| `kernings` | `dict[tuple[int, int], int]` | 有方向的字符 ID 对到有符号的间距调整量 |

### 构造默认值

`FontInfo` 只需提供 `face` 和 `size`。其他生成参数可按需用关键字覆盖，例如 `bmfont.FontInfo('Example', 32, aa=4)`。

| 字段 | 默认值 |
|---|---|
| `bold`、`italic`、`fixed_height` | `False` |
| `unicode`、`smooth` | `True` |
| `charset` | `''` |
| `height_percent` | `100`（保持原始高度） |
| `aa` | `1` |
| `padding` | `(0, 0, 0, 0)` |
| `spacing` | `(1, 1)` |
| `outline` | `0` |

`FontLayout` 只需指定行高、基线和页面宽高。默认采用[无描边白色字形的通道配置](https://www.angelcode.com/products/bmfont/doc/export_options.html)，即 `packed=False`，`alpha=ChannelContent.GLYPH`，`red`、`green` 和 `blue` 均为 `ChannelContent.ONE`。各通道均可按贴图实际内容单独指定。读取文件时仍要求完整的通道声明。

`Glyph.channel` 默认为 `Channel.ALL`。只使用单个通道时可指定 `channel=Channel.ALPHA` 等值。单页字体也需显式传入 `page=0`。

### 身份与顺序

页号是从 0 开始的列表索引。用 `font.pages.append('sheet2.png')` 追加一页，用 `enumerate(font.pages)` 遍历页号和文件名。页面顺序影响字体判等。插入、删除或重排页面时，已有的 `Glyph.page` 不会自动更新，调用方需要同步调整受影响的引用。

字符 ID 和字偶只存放在字典键中。遍历 `.items()` 可以同时得到键和值。字典保留插入顺序，判等忽略顺序。使用整数 ID 可以表达 Unicode 码点和其他字符集中的编号。只有在调用方知道编码时才适合使用 `ord()` 或 `chr()`。

`font.kernings.get((a, b), 0)` 适合计算排版间距。判断是否显式声明零间距时使用 `(a, b) in font.kernings`。查找缺字可以直接使用 `set(map(ord, text)).difference(font.chars)`，无需另建覆盖索引。

### 字段映射

`0`、`False`、空字符串及全零元组都是明确的属性值。文件里的数值、布尔值和逗号分隔的元组由编解码器负责转换。模型中不重复保存集合计数。字段接受 `str` 和 `int` 的子类，包括混入这两种类型的枚举。写出使用字段的实际值，忽略子类自定义的显示文本。

| 格式字段 | Python 字段 | 约定 |
|---|---|---|
| `info.face`、`size` | `face`、`size` | 字体名称和有符号的字号 |
| `info.bold`、`italic`、`unicode`、`smooth` | 同名 | 布尔值 |
| `info` 的固定高度标志 | `fixed_height` | 仅二进制格式保存此标志 |
| `info.charset` | `charset` | 字符集名称，允许空字符串 |
| `info.stretchH`、`aa`、`outline` | `height_percent`、`aa`、`outline` | 高度百分比、超采样等级、描边厚度 |
| `info.padding`、`spacing` | 同名 | 上右下左四元组、水平与垂直二元组 |
| `common.lineHeight`、`base` | `line_height`、`baseline` | 行高和基线位置，基线从行顶向下量，单位为像素 |
| `common.scaleW`、`scaleH` | `page_width`、`page_height` | 页面宽高，单位为像素 |
| `common.packed` | `packed` | 是否把不同字形分装到不同通道 |
| `common.alphaChnl`、`redChnl`、`greenChnl`、`blueChnl` | `alpha`、`red`、`green`、`blue` | 每个通道存储的内容，类型为 `ChannelContent` |
| `page.id`、`file` | `pages[id]` | 列表索引与文件名 |
| `char.id`、`x`、`y`、`width`、`height` | `chars[id]` 的键和同名矩形字段 | 原点为贴图左上角 |
| `char.xoffset`、`yoffset`、`xadvance` | `x_offset`、`y_offset`、`x_advance` | 有符号像素值 |
| `char.page`、`chnl` | `page`、`channel` | 贴图页索引和字形的通道掩码 |
| `kerning.first`、`second`、`amount` | `kernings[first, second]` | 前两个字段组成键，值为绘制第二个字符时的水平调整量 |

`Channel` 是四位掩码，使用 `enum.Flag`。`BLUE`、`GREEN`、`RED`、`ALPHA` 的掩码值分别为 1、2、4、8，别名分别为 `B`、`G`、`R`、`A`。`Channel.ALL` 的值为 15。用 `|` 组合通道，用 `in` 判断是否包含某个通道，用 `&` 取交集。

```python
from bmfont import Channel

mask = Channel.R | Channel.A
assert mask == Channel.RED | Channel.ALPHA
assert mask == Channel(12)
assert Channel.RED in mask
assert Channel.BLUE not in mask
assert mask & Channel.ALPHA == Channel.ALPHA
```

模型可以表达四个位的任意组合，包含未知位的正整数（如 16）会触发 `ValueError`。[官方生成器](https://svn.code.sf.net/p/bmfont/code/trunk/source/fontpage.cpp)写出单通道或全部通道，使用其他组合时需确认目标读取器支持。

`ChannelContent` 是互斥的 `enum.Enum`，标记一个通道中保存的内容。0 到 4 分别为字形、描边、字形和描边、恒为零、恒为一。例如 `Channel.RED` 与 `ChannelContent.ONE` 的值都是 4，两种枚举不能互换。

## 校验字体

可以在组装字体前分别校验生成参数、布局和字形，编辑完成后调用 `font.validate()` 检查整份字体。各方法成功时返回 `None`，遇到第一个问题时抛出 `ValueError`。校验不修改数据，也不缓存结果。

例如，接着上面的构造示例，把 A 移到新增的第 1 页。可以先修改字形再追加页面。

```python
glyph = font.chars[ord('A')]
glyph.page = 1
glyph.validate()
glyph.validate(font.layout)
font.pages.append('sheet2.png')
font.validate()
```

| 调用 | 规则 |
|---|---|
| `font.info.validate()` | `height_percent` 和 `aa` 为正整数。`outline` 非负。`padding` 和 `spacing` 分别包含四个和两个非负值。 |
| `font.layout.validate()` | `line_height` 为正，`baseline` 和页面宽高非负。 |
| `glyph.validate()` | 检查字形的坐标、宽高和页号均非负。 |
| `glyph.validate(font.layout)` | 进一步检查矩形是否在页面内，右边和下边允许恰好落在页面边界上。 |
| `font.validate()` | 执行以上检查，另外要求有页面时宽高均为正，每个字形引用的页面都存在。 |

以上是模型的一致性检查。[AngelCode 的排版说明](https://www.angelcode.com/products/bmfont/doc/render_text.html)分别定义了换行距离和基线偏移。校验允许 `baseline` 大于 `line_height`，例如压缩行距时可以保留原来的基线位置。[格式说明](https://www.angelcode.com/products/bmfont/doc/file_format.html)用 `aa=1` 表示未使用超采样，模型接受任意正整数，因而也能表示超过[官方生成器](https://svn.code.sf.net/p/bmfont/code/trunk/source/fontgen.cpp)配置上限 4 的采样等级。

整份字体校验失败时，异常消息包含字段名和相关数值。对于字形错误，`Font.validate()` 通过 `add_note()` 附上字符 ID，例如 `chars[65]`。标准回溯会显示这条注释。需要自行展示错误时，除 `str(error)` 外还可以读取 `getattr(error, '__notes__', ())`。

校验以调用方遵守类型标注为前提。字号、绘制偏移和推进距离可以带符号，字形可以是零面积。校验不打开贴图，不要求字符 ID 是 Unicode 码点，也不检查某种文件编码的整数位宽。它能发现页号越界，但无法判断重排后仍在范围内的页号是否指向预期贴图。

## 描述文件读写

从 `bmfont` 导入 [`Font`](../src/bmfont/font.py)，通过类方法读取描述文件，通过实例方法写出当前字体。读取时默认按内容识别格式，也可以通过 `fmt` 指定唯一的解析格式。写出默认使用 XML，转换为其他格式时传入 `fmt='text'` 或 `fmt='binary'`。

| 调用 | 输入 | 返回值 |
|---|---|---|
| `Font.read(fp, /, *, fmt=None, encoding=None)` | 可读二进制流 `io.Reader[bytes]` | `Self` |
| `Font.from_bytes(data, /, *, fmt=None, encoding=None)` | 描述文件的原始字节 `bytes` | `Self` |
| `Font.from_string(text, /, *, fmt=None)` | 已解码的 XML 或文本 `str` | `Self` |
| `font.write(fp, /, *, fmt='xml', encoding='utf-8')` | 可写二进制流 `io.Writer[bytes]` | `None` |
| `font.to_bytes(*, fmt='xml', encoding='utf-8')` | 当前字体 | `bytes` |

数据和流按位置传入，`fmt` 和 `encoding` 只接受关键字参数。`bmfont.Format` 是 `Literal['xml', 'text', 'binary']` 的类型别名。`Font.from_string()` 只支持 `'xml'` 和 `'text'`，无需指定编码。

三个读取方法都返回调用它们的类的实例。子类需要兼容 `Font` 的构造签名，构造时即可访问完整的页面、字形和字偶数据。子类可以重写 `validate()`，先调用 `super().validate()` 再检查额外约束。读取时允许保留待修复的数据，`to_bytes()` 和 `write()` 会在写出前调用子类的校验方法。

`Font.read()` 调用一次 `fp.read()`，`font.write()` 调用一次 `fp.write(data)`。调用方应提供能从当前位置读到末尾或完整写入数据的流。两者均不定位或关闭流，可以直接使用 `ZipFile.open()` 返回的文件对象。

下面从 XML 读取字体，修改推进距离，再把文本格式写入内存流。换成磁盘文件时分别用 `rb` 和 `wb` 打开。

```python
from io import BytesIO

from bmfont import Font

data = font.to_bytes()
edited = Font.from_bytes(data)
edited.chars[ord('A')].x_advance += 1

with BytesIO() as stream:
    edited.write(stream, fmt='text')
    stream.seek(0)
    assert Font.read(stream) == edited

text = edited.to_bytes(fmt='text').decode('utf-8')
xml = Font.from_string(text).to_bytes(fmt='xml')
assert Font.from_bytes(xml) == edited
```

### 字符编码

默认按 UTF-8 读写文本和二进制中的名称，XML 读取由标准库 `ElementTree` 处理编码声明。知道文件使用其他编码时，传入 `encoding`。库不会根据系统区域设置、`FontInfo.charset` 或字形内容猜测编码。同一串字节可能在多种编码下都有效。

- 文本和 XML 的 `encoding` 作用于整份描述文件。读取时显式指定的编码优先于 XML 声明。读取 GBK 等 `ElementTree` 不能直接处理的多字节编码时，即使 XML 有声明也要指定编码。
- 二进制的 `encoding` 只作用于字体名和页名。编码必须将 NUL 编为单个零字节，例如 UTF-8 或 GBK。UTF-16 和带签名的 `utf-8-sig` 不适用。
- `encoding` 不改变字符 ID、`FontInfo.charset` 或磁盘上的文件名。生成器写入的页名和实际贴图名若有差异，仍需由调用方核对。

即使读写使用相同的编码，字符串也可能无法原样往返。例如，Python 的 `shift_jis` 将 `¥`（U+00A5）和反斜杠（U+005C）都编码为 `0x5C`，因此页名 `a¥b.png` 回读后会变成 `a\b.png`。目标读取器支持 UTF-8 时，建议使用 UTF-8 保留原始字符。

### 读取规则

三种格式都拒绝重复的字符 ID 和重复的有序字偶。例如，`(65, 86)` 和 `(86, 65)` 可以同时存在。页面按页号区分，允许多个页面引用同一个文件。

解码器先解析单条记录所需的字段，再检查页号顺序或键是否重复。例如，一条字符记录的 ID 重复且通道掩码无效时，会先报告通道错误。读取时保留模型可以表达的布局错误，例如越界的字形页号。需要立即检查时调用 `font.validate()`，也可以修复后再校验。

#### 文本和 XML

[文本格式](../src/bmfont/_text.py)接受可选的 UTF-8 BOM、空行和 CRLF、LF、CR 换行。每行一条记录，顺序为 `info`、`common`、零条或多条 `page`、`chars`、零条或多条 `char`。如有字偶调整，在末尾添加 `kernings` 和对应的 `kerning` 记录。字段之间可用空格或制表符对齐，双引号内的空格、等号和反斜杠按原值读取。错误中的行号从 1 开始，包含空行。

[XML 格式](../src/bmfont/_xml.py)的根元素 `<font>` 必须各含一个 `<info>`、`<common>`、`<pages>` 和 `<chars>`，`<kernings>` 可以省略。错误中的 `char[0]` 表示第一条字形记录。

两种格式共用[字段映射](#字段映射)和[属性转换逻辑](../src/bmfont/_attrs.py)。整数使用 ASCII 十进制数字，可带正负号，不接受下划线。布尔值使用 `0` 或 `1`。

为兼容 [libGDX 的 BitmapFontWriter](https://github.com/libgdx/libgdx/blob/gdx-parent-1.10.0/extensions/gdx-tools/src/com/badlogic/gdx/tools/bmfont/BitmapFontWriter.java#L200-L208)，缺少 `info.outline` 时按 `0` 读取，重新写出时显式生成 `outline="0"`。显式空值、无法解析为整数的值和其他必填属性缺失仍会触发 `ValueError`。

- 按声明顺序读取页面，要求每个 `page.id` 等于该页从 0 开始的序号。跳号、重复或乱序会报告期望页号和实际页号。
- 重复属性、未知记录或属性以及无法解析的值都会触发 `ValueError`。
- `common.pages`、`chars.count` 和 `kernings.count` 需要能解析为整数。实际条目数与计数不一致时读取全部条目，保留原始顺序。

#### 二进制 v3

[二进制编解码器](../src/bmfont/_binary.py)按 [AngelCode v3 布局](https://www.angelcode.com/products/bmfont/doc/file_format.html)处理小端字段。使用 `Font.read()` 或 `Font.from_bytes()` 读取以 `BMF` 开头的字节时会检查版本号，仅支持版本 3。

下面接着上面的编辑示例，给两页指定等长的文件名，再写出二进制描述。修改文件名只影响描述文件，贴图由调用方管理。

```python
binary_font = replace(edited, pages=['sheet0.png', 'sheet1.png'])
binary = binary_font.to_bytes(fmt='binary')
assert binary.startswith(b'BMF\x03')
assert Font.from_bytes(binary) == binary_font

localized = replace(edited, pages=['字体0.png', '字体1.png'])
legacy = localized.to_bytes(fmt='binary', encoding='gbk')
assert Font.from_bytes(legacy, encoding='gbk') == localized
```

文件必须包含 `info`、`common`、`pages`、`chars` 四个块，字偶块可省略。未知、重复、缺失或截断的块会触发 `ValueError`。字形和字偶记录分别占 20 和 10 字节，数量从块长度推导。

- 字体名和页名以 NUL 结尾。页名数量须等于 `common.pages`，每个页名按所选编码转换后的字节数须相同。页号由排列顺序决定。
- 字符 ID 和字偶两端的 ID 用 32 位无符号整数保存。按[官方生成器](https://svn.code.sf.net/p/bmfont/code/trunk/source/fontgen.cpp)的缺字约定，`0xFFFFFFFF` 对应模型中的 `-1`。其余 ID 范围为 `0` 至 `0xFFFFFFFE`。
- `charset` 按[生成器的字符集表](https://svn.code.sf.net/p/bmfont/code/trunk/source/unicode.cpp)在名称和单字节编号间转换。未知编号读为十进制字符串。空字符串和 `'ANSI'` 都写为编号 0，读取 0 时根据 `unicode` 分别返回 `''`（开启）或 `'ANSI'`（关闭）。其他编号保留，即使启用了 Unicode。
- 字号、绘制偏移、推进距离和字偶调整量使用有符号 16 位整数。行高、基线、页面宽高、页数、矩形坐标及尺寸和高度百分比使用无符号 16 位整数。页索引、超采样等级、边距、间距和描边厚度使用无符号 8 位整数。
- 二进制独有的 `fixed_height` 为真时，文本和 XML 写出会抛出 `ValueError`。若允许丢弃该标志，可在转换前显式设置 `font.info.fixed_height = False`。

二进制读取遇到非法通道时会指出具体通道，例如 `layout.red=5`。写出时，模型校验失败、使用保留 ID 等问题会触发 `ValueError`。通过校验后，若整数超出二进制字段的范围，`font.write()` 和 `font.to_bytes()` 会保留标准库的 `struct.error`，通过 `add_note()` 附上出错的记录。

例如，把上例中 `binary_font.chars[65].x_offset` 改为 `65536` 再写出，就可以对照标准库提示的范围检查整条字形记录。程序可以通过 `error.__notes__` 读取附注。

```text
struct.error: 'h' format requires -32768 <= number <= 32767
chars[65] = Glyph(x=0, y=0, width=16, height=24, x_offset=65536, y_offset=4, x_advance=19, page=1, channel=<Channel.ALL: 15>)
```

### 写出规则

写出按当前列表和字典的迭代顺序生成记录，重新计算计数和连续页号，保留零页字体。没有字偶调整时省略 `kernings`。写出以模型中的字段值为准，不保留原文空白、注释、属性顺序和数字的拼写。

文本使用 CRLF 换行，`face`、`charset` 和 `file` 用双引号包围。反斜杠没有转义含义。字段含双引号、回车或换行时，文本写出会抛出 `ValueError`，可改用 XML 保留这些字符。XML 输出带编码声明，无法直接编码的字符可由 `ElementTree` 写成数字字符引用。三种格式都拒绝 NUL 和孤立的代理码位，XML 还会拒绝其他非法 XML 字符。

`font.write()` 在写入前完成 `font.validate()` 和编码。底层 I/O 异常原样传递，已经写出的部分不会回滚。用 `wb` 打开文件会立即截断它，若希望先确认能否编码，可先调用 `font.to_bytes()`，再打开目标文件写入。

## 模块分工

[`Font`](../src/bmfont/font.py) 继承内部数据类 [`FontData`](../src/bmfont/model.py) 的字段和校验方法，提供公开的读写接口。`FontData` 不从包顶层导出。

[`_codec`](../src/bmfont/_codec.py) 负责识别和选择格式。各格式的解码器收集完整数据后，用调用方传入的类构造实例，无需导入 `Font`。

文本和 XML 共用 [`_attrs`](../src/bmfont/_attrs.py) 转换单条记录。例如，`read_char(attrs)` 返回字符 ID 和字形，`char_attrs(code, glyph)` 将它们转换为属性字典。

[`_records`](../src/bmfont/_records.py) 负责将解析结果加入对应的集合。三种格式共用 `add_char()` 和 `add_kerning()` 检查重复键。文本和 XML 还通过 `add_page()` 校验显式页号。二进制格式按文件名在页面块中的顺序确定页号。
