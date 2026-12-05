#!/usr/bin/env python3
"""比较两张图的感知哈希（dHash + aHash），判定是否同一张图（裁剪/缩放/换格式后仍然像）。

用法:
    python3 compare_image_hash.py <原图> <候选1> [候选2 ...]

判读:
    dHash 相似度 >= 90%  -> 基本可以认定同一张图（缩放/重压/轻微裁剪）
    75% ~ 90%            -> 同一个画面但裁剪较多，人工再看一眼
    < 75%                -> 不是同一张图，只是配色/构图相似

依赖: ffmpeg（容器里通常已有），不依赖 PIL。
为什么需要它: Yandex「Сайты」和 Bing 的相似结果经常只是配色相近，
    尺寸又在裁剪/重压后对不上，光看分辨率会误判。哈希比对是便宜的证伪手段。
限制: 纯色或极简构图上的哈希没有意义（实心色块也能到 75%），这类图只能靠内容判断。
"""
import subprocess
import sys


def _raw(path, w, h):
    out = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", path, "-frames:v", "1",
         "-vf", f"scale={w}:{h}:flags=area,format=gray", "-f", "rawvideo", "-"],
        capture_output=True,
    )
    if not out.stdout:
        raise RuntimeError(f"无法解码 {path}: {out.stderr.decode('utf-8', 'ignore')[:200]}")
    return out.stdout


def dhash(path, w=9):
    b = _raw(path, w, 8)
    return [b[r * w + c] > b[r * w + c + 1] for r in range(8) for c in range(w - 1)]


def ahash(path):
    b = _raw(path, 8, 8)
    avg = sum(b) / len(b)
    return [x > avg for x in b]


def sim(a, b):
    d = sum(x != y for x, y in zip(a, b))
    return 100.0 * (1 - d / len(a))


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    ref = sys.argv[1]
    rd, ra = dhash(ref), ahash(ref)
    for cand in sys.argv[2:]:
        try:
            cd, ca = dhash(cand), ahash(cand)
            print(f"{cand}\tdHash {sim(rd, cd):5.1f}%\taHash {sim(ra, ca):5.1f}%")
        except Exception as e:  # 坏图不该中断整批比对
            print(f"{cand}\tERROR {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
