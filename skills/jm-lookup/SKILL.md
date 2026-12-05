---
name: jm-lookup
description: 用 JM 编号查作品元数据（标题 / 作者 / 标签 / 页数）。只查元数据，不下载。
---

# JM 编号查询

## 用法

```bash
uv run scripts/jm_lookup.py 279902
uv run scripts/jm_lookup.py 279902 289442 301111     # 一次查多个
```

脚本头部带 PEP 723 依赖声明，`uv` 会自动装 `jmcomic` 并缓存，不需要建 venv 或手动 `pip install`。

## 输出

JSON 数组，每个编号一条：

| 字段 | 说明 |
|---|---|
| `id` | 编号（字符串） |
| `name` | 标题，形如 `[汉化组](活动/社团) [作者] 作品名 (原作)` |
| `author` / `authors` | 主作者 / 作者列表 |
| `tags` | 站方标签，含语言标记（如 `中文`、`日文`） |
| `pages` | 页数 |
| `pub_date` | 上传日期 |
| `views` | 浏览量 |
| `error` | 该编号失败时的异常摘要，此时其它字段不存在 |

单个编号失败只影响它自己那一条，其余照常返回。退出码：`0` 全部成功 / `1` 全部失败 / `2` 参数错误 / `3` 部分失败。

## 依赖与网络

- 解析入口是 `jmcomic.JmOption.default().new_jm_client()`，编号传字符串给 `get_album_detail()`；库没有 `jmcomic.new_client()`。
- **`uv` 报 `jmcomic was not found in the package registry` 且 hint 里带 403** 是镜像站不收录这个包，用 `UV_DEFAULT_INDEX=https://pypi.org/simple` 覆盖默认索引。
- 库启动时会联网抓最新 API 域名替换内置域名，域名漂移时不报错照常工作；脚本已调 `disable_jm_log()`，否则这些日志会混进 stdout 破坏 JSON。
- 站点在境外，`requests` 读 `HTTPS_PROXY` / `HTTP_PROXY`，需要时导出后再运行。
- 常见失败原因：编号不存在（`MissingAlbumPhotoException`）；部分作品只对登录用户可见。

## 字段解读

- `name` 里的方括号是发布信息，不是标题本身，取作品名要自己裁掉 `[汉化组]`、`[社团]`、`[作者]` 前缀和末尾的 `(原作)`。
- `tags` 里的 `中文` / `日文` 指汉化或原文语言，不是作品题材。
- `pages` 是总页数，不是页码。

## 合规

站点内容是成人向（R-18）加用户上传的未授权汉化，是否使用由调用方判断。本 skill 只取元数据：不下载图片、不登录、不保存 cookie。

## 不做

- 不下载、不解密图片
- 不登录、不使用 cookie 绕过可见性限制
- 不并发刷站：一次调用串行查完即可，多编号失败时按退出码 3 判断，不要自动重试
