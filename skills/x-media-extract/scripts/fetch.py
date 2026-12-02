#!/usr/bin/env python3
"""按直链下载一个媒体文件，可选把视频转成 GIF。

超过 200MB 时按 64MB 一段并发下载，段内可断点续传：中途被杀后用同一条命令
重跑即可，已下载的部分不会重来。进度写 stderr，结果 JSON 写 stdout。
"""

import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

REFERER = "https://x.com/"
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36")
BUF = 256 * 1024
SEGMENT_MIN = 64 * 1024 * 1024
SEGMENT_MAX = 12
SEGMENT_THRESHOLD = 200 * 1024 * 1024


def log(msg):
    print(msg, file=sys.stderr, flush=True)


def fail(msg, code=1):
    log(msg)
    raise SystemExit(code)


def request(url, rng=None):
    req = urllib.request.Request(url, headers={"User-Agent": UA,
                                               "Accept": "*/*",
                                               "Referer": REFERER})
    if rng:
        req.add_header("Range", "bytes=%s" % rng)
    return req


def probe_size(url):
    try:
        with urllib.request.urlopen(request(url, "0-0"), timeout=45) as resp:
            cr = resp.headers.get("Content-Range")
            if cr and "/" in cr:
                return int(cr.rsplit("/", 1)[1])
            length = resp.headers.get("Content-Length")
            return int(length) if length else 0
    except (OSError, urllib.error.URLError, ValueError):
        return 0


def stream_range(url, path, start=0, end=None, timeout=60, retries=8):
    """把 [start,end] 区间追加写入 path，返回该段的已写字节数。"""
    have = os.path.getsize(path) if os.path.exists(path) else 0
    want = None if end is None else end - start + 1
    tries = 0
    while want is None or have < want:
        pos = start + have
        rng = "%d-%s" % (pos, "" if end is None else end)
        try:
            with urllib.request.urlopen(request(url, rng),
                                        timeout=timeout) as resp:
                if resp.status == 206:
                    cr = resp.headers.get("Content-Range") or ""
                    got = cr.split(" ", 1)[-1].split("-")[0]
                    if got.isdigit() and int(got) != pos:
                        raise OSError("区间起点 %s 与请求 %d 不符" % (got, pos))
                elif pos > 0:
                    raise OSError("服务端忽略了 Range 请求，无法续传")
                with open(path, "ab") as fh:
                    last = time.time()
                    while True:
                        chunk = resp.read(BUF)
                        if not chunk:
                            break
                        fh.write(chunk)
                        have += len(chunk)
                        if time.time() - last > 10:
                            last = time.time()
                            log("  .. %s 已下 %.2f MB"
                                % (os.path.basename(path), have / 1048576.0))
                        if want is not None and have >= want:
                            break
        except (OSError, urllib.error.URLError) as exc:
            tries += 1
            if tries > retries:
                fail("下载失败：%s；已下部分保留，重跑同一条命令可续传" % exc)
            log("  .. 重试 %d/%d：%s" % (tries, retries, exc))
            time.sleep(tries)
            continue
        if want is None:
            return have
        have = os.path.getsize(path)
    return have


def download_segmented(url, path, total, segments):
    chunk = total // segments
    jobs = []
    for i in range(segments):
        start = i * chunk
        end = total - 1 if i == segments - 1 else start + chunk - 1
        jobs.append((start, end, "%s.part%02d" % (path, i)))

    errors = []

    def work(start, end, part):
        try:
            stream_range(url, part, start=start, end=end)
        except OSError as exc:
            errors.append(str(exc))

    threads = [threading.Thread(target=work, args=job, daemon=True)
               for job in jobs]
    started = time.time()
    for t in threads:
        t.start()
    while any(t.is_alive() for t in threads):
        got = sum(os.path.getsize(p) for _, _, p in jobs if os.path.exists(p))
        elapsed = max(time.time() - started, 0.1)
        speed = got / 1048576.0 / elapsed
        log("  .. %d/%d (%.1f%%) %.2f MB/s，剩余约 %.0f 秒"
            % (got, total, got * 100.0 / total, speed,
               (total - got) / 1048576.0 / speed if speed else 0))
        time.sleep(20)
    for t in threads:
        t.join()
    if errors:
        fail("分段下载失败：%s；重跑同一条命令可续传" % errors[0])

    got = sum(os.path.getsize(p) for _, _, p in jobs)
    if got != total:
        fail("分段下载不完整 %d/%d；重跑同一条命令可续传" % (got, total))
    with open(path, "wb") as out:
        for _, _, part in jobs:
            with open(part, "rb") as fh:
                shutil.copyfileobj(fh, out, 1 << 20)
    for _, _, part in jobs:
        os.remove(part)
    return total


