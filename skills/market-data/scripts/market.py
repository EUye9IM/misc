#!/usr/bin/env python3
"""取指数/股票报价与历史，输出 JSON。

用法:
    market.py quote .IXIC .DJI AAPL            # CNBC，一次请求多标的
    market.py history NVDA --days 60           # Nasdaq 日线
    market.py summary NVDA                     # 市值/前收/52周/股息
    market.py analyst NVDA                     # 目标价 + 评级分布
    market.py news NVDA --days 7               # Google News RSS 标题与时间

指数代码: COMP / NDX / SPX / DJI（Nasdaq 口径），CNBC 用 .IXIC / .NDX / .SPX / .DJI。
请求只发一次，失败即退出；重试由调用方决定。

退出码: 0 有数据 / 1 请求失败 / 2 参数错误 / 3 返回成功但没有数据
"""
import argparse
import datetime
import html
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
TIMEOUT = 30
CNBC = ("https://quote.cnbc.com/quote-html-webservice/restQuote/symbolType/symbol"
        "?symbols={syms}&requestMethod=itv&noform=1&partnerId=2&fund=1"
        "&exthrs=1&output=json&events=1")
NAS = "https://api.nasdaq.com/api"
NEWS = "https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"
INDEX_SYMBOLS = {"COMP", "NDX", "SPX", "DJI"}


class RequestError(Exception):
    pass


def fetch(url, accept="application/json"):
    req = urllib.request.Request(url, headers={"User-Agent": UA,
                                               "Accept": accept})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            return resp.read().decode("utf-8", "replace")
    except (OSError, urllib.error.URLError) as exc:
        raise RequestError("%s → %s" % (url, exc))


def fetch_json(url):
    body = fetch(url)
    try:
        return json.loads(body)
    except ValueError:
        raise RequestError("%s → 返回体不是 JSON（多半是 403 页面）" % url)


def asset_class(symbol, override):
    if override:
        return override
    return "index" if symbol.upper() in INDEX_SYMBOLS else "stocks"


def num(value):
    """CNBC 的数字带千分位和百分号，统一成 float，取不到就留空。"""
    if value in (None, "", "--"):
        return None
    cleaned = str(value).replace(",", "").replace("%", "").replace("$", "").strip()
    try:
        return float(cleaned)
    except ValueError:
        return value


def quote(symbols):
    url = CNBC.format(syms=urllib.parse.quote("|".join(symbols), safe=""))
    data = fetch_json(url)
    rows = ((data.get("FormattedQuoteResult") or {}).get("FormattedQuote")) or []
    if isinstance(rows, dict):
        rows = [rows]
    out = []
    for q in rows:
        out.append({
            "symbol": q.get("symbol"),
            "name": q.get("name"),
            "last": num(q.get("last")),
            "change": num(q.get("change")),
            "change_pct": num(q.get("change_pct")),
            "previous_close": num(q.get("previous_day_closing")),
            "open": num(q.get("open")),
            "high": num(q.get("high")),
            "low": num(q.get("low")),
            "year_high": num(q.get("yrhiprice")),
            "year_high_date": q.get("yrhidate"),
            "year_low": num(q.get("yrloprice")),
            "year_low_date": q.get("yrlodate"),
            "as_of": q.get("last_timedate"),
            "market_status": q.get("curmktstatus"),
            "extended": ((q.get("ExtendedMktQuote") or {}).get("type")
                         if isinstance(q.get("ExtendedMktQuote"), dict) else None),
        })
    # 代码写错时 CNBC 只回 symbol、其余全空，这种条目不算数据
    return [row for row in out
            if row["last"] is not None or row["change"] is not None]


def history(symbol, days, override):
    cls = asset_class(symbol, override)
    today = datetime.date.today()
    start = today - datetime.timedelta(days=days)
    url = ("%s/quote/%s/historical?assetclass=%s&fromdate=%s&todate=%s&limit=%d"
           % (NAS, symbol.upper(), cls, start.isoformat(), today.isoformat(),
              max(days, 10)))
    data = fetch_json(url)
    rows = ((data.get("data") or {}).get("tradesTable") or {}).get("rows") or []
    out = []
    for r in rows:
        out.append({"date": r.get("date"), "close": num(r.get("close")),
                    "open": num(r.get("open")), "high": num(r.get("high")),
                    "low": num(r.get("low")), "volume": num(r.get("volume"))})
    return {"symbol": symbol.upper(), "assetclass": cls, "rows": out}


