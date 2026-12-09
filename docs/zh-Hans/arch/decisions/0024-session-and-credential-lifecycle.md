# 0024 — 会话与凭据生命周期

- 状态：已接受
- 日期：2026-12-09
- 设计文档：`docs/superpowers/specs/2026-12-09-session-security-design.md`

## 背景

登录此前完全依赖 Django 默认值：会话固定 14 天且始终持久化，没有“记住我”选项、
没有空闲超时，用户看不到已登录设备，吊销只能删除 `django_session` 行；
`rest_framework.authtoken` 每个账户只有一个永不过期的令牌。功能调查把“记住我”标为
已实现，但表单里并没有这个勾选框。

公开维基需要两级登录、服务端强制的生存期、设备可见与吊销、会过期的 API 令牌，以及
不会泄露 IP 的审计。`special.OperationLog` 不能承担审计：`/api/v1/operations/` 在
`SiteConfig.anonymous_read` 下允许匿名读取并序列化 `details`。

## 决定

1. **Django 仍是权威。** 会话仍是 `django.contrib.sessions` 行，认证管线不变；
   删除 Django 会话行就是吊销。
2. **两级登录。** 未勾选时使用浏览器会话 cookie，空闲 12 小时、绝对 24 小时；
   勾选“保持登录”时空闲 30 天、绝对 90 天。`SessionSecurityMiddleware` 从
   `_us_*` 会话键强制两个截止时间，不依赖 cookie 标志，也不产生每请求查询。
3. **`UserSession` 投影。** 每个浏览器会话一行，记录设备标签、IP、UA、是否记住、
   创建/最后活跃/过期时间与吊销状态；以 `session_key` 为键，密钥本身不渲染、不写日志。
   最后活跃时间最多每个触碰间隔写一次。
4. **私有 `AuthEvent`。** 登录、失败、节流、登出、过期、吊销、改密、令牌与
   bot 凭据事件写入 `user.AuthEvent`，没有公开序列化器或路由；`identifier_hash`
   是节流键，原始标识只作显示标签。审计写入使用嵌套保存点，失败不会污染调用方事务。
5. **吊销联动。** 改密在 Django `cycle_key()` 后重键当前 `UserSession` 并吊销其余
   会话；重置密码吊销全部会话与第一方 API 令牌；`soft_delete_user` 在一个事务里
   吊销会话、令牌与 bot 密码。bot 密码按 MediaWiki 语义在改密后保留。只有
   `DJANKI_REVOKE_SESSIONS_ON_BLOCK=True` 时封禁才吊销会话。
6. **`ApiToken` 替换 `rest_framework.authtoken`。** 令牌带标签、过期时间（默认 180 天，
   上限 365 天）、最后使用与吊销状态；所有者可在偏好页和 `/api/v1/tokens/` 创建、
   轮换、吊销。`Authorization: Token` 头不变。数据迁移复制旧行并给迁移日起算的完整
   生存期；旧表保留，验证后可手动删除。
7. **自助凭据。** 持有 `user.bot` 的用户可创建/吊销自己的 bot 密码；为他人创建仍需
   `user.change_user_rights`。
8. **节流。** 登录失败按标识 15 分钟计数（上限 10）；重置请求对每个标识都记录
   （包括不存在的账号），每小时上限 5 次，页面保持不可区分。
9. **通知。** 未见过的 `(device, IP)` 组合可向已确认地址发信，每用户每小时最多一次，
   失败绝不阻塞登录。
10. **部署不强退。** cookie 名仍是 `sessionid`；部署前的会话在下次请求时按默认层级收养。

## 后果

- 会话可观测、可吊销，且没有替换 Django 认证管线。
- 公开站点的默认层级刻意较短；两级生存期均可配置。
- `AuthEvent` 随登录量增长，已为节流计数与所有者历史建索引，且永不进入公开操作历史 API。
- API 令牌成为第一方模型；客户端头与方案不变。
- 本项目默认未挂载 Django admin URLconf，`soft_delete_selected` 动作供挂载 admin 的部署
  使用；经过测试的是服务层。
- 运维新增 `manage.py prune_user_sessions`，与 `clearsessions` 并列。

## 拒绝的方案

- **仅对齐 MediaWiki**（180 天记住 cookie、无设备列表）：可见性与吊销不足。
- **自研会话后端或认证管线**：重复 Django 行为并破坏现有认证测试与 admin 集成。
- **把审计放进 `OperationLog`**：会经公开端点泄露 IP 与设备信息。
- **Passkey/2FA/风险评分**：属于独立身份平台项目，仍在范围之外。
