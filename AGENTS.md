# bmfont 协作约定

- 保持通用的 AngelCode BMFont 描述文件语义。游戏特有的加载顺序、字符回退、资源定位和贴图生成策略留给调用方。接口及取舍见 [docs/api.md](docs/api.md)。
- 采用 Python 3.14 及以上、UTF-8 和 uv。首次检出后运行 `uv sync --locked --inexact`。依赖通过 uv 管理，提交 `uv.lock`。本地实验和验证产物放在 `.bmfont/`。
- 同包和子包使用单点相对导入，包内直接从实现模块导入，包外使用公开入口。私有模块仅供其父包及该包的子包使用。标准库固定导入写法见 [Ruff 配置](pyproject.toml)。
- 修改公开行为时核对文档、类型和测试。提交前运行 `uv run --no-sync ruff check .`、`uv run --no-sync ruff format --check .`、`uv run --no-sync pyright --warnings` 和 `uv run --no-sync pytest`。兼容性和打包检查见 [CI](.github/workflows/ci.yaml)。
- 使用 Conventional Commits 和中文说明。Codex 协作提交使用本地 `git codex-commit`，作者和提交者均为 `mechanic_pig <madmonkpig@gmail.com>`。别名自动添加 `Co-authored-by: Codex <noreply@openai.com>`，不重复手写。首次检出时用 `git config --local alias.codex-commit 'commit --trailer "Co-authored-by: Codex <noreply@openai.com>"'` 配置。未经明确要求不推送。
