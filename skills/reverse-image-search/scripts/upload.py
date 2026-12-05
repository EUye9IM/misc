#!/usr/bin/env python3
"""把本地图片传到公网图床，输出可直接喂给只吃 URL 的搜图引擎的地址。

用法:
    python3 upload.py <图片>

输出: stdout 一行公网地址，例如 https://files.catbox.moe/xxxx.jpg
副作用: 图片会被第三方图床永久保存，敏感图片先确认再传。
退出码: 0 成功 / 1 请求失败 / 2 参数错误
"""
import mimetypes
import os
import sys
import urllib.error
import urllib.request
import uuid

ENDPOINT = "https://catbox.moe/user/api.php"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
TIMEOUT = 60


def multipart(fields, file_field, path):
    boundary = uuid.uuid4().hex
    chunks = []
    for name, value in fields.items():
        chunks.append(
            ('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n'
             % (boundary, name, value)).encode("utf-8"))
    mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
    with open(path, "rb") as fh:
        blob = fh.read()
    chunks.append(
        ('--%s\r\nContent-Disposition: form-data; name="%s"; filename="%s"\r\n'
         'Content-Type: %s\r\n\r\n'
         % (boundary, file_field, os.path.basename(path), mime)).encode("utf-8"))
    chunks.append(blob)
    chunks.append(("\r\n--%s--\r\n" % boundary).encode("utf-8"))
    return b"".join(chunks), "multipart/form-data; boundary=%s" % boundary


def main():
    if len(sys.argv) != 2 or sys.argv[1] in ("-h", "--help"):
        print(__doc__)
        return 2 if len(sys.argv) != 2 else 0
    path = sys.argv[1]
    if not os.path.isfile(path):
        print("文件不存在：%s" % path, file=sys.stderr)
        return 2

    body, ctype = multipart({"reqtype": "fileupload"}, "fileToUpload", path)
    req = urllib.request.Request(ENDPOINT, data=body, method="POST",
                                 headers={"User-Agent": UA,
                                          "Content-Type": ctype})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            url = resp.read().decode("utf-8", "replace").strip()
    except (OSError, urllib.error.URLError) as exc:
        print("上传失败：%s" % exc, file=sys.stderr)
        return 1

    if not url.startswith("http"):
        print("上传失败，返回体不是地址：%s" % url[:200], file=sys.stderr)
        return 1
    print(url)
    return 0


if __name__ == "__main__":
    sys.exit(main())
