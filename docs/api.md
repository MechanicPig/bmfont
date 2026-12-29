# bmfont 的数据模型和公开接口

当前可用的是 [Python 数据模型](../src/bmfont/model.py)。[XML 读写](#xml-读写草案)为接口草案，尚未导出。设计以 [AngelCode BMFont 格式说明](https://www.angelcode.com/products/bmfont/doc/file_format.html)中的 XML 标签为基础。字体描述可以独立于贴图存在，构造和编辑模型都不打开图像。

## 构造和编辑

```python
from dataclasses import replace

import bmfont

font = bmfont.Font(
    bmfont.Info('Example', 32, unicode=True, padding=(0, 0, 0, 0)),
    bmfont.Common(line_height=36, base=28, scale_width=256, scale_height=128),
    pages={0: 'sheet.png'},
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
    channel=bmfont.Channel.ALL,
)
font.chars[ord('V')] = replace(font.chars[ord('A')], x=16, x_offset=0, x_advance=16)
font.chars[ord('A')].x_advance += 1
font.kernings[ord('A'), ord('V')] = -2
```

`Font`、`Info`、`Common`、`Glyph` 都是可变数据类，按字段值判等，不可哈希。构造器接受类型标注对应的 Python 值。给属性赋值没有隐式解析、补全或联动。每个字体默认有独立的空字典，显式传入的字典和对象按引用保存。

| Font 字段 | 类型 | 语义 |
|---|---|---|
| `info` | `Info` | 源字体和生成设置 |
| `common` | `Common` | 行高、基线、页面尺寸和通道用途 |
| `pages` | `dict[int, str]` | 页号到贴图文件名，保留原始路径字符串 |
| `chars` | `dict[int, Glyph]` | 字符 ID 到字形矩形、排版数据和贴图引用 |
| `kernings` | `dict[tuple[int, int], int]` | 有方向的字符 ID 对到有符号的间距调整量 |

### 身份与顺序

页号、字符 ID 和字偶只存放在键中。遍历 `.items()` 可以同时得到身份和值。使用整数 ID 可以表达 Unicode 码点和其他字符集中的编号。只有在调用方知道编码时才适合使用 `ord()` 或 `chr()`。

按页号访问和按声明顺序访问是两个操作。假设先声明第 7 页，再声明第 2 页，`font.pages[2]` 取得第 2 页的文件名，`list(font.pages)` 得到 `[7, 2]`。字典保留插入顺序，字典判等忽略顺序。需要判断顺序时比较条目序列。改键、删除页或删除字形都不会重写其他引用。调用方可以分多步完成编辑。

`font.kernings.get((a, b), 0)` 适合计算排版间距。判断是否显式声明零间距时使用 `(a, b) in font.kernings`。查找缺字可以直接使用 `set(map(ord, text)).difference(font.chars)`，无需另建覆盖索引。

### 字段映射

可选属性用 `None` 表示未声明。显式的 `0`、`False`、空字符串及全零元组均有独立含义。文件里的数值、布尔值和逗号分隔的元组由编解码器负责转换。模型中不重复保存集合计数。

| 格式字段 | Python 字段 | 约定 |
|---|---|---|
| `info.face`、`size` | `face`、`size` | 必填，字号保留符号 |
| `info.bold`、`italic`、`unicode`、`smooth` | 同名 | 可选布尔值 |
| `info.charset` | `charset` | 字符集名称，允许空字符串 |
| `info.stretchH`、`aa`、`outline` | `stretch_height`、`aa`、`outline` | 高度百分比、超采样等级、描边厚度 |
| `info.padding`、`spacing` | 同名 | 上右下左四元组、水平与垂直二元组 |
| `common.lineHeight`、`base` | `line_height`、`base` | 必填，基线从行顶向下量，单位为像素 |
| `common.scaleW`、`scaleH` | `scale_width`、`scale_height` | 必填，页面宽高，单位为像素 |
| `common.packed` | `packed` | 是否把不同字形分装到不同通道 |
| `common.alphaChnl`、`redChnl`、`greenChnl`、`blueChnl` | `alpha_channel`、`red_channel`、`green_channel`、`blue_channel` | 每个通道存储的内容，类型为 `ChannelContent` |
| `page.id`、`file` | `pages[id]` | 页号与文件名 |
| `char.id`、`x`、`y`、`width`、`height` | `chars[id]` 的键和同名矩形字段 | 必填，原点为贴图左上角 |
| `char.xoffset`、`yoffset`、`xadvance` | `x_offset`、`y_offset`、`x_advance` | 必填，有符号像素值 |
| `char.page`、`chnl` | `page`、`channel` | 可选页号和通道掩码，省略页号时由消费者决定如何取页 |
| `kerning.first`、`second`、`amount` | `kernings[first, second]` | 前两个字段组成键，值为绘制第二个字符时的水平调整量 |

`Channel` 是可组合的标志。蓝、绿、红、透明度通道依次为 1、2、4、8，全部通道为 15。`ChannelContent` 标记通道中保存的内容，0 到 4 分别为字形、描边、字形和描边、恒为零、恒为一。例如 `Channel.RED` 与 `ChannelContent.ONE` 的值都是 4，两种枚举不能互换。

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

- 读取时解析必填字段，拒绝缺少必要度量、无法解析的值、重复页号、重复字符 ID 和重复字偶。使用 `ValueError` 报告具体节、条目和字段，底层 I/O 异常保留原类型。字典赋值仍按 Python 习惯显式替换已有值。
- `common.pages`、`chars.count` 和 `kernings.count` 从对应字典长度派生。读取时处理全部实际条目，计数不符也保留条目。实际样本中有两份字体均声明 306 个字形，实际各含 307 个。按声明值截断会漏字。
- 写出时按字典迭代顺序生成条目，保留数值、显式页号和可选属性的缺省状态。空字体可以保持零页。显式引用不存在的页号时，写出应指出字符 ID 和页号，调用方可以先修复再提交。页号省略时保持省略。
- 目标是标准字段能够语义往返。空白、注释、属性顺序和数值的原文拼写不属于这个模型。遇到未建模的扩展属性或元素，初版拟拒绝读取并报告位置，避免编辑后静默丢失。是否需要扩展字段容器留待样本验证。
- 输出前完成可在内存中检查的结构验证。由调用方决定是否覆盖已有文件或保留备份。包内不提供游戏加载、字形回退、字库渲染和贴图打包策略。
