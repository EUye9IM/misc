#!/usr/bin/env python3
"""金十快讯取数：按时间窗口回溯抓取，游标只在确认交付后推进。输出 JSON。

用法:
    feed.py fetch --since "2026-12-10 09:00"
    feed.py fetch --state state.json --keyword 央行,利率,CPI --drop 涨停,龙虎榜
    feed.py fetch --state state.json --since "2026-12-10 09:00" --important-only
    feed.py ack --state state.json          # 交付成功后调用，推进游标
    feed.py status --state state.json

状态文件保存已交付到的时间点、最近 200 个已交付 id（用来挡住同一秒的多条），以及
上一次取数得到的批次。`fetch` 不推进游标，`ack` 才推进：交付失败时下次会重取同一
个窗口，宁可重复几条，不会少几条。

退出码: 0 有新增条目 / 1 请求失败 / 2 参数错误 / 3 窗口内没有新增
"""
import argparse
import datetime
import html
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

# 金十网页端公开的客户端标识，不是账号凭证；换站点前端版本时可能变
APP_ID = "bVBF4FyRTn5NJF5n"
API = "https://flash-api.jin10.com/get_flash_list"
HEADERS = {
    "x-app-id": APP_ID,
    "x-version": "1.0.0",
    "Referer": "https://www.jin10.com/",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0 "
                  "Safari/537.36",
    "Accept": "*/*",
}
TIMEOUT = 25
RECENT_MAX = 200
TAG_RE = re.compile(r"<(script|style).*?</\1>", re.S)


class RequestError(Exception):
    pass


def fetch_page(max_time=None):
    params = {"channel": "-8200", "vip": "1"}
    if max_time:
        params["max_time"] = max_time
    url = API + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            payload = json.load(resp)
    except (OSError, urllib.error.URLError) as exc:
        raise RequestError("%s → %s" % (url, exc))
    except ValueError as exc:
        raise RequestError("%s → 返回的不是 JSON: %s" % (url, exc))
    if payload.get("status") != 200:
        raise RequestError("%s → status=%s message=%s" % (
            url, payload.get("status"), payload.get("message")))
    return payload.get("data") or []


def clean(raw):
    """正文常见 <br/> <b> <span class=...>，一律剥掉并折叠空白。"""
    text = TAG_RE.sub("", raw or "")
    text = re.sub(r"<br\s*/?>", "\n", text)
    text = html.unescape(re.sub(r"<[^>]+>", "", text))
    return re.sub(r"[ \t\u3000]+", " ", text).strip()


def split_headline(content):
    """标题常常藏在正文开头的【…】里，data.title 是空的。"""
    match = re.match(r"\s*【([^】]{1,60})】\s*(.*)", content, re.S)
    if not match:
        return "", content
    return match.group(1).strip(), match.group(2).strip()


def as_item(raw):
    content = clean((raw.get("data") or {}).get("content", ""))
    title, body = split_headline(content)
    source = raw.get("data") or {}
    return {
        "id": str(raw.get("id", "")),
        "time": raw.get("time", ""),
        "important": raw.get("important") == 1,
        "title": title,
        "body": body or content,
        "channels": raw.get("channel") or [],
        "source": source.get("source") or "",
        "link": source.get("source_link") or "",
    }


def collect(since, pages):
    """用 max_time 往回翻到 since。相邻页在边界处会重复一条，按 id 去重。"""
    found, seen, cursor, used = [], set(), None, 0
    oldest = ""
    while used < pages:
        batch = fetch_page(cursor)
        if not batch:
            break
        used += 1
        for raw in batch:
            item = as_item(raw)
            if item["id"] in seen:
                continue
            seen.add(item["id"])
            found.append(item)
        oldest = batch[-1]["time"]
        if oldest <= since:
            break
        cursor = oldest
    found.sort(key=lambda item: item["time"])
    truncated = bool(found) and found[0]["time"] > since and used >= pages
    return found, used, truncated


def load_state(path):
    if not path or not os.path.exists(path):
        return {"delivered_up_to": "", "recent_ids": [], "batch": {"ids": [],
                                                                 "through": ""}}
    with open(path, encoding="utf-8") as handle:
        state = json.load(handle)
    state.setdefault("recent_ids", [])
    state.setdefault("batch", {"ids": [], "through": ""})
    return state


