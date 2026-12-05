# Yandex CBIR 结果页：怎么取、怎么读

## 取

`scripts/search.py --engine yandex --url <公网图址>` 一次取完首屏（sites + similar + tags 三块
都在里面，绝大多数情况不用第二跳）。手工排查时也可以直接请求
`https://yandex.ru/images/search?rpt=imageview&url=<enc>`，附加 `cbir_page=sites` 只看站点页。

三个约束：用 `.ru` 域名（`.com` 回 `under construction`）；必须带桌面浏览器 UA，移动 UA 拿到
的页面没有 sites 区块；首屏 HTML 一般 200–500KB。

## 读

站点列表按 `<li class="CbirSites-Item">` 切开，每条里：

| 数据 | 取法 |
| --- | --- |
| 标题 / 引擎给它打的标 | 第一个 `<img ... alt="…">`，形如 `shu (arknights) drawn by yao_han` |
| 落地页 | `href="(https?://[^\"]+)"[^>]*class="Link Link_view_default` |
| 域名 | `CbirSites-ItemDomain` 后面的文本节点 |

相似图在 `CbirSimilarList-Thumbs` 里，每格链接带 `img_url=` 参数（URL 编码），`aria-label`
是那张图的标签——用 `re.findall(r'img_url=([^&\"]+)', html)` 一次取全，去重后就是候选图址。

## 判

- **`alt` 里的 `角色 (作品) drawn by 画师` 是角色识别，不是人脸识别**。它证明「这是谁」，
  不证明「这张图是谁发的」。二次元角色图会成片命中 booru/壁纸站，真人 cos 图会把同一
  角色的 fanart 一起带出来——别把 fanart 页当 cos 出处。
- 相似图列表天然以 fanart 为主；**只有当里面出现 cos 站/社交站点时**才沿着那条线往下走。
- 站点区块里混着 VK、Pinterest、聚合站抓的副本；同一张图常以多个域名重复出现，按 md5 去重
  后再看域名分布，别把 20 条当 20 个独立来源。
- 站点是聚合站（cosplay 站、pinterest、VK 转发）时只能推进到「人/角色是谁」，原帖还得另找。
