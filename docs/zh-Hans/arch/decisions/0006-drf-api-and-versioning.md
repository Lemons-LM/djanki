# 0006 — DRF API、版本化与乐观并发

- 状态：已接受
- 日期：2026-11-20

## 背景

项目承诺提供 RESTful API 而非 MediaWiki 的 `api.php?action=...`，同时仍希望 MediaWiki
工具保持可用。仓库中此前没有 API 框架、路由或序列化器。

## 决策

- 使用 Django REST Framework 与 `drf-spectacular`。
- 暴露 `/api/v1/` 并显式版本化；`/api/schema/` 与 `/api/docs/` 用于 OpenAPI。
- 认证：浏览器客户端使用会话，工具使用令牌；初期不采用 JWT。
- 所有变更操作都需要 `base_revid`。不匹配会返回 `409 edit_conflict`，并附带当前 revid
  与 slug。
- 错误使用统一信封：

```json
{
  "error": {
    "code": "edit_conflict",
    "message": "The page changed since base_revid.",
    "details": {"base_revid": 10, "current_revid": 11, "current_slug": "p7-r5"}
  }
}
```

- MediaWiki `action=query/edit/move` 兼容性是边缘的轻量适配器。它转换到相同的服务；
  领域模型不由 `action=` 塑造。

## 端点（第一版）

- `GET/POST /api/v1/pages/`
- `GET /api/v1/pages/{id}/`
- `POST /api/v1/pages/{id}/edit`
- `GET /api/v1/pages/{id}/revisions/`
- `DELETE /api/v1/pages/{id}/`
- `POST /api/v1/pages/{id}/restore`
- `POST /api/v1/pages/{id}/move`
- `POST /api/v1/pages/{id}/protect`
- `GET /api/v1/revisions/{revid-or-slug}/`
- `GET /api/v1/revisions/{revid-or-slug}/slots/`
- `GET /api/v1/titles/?title=...`
- `GET /api/v1/titles/bindings/?title=...`

## 后果

- API 视图保持轻薄；所有写入都通过领域服务。
- `base_revid` 防止丢失更新。
- 修订与绑定历史必须分页。
- 可以在不修改核心模型的情况下添加 MediaWiki 适配器。

## 被否决的备选方案

- Django Ninja：优秀的类型优先/异步选项，但对于首个实现，DRF 的权限与生态成熟度胜出。
- 纯 Django 视图：需要过多自定义序列化/认证/分页工作。
- 先实现 `action=`：会把 MediaWiki 的 API 形状泄漏进领域。

## 后续工作

- 增加 OAuth/机器人密码认证。
- 在相同的服务之上构建 `/w/api.php` 适配器。
