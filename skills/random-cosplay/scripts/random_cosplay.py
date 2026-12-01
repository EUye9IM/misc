#!/usr/bin/env python3
"""从 cosplay.cyou 随机取一张 cosplay 专辑封面与信息。

只依赖 Python 3 标准库。
"""

import argparse
import gzip
import json
import os
import random
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = "https://cosplay.cyou"
INDEX_URL = BASE_URL + "/data/albums-index.json"
INDEX_NAME = "albums-index.json"
# Cloudflare 会拒绝缺 Accept 头的请求，这套头按浏览器习惯取最小集
HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
    "Accept": "*/*",
}


def log(msg):
    print(msg, file=sys.stderr)


def fail(msg, code=1):
    log(msg)
    raise SystemExit(code)


def open_url(url, timeout):
    req = urllib.request.Request(url, headers=HEADERS)
    return urllib.request.urlopen(req, timeout=timeout)


def read_url(url, timeout):
    with open_url(url, timeout) as resp:
        if resp.status != 200:
            raise OSError(f"HTTP {resp.status}")
        data = resp.read()
        if resp.headers.get("Content-Encoding") == "gzip":
            data = gzip.decompress(data)
        return data


def download(url, dest, timeout):
    data = read_url(url, timeout)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(dest) or ".", suffix=".part")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.chmod(tmp, 0o644)
        os.replace(tmp, dest)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    return len(data)


def cache_age(path):
    try:
        return time.time() - os.stat(path).st_mtime
    except FileNotFoundError:
        return None


def load_index(cache_dir, ttl, refresh, timeout):
    path = os.path.join(cache_dir, INDEX_NAME)
    age = cache_age(path)
    if not refresh and age is not None and age < ttl:
        log(f"缓存命中（{int(age)}s / {ttl}s）")
    else:
        log("缓存未命中，下载索引")
        try:
            download(INDEX_URL, path, timeout)
        except (OSError, urllib.error.URLError, TimeoutError) as exc:
            fail(f"索引下载失败：{exc}")
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError) as exc:
        fail(f"索引不可用：{exc}")


def pick_album(albums):
    valid = [
        a for a in albums
        if isinstance(a, dict)
        and a.get("slug")
        and a.get("title")
        and a.get("cover")
    ] if isinstance(albums, list) else []
    if not valid:
        fail("索引里没有可用专辑")
    return random.choice(valid)


def album_url(slug):
    return f"{BASE_URL}/album/?s={urllib.parse.quote(slug, safe='/-')}"


def fetch_cover(cover_url, dest, timeout):
    try:
        download(cover_url, dest, timeout)
    except (OSError, urllib.error.URLError, TimeoutError) as exc:
        fail(f"封面下载失败：{exc}；必要时设置 HTTPS_PROXY 后重试")


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="从 cosplay.cyou 随机取一张 cosplay 专辑封面与信息，结果以 JSON 写到 stdout。",
        epilog="退出码：0 成功，1 网络或数据失败，2 参数错误。",
    )
    parser.add_argument("--cache-dir", required=True,
                        help="索引缓存目录，需可写，无默认值")
    parser.add_argument("--image-out", required=True,
                        help="封面图保存路径，需可写，无默认值")
    parser.add_argument("--ttl", type=int, default=172800,
                        help="索引缓存有效期，单位秒，默认 172800（48 小时）")
    parser.add_argument("--timeout", type=float, default=20.0,
                        help="单次请求超时，单位秒，默认 20")
    parser.add_argument("--refresh", action="store_true",
                        help="忽略缓存有效期，强制重新下载索引")
    parser.add_argument("--seed", type=int, default=None,
                        help="随机种子，仅用于复现，默认不固定")
    args = parser.parse_args(argv)

    os.makedirs(args.cache_dir, exist_ok=True)
    out_dir = os.path.dirname(args.image_out)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    if args.seed is not None:
        random.seed(args.seed)

    albums = load_index(args.cache_dir, args.ttl, args.refresh, args.timeout)
    album = pick_album(albums)
    fetch_cover(album["cover"], args.image_out, args.timeout)

    print(json.dumps({
        "title": album["title"],
        "total": album.get("total"),
        "url": album_url(album["slug"]),
        "cover_url": album["cover"],
        "image": os.path.abspath(args.image_out),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
