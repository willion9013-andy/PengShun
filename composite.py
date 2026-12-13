"""綜合情緒分數（0 = 極度恐懼，100 = 極度貪婪），概念類似 CNN Fear & Greed Index。

每個市場由數個指標組成，每個指標先換算成 0~100：
  momentum  股價相對 125 日均線的乖離，取過去 2 年百分位（越高越貪婪）
  strength  股價距 52 週高點的距離，取過去 2 年百分位
  vix       VIX 恐慌指數，取過去 2 年百分位後反轉（VIX 越低越貪婪）
  realvol   指數 20 日實際波動率，百分位反轉（台股用，因為沒有免費的台指 VIX）
  sffed     SF Fed 新聞情緒指數，取過去 2 年百分位（美股用）
  headlines 自己抓的新聞標題情緒，7 日平均，直接換算 50 + 50 × 平均分數
綜合分數 = 當天可用指標的平均（至少要有 2 個指標）。
"""
import bisect, datetime, json, math
from collections import deque

from config import (MARKETS, VIX, PERCENTILE_WINDOW, MOMENTUM_MA, HIGH_WINDOW,
                    REALIZED_VOL_WINDOW, HEADLINE_SMOOTH_DAYS, SCORE_LABELS)

COMPONENT_NAMES = {
    "momentum": "股價動能（vs 125日均線）",
    "strength": "距 52 週高點",
    "vix": "VIX 恐慌指數（反向）",
    "realvol": "實際波動率（反向）",
    "sffed": "SF Fed 新聞情緒",
    "headlines": "新聞標題情緒",
}
MARKET_COMPONENTS = {
    "us": ["momentum", "strength", "vix", "sffed", "headlines"],
    "tw": ["momentum", "strength", "realvol", "vix", "headlines"],
}


def label(score):
    for upper, name in SCORE_LABELS:
        if score < upper:
            return name
    return SCORE_LABELS[-1][1]


class RollingPercentile:
    def __init__(self, window):
        self.window, self.q, self.sorted = window, deque(), []

    def push(self, x):
        self.q.append(x)
        bisect.insort(self.sorted, x)
        if len(self.q) > self.window:
            old = self.q.popleft()
            del self.sorted[bisect.bisect_left(self.sorted, old)]
        n = len(self.sorted)
        if n < 60:            # 資料太少不計算
            return None
        lo = bisect.bisect_left(self.sorted, x)
        hi = bisect.bisect_right(self.sorted, x)
        return (lo + (hi - lo - 1) / 2) / (n - 1) * 100 if n > 1 else 50.0


def _ffill(dates, series, max_gap_days):
    """把 {date: value} 對齊到 dates，向前填補，超過 max_gap_days 就視為缺值。"""
    keys = sorted(series)
    out, j, last_d, last_v = [], 0, None, None
    for d in dates:
        while j < len(keys) and keys[j] <= d:
            last_d, last_v = keys[j], series[keys[j]]
            j += 1
        if last_d is not None and (datetime.date.fromisoformat(d) - datetime.date.fromisoformat(last_d)).days <= max_gap_days:
            out.append(last_v)
        else:
            out.append(None)
    return out


def headline_daily(conn, market):
    rows = conn.execute(
        "SELECT date, AVG(score) s, COUNT(*) n, SUM(score>0) p, SUM(score<0) g "
        "FROM headlines WHERE market=? GROUP BY date ORDER BY date", (market,)).fetchall()
    return [dict(date=r["date"], tone=r["s"], n=r["n"], pos=r["p"], neg=r["g"]) for r in rows]


def _headline_smoothed(conn, market):
    """以「篇數加權」的 N 日（日曆日）滾動平均。回傳 {date: 0~100}。"""
    daily = {r["date"]: (r["tone"] * r["n"], r["n"]) for r in headline_daily(conn, market)}
    if not daily:
        return {}
    start = datetime.date.fromisoformat(min(daily))
    end = datetime.date.fromisoformat(max(daily))
    out, d = {}, start
    while d <= end:
        tot = cnt = 0
        for k in range(HEADLINE_SMOOTH_DAYS):
            v = daily.get((d - datetime.timedelta(days=k)).isoformat())
            if v:
                tot += v[0]
                cnt += v[1]
        if cnt >= 5:
            out[d.isoformat()] = max(0.0, min(100.0, 50 + 50 * tot / cnt))
        d += datetime.timedelta(days=1)
    return out


def compute_market(conn, market):
    cfg = MARKETS[market]
    px = conn.execute("SELECT date, close FROM prices WHERE symbol=? ORDER BY date", (cfg["index"],)).fetchall()
    if not px:
        return 0
    dates = [r["date"] for r in px]
    closes = [r["close"] for r in px]
    vix = _ffill(dates, {r["date"]: r["close"] for r in conn.execute(
        "SELECT date, close FROM prices WHERE symbol=?", (VIX,))}, 5)
    sffed = _ffill(dates, {r["date"]: r["value"] for r in conn.execute("SELECT date, value FROM news_index")}, 30)
    heads = _headline_smoothed(conn, market)
    heads_aligned = _ffill(dates, heads, 3) if heads else [None] * len(dates)

    rp = {k: RollingPercentile(PERCENTILE_WINDOW) for k in ("momentum", "strength", "vix", "realvol", "sffed")}
    win_ma, win_hi, rets = deque(), deque(), deque()
    ma_sum = 0.0
    rows = []
    for i, (d, c) in enumerate(zip(dates, closes)):
        comp = {}
        win_ma.append(c); ma_sum += c
        if len(win_ma) > MOMENTUM_MA:
            ma_sum -= win_ma.popleft()
        if len(win_ma) == MOMENTUM_MA:
            comp["momentum"] = rp["momentum"].push(c / (ma_sum / MOMENTUM_MA) - 1)
        while win_hi and win_hi[0][0] <= i - HIGH_WINDOW:
            win_hi.popleft()
        while win_hi and win_hi[-1][1] <= c:
            win_hi.pop()
        win_hi.append((i, c))
        if i >= HIGH_WINDOW - 1:
            comp["strength"] = rp["strength"].push(c / win_hi[0][1] - 1)
        if i > 0:
            rets.append(math.log(c / closes[i - 1]))
            if len(rets) > REALIZED_VOL_WINDOW:
                rets.popleft()
        if "realvol" in MARKET_COMPONENTS[market] and len(rets) == REALIZED_VOL_WINDOW:
            m = sum(rets) / len(rets)
            vol = math.sqrt(sum((x - m) ** 2 for x in rets) / (len(rets) - 1)) * math.sqrt(252)
            p = rp["realvol"].push(vol)
            comp["realvol"] = None if p is None else 100 - p
        if "vix" in MARKET_COMPONENTS[market] and vix[i] is not None:
            p = rp["vix"].push(vix[i])
            comp["vix"] = None if p is None else 100 - p
        if "sffed" in MARKET_COMPONENTS[market] and sffed[i] is not None:
            comp["sffed"] = rp["sffed"].push(sffed[i])
        if heads_aligned[i] is not None:
            comp["headlines"] = heads_aligned[i]
        comp = {k: round(v, 1) for k, v in comp.items() if v is not None}
        if len(comp) >= 2:
            rows.append((market, d, round(sum(comp.values()) / len(comp), 1), json.dumps(comp)))
    conn.execute("DELETE FROM composite WHERE market=?", (market,))
    conn.executemany("INSERT INTO composite VALUES (?,?,?,?)", rows)
    return len(rows)


def compute_all(conn):
    return {m: compute_market(conn, m) for m in MARKETS}
