# /// script
# dependencies = ["baostock", "matplotlib"]
# ///
"""取 A 股 K 线并画图（默认 5 分钟）。

用法:
    uv run kline.py 300450 --start 2026-11-24 --end 2026-12-04
    uv run kline.py sh.600519 --period 60 --days 20 --out moutai.png
    uv run kline.py 000001 --period d --days 120 --data-only

代码: 6 位数字按首位推断交易所（6 开头 sh，0/3 开头 sz），也可直接写 sz.300450。
输出: JSON，含行数、首末一根与图片路径；--data-only 时额外带上每根 K 线。
退出码: 0 有数据 / 1 请求失败 / 2 参数错误 / 3 区间内没有数据

数据源是 baostock：免 token、分钟线与日线同源。分钟线只覆盖最近 5 年，指数只有日线。
"""
import argparse
import contextlib
import datetime
import io
import json
import sys

import baostock as bs

PERIODS = {"5": "5", "15": "15", "30": "30", "60": "60", "d": "d"}
FIELDS_INTRADAY = "date,time,open,high,low,close,volume"
FIELDS_DAILY = "date,open,high,low,close,volume"
ADJUST = {"none": "3", "qfq": "2", "hfq": "1"}
CJK_FONTS = ["Sarasa Gothic SC", "Noto Sans CJK SC", "WenQuanYi Zen Hei",
             "Source Han Sans SC", "AR PL UMing CN"]


class FetchError(Exception):
    pass


def normalize(code):
    code = code.strip().lower()
    if "." in code:
        market, _, num = code.partition(".")
        if market not in ("sh", "sz") or not num.isdigit() or len(num) != 6:
            raise ValueError("代码格式不对：%s（写 sh.600519 或 600519）" % code)
        return "%s.%s" % (market, num)
    if not (code.isdigit() and len(code) == 6):
        raise ValueError("代码格式不对：%s（6 位数字或 sh./sz. 前缀）" % code)
    return ("sh." if code[0] == "6" else "sz.") + code


def session_ok(hhmm):
    """A 股交易时段：09:30-11:30、13:00-15:00。"""
    return "09:30" <= hhmm <= "11:30" or "13:00" <= hhmm <= "15:00"


def parse_bar(row, intraday):
    date = row[0]
    if intraday:
        stamp = row[1]                      # 20261124093500000
        hhmm = "%s:%s" % (stamp[8:10], stamp[10:12])
        rest = row[2:]
    else:
        hhmm = ""
        rest = row[1:]
    open_, high, low, close, volume = rest[:5]
    return {"date": date, "time": hhmm,
            "open": float(open_), "high": float(high), "low": float(low),
            "close": float(close), "volume": float(volume or 0)}


def quiet():
    """baostock 的 login/logout 会往 stdout 打一行，会破坏 JSON 输出。"""
    return contextlib.redirect_stdout(io.StringIO())


def fetch(code, period, start, end, adjust):
    with quiet():
        login = bs.login()
    if login.error_code != "0":
        raise FetchError("baostock 登录失败：%s %s"
                         % (login.error_code, login.error_msg))
    try:
        intraday = period != "d"
        rs = bs.query_history_k_data_plus(
            code, FIELDS_INTRADAY if intraday else FIELDS_DAILY,
            start_date=start, end_date=end,
            frequency=PERIODS[period], adjustflag=ADJUST[adjust])
        if rs.error_code != "0":
            raise FetchError("baostock 返回错误：%s %s"
                             % (rs.error_code, rs.error_msg))
        bars = []
        while rs.next():
            bar = parse_bar(rs.get_row_data(), intraday)
            if intraday and not session_ok(bar["time"]):
                continue                    # 集合竞价与盘后清零
            bars.append(bar)
        return bars
    finally:
        with quiet():
            bs.logout()


def setup_fonts():
    """有中文字体就用中文标题，没有就退回英文，避免图上出现方框。"""
    import matplotlib
    from matplotlib import font_manager
    available = {f.name for f in font_manager.fontManager.ttflist}
    for name in CJK_FONTS:
        if name in available:
            matplotlib.rcParams["font.sans-serif"] = [name] + CJK_FONTS
            matplotlib.rcParams["axes.unicode_minus"] = False
            return True
    return False


def ticks_for(bars, days):
    """多日只在每天的第一根上标日期，单日标几个固定时点，最多 12 个刻度。"""
    xs = list(range(len(bars)))
    if len(days) == 1:
        wanted = ("09:35", "10:30", "11:30", "13:30", "14:30", "15:00")
        ticks = [x for x, bar in zip(xs, bars) if bar["time"] in wanted]
        labels = [bars[x]["time"] for x in ticks]
        if not ticks:
            ticks, labels = [xs[0], xs[-1]], [bars[0]["time"] or "open",
                                              bars[-1]["time"] or "close"]
        return ticks, labels

    ticks, labels, seen = [], [], set()
    for x, bar in zip(xs, bars):
        if bar["date"] not in seen:
            seen.add(bar["date"])
            ticks.append(x)
            labels.append(bar["date"][5:].replace("-", "/"))
    while len(ticks) > 12:
        step = (len(ticks) + 11) // 12
        ticks, labels = ticks[::step], labels[::step]
    return ticks, labels


