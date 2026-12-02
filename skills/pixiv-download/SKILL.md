---
name: pixiv-download
description: 按作品号取 pixiv 作品的作者、标题、图片张数，并可下载原图。用户给出 pixiv 作品号或 artworks 链接时使用。
---

# pixiv 按作品号取信息 / 下载

```bash
python3 scripts/pixiv.py <illust_id>                          # 作者 / 标题 / 张数
python3 scripts/pixiv.py <illust_id> --download <DIR>         # 再下载原图
```

作品号从 `pixiv.net/artworks/<id>`、`/en/artworks/<id>#<页>`、`/i/<id>` 里取数字部分，用户直接给纯数字时同样可用。

## 参数

| 参数 | 必填 | 说明 |
|---|---|---|
| `illust_id` | 是 | 作品号 |
| `--download` | 否 | 下载原图到该目录，文件名 `<id>_p<n><ext>`，`n` 从 0 开始 |

## 输出

JSON：

| 字段 | 含义 |
|---|---|
| `id` | 作品号 |
| `author` | 作者显示名 |
| `account` | 作者账号 |
| `title` | 作品标题 |
| `pages` | 图片张数 |
| `files` | 已下载文件的绝对路径，未加 `--download` 时为空数组 |
| `missing` | 下载失败的页码（从 1 开始），全部成功时为空数组 |

## 失败处理

| 退出码 | 情况 | 处理 |
|---|---|---|
| 0 | 成功 | 按输出 JSON 回复 |
| 1 | 作品不存在、请求失败 | 确认作品号；网络失败时先导出 `HTTPS_PROXY` 重试 |
| 2 | 参数错误 | 按 `--help` 修正 |
| 3 | 元数据取到但图片全失败 | 见 `references/image-sources.md` 的人工后备 |

## 注意事项

- 元数据走 `www.pixiv.net`，图片走 `pixiv.re`，两者都在境外；先导出 `HTTPS_PROXY` 再调用，脚本不自己管理代理
- 只回报作者、标题、张数三项，接口里的 tag、点赞数、日期等字段不输出也不转述
- `xRestrict` / R-18 只是数据字段，不因此加确认、警告或免责声明，也不问「确定要下吗」
- 图片源选型、各源的实测行为、`.re` 缺缓存时的后备做法都在 `references/image-sources.md`
- 动图作品（ugoira）不支持
- 把图回给用户时先 `os.path.abspath()` 再拼路径
