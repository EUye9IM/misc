#!/usr/bin/env python3
"""用 TinEye / SauceNAO / Yandex / Google Lens 查一张图的来源，输出 JSON。

用法:
    python3 search.py <图片> --engine tineye
    python3 search.py <图片> --engine saucenao
    python3 search.py <图片> --engine google          # 只生成要人工打开的链接
    python3 search.py --url <公网图址> --engine yandex
    python3 search.py <图片> --engine all              # tineye + saucenao（有 --url 时再加 yandex）

Yandex 只接受公网图址：本地文件先跑 upload.py 换地址。
请求只发一次，失败即退出；重试由调用方决定。

退出码:
    0 有结果（google 档表示链接已生成）
    1 请求失败
    2 参数错误（含「yandex 需要 --url」）
    3 请求成功但零命中
"""
import argparse
import html
import json
import mimetypes
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
TIMEOUT = 60
TINEYE = "https://tineye.com/api/v1/result_json/"
SAUCENAO = "https://saucenao.com/search.php"
YANDEX = "https://yandex.ru/images/search"
LENS_UPLOAD = "https://lens.google.com/v3/upload"
LENS_BY_URL = "https://lens.google.com/uploadbyurl"


class RequestError(Exception):
    pass


def encode_multipart(fields, file_field=None, file_path=None):
    boundary = uuid.uuid4().hex
    chunks = []
    for name, value in fields.items():
        chunks.append(('--%s\r\nContent-Disposition: form-data; name="%s"'
                       '\r\n\r\n%s\r\n' % (boundary, name, value)).encode("utf-8"))
    if file_field and file_path:
        mime = mimetypes.guess_type(file_path)[0] or "application/octet-stream"
        with open(file_path, "rb") as fh:
            blob = fh.read()
        chunks.append(('--%s\r\nContent-Disposition: form-data; name="%s";'
                       ' filename="%s"\r\nContent-Type: %s\r\n\r\n'
                       % (boundary, file_field,
                          os.path.basename(file_path), mime)).encode("utf-8"))
        chunks.append(blob)
        chunks.append(b"\r\n")
    chunks.append(("--%s--\r\n" % boundary).encode("utf-8"))
    return b"".join(chunks), "multipart/form-data; boundary=%s" % boundary


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request(url, data=None, headers=None, method=None, follow=True):
    """返回 (状态码, 响应头, 正文)。非 2xx/3xx 视为失败。"""
    hdrs = {"User-Agent": UA}
    hdrs.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=hdrs,
                                 method=method or ("POST" if data else "GET"))
    opener = (urllib.request.build_opener() if follow
              else urllib.request.build_opener(NoRedirect))
    try:
        with opener.open(req, timeout=TIMEOUT) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as exc:
        if 300 <= exc.code < 400:
            return exc.code, dict(exc.headers), exc.read()
        raise RequestError("%s → HTTP %d" % (url, exc.code))
    except (OSError, urllib.error.URLError) as exc:
        raise RequestError("%s → %s" % (url, exc))


def strip_tags(fragment):
    return html.unescape(re.sub(r"<[^>]+>", "", fragment)).strip()


def tineye(image, url):
    fields = {"url": url} if url else {}
    body, ctype = encode_multipart(fields, "image", None if url else image)
    _, _, raw = request(TINEYE, data=body, method="POST",
                        headers={"Content-Type": ctype,
                                 "Accept": "application/json",
                                 "Referer": "https://tineye.com/"})
    text = raw.decode("utf-8", "replace")
    try:
        data = json.loads(text)
    except ValueError:
        return {"engine": "tineye", "status": "no_data",
                "reason": "返回体不是 JSON（多半是验证壳）"}
    matches = []
    for match in data.get("matches") or []:
        for link in (match.get("backlinks") or [])[:5]:
            matches.append({"site": link.get("backlink", ""),
                            "page": link.get("url", ""),
                            "crawl_date": link.get("crawl_date", ""),
                            "name": link.get("image_name", "")})
    return {"engine": "tineye",
            "num_matches": data.get("num_matches", 0),
            "first_crawl_date": data.get("first_crawl_date", ""),
            "matches": matches}


def saucenao(image, url):
    fields = {"db": "999"}
    if url:
        fields["url"] = url
    body, ctype = encode_multipart(fields, "file", None if url else image)
    _, _, raw = request(SAUCENAO, data=body, method="POST",
                        headers={"Content-Type": ctype})
    text = raw.decode("utf-8", "replace")

    marks = list(re.finditer(r'<div class="result( hidden)?">', text))
    results, dropped = [], 0
    for i, mark in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        block = text[mark.end():end]
        hidden = bool(mark.group(1))
        similarity = re.search(r'resultsimilarityinfo">([\d.]+)%', block)
        score = float(similarity.group(1)) if similarity else 0.0
        if hidden:
            dropped += 1      # SauceNAO 用 hidden 标记低相似度结果，是噪声
            continue
        title = re.search(r'class="resulttitle">(.*?)</div>', block, re.S)
        links = [u for u in re.findall(r'<a href="(https?://[^"]+)"', block)
                 if "saucenao.com" not in u]
        results.append({"similarity": score,
                        "title": strip_tags(title.group(1)) if title else "",
                        "links": list(dict.fromkeys(links))[:4]})
    results.sort(key=lambda r: r["similarity"], reverse=True)
    return {"engine": "saucenao", "results": results,
            "dropped_low_similarity": dropped}


