#!/usr/bin/env python3
"""按关键词搜 dmhy / nyaa / sukebei，输出条目列表。

请求只发一次，失败即退出；重试由调用方决定。
"""

import argparse
import html
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")
TIMEOUT = 30
DMHY = "https://share.dmhy.org"
NYAA = "https://nyaa.si"
SUKEBEI = "https://sukebei.nyaa.si"


class FetchError(Exception):
    pass


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA,
                                               "Accept": "text/html"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            return resp.read().decode("utf-8", "replace")
    except (OSError, urllib.error.URLError) as exc:
        raise FetchError("%s：%s" % (url, exc))


def text(fragment):
    return html.unescape(re.sub(r"<[^>]+>", "", fragment)).strip()


def unescape(value):
    return html.unescape(value).strip()


def first(pattern, source, flags=0):
    m = re.search(pattern, source, flags)
    return m.group(1) if m else ""


def dmhy_category(row):
    """dmhy 的分类是 sort_id 链接里的文字，外面可能还包一层 <font>。"""
    m = re.search(r'sort_id/\d+"[^>]*>(.*?)</a>', row, re.S)
    return text(m.group(1)) if m else ""


def nyaa_category(row):
    """nyaa 的分类是 ?c=<主分类>_<子分类> 链接的 title。"""
    m = re.search(r'href="/\?c=\d+_\d+"[^>]*title="([^"]*)"', row)
    return unescape(m.group(1)) if m else ""

def search_dmhy(keyword, page):
    url = "%s/topics/list?keyword=%s&page=%d" % (DMHY,
                                                 urllib.parse.quote(keyword),
                                                 page)
    body = fetch(url)
    rows = [r for r in re.findall(r"<tr\b[^>]*>(.*?)</tr>", body, re.S)
            if "/topics/view/" in r]
    cells_re = re.compile(r"<td\b[^>]*>(.*?)</td>", re.S)

    items = []
    for row in rows:
        link = re.search(r'<a\b[^>]*href="(/topics/view/[^"]+)"[^>]*>(.*?)</a>',
                         row, re.S)
        if not link:
            continue
        cells = [text(c) for c in cells_re.findall(row)]
        items.append({
            "site": "dmhy",
            "title": text(link.group(2)),
            "size": next((c for c in cells if re.fullmatch(
                r"[0-9.]+\s*[KMGT]?B", c)), ""),
            "date": first(r"(\d{4}/\d{2}/\d{2} \d{2}:\d{2})",
                         row).replace("/", "-"),
            "cat": dmhy_category(row),
            "seeds": "",
            "url": DMHY + link.group(1),
            "magnet": unescape(first(r'href="(magnet:[^"]+)"', row)),
        })

    # dmhy 的搜索结果页不输出总页数（结果数由前端脚本另算），只能看本页是否装满
    return items, len(items) >= 40