def summary(symbol, override):
    cls = asset_class(symbol, override)
    data = fetch_json("%s/quote/%s/summary?assetclass=%s"
                      % (NAS, symbol.upper(), cls))
    body = data.get("data")
    if body is None:
        return {"symbol": symbol.upper(), "assetclass": cls, "summary": {},
                "note": "Nasdaq 不提供该标的的 summary（SPX / DJI 返回 400），"
                        "改用 CNBC quote 取 52 周高低与前收"}
    keep = {}
    for entry in (body.get("summaryData") or {}).values():
        if isinstance(entry, dict) and entry.get("label"):
            keep[entry["label"]] = entry.get("value")
    return {"symbol": symbol.upper(), "assetclass": cls, "summary": keep,
            "as_of": (data.get("status") or {}).get("timestamp")}


def analyst(symbol):
    symbol = symbol.upper()
    price = fetch_json("%s/analyst/%s/targetprice" % (NAS, symbol))
    ratings = fetch_json("%s/analyst/%s/ratings" % (NAS, symbol))
    target = (price.get("data") or {}).get("consensusOverview") or {}
    rating = ratings.get("data") or {}
    return {"symbol": symbol,
            "target": {"average": target.get("priceTarget"),
                       "high": target.get("highPriceTarget"),
                       "low": target.get("lowPriceTarget")},
            "ratings": {"buy": target.get("buy"), "hold": target.get("hold"),
                        "sell": target.get("sell"),
                        "consensus": rating.get("meanRatingType"),
                        "summary": rating.get("ratingsSummary")}}


def news(query, days):
    url = NEWS.format(q=urllib.parse.quote("%s when:%dd" % (query, days),
                                          safe=""))
    body = fetch(url, accept="application/rss+xml")
    items = []
    for block in re.findall(r"<item>(.*?)</item>", body, re.S):
        title = re.search(r"<title>(.*?)</title>", block, re.S)
        date = re.search(r"<pubDate>(.*?)</pubDate>", block, re.S)
        source = re.search(r"<source[^>]*>(.*?)</source>", block, re.S)
        items.append({
            "title": html.unescape(re.sub(r"<[^>]+>", "",
                                          title.group(1))).strip() if title else "",
            "published": date.group(1).strip() if date else "",
            "source": html.unescape(source.group(1)).strip() if source else "",
        })
    return {"query": query, "days": days, "items": items}


def main():
    ap = argparse.ArgumentParser(
        description="取指数/股票报价、历史、估值口径与新闻时间线")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_quote = sub.add_parser("quote", help="CNBC 实时报价，可多标的")
    p_quote.add_argument("symbols", nargs="+",
                         help="CNBC 代码：指数 .IXIC/.NDX/.SPX/.DJI，股票直接写 ticker")

    p_hist = sub.add_parser("history", help="Nasdaq 日线")
    p_hist.add_argument("symbol")
    p_hist.add_argument("--days", type=int, default=30, help="往回取多少自然日，默认 30")
    p_hist.add_argument("--assetclass", choices=["index", "stocks", "etf"])

    p_sum = sub.add_parser("summary", help="市值/前收/52周/股息")
    p_sum.add_argument("symbol")
    p_sum.add_argument("--assetclass", choices=["index", "stocks", "etf"])

    p_an = sub.add_parser("analyst", help="目标价与评级分布")
    p_an.add_argument("symbol")

    p_news = sub.add_parser("news", help="Google News RSS 标题与时间")
    p_news.add_argument("query")
    p_news.add_argument("--days", type=int, default=7, help="搜索最近多少天，默认 7")

    args = ap.parse_args()

    try:
        if args.cmd == "quote":
            bad = [s for s in args.symbols if not re.fullmatch(r"[.\w-]+", s)]
            if bad:
                print("代码里有不能用的字符：%s" % ", ".join(bad), file=sys.stderr)
                return 2
            result = {"quote": quote(args.symbols)}
        elif args.cmd == "history":
            result = history(args.symbol, args.days, args.assetclass)
        elif args.cmd == "summary":
            result = summary(args.symbol, args.assetclass)
        elif args.cmd == "analyst":
            result = analyst(args.symbol)
        else:
            result = news(args.query, args.days)
    except RequestError as exc:
        print("请求失败：%s" % exc, file=sys.stderr)
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2))

    payload = result.get("quote") or result.get("rows") or result.get("items")
    if payload is None:
        payload = [result.get("summary") or result.get("target") or {}]
    if not payload or all(not v for v in (payload if isinstance(payload, list)
                                          else [payload])):
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