def save_state(path, state):
    if not path:
        return
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(state, handle, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def matches(item, keywords, drops):
    haystack = (item["title"] + " " + item["body"]).lower()
    if drops and any(word.lower() in haystack for word in drops):
        return False
    if keywords and not any(word.lower() in haystack for word in keywords):
        return False
    return True


def cmd_fetch(args):
    state = load_state(args.state)
    since = args.since or state.get("delivered_up_to") or ""
    if not since:
        print("--since 和状态文件都没有给出下界：至少给一个", file=sys.stderr)
        return 2
    items, pages_used, truncated = collect(since, args.pages)
    recent = set(state.get("recent_ids") or [])
    fresh = [item for item in items
             if item["id"] not in recent and item["time"] >= since]
    if args.important_only:
        fresh = [item for item in fresh if item["important"]]
    fresh = [item for item in fresh if matches(item, args.keyword, args.drop)]
    if args.limit:
        fresh = fresh[:args.limit]

    batch = {"ids": [item["id"] for item in fresh],
             "through": fresh[-1]["time"] if fresh else ""}
    if args.state and fresh:
        state["batch"] = batch
        save_state(args.state, state)

    result = {
        "window": {"since": since, "requested_pages": args.pages,
                   "pages_used": pages_used, "truncated": truncated},
        "counts": {"fetched": len(items), "new": len(fresh)},
        "filters": {"keyword": args.keyword, "drop": args.drop,
                    "important_only": args.important_only},
        "items": fresh,
        "ack_hint": ("python3 feed.py ack --state %s" % args.state
                     if args.state and fresh else ""),
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if fresh else 3


def cmd_ack(args):
    state = load_state(args.state)
    if not os.path.exists(args.state):
        print("状态文件不存在：%s" % args.state, file=sys.stderr)
        return 2
    batch = state.get("batch") or {}
    through = batch.get("through") or ""
    if not through:
        print("状态里没有待确认的批次，先跑 fetch --state", file=sys.stderr)
        return 2
    if through > (state.get("delivered_up_to") or ""):
        state["delivered_up_to"] = through
    recent = list(state.get("recent_ids") or []) + list(batch.get("ids") or [])
    state["recent_ids"] = recent[-RECENT_MAX:]
    state["batch"] = {"ids": [], "through": ""}
    save_state(args.state, state)
    print(json.dumps({"delivered_up_to": state["delivered_up_to"],
                      "recent_ids": len(state["recent_ids"])},
                     ensure_ascii=False))
    return 0


def cmd_status(args):
    state = load_state(args.state)
    print(json.dumps({
        "state": args.state,
        "exists": os.path.exists(args.state),
        "delivered_up_to": state.get("delivered_up_to") or "",
        "recent_ids": len(state.get("recent_ids") or []),
        "unacked_batch": state.get("batch") or {},
        "now": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }, ensure_ascii=False, indent=2))
    return 0


def words(value):
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def main():
    parser = argparse.ArgumentParser(description="金十快讯取数")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_fetch = sub.add_parser("fetch", help="按窗口回溯抓取新条目")
    p_fetch.add_argument("--since", help="窗口下界 YYYY-MM-DD HH:MM:SS；默认取状态里的游标")
    p_fetch.add_argument("--state", help="状态文件路径，给了才能做 id 去重与 ack")
    p_fetch.add_argument("--pages", type=int, default=20, help="最多回溯多少页，默认 20")
    p_fetch.add_argument("--keyword", type=words, default=[], help="召回关键词，逗号分隔")
    p_fetch.add_argument("--drop", type=words, default=[], help="噪音关键词，逗号分隔")
    p_fetch.add_argument("--important-only", action="store_true", help="只要 important=1")
    p_fetch.add_argument("--limit", type=int, default=0, help="最多返回多少条，0 为不限")

    p_ack = sub.add_parser("ack", help="交付成功后推进游标")
    p_ack.add_argument("--state", required=True)

    p_status = sub.add_parser("status", help="查看状态")
    p_status.add_argument("--state", required=True)

    args = parser.parse_args()
    if args.cmd == "fetch":
        if args.pages < 1 or args.limit < 0:
            print("--pages 至少为 1，--limit 不能为负", file=sys.stderr)
            return 2
        try:
            return cmd_fetch(args)
        except RequestError as exc:
            print("请求失败：%s" % exc, file=sys.stderr)
            return 1
    if args.cmd == "ack":
        return cmd_ack(args)
    return cmd_status(args)


if __name__ == "__main__":
    sys.exit(main())
