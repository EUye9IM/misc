---
name: reverse-image-search
description: 查一张图的来源：TinEye 看有没有被收录，SauceNAO 查画师作品，Yandex 查真实照片与人物，Google Lens 生成供人工打开的链接。
---

# 图片溯源

## 用法

```bash
python3 scripts/search.py 图.jpg --engine tineye        # 有没有被收录，最干脆
python3 scripts/search.py 图.jpg --engine saucenao      # 二次元 / 画师出处
python3 scripts/upload.py 图.jpg                        # 本地图 → 公网地址
python3 scripts/search.py --url <公网地址> --engine yandex
python3 scripts/search.py 图.jpg --engine google        # 兜底：只生成人工查看链接
python3 scripts/compare_image_hash.py 原图 候选1 候选2    # 相似候选证伪
```

## 参数

| 参数 | 默认 | 说明 |
|---|---|---|
| `image` | 必填（有 `--url` 时可省） | 本地图片路径 |
| `--url` | — | 图片的公网地址；`yandex` 只接受 URL |
| `--engine` | `all` | `tineye` / `saucenao` / `yandex` / `google` / `all`（= TinEye + SauceNAO，给了 `--url` 时再加 Yandex） |
| `--limit` | `10` | 每个引擎最多输出多少条 |

`compare_image_hash.py` 的用法是 `原图 候选...`，输出每张候选的 dHash / aHash 相似度百分比。

## 输出

JSON，按引擎分节：

| 引擎 | 主要字段 |
|---|---|
| `tineye` | `num_matches`、`first_crawl_date`、`matches[]`（`site` 落地页、`page` 图片地址、`crawl_date`、`name`） |
| `saucenao` | `results[]`（`similarity`、`title`、`links[]`）、`dropped_low_similarity` |
| `yandex` | `sites[]`（`title` 含「角色 (作品) drawn by 画师」、`url`、`domain`）、`similar[]` |
| `google` | `status: manual_required`、`url` |

退出码：`0` 有结果 / `1` 请求失败 / `2` 参数错误（含「yandex 需要 `--url`」）/ `3` 请求成功但零命中。`google` 档不适用这个表：`0` 表示链接已生成，与结果页内容无关。

## 引擎分工

- **TinEye 先跑**：它给的是二值答案。`num_matches = 0` 是有效结论——这张图没被它收录，来源要么新、要么小众、要么被裁过。有命中就按 `first_crawl_date` 最早的继续。
- **SauceNAO 只回答「是不是某个画师的作品」**：命中给 pixiv / Twitter / FA 的原始链接。
- **Yandex 查真实照片与人脸**：需要公网图址，所以本地图要先过 `upload.py`。
- **Google Lens 只做兜底**：脚本只负责把图变成一条链接，结果页交给人看。

## 判读

- **SauceNAO 的 `hidden` 结果是噪声**：≤50% 的条目 SauceNAO 自己标成 `class="result hidden"`，脚本已丢弃并计入 `dropped_low_similarity`。可见结果里 <70% 的也不要报给用户。
- **整页挤在 34.x%**（34.21 / 34.10 / 34.08）是视觉哈希底噪，直接判无命中，别逐条解读。
- **Yandex「Сайты」区块不可信**：它经常把配色、构图相近的**别的图**塞进来。候选必须下载后跑 `compare_image_hash.py` 才算数。
- **dHash ≥ 90% 才是同一张**；75–90% 是同画面但裁剪较多；< 75% 排除。尺寸差一点点不是「裁剪版」，先算哈希。
- **纯色或极简构图上看哈希没有意义**：实心色块能到 75%，噪声图也有 67%，这类图只能靠内容判断。
- **`alt` 里的「角色 (作品) drawn by 画师」是角色识别，不是作者识别**：它证明这张图画的是谁，不证明这张图是谁发的。
- **Bing 不在脚本里**：需要时用 `https://www.bing.com/images/search?iss=sbi&q=imgurl:<URL编码图址>`，页面 title 给的「主体名」是按配色猜的，报之前拿参考图核对发色、瞳色、标志性饰品。

## 搜之前先裁

带浏览器界面、播放器边框、字幕条的截图必须裁出主体再搜，否则引擎按 UI 构图去找相似截图。人物占主体、脸清楚时再准备一个头脸放大 3 倍的版本：整图/主体裁切回答「这是什么角色」，头脸裁切才可能命中真人图集页。

```bash
ffmpeg -y -v error -i in.jpg -vf "crop=W:H:X:Y" subject.png
ffmpeg -y -v error -i subject.png -vf "crop=W:H:X:Y,scale=iw*3:ih*3:flags=lanczos" face.png
```

## 真人 / cos 图

角色好认、人难认时按「角色 → 人 → 套图 → 原帖」四级往下走，每级只回答一个问题，细则见 `references/real-person-cosplay.md`。图集整组核对用 ImageMagick 拼联络表：

```bash
montage -label '%f' cand/*.jpg -tile 6x -geometry 210x210+2+2 -background '#111' sheet.jpg
```

## Google Lens 兜底

前面几家都给不出结论，或用户明确要看 Google 时：

```bash
python3 scripts/search.py 图.jpg --engine google
```

拿到的 `url` **原样发给用户**，说明这条要他自己在浏览器里打开——agent 打开只会拿到 `enablejs` 空壳，或者在本机出口直接撞 `unusual traffic` 验证码页。用户遇到滑块手动过一下即可。

- 链接的会话信息全在 URL 里，不依赖 cookie，换机器也能开；有效期未知，但实测 5 分钟内仍有效，不要隔夜挂着。
- 一轮只生成一条链接。旧链接还有效，重复生成只是多传一次图。
- 图只发给 Google 一家，不经过第三方图床。

## 交付

三段：

1. **证据表**，逐引擎一行：`引擎 | 用了什么方式 | 拿到什么`。没跑的引擎写明「未使用」。
2. **结论**一句话，三种措辞之一：`查到出处：<链接>` / `<角色/人> 已确认，原发布页未找到` / `没有找到精确匹配`。
3. **附件**：用到的裁切图、联络表路径，让用户能对照。

聚合站页面、相似图、二次转载帖都不算「出处」。同一张图在多个域名重复出现时按 md5 去重后再看分布，别把 20 条当 20 个来源。

## 不做的事

- 不判断图片是否 AI 生成
- 不在同一引擎上换参数反复重试：请求失败即退出，是否再跑一次由调用方决定
- 不批量下载候选池，只下载要哈希比对的少数几张
- 不把相似图当来源

## 环境

四个引擎都在境外，先导出 `HTTPS_PROXY`。`upload.py` 会把图片交给第三方图床（catbox），敏感图片先问用户是否接受；只走 Google 那条不需要图床。`yandex.ru` 对非浏览器客户端偶发 `SSL: UNEXPECTED_EOF_WHILE_READING`，这是链路问题不是站点没了，隔一会儿重跑或换出口。
