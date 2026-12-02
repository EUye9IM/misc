# pixiv 图片源与后备手段

脚本只用 `pixiv.re` 取图。这里记录各源的实测行为，以及脚本不实现、需要人工介入时的做法。

## 采用的源：pixiv.re

| 项目 | 行为 |
|---|---|
| 域名 | Cloudflare 后面，国内可直连；走代理更快 |
| 单页作品 | `https://pixiv.re/<id>.jpg` 返回 200；`<id>-1.jpg` 返回 404 |
| 多页作品 | `https://pixiv.re/<id>.jpg` 返回 301 跳到 `/<id>-1.jpg` |
| 页序 | `<id>-1.jpg` 到 `<id>-<pageCount>.jpg`，超出返回 404 |
| 受限作品 | `xRestrict=1` 的作品同样返回原图，无需登录 |
| 格式 | 响应 `Content-Type` 即真实格式，受限作品多为 `image/png` |
| 响应头 | `x-origin-url` 给出官方 `i.pximg.net` 地址，`x-crawl-date` 是抓取时间 |
| 时效 | 只服务爬过的作品，新作可能还没有；404 先怀疑这个 |

实测：`82775556`（单页）3155497 字节；`150738076`（5 页）逐页 155031/550401/499594/225850/455662 字节；`150706632`（`xRestrict=1`，7 页）逐页原图，与官方 CDN 字节数一致。

## 官方 CDN：i.pximg.net

- 必须走代理，直连超时。
- 必须带 `Referer`，否则 403。Referer 只认 `*.pixiv.net` 与 `*.pximg.net`；`notpixiv.net`、`www.pixiv.net.evil.com`、`fanbox.cc`、`example.com` 一律 403。
- UA 与 Cookie 对图片下载无关，空 UA 带 Referer 也返回 200。
- 关键事实：受限作品的原图**没有任何鉴权**，只要知道带 hash 的路径就能取。hash 形如 `150706632-da36de912679344802702a7912763e4a_p0.png`，普通请求推不出来，所以保护实际落在「地址发现」这一层。

## 官方接口：/ajax/illust/<id>/pages

- 未登录时，`xRestrict=1` 的作品返回 HTTP 404 + `{"error":true,"body":[]}`，拿不到地址；普通作品正常返回 `urls.{original,regular,small,thumb_mini}`。
- 自带登录态（`PHPSESSID`）后可正常取。
- 元数据接口 `/ajax/illust/<id>` 不需要登录，任何作品都能取作者、标题、张数。

## 不采用的源

**pixiv.cat**：IPv4 `128.121.146.235`，直连超时；走代理时 TLS 握手间歇卡死——同一地址 5.4s 返回 200，下一次 40s 超时；把 TLS 版本钉死为单一 1.2 或 1.3 才稳定。属服务端 TLS 实现问题，不适合脚本使用。

**HibiAPI / pixivmoe.cocomi.eu.org**：能返回受限作品地址，是因为它服务器上挂着别人的 pixiv 账号登录态，走官方 App 接口。另需知道：公开的 client_id/secret 单独换不到任何权限，`grant_type=client_credentials` 已被 pixiv 关闭（`400 code 1508`），该凭据只表明「客户端是官方 iOS App」。

## 人工后备（脚本不实现）

1. **浏览器直接看**：`https://www.pixiv.net/artworks/<id>`，登录后可看全部页面。
2. **浏览器直接下**：`https://pixiv.re/<id>` 或 `https://pixiv.re/<id>-<n>.jpg`。
3. **换官方原图**：先取 `pixiv.re` 响应的 `x-origin-url`，再用 `curl -x $HTTPS_PROXY -H 'Referer: https://www.pixiv.net/' <那个地址>` 从 `i.pximg.net` 下载。字节数与镜像一致，换来的是流量走官方链路。
4. **`.re` 没有缓存时**：若 `pixiv.re` 对某作品返回 404 而官方页面能看到图，只能用自己的登录态调 `/ajax/illust/<id>/pages` 取地址，再按第 3 条下载。

## 已排除

`pixiv.re` 不处理动图作品（ugoira 的 zip 帧序列），脚本也不支持。
