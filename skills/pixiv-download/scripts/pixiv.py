#!/usr/bin/env python3
"""按作品号取 pixiv 作品的作者、标题、图片张数，并可下载原图。

元数据走 pixiv 官方 ajax 接口，图片走 pixiv.re。两者都在境外，需要代理时先导出
HTTPS_PROXY；脚本不自己管理代理。图片源的选择理由与后备方案见
references/image-sources.md，本文件不实现后备。
"""

import argparse
import json
import os
import sys
import urllib.error
import urllib.request

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")
API = "https://www.pixiv.net/ajax/illust/{id}"
WORK = "https://www.pixiv.net/artworks/{id}"
IMAGE = "https://pixiv.re/{name}.jpg"
REFERER = "https://www.pixiv.net/"
TIMEOUT = 40
EXT = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp",
       "image/gif": ".gif"}


def fail(msg, code=1):
    print(msg, file=sys.stderr)
    raise SystemExit(code)


def open_url(url, referer=None, timeout=TIMEOUT):
    headers = {"User-Agent": UA, "Accept": "*/*"}
    if referer:
        headers["Referer"] = referer
    req = urllib.request.Request(url, headers=headers)
    return urllib.request.urlopen(req, timeout=timeout)


def fetch_json(url):
    try:
        with open_url(url, REFERER) as resp:
            return json.loads(resp.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        return json.loads(exc.read().decode("utf-8", "replace") or "{}")
    except (OSError, urllib.error.URLError) as exc:
        fail("请求 %s 失败：%s；pixiv 在境外，需先设 HTTPS_PROXY" % (url, exc))
    except ValueError:
        fail("响应不是 JSON：%s" % url)


def fetch_meta(illust_id):
    data = fetch_json(API.format(id=illust_id))
    body = data.get("body")
    if data.get("error") or not body:
        fail("作品 %s 取不到：%s" % (illust_id,
                                   data.get("message") or "作品不存在"),
             code=1)
    return {
        "id": str(body.get("id") or illust_id),
        "author": body.get("userName") or "",
        "account": body.get("userAccount") or "",
        "title": body.get("illustTitle") or body.get("title") or "",
        "pages": int(body.get("pageCount") or 0),
    }


def download_page(illust_id, index, pages, outdir):
    """返回落盘路径；该页不存在或下载失败返回 None。"""
    name = str(illust_id) if pages == 1 else "%s-%d" % (illust_id, index)
    url = IMAGE.format(name=name)
    try:
        resp = open_url(url)
    except urllib.error.HTTPError as exc:
        if exc.code != 404:
            print("  p%d 取不到（HTTP %s）" % (index, exc.code), file=sys.stderr)
        return None
    except (OSError, urllib.error.URLError) as exc:
        print("  p%d 下载失败：%s" % (index, exc), file=sys.stderr)
        return None

    ext = EXT.get((resp.headers.get("Content-Type") or "").split(";")[0], ".jpg")
    path = os.path.join(outdir, "%s_p%d%s" % (illust_id, index - 1, ext))
    tmp = path + ".part"
    try:
        with resp, open(tmp, "wb") as fh:
            while True:
                chunk = resp.read(256 * 1024)
                if not chunk:
                    break
                fh.write(chunk)
        os.replace(tmp, path)
    except (OSError, urllib.error.URLError) as exc:
        print("  p%d 写入失败：%s" % (index, exc), file=sys.stderr)
        if os.path.exists(tmp):
            os.remove(tmp)
        return None
    return path


def main():
    ap = argparse.ArgumentParser(
        description="取 pixiv 作品的作者、标题、张数，并可下载原图")
    ap.add_argument("illust_id", help="作品号，如 150738190")
    ap.add_argument("--download", metavar="DIR",
                    help="下载原图到该目录，文件名为 <id>_p<n><ext>")
    args = ap.parse_args()

    meta = fetch_meta(args.illust_id)
    result = {"id": meta["id"], "author": meta["author"],
              "account": meta["account"], "title": meta["title"],
              "pages": meta["pages"], "files": [], "missing": []}

    if not args.download:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    os.makedirs(args.download, exist_ok=True)
    for index in range(1, meta["pages"] + 1):
        path = download_page(meta["id"], index, meta["pages"], args.download)
        if path:
            result["files"].append(os.path.abspath(path))
        else:
            result["missing"].append(index)

    print(json.dumps(result, ensure_ascii=False, indent=2))
    if not result["files"]:
        print("图片全部取不到，见 references/image-sources.md", file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
