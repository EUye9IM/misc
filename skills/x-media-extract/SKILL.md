---
name: x-media-extract
description: 从 X/Twitter 推文下载图片、动图、视频，可把动图/视频转成 GIF。在用户给出推文链接并要求取其中的媒体时使用。
---

# X Media Extract

两步：`scripts/info.py` 列出推文里的媒体和各自体积，`scripts/fetch.py` 下载单个文件并按需转 GIF。

## 第一步：列出媒体

```bash
python3 scripts/info.py <推文链接或ID>
```

stdout 是 JSON：

| 字段 | 含义 |
|---|---|
| `id` | 推文 ID |
| `author` | 作者 screen_name |
| `text` | 推文正文 |
| `media[]` | 媒体列表，见下 |

每个 `media[]` 元素：

| 字段 | 含义 |
|---|---|
| `index` | 序号，从 1 开始，用于命名 |
| `type` | `photo`、`gif`、`video` |
| `url` | 直链；视频/动图取码率最高的变体，图片取原图 |
| `ext` | 文件扩展名，含点 |
| `bytes` | 文件字节数，探测失败为 `0` |
| `width` / `height` | 尺寸，来自推文元数据 |

## 第二步：按体积选同步还是后台

依据 `media[].bytes`：

| 体积 | 做法 |
|---|---|
| 不超过 30MB | 前台同步执行 `fetch.py` |
| 超过 30MB | 以后台任务执行 `fetch.py`，stdout/stderr 重定向到日志文件；进度每 20 秒一行，结束后读日志末尾的 JSON |

用户等着看结果时，先给已下字节和总量，不要只说「还在跑」。

## 下载单个文件

```bash
python3 scripts/fetch.py \
  --url "<media[].url>" \
  --out "<目录>/<author>_<id>_<index><ext>" \
  --bytes <media[].bytes> \
  [--gif] [--max-gif-mb 5]
```

| 参数 | 必填 | 说明 |
|---|---|---|
| `--url` | 是 | 媒体直链，取自 `info.py` 的 `media[].url` |
| `--out` | 是 | 保存路径，脚本创建上级目录 |
| `--bytes` | 否 | 预期字节数，传了省一次探测，并用于校验完整性 |
| `--gif` | 否 | 转成 GIF，转完删除原始 mp4 |
| `--max-gif-mb` | 否 | GIF 体积上限，默认 5 |

输出 JSON：

| 字段 | 含义 |
|---|---|
| `file` | 最终文件绝对路径（`--gif` 时是 .gif） |
| `bytes` | 最终文件字节数 |
| `duration` / `fps` / `width` / `height` | ffprobe 实测值，图片时为 `null` |
| `mp4_removed` | 仅在 `--gif` 时出现，恒为 `true` |

## 失败处理

| 退出码 | 情况 | 处理 |
|---|---|---|
| 0 | 成功 | 按输出 JSON 回复 |
| 1 | 推文取不到、下载不完整、ffmpeg 失败 | 下载类失败重跑同一条命令会续传；推文取不到则告知不存在或已删除 |
| 2 | 参数错误、缺 ffmpeg | 按 `--help` 修正 |
| 130 | 被中断 | 已下载部分保留，重跑同一条命令续传 |

## 注意事项

- `api.fxtwitter.com` 通常可直连，媒体直链（`pbs.twimg.com`、`video.twimg.com`）在境外直连超时；下载阶段先导出 `HTTPS_PROXY`，脚本只走 urllib 对该变量的默认支持
- 媒体直链必须带 `Referer: https://x.com/`，脚本已带，手工 curl 时要补
- 超过 200MB 自动按 64MB 一段并发下载，段内独立续传；未提供 `--bytes` 时会先探测一次
- X 的「动图」实为无声 mp4。`--gif` 默认保源分辨率与帧率、只压调色板，因此 960×960 的动图常转出 7–10MB；`--max-gif-mb` 只能靠降色数逼近，达不到就保留最低色数版本并在 stderr 告警
- 转 GIF 后原 mp4 被删除；想留原文件就不加 `--gif`，或转完另存
- 一条推文有多个媒体时逐个调用 `fetch.py`，文件名带 `index`
