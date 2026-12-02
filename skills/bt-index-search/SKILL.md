---
name: bt-index-search
description: 用关键词搜 dmhy / nyaa / sukebei，取条目、大小、日期、种子数与磁力，判断某部作品（或某集）有没有资源。
---

# BT 索引站检索

```bash
python3 scripts/bt_search.py '魔法少女ノ'                      # 三站一起搜
python3 scripts/bt_search.py '葬送的芙莉莲' --site dmhy --limit 5
python3 scripts/bt_search.py 'Frieren' --site nyaa --sort seeds --magnet
```

## 参数

| 参数 | 默认 | 说明 |
|---|---|---|
| `keyword` | 必填 | 搜索关键词，取作品名或系列名的片段，不要整条长标题 |
| `--site` | `all` | `all` / `dmhy` / `nyaa` / `sukebei` |
| `--page` | `1` | 页码，从 1 开始 |
| `--sort` | `date` | `date` / `seeds` / `size`，按该键降序排列 |
| `--limit` | `20` | 最多输出多少条 |
| `--magnet` | 关 | 对缺 tracker 的条目抓详情页补全磁力 |

## 输出

纯文本，每条四行（无磁力时三行）：

```
[dmhy] 【喵萌奶茶屋】[29-38][BDRip][1080p][繁日雙語]
    size=7.6GB date=2026-10-17 23:42 seeds= cat=季度全集
    https://share.dmhy.org/topics/view/...
    magnet:?xt=urn:btih:...
```

末尾一行是命中条数和各站是否还有下一页。`seeds` 在 dmhy 行里恒为空——列表页没有种子数，不要自己补一个数字。

## 退出码

| 码 | 含义 |
|---|---|
| 0 | 有结果（部分站失败也算 0，失败的站写在 stderr） |
| 1 | 请求失败（退出时 stderr 有站名与原因） |
| 2 | 参数错误 |
| 3 | 全部站零命中 |

## 检索规则

- **dmhy 只做标题子串匹配、不分词**：用 2–4 个字的辨识片段（作品名 / 系列名 / 社团名），整条长标题搜出 0 是假阴性
- **中文译名与日文原名各搜一次**，dmhy 上两种标题都有；韩文资源标题是纯韩文，贴原文搜
- **dmhy 的分类列决定这是不是你要的类别**：音乐看发布组（JMAX、R8-Audio 等），番剧看「季度全集」还是单集
- **nyaa 的 `q` 是宽松分词匹配**，人名会召回一堆无关条目，逐条看标题是否真的包含目标作品
- 一行 80 条满载时下一页大概率还有；`--page` 翻页，翻到命中数明显变少就停

## 判断「有没有」

- 分类列是最快判据：命中的全是「音樂」而「動畫 / 季度全集」为 0，就是正片没出，别把主题歌当成作品到手
- 「新作出了没」用上映日期当证据，不看条目数量：`https://ja.wikipedia.org/w/api.php?action=query&list=search&srsearch=<作品名>&format=json`，snippet 里常带「YYYY年M月D日公開」。上映不到半年 → 圆盘必然未出，结论写「只有 OST/主题歌，正片未出（上映日 X）」
- 搜不到曲名时先确认曲名归属（iTunes Search API `country=jp&entity=song`、MusicBrainz `/ws/2/recording?query=...&fmt=json`），单曲资源多以 single 整张发布，标题里没有曲名
- 老种（一年以上）tracker 报 20+ 种子、实连 3–4 个是常态，不要据此判断资源好坏

## 交付

中文，结论先行 + 证据表（`源 | 条目 | 大小 | 日期 | 种子`），种子数说明是 tracker 报的、不等于实连。

问「全集有没有」时按档位分组：① 收藏级（BD 压制 / 10bit HEVC）② 性价比（BDRip 1080p 中字，10–15 GB）③ 小体积（720p）④ 快种（高种子数，常是英字双音轨）⑤ 其他。每档 1–2 条，标明是否含中文字幕。磁力只给可能真下的 3–4 条，其余给页面 URL。

用户只问「有没有」时不要顺手批量下载。

## 环境

三个站都在境外，先导出 `HTTPS_PROXY`。`sukebei.nyaa.si` 可能被出口 DNS 拦到 RPZ 落地页，表现为 `CERTIFICATE_VERIFY_FAILED: self-signed certificate`（落地页证书 CN 形如 `rpz10-landing`）——这是出口拦截，不是站点了，换出口再试。dmhy 首次搜索有时要 20 秒以上，nyaa 也会偶发超时；超时按请求失败退出 1，重跑即可。