def plot(bars, code, period, out, cjk):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle

    xs = list(range(len(bars)))
    fig, (ax, ax_vol) = plt.subplots(
        2, 1, figsize=(14, 7), dpi=150, sharex=True,
        gridspec_kw={"height_ratios": [3, 1], "hspace": 0.08})

    for x, bar in zip(xs, bars):
        up = bar["close"] >= bar["open"]
        color = "#d32f2f" if up else "#2e7d32"        # A 股：红涨绿跌
        ax.vlines(x, bar["low"], bar["high"], color=color, linewidth=0.8)
        lo, hi = sorted((bar["open"], bar["close"]))
        ax.add_patch(Rectangle((x - 0.3, lo), 0.6, max(hi - lo, 1e-9),
                               facecolor=color, edgecolor=color))
        ax_vol.bar(x, bar["volume"] / 1e6, width=0.6, color=color, alpha=0.25)

    days = sorted({b["date"] for b in bars})
    intraday = bool(bars[0]["time"])
    for x, bar in enumerate(bars):
        if intraday and x and bar["date"] != bars[x - 1]["date"]:
            ax.axvline(x - 0.5, color="#90a4ae", linestyle=":", linewidth=0.6)

    ticks, labels = ticks_for(bars, days)
    ax.set_xticks(ticks)
    ax.set_xticklabels(labels)
    ax.set_xlim(-1, len(bars))

    first, last = days[0], days[-1]
    span = first if first == last else "%s ~ %s" % (first, last)
    if cjk:
        head = "%s %s 分钟 K 线" % (code, period) if period != "d" else "%s 日 K 线" % code
        ax.set_title("%s  %s" % (head, span))
        ax.set_ylabel("价格")
        ax_vol.set_ylabel("成交量（万手）")
    else:
        ax.set_title("%s %s %s" % (code, period, span))
        ax.set_ylabel("price")
        ax_vol.set_ylabel("volume (M shares)")
    for axis in (ax, ax_vol):
        axis.grid(alpha=0.25, linewidth=0.5)
        axis.margins(x=0)
    fig.tight_layout(pad=0.6)
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser(description="取 A 股 K 线并画图（默认 5 分钟）")
    ap.add_argument("code", help="6 位代码或 sh./sz. 前缀代码")
    ap.add_argument("--period", default="5", choices=sorted(PERIODS),
                    help="5/15/30/60 分钟或 d（日线），默认 5")
    ap.add_argument("--start", help="起始日期 YYYY-MM-DD，默认最近 --days 天")
    ap.add_argument("--end", help="结束日期 YYYY-MM-DD，默认今天")
    ap.add_argument("--days", type=int, default=10,
                    help="不给 --start 时往回取多少自然日，默认 10")
    ap.add_argument("--adjust", default="none", choices=sorted(ADJUST),
                    help="复权方式：none（默认）/ qfq / hfq")
    ap.add_argument("--out", default="chart.png", help="图片路径，默认 chart.png")
    ap.add_argument("--data-only", action="store_true",
                    help="只输出数据，不画图")
    args = ap.parse_args()

    try:
        code = normalize(args.code)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 2

    end = args.end or datetime.date.today().isoformat()
    start = args.start or (datetime.date.fromisoformat(end)
                           - datetime.timedelta(days=args.days)).isoformat()
    if start > end:
        print("起始日期晚于结束日期：%s > %s" % (start, end), file=sys.stderr)
        return 2

    try:
        bars = fetch(code, args.period, start, end, args.adjust)
    except FetchError as exc:
        print("取数失败：%s" % exc, file=sys.stderr)
        return 1

    result = {"code": code, "period": args.period, "adjust": args.adjust,
              "start": start, "end": end, "rows": len(bars)}
    if bars:
        result["first"] = bars[0]
        result["last"] = bars[-1]

    if not bars:
        result["note"] = ("区间内没有 K 线：可能停牌、非交易日，或分钟线超出"
                          " baostock 的近 5 年覆盖范围（指数只有日线）")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 3

    if args.data_only:
        result["bars"] = bars
    else:
        cjk = setup_fonts()
        try:
            plot(bars, code, args.period, args.out, cjk)
        except OSError as exc:
            print("画图失败：%s" % exc, file=sys.stderr)
            return 1
        result["chart"] = args.out
        result["cjk_font"] = cjk

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
