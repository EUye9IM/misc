---
name: asmr-one-lookup
description: 在 asmr.one（DLsite 音声镜像）搜音声作品、查作品音轨清单与社团信息，必要时到 DLsite 站内确认是否收录。只查元数据，不下载。
---

# asmr.one 音声作品查询

`scripts/asmr_search.py` 封装三个动作：在 asmr.one 搜作品、列某作品的文件树、在 DLsite 站内按商品号确认。漫画编号用 `jm-lookup`，日文 AV 番号用 `av-code-lookup`，音声（ASMR / 同人音声 / 実演音声）用本技能。

## 搜索作品

```bash
python3 scripts/asmr_search.py search "耳かき" [--size 10] [--page 1] [--order dl_count] [--subtitle]
```

| 参数 | 说明 |
|---|---|
| `keyword` | 关键词，用系列名/社团名/声优名这类有辨识度的片段，别贴整条标题 |
| `--size` | 每页条数，默认 10 |
| `--page` | 页码，默认 1 |
| `--order` | 排序，`dl_count` 按销量降序 |
| `--subtitle` | 只返回带字幕的版本 |

输出 JSON：`total`（命中总数）与 `works[]`，每条有 `id`、`title`、`circle`、`circle_id`、`release`、`dl_count`、`rate`、`price`、`has_subtitle`、`vas[]`。

## 列出作品文件树

```bash
python3 scripts/asmr_search.py tracks 1727560
```

输出 JSON：`counts`（各类型条目数）、`total_bytes`、`files[]`，每个文件有 `path`（含目录层级）、`type`（`audio`/`image`/`text`/`other`）、`size`、`duration`。单作常上百个文件，输出落文件再读，不要直接打到终端。

## 到 DLsite 站内确认

```bash
python3 scripts/asmr_search.py dlsite "猫舐つな" [--size 20]
```

输出 JSON：`count` 与 `works[]`，每条有 `id`（`RJ`/`VJ`/`BJ` 开头）、`title`、`circle`。`--size` 是每页条数的建议值，站点可能返回更多，以 `count` 为准。

asmr.one 的 `id` 是站内数字主键，与 DLsite 商品号不是同一套；DLsite 商品号在 `tracks` 输出的路径里看不到，需要 `dlsite` 子命令或站内页面。

## 判定「有没有这部作品」

1. 先搜最有辨识度的片段，看 `total` 和每条 `title` 是否完整包含该片段。
2. 整条长标题 `total` 为 0 时，再搜其中 2–4 个关键词；若结果只是分词噪声（标题里根本没有该短语），判定为站内无此作，不要当成「有类似作品」上报。
3. 角色名与作者是两回事：先看 `circle` 和 `vas` 再下结论。
4. 站内 0 命中只能说明本站没有，不能说明资源不存在。asmr.one 只索引 DLsite 音声，Fantia / Myfans / 推特会员 的付费実演视频和 B 站搬运都不在其中。
5. 站内收実演**音声**（搜 `実演` 有数千条），所以某部実演**视频** 0 命中是「没有这一部」，不是「本站不收実演类」。

## 失败处理

| 退出码 | 情况 | 处理 |
|---|---|---|
| 0 | 成功 | 按输出 JSON 回复 |
| 1 | 请求失败、非 JSON 响应、作品 id 不存在（HTTP 404） | 先确认代理是否导出，再确认 id |
| 2 | 参数错误 | 按 `--help` 修正 |

## 注意事项

- `api.asmr.one` 与 `www.dlsite.com` 在境外，直连会在 TLS 握手阶段被 reset；先导出 `HTTPS_PROXY` 再调用
- 需要 token 的端点（`/api/works/{id}`、`POST /api/search`、`/api/tags`）一律 401，不要在这上面耗时间
- `/api/works?tag=…&circle=…&va=…` 的参数会被忽略，返回全站默认列表却给 200，属于假阳性；筛选只认 `/api/search/{kw}`
- 关键词里的 `♡`、`_作者名`、`アーカイブ<数字>` 是发布者命名习惯，不是作品元数据；搜索时去掉，判断存在性时用它们识别「这是某个人的私售内容」
- 别用通用搜索引擎查这类标题：Bing 会替换成人向查询、Google 结果页要 JS、DDG lite 常回空壳；直接打站内接口
- 只做查询。用户明确要求之前，不要抓音频、批量下载或写新脚本

## 输出格式

中文，结论先行，再给证据（用了哪个子命令、`total` 多少），列代表作时给 `id + 标题 + 销量 + 社团`。「能不能访问 / 有没有」这类问询只给调研结论。
