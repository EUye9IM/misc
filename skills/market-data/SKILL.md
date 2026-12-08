---
name: market-data
description: 取指数/股票/ETF 的实时报价、日线历史、估值口径与近几日新闻时间线，并给出按模板组织的单票分析。
---

# 行情数据

免费、无需 API key 的 JSON 接口。不覆盖加密订单簿和分时逐笔数据。

## 用法

```bash
python3 scripts/market.py quote .IXIC .DJI AAPL          # 实时报价，一次请求多标的
python3 scripts/market.py quote NVDA AMD MU AVGO TSM    # 同业对照
python3 scripts/market.py history NVDA --days 60        # 日线
python3 scripts/market.py summary NVDA                  # 市值/前收/52周/股息
python3 scripts/market.py analyst NVDA                  # 目标价 + 评级分布
python3 scripts/market.py news NVDA --days 7            # 新闻标题与时间
```

| 子命令 | 数据源 | 主要字段 |
|---|---|---|
| `quote` | CNBC | `last` / `change_pct` / `previous_close` / `open` / `high` / `low` / `year_high` / `year_high_date` / `year_low` / `year_low_date` / `as_of` / `market_status` |
| `history` | Nasdaq 日线 | `rows[]`：`date` / `close` / `open` / `high` / `low` / `volume`（指数无成交量） |
| `summary` | Nasdaq | 交易所 / 板块 / 行业 / 1 年目标价 / 前收 / 52 周高低 / 市值 / 股息 / 收益率 |
| `analyst` | Nasdaq | `target`（均值 / 高 / 低）、`ratings`（buy / hold / sell、共识、覆盖机构数） |
| `news` | Google News RSS | `items[]`：`title` / `published` / `source` |

`--assetclass` 可取 `index` / `stocks` / `etf`，不传时按代码猜（`COMP`、`NDX`、`SPX`、`DJI` 当指数，其余当股票）。

退出码：`0` 有数据 / `1` 请求失败 / `2` 参数错误 / `3` 返回成功但没有数据。

## 代码映射

| 指数 | CNBC（`quote`） | Nasdaq（`history` / `summary`） |
|---|---|---|
| Nasdaq Composite | `.IXIC` | `COMP` |
| Nasdaq 100 | `.NDX` | `NDX` |
| S&P 500 | `.SPX` | `SPX` |
| Dow Jones Ind. | `.DJI` | `DJI` |

股票 ticker 两边通用。

`summary` 只对 `COMP`、`NDX` 和个股有效：`SPX`、`DJI` 在 Nasdaq 返回 400，脚本给 `exit 3` 并附说明，
这三家的 52 周高低与前收改用 `quote .SPX .DJI` 取。

## 取数顺序

1. **先取实时报价**，读 `last`、`change_pct`、`previous_close`，并记下 `as_of` 与 `market_status`（`REG_MKT` = 开盘）
2. **问「近几天」时补日线**，`history --days` 按自然日往回取
3. **第二家交叉核对**：同一标的在 CNBC 与 Nasdaq 各取一次。常规交易日两边应一致；不一致时以 Nasdaq 日线的收盘价为准，并在回答里写明另一口径的数值与差异，不要静默挑一个
4. **涨跌幅用工具算**，不要心算，同时引用接口自带的 `change_pct`
5. **同业对照**：`quote` 一次传 5–6 个同业。整片同跌还是只有这一只跌，决定结论是「个股事故」还是「板块去杠杆」
6. **催化剂时间线**：`news` 近 7 天标题按日期排，再回公司 newsroom / IR 取一手公告
7. **估值与结论**：按 `references/stock-analysis-playbook.md` 算回撤、PE、预期 PE、P/S，给多空两边与观察清单，而不是一句「看多/看空」

## 坑

- **Yahoo（`query1.finance.yahoo.com`）和 Stooq 对 plain curl 返回 bot-wall 或 sad panda 页**，别在这两家上耗调用，直接用 CNBC + Nasdaq
- **必须带浏览器 UA**，缺 UA 会静默 403 或跳转；脚本已带
- **盘中 `last` 两次取值不同是正常的**，是数据活的证据，不是报错；重复报告时刷新 `as_of`
- **盘中价 ≠ 收盘价**：收盘后要重取并标注最终收盘，别把盘中数字当当日收盘
- **`previous_close` 可能等于 `last`**：大跌日 CNBC 缓存会回填，看着像平盘。判断涨跌用 `change_pct` 或另一家的日线，不要用它反推前收
- **Nasdaq `info` 的收盘价与它自己的 `historical` 日线表可能不一致**（差 2% 量级）。以日线表 + CNBC `last` 为准并注明差异，别把两个数混着算同一条涨跌幅
- **盘前与收盘不能混用**：`market_status` 显示盘前时，报价要单独标「盘前 ±X%」并注明距开盘多久
- **卖方一致预期可能是事件之前的**：引用目标价/评级时点明采样时点，别把旧共识当安全垫
- **Google News RSS 的链接不要 curl**：news.google.com 的跳转页是 JS interstitial，只拿到壳；要正文就换一手源
- 一手源优先：财报数字、下季指引、人事变动在公司 newsroom / `ir.<company>.com` 的公告里是全文可读的，比聚合媒体转述可靠

## 汇报口径

中文；每个指标翻成日常语言（PE = 股价是每股年利润的几倍、回撤 = 离最高点跌了多少）并说明它意味着什么，不能只甩数字。问询与分析类请求只做解答，不代为交易、不改环境。

单只股票「分析一下」按 `references/stock-analysis-playbook.md` 的取数清单、公式与八段结构写。

## 环境

CNBC 与 Nasdaq 直连可通；Google News（`news.google.com`）直连会超时，先导出 `HTTPS_PROXY` 再跑 `news` 子命令。
