"""資料抓取：Yahoo Finance 股價、SF Fed 新聞情緒指數、Google 新聞 RSS。"""
import datetime, io, json, re, time, zipfile, urllib.request, urllib.parse
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo

from config import USER_AGENT, YAHOO_CHART_URL, SFFED_URL, GOOGLE_NEWS_URL


def http_get(url, timeout=30, retries=3, user_agent=USER_AGENT):
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": user_agent})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 * (i + 1))
    raise RuntimeError(f"下載失敗 {url}: {last}")


# ---------- Yahoo Finance ----------
def fetch_yahoo_daily(symbol, start_date):
    """回傳 [(YYYY-MM-DD, close)]，日期為該交易所當地日期。"""
    p1 = int(datetime.datetime.combine(start_date, datetime.time()).replace(tzinfo=datetime.timezone.utc).timestamp())
    p2 = int(time.time()) + 86400
    url = YAHOO_CHART_URL.format(symbol=urllib.parse.quote(symbol), p1=p1, p2=p2)
    # Yahoo 對完整瀏覽器 UA（沒有 cookie）會回 429，用簡短 UA 反而可以正常取得
    try:
        raw = http_get(url, user_agent="Mozilla/5.0")
    except RuntimeError:
        raw = http_get(url.replace("query1.", "query2."), user_agent="Mozilla/5.0")
    res = json.loads(raw)["chart"]["result"][0]
    tz = ZoneInfo(res["meta"].get("exchangeTimezoneName", "UTC"))
    out = {}
    for ts, c in zip(res.get("timestamp", []), res["indicators"]["quote"][0]["close"]):
        if c is None:
            continue
        d = datetime.datetime.fromtimestamp(ts, tz).date().isoformat()
        out[d] = float(c)
    return sorted(out.items())


# ---------- SF Fed Daily News Sentiment Index ----------
def fetch_sffed_news_index():
    """下載 xlsx 並解析（只用標準函式庫）。回傳 [(YYYY-MM-DD, value)]。"""
    raw = http_get(SFFED_URL, timeout=60)
    z = zipfile.ZipFile(io.BytesIO(raw))
    ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall(ns + "si"):
            shared.append("".join(t.text or "" for t in si.iter(ns + "t")))

    # 找出含 "News Sentiment" 標題的工作表
    sheets = sorted(n for n in z.namelist() if re.match(r"xl/worksheets/sheet\d+\.xml$", n))
    base = datetime.date(1899, 12, 30)
    for name in sheets:
        root = ET.fromstring(z.read(name))
        rows = []
        for r in root.iter(ns + "row"):
            cells = {}
            for c in r.findall(ns + "c"):
                col = re.match(r"[A-Z]+", c.get("r")).group()
                v = c.find(ns + "v")
                if v is None:
                    continue
                cells[col] = shared[int(v.text)] if c.get("t") == "s" else v.text
            rows.append(cells)
        if not rows or "News Sentiment" not in rows[0].values():
            continue
        out = []
        for cells in rows[1:]:
            try:
                d = base + datetime.timedelta(days=int(float(cells["A"])))
                out.append((d.isoformat(), float(cells["B"])))
            except (KeyError, ValueError):
                pass
        return out
    raise RuntimeError("SF Fed 檔案格式改變，找不到 News Sentiment 欄位")


# ---------- Google News RSS ----------
_SUFFIX = re.compile(r"\s+-\s+[^-]{1,60}$")


def fetch_google_news(query, news_cfg, tz_name):
    url = GOOGLE_NEWS_URL.format(q=urllib.parse.quote(query), hl=news_cfg["hl"],
                                 gl=news_cfg["gl"], ceid=urllib.parse.quote(news_cfg["ceid"]))
    root = ET.fromstring(http_get(url))
    tz = ZoneInfo(tz_name)
    items = []
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        src_el = it.find("source")
        source = (src_el.text or "").strip() if src_el is not None else ""
        if source and title.endswith(" - " + source):
            title = title[: -len(" - " + source)]
        else:
            title = _SUFFIX.sub("", title)
        try:
            pub = parsedate_to_datetime(it.findtext("pubDate"))
        except (TypeError, ValueError):
            continue
        items.append({
            "title": title, "source": source, "url": it.findtext("link") or "",
            "published": pub.astimezone(datetime.timezone.utc).isoformat(),
            "date": pub.astimezone(tz).date().isoformat(),
        })
    return items