def download(url, path, expected):
    total = expected or probe_size(url)
    if total and os.path.exists(path) and os.path.getsize(path) == total:
        log("  已存在完整文件，跳过下载：%s" % path)
        return total
    segments = 1
    if total > SEGMENT_THRESHOLD:
        segments = min(SEGMENT_MAX, max(1, math.ceil(total / SEGMENT_MIN)))
    log("  %s：%s 字节，%d 段%s" % (os.path.basename(path),
                                 total or "未知", segments,
                                 "" if expected else "（体积未提供，现探）"))
    if segments > 1:
        return download_segmented(url, path, total, segments)
    got = stream_range(url, path)
    if total and got != total:
        fail("下载不完整 %d/%d；重跑同一条命令可续传" % (got, total))
    return got


def ffprobe(args):
    proc = subprocess.run(["ffprobe", "-v", "error"] + args,
                          capture_output=True, text=True)
    return proc.stdout.strip() if proc.returncode == 0 else ""


def probe_video(path):
    """返回 (duration, fps, width, height)，拿不到的项为 0。"""
    out = ffprobe(["-select_streams", "v:0", "-show_entries",
                   "stream=avg_frame_rate,width,height:format=duration",
                   "-of", "json", path])
    try:
        info = json.loads(out)
        stream = (info.get("streams") or [{}])[0]
        num, _, den = (stream.get("avg_frame_rate") or "0/1").partition("/")
        fps = float(num) / float(den) if float(den or 0) else 0.0
        return (float((info.get("format") or {}).get("duration") or 0),
                round(fps, 2), int(stream.get("width") or 0),
                int(stream.get("height") or 0))
    except (ValueError, KeyError, IndexError, TypeError, ZeroDivisionError):
        return 0.0, 0.0, 0, 0


def to_gif(src, dst, max_bytes):
    """保源分辨率与帧率转 GIF，只压调色板；超限时降色数并告警。"""
    _, fps, _, _ = probe_video(src)
    rate = "fps=%.6f," % fps if fps else ""
    size = 0
    colors = 0
    for colors in (192, 128, 96, 64):
        vf = ("%ssplit[a][b];"
              "[a]palettegen=max_colors=%d:stats_mode=diff[p];"
              "[b][p]paletteuse=dither=bayer:bayer_scale=4" % (rate, colors))
        proc = subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", src,
                               "-vf", vf, "-loop", "0", dst],
                              capture_output=True, text=True)
        if proc.returncode != 0:
            fail("ffmpeg 转码失败：%s" % proc.stderr.strip()[:200])
        size = os.path.getsize(dst)
        if size <= max_bytes:
            break
    if size > max_bytes:
        log("警告：GIF 有 %.1f MB，超过上限，已用最低色数（%d 色）"
            % (size / 1048576.0, colors))


def main():
    ap = argparse.ArgumentParser(
        description="按直链下载 X 媒体，可选转 GIF；大文件自动分段并支持续传")
    ap.add_argument("--url", required=True, help="媒体直链，来自 info.py 输出")
    ap.add_argument("--out", required=True, help="保存路径，自动创建上级目录")
    ap.add_argument("--bytes", type=int, default=0,
                    help="预期字节数，来自 info.py 输出；给出可省一次探测")
    ap.add_argument("--gif", action="store_true",
                    help="转成 GIF，成功后删除原始 mp4")
    ap.add_argument("--max-gif-mb", type=float, default=5.0,
                    help="GIF 体积上限，超出时降低色数，默认 5")
    args = ap.parse_args()

    if args.gif and not shutil.which("ffmpeg"):
        fail("--gif 需要 ffmpeg，当前环境没有", 2)

    parent = os.path.dirname(os.path.abspath(args.out))
    os.makedirs(parent, exist_ok=True)

    try:
        got = download(args.url, args.out, args.bytes)
    except KeyboardInterrupt:
        log("已中断，已下载部分保留：%s（重跑同一条命令续传）"
            % os.path.abspath(args.out))
        return 130
    result = {"file": os.path.abspath(args.out), "bytes": got,
              "duration": None, "fps": None, "width": None, "height": None}

    if args.gif:
        duration, fps, width, height = probe_video(args.out)
        gif = os.path.splitext(os.path.abspath(args.out))[0] + ".gif"
        to_gif(args.out, gif, args.max_gif_mb * 1024 * 1024)
        result.update(file=gif, bytes=os.path.getsize(gif),
                      duration=round(duration, 2) or None, fps=fps or None,
                      width=width or None, height=height or None,
                      mp4_removed=True)
        os.remove(args.out)
    else:
        duration, fps, width, height = probe_video(args.out)
        result.update(duration=round(duration, 2) or None, fps=fps or None,
                      width=width or None, height=height or None)

    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
