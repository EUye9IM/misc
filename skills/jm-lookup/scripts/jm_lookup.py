# /// script
# dependencies = ["jmcomic"]
# ///
"""用 JM 编号查作品元数据，输出 JSON。

用法:
    uv run jm_lookup.py <编号> [<编号> ...]

输出: JSON 数组，每个编号一条；失败的那条带 error 字段，不影响其它编号。
退出码: 0 全部成功 / 1 全部失败 / 2 参数错误 / 3 部分失败
"""
import json
import sys

import jmcomic

jmcomic.disable_jm_log()


def record(client, jm_id):
    album = client.get_album_detail(jm_id)
    return {
        "id": str(album.album_id),
        "name": album.name,
        "author": album.author,
        "authors": album.authors,
        "tags": album.tags,
        "pages": album.page_count,
        "pub_date": getattr(album, "pub_date", None),
        "views": getattr(album, "views", None),
    }


def main():
    ids = [a for a in sys.argv[1:] if not a.startswith("-")]
    if not ids:
        print(__doc__, file=sys.stderr)
        return 2

    client = jmcomic.JmOption.default().new_jm_client()
    results, failed = [], 0
    for jm_id in ids:
        try:
            results.append(record(client, jm_id))
        except Exception as exc:      # 单个编号失败不该中断整批
            failed += 1
            results.append({"id": jm_id,
                            "error": "%s: %s" % (type(exc).__name__,
                                                 str(exc).strip())})

    print(json.dumps(results, ensure_ascii=False, indent=2))
    if failed == len(ids):
        return 1
    return 3 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
