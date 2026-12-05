# File 应用

file 应用通过 Django 配置的存储后端存储上传内容，并保留不可变的 `FileRevision` 元数据。当前存储键是随机的，绝不从用户控制的名称派生。下载使用 `application/octet-stream` 和 `Content-Disposition: attachment`。

## 模型

`file.File` 存储：

- `title`、`namespace`（默认 6）、`storage_key`、`original_name`、`mime_type`
- `size`、`sha1`、`uploaded_by`、`is_deleted`、`created_at`

`file.FileRevision` 存储每个上传版本的内容键和元数据。替换已有标题需要当前的 `base_revision`；过期的上传会返回冲突，并移除未提交的存储对象。

`file.FileUsageBinding` 是每个页面当前主槽位中 `[[File:...]]` / `[[Image:...]]` 链接的可重建投影，带释放历史。同步器按内容模型分派：wikitext 使用 parse-v1 事实，Markdown 使用 markdown-parser 事实。file 应用向 `apps.core.projections` 注册其同步器；页面删除会释放活跃使用，恢复会重新同步它们。使用 `rebuild_file_usage [--check]` 进行核对或报告漂移。

`Meta.permissions` 添加 `upload_file` 和 `move_file`；Django 提供内置的 `delete_file` 和 `view_file` 权限。

## 范围

- `POST /api/v1/files/` 接受 multipart `file`、可选 `title`、可选 `base_revision` 和 `comment`。
- `GET /api/v1/files/{id}/` 下载活跃文件，受站点读取策略约束。
- `GET /api/v1/files/{id}/revisions/` 返回不可变的元数据历史。
- `POST /api/v1/files/{id}/move` 使用 `file.move_file` 重命名文件。
- 上传受 `MAX_FILE_UPLOAD_BYTES` 限制（默认 20 MiB）；生产部署应配置持久存储后端和适当的限制。
