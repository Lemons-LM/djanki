# CI 与本地钩子

## GitHub Actions

`.github/workflows/ci.yml` 有三个任务：`sqlite`、`rust-parser` 和 `postgres`。

### `sqlite` — Python 3.12 和 3.13

1. `uv sync --extra dev`
2. `uv run ruff check .`
3. `uv run black --check .`
4. `uv run python manage.py check`
5. `uv run python manage.py makemigrations --check --dry-run`
6. `uv run mypy apps config`
7. `uv run python manage.py compilemessages`
8. `uv run pytest -q`，覆盖率为 85%
9. 契约一致性：`pytest apps/parser/tests.py apps/search/tests.py apps/core/tests/test_outbox.py` — 解析器、搜索和事务性发件箱测试套件是 ADR 0014 中的可替换性门槛。

矩阵用于捕捉受支持 Python 版本之间的语法和类型差异。

### `rust-services`

使用 `cargo build --release` 构建 `services/parser` 和 `services/search`，并针对每个
manifest 运行 `cargo test`，对 Rust 实现执行已检入的 parse-v1、render-v1、markdown-v1
和 search-v1 一致性 fixtures。

在本地运行：

```bash
cargo test --manifest-path services/parser/Cargo.toml
cargo test --manifest-path services/search/Cargo.toml
```

### `postgres`

运行 `postgres:16` 服务并设置：

```
DJANGO_SETTINGS_MODULE=config.settings.test
DJANGO_SECRET_KEY=ci-secret-key
DB_NAME=djanki
DB_USER=djanki
DB_PASSWORD=djanki
DB_HOST=127.0.0.1
DB_PORT=5432
```

它使用 `--ds=config.settings.test` 运行 Django 检查和完整的 pytest 套件。这是唯一
会执行真实 `select_for_update()` 行锁的任务；SQLite 将其视为空操作。

## Pre-commit

`.pre-commit-config.yaml` 运行本地钩子：

- 提交时运行 `ruff check .`
- 提交时运行 `black --check .`
- 推送前运行 `pytest -q`

安装一次：

```bash
uv run pre-commit install
uv run pre-commit install --hook-type pre-push
uv run pre-commit run --all-files
```

钩子使用 `language: system`，因此运行的是由 `uv` 安装的版本。

## 在本地复现 CI

```bash
uv sync --extra dev --system-certs   # --system-certs only for private mirrors
uv run ruff check .
uv run black --check .
uv run python manage.py check
uv run python manage.py makemigrations --check --dry-run
uv run mypy apps config
uv run pytest -q
```

## 添加 CI 步骤

除非需要 PostgreSQL，否则将步骤添加到 `sqlite` 任务。保持步骤快速且确定；
不要安装 `pyproject.toml` 或锁文件中没有的临时工具。如果某个工具成为工作流的一部分，
将其添加到 `dev` extra 并用 `uv lock` 锁定。

## 故障排查

- **`uv sync` 中的证书错误** — 在本地使用 `--system-certs`。CI runner 使用公共
  根证书，无需该选项。
- **PostgreSQL 连接被拒绝** — 服务需要几秒钟启动；工作流中的健康检查会处理这一点。
  在本地，请验证 `pg_isready`。
- **Mypy 版本漂移** — `django-stubs[compatible-mypy]` 会固定兼容的 mypy 版本。
  一起升级 stubs 和 mypy，然后重新运行 `uv lock`。
