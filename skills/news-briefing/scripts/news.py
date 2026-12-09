#!/usr/bin/env python3
"""新闻取数：Google News RSS 检索、中新网滚动列表、正文抽取。输出 JSON。

用法:
    news.py rss "APEC 深圳" --hours 24 --limit 20
    news.py rss "Nvidia" --lang en --hours 6
    news.py scroll --pages 3 --match 人工智能
    news.py article https://www.chinanews.com.cn/gn/2026/12-09/10745751.shtml

时间统一换算成 +08:00 输出，同时保留 RSS 原始的 GMT 字符串。
请求只发一次，失败即退出；重试与合并事件由调用方决定。

退出码: 0 有数据 / 1 请求失败 / 2 参数错误 / 3 返回成功但没有解析出条目
"""
import argparse
import datetime
import email.utils
import html
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
TIMEOUT = 40
LOCAL_TZ = datetime.timezone(datetime.timedelta(hours=8))
RSS = "https://news.google.com/rss/search?q={q}&hl={hl}&gl={gl}&ceid={ceid}"
LANGS = {"zh": ("zh-CN", "CN", "CN:zh-Hans"),
         "en": ("en-US", "US", "US:en")}
SCROLL = "https://www.chinanews.com.cn/scroll-news/news%d.html"
ITEM_RE = re.compile(
    r'<div class="dd_lm">(.*?)</div>\s*<div class="dd_bt"><a href="([^"]+)"[^>]*>'
    r'(.*?)</a>\s*</div>\s*(?:<div class="dd_time">(.*?)</div>)?', re.S)


class RequestError(Exception):
    pass


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA,
                                               "Accept": "*/*"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            return resp.read()
    except (OSError, urllib.error.URLError) as exc:
        raise RequestError("%s → %s" % (url, exc))


def text(raw):
    """中新网部分老页面是 gb18030 编码。"""
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("gb18030", "replace")


def strip_tags(fragment):
    return html.unescape(re.sub(r"<[^>]+>", "", fragment)).strip()


def to_local(dt):
    return dt.astimezone(LOCAL_TZ).isoformat(timespec="seconds")


def rss(query, hours, lang, limit):
    hl, gl, ceid = LANGS[lang]
    q = query if not hours else "%s when:%dh" % (query, hours)
    url = RSS.format(q=urllib.parse.quote(q, safe=""), hl=hl, gl=gl, ceid=ceid)
    body = text(fetch(url))
    items = []
    for block in re.findall(r"<item>(.*?)</item>", body, re.S):
        title = re.search(r"<title>(.*?)</title>", block, re.S)
        date = re.search(r"<pubDate>(.*?)</pubDate>", block, re.S)
        source = re.search(r"<source[^>]*>(.*?)</source>", block, re.S)
        link = re.search(r"<link>(.*?)</link>", block, re.S)
        published = date.group(1).strip() if date else ""
        try:
            dt = email.utils.parsedate_to_datetime(published)
            iso = to_local(dt) if dt.tzinfo else ""
        except (TypeError, ValueError):
            iso = ""
        items.append({
            "title": strip_tags(title.group(1)) if title else "",
            "source": strip_tags(source.group(1)) if source else "",
            "published": iso,
            "published_utc": published,
            "link": link.group(1).strip() if link else "",
        })
    items.sort(key=lambda item: item["published"], reverse=True)
    if limit:
        items = items[:limit]
    return {"query": q, "lang": lang, "fetched_at": datetime.datetime.now(
        LOCAL_TZ).isoformat(timespec="seconds"), "items": items}


def scroll_time(raw, today):
    """`12-9 20:56` 没有年份：跨年时 12 月的条目落在去年。"""
    match = re.match(r"(\d{1,2})-(\d{1,2})\s+(\d{2}):(\d{2})", raw or "")
    if not match:
        return ""
    month, day, hour, minute = (int(x) for x in match.groups())
    year = today.year
    try:
        dt = datetime.datetime(year, month, day, hour, minute, tzinfo=LOCAL_TZ)
    except ValueError:
        return ""
    if dt.date() > today + datetime.timedelta(days=1):
        try:
            dt = dt.replace(year=year - 1)
        except ValueError:
            return ""
    return dt.isoformat(timespec="seconds")