def yandex(url, cbir_page=None):
    params = {"rpt": "imageview", "url": url}
    if cbir_page:
        params["cbir_page"] = cbir_page
    endpoint = "%s?%s" % (YANDEX, urllib.parse.urlencode(params))
    _, _, raw = request(endpoint, headers={"Accept": "text/html"})
    text = raw.decode("utf-8", "replace")

    items = text.split('<li class="CbirSites-Item')[1:]
    sites = []
    for item in items:
        alt = re.search(r'alt="([^"]*)"', item)
        href = re.search(r'href="(https?://[^"]+)"[^>]*class="Link Link_view_default',
                         item)
        if not href:
            continue
        domain = re.search(r'CbirSites-ItemDomain[^>]*>(.*?)<', item, re.S)
        sites.append({"title": html.unescape(alt.group(1)) if alt else "",
                      "url": html.unescape(href.group(1)),
                      "domain": strip_tags(domain.group(1)) if domain else ""})

    similar = list(dict.fromkeys(
        urllib.parse.unquote(u) for u in re.findall(r'img_url=([^&"]+)', text)))
    return {"engine": "yandex", "sites": sites,
            "similar": similar[:20], "html_bytes": len(raw)}


def google(image, url):
    if url:
        endpoint = "%s?%s" % (LENS_BY_URL,
                              urllib.parse.urlencode({"url": url}))
        status, headers, body = request(endpoint, follow=False,
                                       headers={"Accept": "text/html"})
    else:
        stamp = int(time.time() * 1000)
        body, ctype = encode_multipart({}, "encoded_image", image)
        status, headers, body = request("%s?stcs=%d" % (LENS_UPLOAD, stamp),
                                       data=body, method="POST", follow=False,
                                       headers={"Content-Type": ctype})
    location = headers.get("Location") or headers.get("location")
    if status not in (301, 302, 303, 307) or not location:
        raise RequestError("没有拿到跳转地址（HTTP %d）" % status)
    return {"engine": "google", "status": "manual_required",
            "url": location,
            "note": "把 url 交给用户，在浏览器里打开；agent 自己打开会撞 enablejs 壳或验证码页",
            "expires": "unknown"}


ENGINES = {"tineye": tineye, "saucenao": saucenao,
           "yandex": yandex, "google": google}


def main():
    ap = argparse.ArgumentParser(
        description="查一张图的来源：TinEye / SauceNAO / Yandex / Google Lens")
    ap.add_argument("image", nargs="?", help="本地图片路径")
    ap.add_argument("--url", help="图片的公网地址；给 yandex 时必需")
    ap.add_argument("--engine", default="all",
                    choices=["all", "tineye", "saucenao", "yandex", "google"])
    ap.add_argument("--limit", type=int, default=10, help="每个引擎最多输出多少条")
    args = ap.parse_args()

    if not args.image and not args.url:
        print("需要 <图片> 或 --url", file=sys.stderr)
        return 2
    if args.image and not os.path.isfile(args.image) and not args.url:
        print("文件不存在：%s" % args.image, file=sys.stderr)
        return 2

    chosen = ["tineye", "saucenao"] if args.engine == "all" else [args.engine]
    if args.engine == "all" and args.url:
        chosen.append("yandex")
    if "yandex" in chosen and not args.url:
        print("yandex 只接受公网图址：先跑 upload.py 拿地址，再用 --url 传入",
              file=sys.stderr)
        return 2

    output, failed = {}, []
    for name in chosen:
        try:
            if name in ("tineye", "saucenao"):
                result = ENGINES[name](args.image, args.url)
            elif name == "yandex":
                result = ENGINES[name](args.url)
            else:
                result = ENGINES[name](args.image, args.url)
        except RequestError as exc:
            failed.append(name)
            print("%s 请求失败：%s" % (name, exc), file=sys.stderr)
            continue
        if "results" in result:
            result["results"] = result["results"][: args.limit]
        if "sites" in result:
            result["sites"] = result["sites"][: args.limit]
        output[name] = result

    print(json.dumps(output, ensure_ascii=False, indent=2))

    if failed and len(failed) == len(chosen):
        return 1
    if failed:
        return 1
    hits = any(r.get("num_matches") or r.get("results") or r.get("sites")
               or r.get("status") == "manual_required" for r in output.values())
    return 0 if hits else 3


if __name__ == "__main__":
    sys.exit(main())
