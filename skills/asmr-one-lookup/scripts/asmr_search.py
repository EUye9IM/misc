#!/usr/bin/env python3
"""查询 asmr.one（DLsite 音声镜像）的作品、音轨与社团信息，只输出元数据。

json 写 stdout，错误和提示写 stderr。境外站点，需要代理时先导出 HTTPS_PROXY。
"""

import argparse
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.asmr.one/api"
DL = "https://www.dlsite.com/maniax/fsr/=/language/jp"
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")
DL_COOKIE = "adultchecked=1; locale=ja-jp"
TIMEOUT = 45


def fail(msg, code=1):
    print(msg, file=sys.stderr)
    raise SystemExit(code)


def fetch(url, cookie=None):
    req = urllib.request.Request(url, headers={"User-Agent": UA,
                                               "Accept": "*/*"})
    if cookie:
        req.add_header("Cookie", cookie)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            return resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        fail("请求 %s 失败（HTTP %s）" % (url, exc.code))
    except (OSError, urllib.error.URLError) as exc:
        fail("请求 %s 失败：%s；境外站点需先设 HTTPS_PROXY" % (url, exc))


def fetch_json(url):
    text = fetch(url)
    try:
        return json.loads(text)
    except ValueError:
        fail("响应不是 JSON：%s" % text[:200])


def cmd_search(args):
    qs = {"page": args.page, "pageSize": args.size}
    if args.order:
        qs["order"] = args.order
    if args.subtitle:
        qs["subtitle"] = 1
    url = "%s/search/%s?%s" % (API, urllib.parse.quote(args.keyword),
                               urllib.parse.urlencode(qs))
    data = fetch_json(url)
    works = data.get("works") or []
    print(json.dumps({
        "total": (data.get("pagination") or {}).get("totalCount"),
        "page": args.page,
        "works": [{
            "id": w.get("id"),
            "title": w.get("title"),
            "circle": w.get("name"),
            "circle_id": w.get("circle_id"),
            "release": w.get("release"),
            "dl_count": w.get("dl_count"),
            "rate": w.get("rate_average_2dp"),
            "price": w.get("price"),
            "has_subtitle": w.get("has_subtitle"),
            "vas": [v.get("name") for v in (w.get("vas") or [])],
        } for w in works],
    }, ensure_ascii=False, indent=2))


def walk(nodes, prefix="", files=None, counts=None):
    files = files if files is not None else []
    counts = counts if counts is not None else {}
    for node in nodes or []:
        title = node.get("title") or node.get("name") or ""
        path = "%s/%s" % (prefix, title) if prefix else title
        kind = node.get("type")
        counts[kind] = counts.get(kind, 0) + 1
        if kind == "folder":
            walk(node.get("children"), path, files, counts)
            continue
        files.append({"path": path, "type": kind,
                      "size": node.get("size"),
                      "duration": node.get("duration")})
    return files, counts


def cmd_tracks(args):
    data = fetch_json("%s/tracks/%s" % (API, args.id))
    files, counts = walk(data)
    total = sum(f["size"] or 0 for f in files)
    print(json.dumps({
        "id": args.id,
        "counts": counts,
        "total_bytes": total,
        "files": files,
    }, ensure_ascii=False, indent=2))


def cmd_dlsite(args):
    query = urllib.parse.quote(args.keyword)
    url = "%s/keyword/%s/per_page/%d" % (DL, query, args.size)
    html = fetch(url, DL_COOKIE)
    results = []
    seen = set()
    for block in html.split('<dd class="work_name">')[1:]:
        m = re.search(r'/product_id/([A-Z]{2}\d+)\.html"[^>]*title="([^"]*)"',
                      block)
        if not m:
            continue
        pid, title = m.group(1), m.group(2)
        if pid in seen:
            continue
        seen.add(pid)
        circle = re.search(r'/maker_id/RG\d+\.html"[^>]*>([^<]*)<', block)
        results.append({"id": pid, "title": title,
                        "circle": circle.group(1) if circle else None})
    print(json.dumps({"count": len(results), "works": results},
                     ensure_ascii=False, indent=2))


def main():
    ap = argparse.ArgumentParser(description="查询 asmr.one / DLsite 音声作品元数据")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("search", help="在 asmr.one 搜作品")
    p.add_argument("keyword")
    p.add_argument("--page", type=int, default=1)
    p.add_argument("--size", type=int, default=10)
    p.add_argument("--order", help="排序，如 dl_count")
    p.add_argument("--subtitle", action="store_true", help="只要带字幕的版本")
    p.set_defaults(func=cmd_search)

    p = sub.add_parser("tracks", help="列出作品的文件树")
    p.add_argument("id", help="asmr.one 作品 id，如 1727560")
    p.set_defaults(func=cmd_tracks)

    p = sub.add_parser("dlsite", help="在 DLsite 站内搜，确认 asmr.one 是否收录")
    p.add_argument("keyword")
    p.add_argument("--size", type=int, default=20)
    p.set_defaults(func=cmd_dlsite)

    args = ap.parse_args()
    args.func(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