def scroll(pages, match, limit):
    today = datetime.datetime.now(LOCAL_TZ).date()
    items, errors = [], []
    for page in range(1, pages + 1):
        try:
            body = text(fetch(SCROLL % page))
        except RequestError as exc:
            errors.append(str(exc))
            break                            # 首页就失败没必要继续翻
        for channel, href, title, when in ITEM_RE.findall(body):
            name = strip_tags(title)
            if match and match not in name:
                continue
            label = strip_tags(channel).strip("[]【】")
            items.append({"title": name, "channel": label,
                          "published": scroll_time(when, today),
                          "url": urllib.parse.urljoin(
                              "https://www.chinanews.com.cn/", href)})
    if errors and not items:
        raise RequestError(errors[0])
    items.sort(key=lambda item: item["published"], reverse=True)
    if limit:
        items = items[:limit]
    return {"pages": pages, "match": match,
            "fetched_at": datetime.datetime.now(LOCAL_TZ).isoformat(
                timespec="seconds"),
            "items": items}


def article(url):
    body = text(fetch(url))
    title = re.search(r"<title>(.*?)</title>", body, re.S)
    block = re.search(r'<div class="left_zw"[^>]*>(.*?)</div>\s*'
                      r'(?:<div class="left_hz|<!--)', body, re.S)
    result = {"url": url, "title": strip_tags(title.group(1)) if title else ""}
    if not block:
        result["note"] = ("页面里没有 left_zw 正文容器：视频页、图集页或站点改版，"
                          "换别的来源或换一条同题稿件")
        result["chars"] = 0
        return result
    content = re.sub(r"<(script|style).*?</\1>", "", block.group(1), flags=re.S)
    content = re.sub(r"<br\s*/?>|</p>", "\n", content)
    content = re.sub(r"<!--.*?-->", "", content, flags=re.S)
    content = html.unescape(re.sub(r"<[^>]+>", "", content))
    content = content.replace("\r\n", "\n").replace("\r", "\n")
    content = re.sub(r"【编辑[:：][^】]*】\s*$", "", content.strip())
    content = re.sub(r"-{2,}>$", "", content.strip())
    content = re.sub(r"\n{3,}", "\n\n", content).strip()
    result["chars"] = len(content)
    result["body"] = content
    return result


def main():
    ap = argparse.ArgumentParser(description="新闻取数：RSS 检索 / 滚动列表 / 正文")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_rss = sub.add_parser("rss", help="Google News RSS 检索，需要代理")
    p_rss.add_argument("query")
    p_rss.add_argument("--hours", type=int, default=24,
                       help="查询窗口 when:Nh，默认 24；给 0 表示不加窗口")
    p_rss.add_argument("--lang", default="zh", choices=sorted(LANGS))
    p_rss.add_argument("--limit", type=int, default=20)

    p_scroll = sub.add_parser("scroll", help="中新网滚动新闻列表")
    p_scroll.add_argument("--pages", type=int, default=1, help="翻多少页，每页约 100 条")
    p_scroll.add_argument("--match", help="只保留标题里含这个子串的条目")
    p_scroll.add_argument("--limit", type=int, default=100)

    p_art = sub.add_parser("article", help="抽取中新网/新华网正文")
    p_art.add_argument("url")

    args = ap.parse_args()

    try:
        if args.cmd == "rss":
            result = rss(args.query, args.hours, args.lang, args.limit)
        elif args.cmd == "scroll":
            if args.pages < 1 or args.limit < 0:
                print("--pages 至少为 1，--limit 不能为负", file=sys.stderr)
                return 2
            result = scroll(args.pages, args.match, args.limit)
        else:
            if not args.url.startswith(("http://", "https://")):
                print("url 要以 http(s):// 开头：%s" % args.url, file=sys.stderr)
                return 2
            result = article(args.url)
    except RequestError as exc:
        print("请求失败：%s" % exc, file=sys.stderr)
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2))

    payload = result.get("items") or result.get("body")
    if not payload:
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
