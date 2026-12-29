# bmfont 的数据模型和公开接口

当前可用的是 [Python 数据模型](../src/bmfont/model.py)。[XML 读写](#xml-读写草案)为接口草案，尚未导出。设计以 [AngelCode BMFont 格式说明](https://www.angelcode.com/products/bmfont/doc/file_format.html)中的 XML 标签为基础。字体描述可以独立于贴图存在，构造和编辑模型都不打开图像。

格式说明列举了各标签的字段，没有为缺失的 XML 属性指定通用默认值。本库按[官方生成器](https://svn.code.sf.net/p/bmfont/code/trunk/source/fontgen.cpp)输出的完整字段集建模。下列默认值仅用于在 Python 中构造新对象。XML 读写草案仍要求文件提供完整的字段。

## 构造和编辑

```python
from dataclasses import replace

import bmfont
from bmfont import ChannelContent as CC

font = bmfont.Font(
    info=bmfont.FontInfo('Example', 32),
    layout=bmfont.FontLayout(
        line_height=36,
        baseline=28,
        page_width=256,
        page_height=128,
        alpha=CC.GLYPH,
        red=CC.ONE,
        green=CC.ONE,
        blue=CC.ONE,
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
| `info` | `FontInfo` | 源字体和生成设置，对应 XML 的 `<info>` |
| `layout` | `FontLayout` | 行高、基线、页面尺寸和通道用途，对应 XML 的 `<common>` |
| `pages` | `list[str]` | 按页号排列的贴图文件名，保留原始路径字符串 |
| `chars` | `dict[int, Glyph]` | 字符 ID 到字形矩形、排版数据和贴图引用 |
| `kernings` | `dict[tuple[int, int], int]` | 有方向的字符 ID 对到有符号的间距调整量 |

### 构造默认值

`FontInfo` 只需提供 `face` 和 `size`。其他生成参数可按需用关键字覆盖，例如 `bmfont.FontInfo('Example', 32, aa=4)`。

| 字段 | 默认值 |
|---|---|
| `bold`、`italic` | `False` |
| `unicode`、`smooth` | `True` |
| `charset` | `''` |
| `height_percent` | `100`（保持原始高度） |
| `aa` | `1` |
| `padding` | `(0, 0, 0, 0)` |
| `spacing` | `(1, 1)` |
| `outline` | `0` |

`FontLayout` 仅为 `packed` 提供默认值 `False`。即使没有分通道打包，也需要按贴图实际布局指定四个通道的内容。上例把字形存入透明度通道，三个颜色通道恒为一。

`Glyph.channel` 默认为 `Channel.ALL`。只使用单个通道时可指定 `channel=Channel.ALPHA` 等值。单页字体也需显式传入 `page=0`。

### 身份与顺序

页号是从 0 开始的列表索引。用 `font.pages.append('sheet2.png')` 追加一页，用 `enumerate(font.pages)` 遍历页号和文件名。页面顺序影响字体判等。插入、删除或重排页面时，已有的 `Glyph.page` 不会自动更新，调用方需要同步调整受影响的引用。

字符 ID 和字偶只存放在字典键中。遍历 `.items()` 可以同时得到键和值。字典保留插入顺序，判等忽略顺序。使用整数 ID 可以表达 Unicode 码点和其他字符集中的编号。只有在调用方知道编码时才适合使用 `ord()` 或 `chr()`。

`font.kernings.get((a, b), 0)` 适合计算排版间距。判断是否显式声明零间距时使用 `(a, b) in font.kernings`。查找缺字可以直接使用 `set(map(ord, text)).difference(font.chars)`，无需另建覆盖索引。

### 字段映射

`0`、`False`、空字符串及全零元组都是明确的属性值。文件里的数值、布尔值和逗号分隔的元组由编解码器负责转换。模型中不重复保存集合计数。

| 格式字段 | Python 字段 | 约定 |
|---|---|---|
| `info.face`、`size` | `face`、`size` | 字体名称和有符号的字号 |
| `info.bold`、`italic`、`unicode`、`smooth` | 同名 | 布尔值 |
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

`Channel` 是四位掩码，使用 `enum.Flag`。蓝、绿、红、透明度通道对应的掩码值分别为 1、2、4、8，`Channel.ALL` 的值为 15。用 `|` 组合通道，用 `in` 判断是否包含某个通道，用 `&` 取交集。

```python
from bmfont import Channel

mask = Channel.RED | Channel.ALPHA
assert mask == Channel(12)
assert Channel.RED in mask
assert Channel.BLUE not in mask
assert mask & Channel.ALPHA == Channel.ALPHA
```

模型可以表达四个位的任意组合，包含未知位的正整数（如 16）会触发 `ValueError`。[官方生成器](https://svn.code.sf.net/p/bmfont/code/trunk/source/fontpage.cpp)写出单通道或全部通道，使用其他组合时需确认目标读取器支持。

`ChannelContent` 是互斥的 `enum.Enum`，标记一个通道中保存的内容。0 到 4 分别为字形、描边、字形和描边、恒为零、恒为一。例如 `Channel.RED` 与 `ChannelContent.ONE` 的值都是 4，两种枚举不能互换。

## 校验字体

编辑过程中可以暂时留下无效引用。修改完成后调用 `font.validate()` 检查当前状态。成功返回 `None`，遇到第一个问题时抛出 `ValueError`，消息包含字段名或字符 ID 和相关数值。校验不修改数据，也不缓存结果。

例如，接着上面的构造示例，把 A 移到新增的第 1 页。可以先修改字形再追加页面。

```python
glyph = font.chars[ord('A')]
glyph.page = 1
font.pages.append('sheet2.png')
font.validate()
```

| 检查对象 | 规则 |
|---|---|
| `font.info` | `height_percent` 和 `aa` 为正整数。`outline` 非负。`padding` 和 `spacing` 分别包含四个和两个非负值。 |
| `font.layout` | `line_height` 为正，`baseline` 在 0 和行高之间，含两端。页面宽高非负，有页面时必须大于 0。 |
| `font.chars` | 每个字形都满足 `0 <= page < len(font.pages)`。矩形的坐标及宽高非负，右边和下边允许恰好落在页面边界上。 |

校验以调用方遵守类型标注为前提。字号、绘制偏移和推进距离可以带符号，字形可以是零面积。校验不打开贴图，不要求字符 ID 是 Unicode 码点，也不检查某种文件编码的整数位宽。它能发现页号越界，但无法判断重排后仍在范围内的页号是否指向预期贴图。

## XML 读写草案

以下签名用于评审。实现后从包顶层导出。先支持 XML 描述文件，纯文本和二进制格式的编码细节留到需要时决定。

```python
from io import Reader, Writer

from bmfont import Font


def load(fp: Reader[bytes], /) -> Font: ...
def loads(data: bytes | str, /) -> Font: ...
def dump(font: Font, fp: Writer[bytes], /) -> None: ...
def dumps(font: Font, /) -> bytes: ...
```

文件由调用方打开和关闭。二进制流和内存字节可以直接对接 ZIP、网络或普通文件。读取字节时按 XML 的编码规则解码，传入字符串表示已完成解码。写出 UTF-8 字节。此层只访问描述文件，贴图名称无需能在宿主文件系统中解析。

- 读取时按字段映射检查每条记录，拒绝缺失属性、无法解析的值、重复字符 ID 和重复字偶。使用 `ValueError` 报告具体节、条目和字段，底层 I/O 异常保留原类型。没有字偶调整时可以省略整个 `kernings` 节。
- 按声明顺序读取页面，要求每个 `page.id` 等于该页从 0 开始的序号。遇到跳号、重复或乱序时报告期望页号和实际页号。写出时用 `enumerate(font.pages)` 生成连续页号，允许零页。
- `common.pages`、`chars.count` 和 `kernings.count` 从对应容器长度派生。读取时处理全部实际条目，计数不符也保留条目。实际样本中有两份字体均声明 306 个字形，实际各含 307 个。按声明值截断会漏字。
- 按字典迭代顺序写出字形和字偶。每条字形都写出 `page` 和 `chnl`。
- 目标是标准字段能够语义往返。空白、注释、属性顺序和数值的原文拼写不属于这个模型。遇到未建模的扩展属性或元素，初版拟拒绝读取并报告位置，避免编辑后静默丢失。是否需要扩展字段容器留待样本验证。
- 读取时保留模型能够表达的错误，例如越界的字形页号，供调用方检查和修复。写出前调用 `font.validate()`，再检查 XML 编码约束。由调用方决定是否覆盖已有文件或保留备份。包内不提供游戏加载、字形回退、字库渲染和贴图打包策略。
