# 新闻源的网络可达性

2026-12-09 实测：`curl -sS -m 12` 本机直连（国内出口）与经代理出口两种，跟随跳转前的状态码。
CDN 与封锁策略会漂移，隔一段时间重测再信这张表。

## 矩阵

| Host | 直连 | 代理 | 说明 |
|---|---|---|---|
| `www.chinanews.com.cn`（中新网） | 200 | 200 | 最好用的滚动新闻列表，正文容器稳定 |
| `www.news.cn`（新华网） | 200 | 200 | 首页与文章可读；`so.news.cn` 搜索接口是反爬 |
| `www.stcn.com`（证券时报） | 200 | 200 | 财经 |
| `www.zaobao.com.sg`（联合早报） | 302 | 200 | 直连会被跳走，取正文要么跟跳转要么走代理 |
| `www.bbc.com/zhongwen` | 连不上 | 301 | 必须代理，且要跟随跳转 |
| `www.dw.com/zh` | 连不上 | 301 | 同上 |
| `news.google.com`（RSS） | 连不上 | 200 | 必须代理 |
| `html.duckduckgo.com` | 200 但 anomaly 页 | — | 不可用 |
| `www.bing.com`（国内版） | 200 | — | 新闻查询返回不相关结果 |

「连不上」指连接没建立（路由被封），不是 4xx 拒绝——这种情况换代理再判断。

## 抓取入口

- **Google News RSS**：走 `scripts/news.py rss`
- **中新网滚动列表**：走 `scripts/news.py scroll`，每页约 100 条，带频道名与分钟级时间，第 1 页最新
- **正文**：走 `scripts/news.py article`，抽 `left_zw` 容器，视频页和改版页会返回 `exit 3` 并说明原因

解析规则都在脚本里，文档不再重复正则——站点改版时只改脚本一处。

## Google News 的 link 解不开

`https://news.google.com/rss/articles/CBMi…` 用 `curl -L` 最终落在
`news.google.com/rss/articles/…&hl=en-US&gl=US&ceid=US:en`，是一层 consent/JS interstitial，
没有可靠的纯跳转头。把 link 当标识符用：从 feed 里取 `source` + `title`，去发布方自己的站点找。

## 体量参考

广度查询（如 `APEC`）约 100 条、跨度 4 天左右；`when:1h` 约 15 条。一次性简报读时间最近的 20 条即可，
再往下翻基本是同一事件的改写稿。
