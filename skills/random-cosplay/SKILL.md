---
name: random-cosplay
description: 从 cosplay.cyou 随机取一张 cosplay 专辑封面与信息。在用户要求随机来一张 cosplay 图时使用。
---

# Random Cosplay

从 cosplay.cyou 的专辑索引里随机挑一个专辑，下载封面图，给出标题、张数、专辑链接。

## 调用

```bash
python3 scripts/random_cosplay.py \
  --cache-dir "${XDG_CACHE_HOME:-$HOME/.cache}/random-cosplay" \
  --image-out /tmp/cos_cover.jpg
```

站点与封面图都在境外，需要代理时先导出 `HTTPS_PROXY`（如 `HTTPS_PROXY=http://<host>:<port>`）。脚本不自己管理代理，只走 Python 对 `HTTPS_PROXY`/`ALL_PROXY` 的默认支持；不设则直连。

参数：

| 参数 | 必填 | 说明 |
|---|---|---|
| `--cache-dir` | 是 | 索引缓存目录，脚本自动创建。无默认值 |
| `--image-out` | 是 | 封面图保存路径，脚本自动创建上级目录。无默认值 |
| `--ttl` | 否 | 索引缓存有效期，秒，默认 172800（48 小时） |
| `--timeout` | 否 | 单次请求超时，秒，默认 20 |
| `--refresh` | 否 | 忽略缓存有效期，强制重新下载索引 |
| `--seed` | 否 | 随机种子，仅用于复现 |

索引约 2.6MB，首次调用会下载一次，之后 48 小时内复用本地缓存。

## 输出

stdout 是一个 JSON 对象：

| 字段 | 含义 |
|---|---|
| `title` | 专辑标题 |
| `total` | 该专辑照片数，索引缺该字段时为 `null` |
| `url` | 专辑页链接，slug 已做 URL 编码 |
| `cover_url` | 封面图原始地址（telegra.ph） |
| `image` | 下载到本地的封面绝对路径 |

回复用户时给出三行：

```
{title}，共{total}张
MEDIA:{image}
{url}
```

## 失败处理

| 退出码 | 情况 | 处理 |
|---|---|---|
| 0 | 成功 | 按上面的格式回复 |
| 1 | 索引或封面下载失败、索引里没有可用专辑 | 告知「站点暂时无法访问」，不换其它站点；境外网络需先设 `HTTPS_PROXY` |
| 2 | 缺必填参数 | 按 `--help` 补参数重试 |

## 注意事项

- 索引（约 2.6MB）和封面都在境外，直连常超时；设 `HTTPS_PROXY` 后 10 秒左右完成，不设则失败退出
- 站点在 Cloudflare 后面，缺 `Accept` 头的请求会回 403；脚本已带浏览器 `User-Agent` 与 `Accept: */*`，不要把自己的请求头换回最小集
- slug 含中文字符，专辑链接必须走脚本输出的 `url`，不要自己拼接模板
- 缓存丢失不影响使用，下次调用自动重新下载
