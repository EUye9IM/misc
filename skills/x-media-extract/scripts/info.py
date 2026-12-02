#!/usr/bin/env python3
"""列出 X/Twitter 推文里的媒体，并探测每条的字节数，不下载内容。

字节数用 Range 0-0 探测，拿不到时为 0。
"""

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.fxtwitter.com/status/{id}"
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36")
REFERER = "https://x.com/"


def fail(msg, code=1):
    print(msg, file=sys.stderr)
    raise SystemExit(code)


def request(url, rng=None):
    req = urllib.request.Request(url, headers={"User-Agent": UA,
                                               "Accept": "*/*",
                                               "Referer": REFERER})
    if rng:
        req.add_header("Range", "bytes=%s" % rng)
    return req


def fetch_tweet(tid):
    try:
        with urllib.request.urlopen(request(API.format(id=tid)),
                                    timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            fail("推文 %s 不存在或已删除" % tid)
        fail("取推文 %s 失败（HTTP %s）" % (tid, exc.code))
    except (OSError, urllib.error.URLError) as exc:
        fail("取推文 %s 失败：%s；境外网络需先设 HTTPS_PROXY" % (tid, exc))
    tweet = data.get("tweet") if isinstance(data, dict) else None
    if not tweet:
        fail("取推文 %s 失败：响应里没有 tweet 字段" % tid)
    return tweet


def parse_id(text):
    m = re.search(r"status/(\d+)", text)
    if m:
        return m.group(1)
    if text.isdigit():
        return text
    fail("无法从 %r 解析推文 ID" % text, 2)


def media_url(media):
    """视频/动图取码率最高的变体，图片取原图。"""
    variants = media.get("variants") or []
    if variants:
        return max(variants, key=lambda v: v.get("bitrate") or 0)["url"]
    url = media.get("url") or ""
    if media.get("type") == "photo":
        return re.sub(r"[?&]name=\w+$", "", url)
    return url


def probe_size(url):
    """用 Range 0-0 换 Content-Range 拿总长；拿不到返回 0。"""
    try:
        with urllib.request.urlopen(request(url, "0-0"), timeout=45) as resp:
            cr = resp.headers.get("Content-Range")
            if cr and "/" in cr:
                return int(cr.rsplit("/", 1)[1])
            length = resp.headers.get("Content-Length")
            return int(length) if length else 0
    except (OSError, urllib.error.URLError, ValueError):
        return 0


def main():
    ap = argparse.ArgumentParser(description="列出 X 推文里的媒体与各自字节数")
    ap.add_argument("tweet", help="推文链接或推文 ID")
    args = ap.parse_args()

    tid = parse_id(args.tweet)
    tweet = fetch_tweet(tid)
    media_list = (tweet.get("media") or {}).get("all") or []
    if not media_list:
        fail("推文 %s 里没有媒体" % tid)

    results = []
    for index, media in enumerate(media_list, 1):
        kind = media.get("type") or "photo"
        url = media_url(media)
        ext = os_ext(url) or (".jpg" if kind == "photo" else ".mp4")
        results.append({
            "index": index,
            "type": kind,
            "url": url,
            "ext": ext,
            "bytes": probe_size(url),
            "width": media.get("width"),
            "height": media.get("height"),
        })

    print(json.dumps({
        "id": tid,
        "author": (tweet.get("author") or {}).get("screen_name", ""),
        "text": tweet.get("text", ""),
        "media": results,
    }, ensure_ascii=False, indent=2))
    return 0


def os_ext(url):
    return os.path.splitext(urllib.parse.urlparse(url).path)[1]


if __name__ == "__main__":
    sys.exit(main())
