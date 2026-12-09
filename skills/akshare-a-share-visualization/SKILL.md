---
name: akshare-a-share-visualization
description: 取 A 股日线与 5/15/30/60 分钟 K 线并画成图（红涨绿跌，含成交量副轴）。
---

# A 股 K 线

数据源是 **baostock**：免 token、免注册，日线和分钟线同一个接口。

```bash
uv run scripts/kline.py 300450 --start 2026-11-24 --end 2026-12-04 --out chart.png
uv run scripts/kline.py sh.600519 --period d --days 90
uv run scripts/kline.py 000001 --period 60 --days 20 --adjust qfq
uv run scripts/kline.py 300450 --start 2026-12-04 --end 2026-12-04 --data-only
```

脚本头部带 PEP 723 依赖（`baostock`、`matplotlib`），`uv` 首次运行会装好并缓存。

## 参数

| 参数 | 说明 |
|---|---|
| `code` | 6 位代码或 `sh.600519` / `sz.300450`；纯数字按首位推断（`6`→sh，`0`/`3`→sz） |
| `--period` | `5` / `15` / `30` / `60` 分钟，或 `d` 日线，默认 `5` |
| `--start` / `--end` | 日期区间 `YYYY-MM-DD` |
| `--days` | 不给 `--start` 时往回取多少自然日，默认 10 |
| `--adjust` | `none`（默认，不复权）/ `qfq`（前复权）/ `hfq`（后复权） |
| `--out` | 图片路径，默认 `chart.png` |
| `--data-only` | 只输出数据不画图，用于核对某几根 K 线 |

## 输出

JSON：`code` / `period` / `adjust` / `start` / `end` / `rows`，有数据时附 `first`、`last` 两根 K 线（`date` / `time` / `open` / `high` / `low` / `close` / `volume`）与 `chart` 路径；`--data-only` 时改附全量 `bars`。

退出码：`0` 有数据 / `1` 取数或画图失败 / `2` 参数错误 / `3` 区间内没有 K 线（附 `note` 说明可能原因）。

## 覆盖范围

- **分钟线只覆盖最近 5 年**：2021 年起的区间有数据，2018 年及更早返回空
- **指数只有日线**：`sh.000001` 的 `--period 5` 返回空，日线正常
- 每个交易日 48 根 5 分钟线，时间戳是**区间结束时刻**（首根 `09:35`，末根 `15:00`）
- 停牌、非交易日、区间过窄都会返回 0 行，按 `exit 3` 处理

## 制图约定

- **红涨绿跌**：A 股与欧美相反，涨用红、跌用绿
- X 轴用**顺序索引**而不是时间戳，午休和隔夜不留空隙；跨日时段在多分钟图上用竖虚线分隔，多日时只在每天第一根标 `MM/DD`，单日时标 `09:35 / 10:30 / 11:30 / 13:30 / 14:30 / 15:00`
- 影线用 `vlines`、实体用 `Rectangle`，开盘=收盘时实体压成一条横线
- 成交量挂 `twinx()` 副轴，单位**万手**，透明度 0.25
- 有中文字体时用中文标题与轴名，否则退回英文，避免图上出现方框（输出里 `cjk_font` 标记用的是哪种）

## 环境

境内数据源，**运行时不要带代理**：`unset http_proxy https_proxy HTTP_PROXY HTTPS_PROXY`。脚本自己不读也不改代理设置，失败就退出，重试由调用方决定。

## 关于 akshare

`akshare` 的东财分钟线接口（`stock_zh_a_hist_min_em`）仍可用，但 push2 行情服务器按 IP 限流：一旦触发，同 IP 约 5 分钟内全部失败，反复触发会延长到 40 分钟以上。本 skill 不走这条路，不要把它当备选来回切换。

## 不做

- 不重试、不 `sleep` 限流
- 不画分时 Line、不复权处理以外的指标（MA/MACD 等由调用方拿 `--data-only` 自己算）
