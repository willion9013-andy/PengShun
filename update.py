"""更新所有資料並重新計算綜合情緒分數。

用法：
  python3 update.py                     # 一般每日更新
  python3 update.py --backfill-news 180 # 回補過去 180 天的新聞標題（每週查一次 Google 新聞）
  python3 update.py --rescore           # 修改字典後，重新為所有已存標題評分
"""
import argparse, datetime, hashlib, json, logging, os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import MARKETS, VIX, HISTORY_START, LOG_PATH, DATA_DIR  # noqa: E402
import db, fetchers, lexicon, composite  # noqa: E402

os.makedirs(DATA_DIR, exist_ok=True)
log = logging.getLogger("update")
if not log.handlers:
    log.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    for h in (logging.FileHandler(LOG_PATH, encoding="utf-8"), logging.StreamHandler(sys.stdout)):
        h.setFormatter(fmt)
        log.addHandler(h)

LOCK = os.path.join(DATA_DIR, "update.lock")


def update_prices(conn):
    symbols = [m["index"] for m in MARKETS.values()] + [VIX]
    for sym in symbols:
        last = conn.execute("SELECT MAX(date) FROM prices WHERE symbol=?", (sym,)).fetchone()[0]
        start = (datetime.date.fromisoformat(last) - datetime.timedelta(days=10)) if last \
            else datetime.date.fromisoformat(HISTORY_START)
        rows = fetchers.fetch_yahoo_daily(sym, start)
        conn.executemany("INSERT OR REPLACE INTO prices VALUES (?,?,?)", [(sym, d, c) for d, c in rows])
        log.info("股價 %s：%d 筆（%s ~ %s）", sym, len(rows), rows[0][0] if rows else "-", rows[-1][0] if rows else "-")


def update_sffed(conn, force=False):
    last = db.get_meta(conn, "sffed_fetched")
    if not force and last and (time.time() - float(last)) < 20 * 3600:
        log.info("SF Fed 指數今天已更新過，略過")
        return
    rows = fetchers.fetch_sffed_news_index()
    conn.execute("DELETE FROM news_index")
    conn.executemany("INSERT INTO news_index VALUES (?,?)", rows)
    db.set_meta(conn, "sffed_fetched", time.time())
    log.info("SF Fed 新聞情緒：%d 筆，最新 %s = %.3f", len(rows), rows[-1][0], rows[-1][1])


def _store_headlines(conn, market, items):
    lang = MARKETS[market]["lang"]
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    new = 0
    for it in items:
        hid = hashlib.sha1((market + "|" + it["title"]).encode("utf-8")).hexdigest()
        if conn.execute("SELECT 1 FROM headlines WHERE id=?", (hid,)).fetchone():
            continue
        s = lexicon.score(it["title"], lang)
        conn.execute("INSERT INTO headlines VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                     (hid, market, it["title"], it["source"], it["url"], it["published"], it["date"],
                      s["score"], s["pos"], s["neg"], json.dumps(s["hits"], ensure_ascii=False), now))
        new += 1
    return new


def update_headlines(conn):
    for m, cfg in MARKETS.items():
        total = new = 0
        for q in cfg["news"]["queries"]:
            try:
                items = fetchers.fetch_google_news(q, cfg["news"], cfg["tz"])
            except RuntimeError as e:
                log.warning("新聞抓取失敗 %s / %s：%s", m, q, e)
                continue
            total += len(items)
            new += _store_headlines(conn, m, items)
            time.sleep(1)
        log.info("新聞標題 %s：抓到 %d 則，新增 %d 則", m, total, new)


def backfill_headlines(conn, days):
    """用 Google 新聞 after:/before: 語法，每 7 天一個區間往回抓。"""
    today = datetime.date.today()
    for m, cfg in MARKETS.items():
        new = 0
        end = today
        while (today - end).days < days:
            start = end - datetime.timedelta(days=7)
            for q in cfg["news"]["queries"][:2]:
                query = f"{q} after:{start.isoformat()} before:{end.isoformat()}"
                try:
                    new += _store_headlines(conn, m, fetchers.fetch_google_news(query, cfg["news"], cfg["tz"]))
                except RuntimeError as e:
                    log.warning("回補失敗 %s：%s", query, e)
                time.sleep(1.5)
            conn.commit()
            end = start
        log.info("回補新聞 %s：過去 %d 天，新增 %d 則", m, days, new)


def rescore(conn):
    rows = conn.execute("SELECT id, market, title FROM headlines").fetchall()
    for r in rows:
        s = lexicon.score(r["title"], MARKETS[r["market"]]["lang"])
        conn.execute("UPDATE headlines SET score=?, pos=?, neg=?, hits=? WHERE id=?",
                     (s["score"], s["pos"], s["neg"], json.dumps(s["hits"], ensure_ascii=False), r["id"]))
    log.info("重新評分 %d 則標題", len(rows))


def run(backfill_days=0, skip_news=False, force=False, do_rescore=False):
    if os.path.exists(LOCK) and time.time() - os.path.getmtime(LOCK) < 1800:
        log.warning("另一個更新正在執行中，略過")
        return False
    open(LOCK, "w").close()
    t0 = time.time()
    try:
        conn = db.connect()
        steps = [("股價", lambda: update_prices(conn)), ("SF Fed", lambda: update_sffed(conn, force))]
        if not skip_news:
            steps.append(("新聞標題", lambda: update_headlines(conn)))
        if backfill_days:
            steps.append(("回補新聞", lambda: backfill_headlines(conn, backfill_days)))
        if do_rescore:
            steps.append(("重新評分", lambda: rescore(conn)))
        errors = []
        for name, fn in steps:
            try:
                fn()
                conn.commit()
            except Exception as e:  # noqa: BLE001  單一步驟失敗不影響其他步驟
                log.exception("%s 更新失敗", name)
                errors.append(f"{name}: {e}")
        n = composite.compute_all(conn)
        db.set_meta(conn, "last_update", datetime.datetime.now().isoformat(timespec="seconds"))
        db.set_meta(conn, "last_errors", "; ".join(errors))
        conn.commit()
        conn.close()
        log.info("綜合分數已計算 %s，耗時 %.1f 秒%s", n, time.time() - t0, "（有錯誤）" if errors else "")
        return not errors
    finally:
        os.remove(LOCK)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="更新市場情緒資料")
    ap.add_argument("--backfill-news", type=int, default=0, metavar="DAYS", help="回補過去 N 天的新聞標題")
    ap.add_argument("--skip-news", action="store_true", help="不抓新聞標題")
    ap.add_argument("--force", action="store_true", help="強制重新下載 SF Fed 指數")
    ap.add_argument("--rescore", action="store_true", help="用目前的字典重新為所有標題評分")
    a = ap.parse_args()
    ok = run(a.backfill_news, a.skip_news, a.force, a.rescore)
    sys.exit(0 if ok else 1)