def search_nyaa(keyword, page, host):
    url = "%s/?f=0&c=0_0&q=%s&p=%d" % (host,
                                       urllib.parse.quote(keyword), page)
    body = fetch(url)
    cells_re = re.compile(r"<td\b[^>]*>(.*?)</td>", re.S)

    items = []
    for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", body, re.S):
        ident = re.search(r'href="(/view/(\d+))"', row)
        if not ident:
            continue
        anchor = re.search(r'<a\b[^>]*href="/view/\d+"[^>]*>(.*?)</a>', row, re.S)
        title = ""
        m = re.search(r'<a\b[^>]*href="/view/\d+"[^>]*title="([^"]*)"', row)
        if m:
            title = unescape(m.group(1))
        elif anchor:
            title = text(anchor.group(1))
        if not title:
            continue

        cells = [text(c) for c in cells_re.findall(row)]
        size = next((c for c in cells if re.fullmatch(
            r"[0-9.]+\s*(?:[KMGT]i?B|B)", c)), "")
        date = next((c for c in cells if re.fullmatch(
            r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}", c)), "")
        numbers = [c for c in cells if c.isdigit()]
        seeds = numbers[-3] if len(numbers) >= 3 else ""

        items.append({
            "site": host.split("//")[1],
            "title": title,
            "size": size,
            "date": date,
            "cat": nyaa_category(row),
            "seeds": seeds,
            "url": "%s%s" % (host, ident.group(1)),
            "magnet": unescape(first(r'href="(magnet:[^"]+)"', row)),
        })

    has_next = bool(re.search(r'href="[^"]*[?&]p=%d[\x22\']' % (page + 1), body))
    return items, has_next


def fill_magnet(item):
    if "&tr=" in item["magnet"]:
        return item
    try:
        body = fetch(item["url"])
    except FetchError as exc:
        print("skip %s：%s" % (item["title"][:40], exc), file=sys.stderr)
        return item
    magnet = unescape(first(r'href="(magnet:\?[^"]+)"', body))
    if magnet:
        item["magnet"] = magnet
    return item


def sort_items(items, key):
    if key == "seeds":
        items.sort(key=lambda i: int(i["seeds"] or 0), reverse=True)
    elif key == "size":
        scale = {"B": 1, "KB": 1 << 10, "MB": 1 << 20, "GB": 1 << 30,
                 "TB": 1 << 40, "KIB": 1 << 10, "MIB": 1 << 20,
                 "GIB": 1 << 30, "TIB": 1 << 40}
        def weight(item):
            m = re.fullmatch(r"([0-9.]+)\s*([KMGT]i?B|B)", item["size"] or "")
            if not m:
                return 0
            return float(m.group(1)) * scale.get(m.group(2).upper(), 1)
        items.sort(key=weight, reverse=True)
    else:
        items.sort(key=lambda i: i["date"], reverse=True)
    return items


def main():
    ap = argparse.ArgumentParser(
        description="按关键词搜 dmhy / nyaa / sukebei，输出条目列表")
    ap.add_argument("keyword", help="搜索关键词，取作品名或系列名的片段")
    ap.add_argument("--site", default="all",
                    choices=["all", "dmhy", "nyaa", "sukebei"],
                    help="要搜的站，默认 all")
    ap.add_argument("--page", type=int, default=1, help="页码，默认 1")
    ap.add_argument("--magnet", action="store_true",
                    help="对缺 tracker 的条目抓详情页补全磁力")
    ap.add_argument("--sort", default="date", choices=["date", "seeds", "size"],
                    help="排序键，默认 date")
    ap.add_argument("--limit", type=int, default=20, help="最多输出多少条，默认 20")
    args = ap.parse_args()

    if args.page < 1:
        print("--page 从 1 开始", file=sys.stderr)
        return 2

    targets = {"dmhy": [(search_dmhy, DMHY)],
               "nyaa": [(search_nyaa, NYAA)],
               "sukebei": [(search_nyaa, SUKEBEI)]}
    chosen = ["dmhy", "nyaa", "sukebei"] if args.site == "all" else [args.site]

    items, failed, has_next = [], [], {}
    for name in chosen:
        func, host = targets[name][0]
        try:
            if name == "dmhy":
                found, more = func(args.keyword, args.page)
            else:
                found, more = func(args.keyword, args.page, host)
        except FetchError as exc:
            failed.append(name)
            print("%s 请求失败：%s" % (name, exc), file=sys.stderr)
            continue
        items += found
        has_next[name] = more

    if args.magnet:
        items = [fill_magnet(i) for i in items]

    items = sort_items(items, args.sort)[: args.limit]

    for i in items:
        print("[%s] %s" % (i["site"], i["title"]))
        print("    size=%s date=%s seeds=%s cat=%s"
              % (i["size"], i["date"], i["seeds"], i["cat"]))
        print("    %s" % i["url"])
        if i["magnet"]:
            print("    %s" % i["magnet"])
    print("--- %d 条；下一页：%s" % (
        len(items),
        ", ".join("%s=%s" % (k, "有" if v else "无") for k, v in has_next.items())
        or "无"))

    if failed and len(failed) == len(chosen):
        return 1
    if not items:
        return 3
    if failed:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
