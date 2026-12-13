"""市場情緒儀表板伺服器（只用 Python 標準函式庫）。

用法：python3 server.py   然後打開 http://127.0.0.1:8765
伺服器開著時，每天 AUTO_UPDATE_HOURS 指定的時間會自動更新資料。
"""
import datetime, json, os, sys, threading, time, urllib.parse
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import MARKETS, STATIC_DIR, HOST, PORT, AUTO_UPDATE_HOURS, VIX  # noqa: E402
import db, composite, update  # noqa: E402

_update_state = {"running": False}


def _run_update(**kw):
    if _update_state["running"]:
        return
    _update_state["running"] = True
    try:
        update.run(**kw)
    finally:
        _update_state["running"] = False


# ---------------- API ----------------
def api_summary(_q):
    conn = db.connect()
    out = {"last_update": db.get_meta(conn, "last_update"), "errors": db.get_meta(conn, "last_errors", ""),
           "updating": _update_state["running"], "markets": {}}
    for m, cfg in MARKETS.items():
        rows = conn.execute("SELECT date, score, components FROM composite WHERE market=? ORDER BY date DESC LIMIT 260",
                            (m,)).fetchall()
        if not rows:
            continue
        cur = rows[0]

        def ago(n):
            return rows[n]["score"] if len(rows) > n else None
        px = conn.execute("SELECT date, close FROM prices WHERE symbol=? ORDER BY date DESC LIMIT 2",
                          (cfg["index"],)).fetchall()
        hd = composite.headline_daily(conn, m)[-7:]
        comps = json.loads(cur["components"])
        out["markets"][m] = {
            "name": cfg["name"], "index_name": cfg["index_name"], "date": cur["date"],
            "score": cur["score"], "label": composite.label(cur["score"]),
            "prev": {"1日前": ago(1), "1週前": ago(5), "1月前": ago(21), "1年前": ago(252)},
            "components": [{"key": k, "name": composite.COMPONENT_NAMES[k], "value": comps.get(k)}
                           for k in composite.MARKET_COMPONENTS[m]],
            "index_close": px[0]["close"] if px else None,
            "index_change": (px[0]["close"] / px[1]["close"] - 1) * 100 if len(px) > 1 else None,
            "headlines_7d": {"n": sum(r["n"] for r in hd), "pos": sum(r["pos"] for r in hd),
                             "neg": sum(r["neg"] for r in hd)},
        }
    vix = conn.execute("SELECT date, close FROM prices WHERE symbol=? ORDER BY date DESC LIMIT 1", (VIX,)).fetchone()
    out["vix"] = dict(vix) if vix else None
    conn.close()
    return out


def api_history(q):
    m = q.get("market", "us")
    conn = db.connect()
    comp = conn.execute("SELECT date, score, components FROM composite WHERE market=? ORDER BY date", (m,)).fetchall()
    px = dict(conn.execute("SELECT date, close FROM prices WHERE symbol=?", (MARKETS[m]["index"],)).fetchall())
    conn.close()
    keys = composite.MARKET_COMPONENTS[m]
    out = {"dates": [], "score": [], "index": [], "components": {k: [] for k in keys},
           "component_names": {k: composite.COMPONENT_NAMES[k] for k in keys}}
    for r in comp:
        c = json.loads(r["components"])
        out["dates"].append(r["date"])
        out["score"].append(r["score"])
        out["index"].append(px.get(r["date"]))
        for k in keys:
            out["components"][k].append(c.get(k))
    return out


def api_headlines(q):
    m = q.get("market", "us")
    limit = min(int(q.get("limit", 60)), 500)
    flt = q.get("filter", "all")
    where = {"pos": "AND score>0", "neg": "AND score<0", "all": ""}.get(flt, "")
    conn = db.connect()
    rows = conn.execute(f"SELECT title, source, url, published, date, score, hits FROM headlines "
                        f"WHERE market=? {where} ORDER BY published DESC LIMIT ?", (m, limit)).fetchall()
    daily = composite.headline_daily(conn, m)
    conn.close()
    return {"items": [dict(r, hits=json.loads(r["hits"] or "[]")) for r in rows], "daily": daily}


def api_stats(q):
    """依綜合分數分組，統計之後 N 個交易日的指數報酬。"""
    m = q.get("market", "us")
    conn = db.connect()
    comp = conn.execute("SELECT date, score FROM composite WHERE market=? ORDER BY date", (m,)).fetchall()
    px = conn.execute("SELECT date, close FROM prices WHERE symbol=? ORDER BY date", (MARKETS[m]["index"],)).fetchall()
    conn.close()
    pos = {r["date"]: i for i, r in enumerate(px)}
    closes = [r["close"] for r in px]
    buckets = [(0, 25, "極度恐懼 0-25"), (25, 45, "恐懼 25-45"), (45, 55, "中性 45-55"),
               (55, 75, "貪婪 55-75"), (75, 101, "極度貪婪 75-100")]
    horizons = [("1個月", 21), ("3個月", 63), ("6個月", 126), ("1年", 252)]
    res = []
    for lo, hi, name in buckets:
        row = {"bucket": name, "days": 0, "horizons": {}}
        for hname, h in horizons:
            rets = []
            for r in comp:
                if lo <= r["score"] < hi:
                    i = pos.get(r["date"])
                    if i is not None and i + h < len(closes):
                        rets.append(closes[i + h] / closes[i] - 1)
            row["days"] = max(row["days"], len(rets))
            if rets:
                rets.sort()
                row["horizons"][hname] = {"avg": sum(rets) / len(rets) * 100, "median": rets[len(rets) // 2] * 100,
                                          "up": sum(x > 0 for x in rets) / len(rets) * 100, "n": len(rets)}
        res.append(row)
    days_all = [r for r in comp if r["date"] in pos]
    return {"buckets": res, "horizons": [h for h, _ in horizons],
            "since": comp[0]["date"] if comp else None, "n": len(days_all)}


def api_update(q):
    if _update_state["running"]:
        return {"started": False, "message": "更新進行中"}
    threading.Thread(target=_run_update, daemon=True).start()
    return {"started": True}


ROUTES = {"/api/summary": api_summary, "/api/history": api_history, "/api/headlines": api_headlines,
          "/api/stats": api_stats, "/api/update": api_update}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=STATIC_DIR, **kw)

    def log_message(self, fmt, *args):
        pass

    def _json(self, obj, status=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _dispatch(self):
        u = urllib.parse.urlparse(self.path)
        fn = ROUTES.get(u.path)
        if not fn:
            return False
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        try:
            self._json(fn(q))
        except Exception as e:  # noqa: BLE001
            self._json({"error": str(e)}, 500)
        return True

    def do_GET(self):
        if not self._dispatch():
            super().do_GET()

    def do_POST(self):
        if not self._dispatch():
            self._json({"error": "not found"}, 404)


def scheduler():
    """伺服器開著時的每日自動更新；啟動時若資料超過 12 小時也會先更新一次。"""
    conn = db.connect()
    last = db.get_meta(conn, "last_update")
    conn.close()
    if not last or (datetime.datetime.now() - datetime.datetime.fromisoformat(last)).total_seconds() > 12 * 3600:
        _run_update()
    done = set()
    while True:
        now = datetime.datetime.now()
        key = (now.date(), now.hour)
        if now.hour in AUTO_UPDATE_HOURS and key not in done:
            done.add(key)
            _run_update()
        time.sleep(60)


if __name__ == "__main__":
    threading.Thread(target=scheduler, daemon=True).start()
    srv = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"市場情緒儀表板：http://{HOST}:{PORT}  （Ctrl+C 結束）")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
