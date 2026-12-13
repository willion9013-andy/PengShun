"""全域設定：市場、資料來源、新聞關鍵字、伺服器設定。"""
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
DB_PATH = os.path.join(DATA_DIR, "sentiment.db")
LOG_PATH = os.path.join(DATA_DIR, "update.log")
STATIC_DIR = os.path.join(BASE_DIR, "static")

HISTORY_START = "2000-01-01"
USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"

SFFED_URL = "https://www.frbsf.org/wp-content/uploads/news_sentiment_data.xlsx"
YAHOO_CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?interval=1d&period1={p1}&period2={p2}"
GOOGLE_NEWS_URL = "https://news.google.com/rss/search?q={q}&hl={hl}&gl={gl}&ceid={ceid}"

VIX = "^VIX"

MARKETS = {
    "us": {
        "name": "美股",
        "index": "^GSPC",
        "index_name": "S&P 500",
        "tz": "America/New_York",
        "lang": "en",
        "news": {"hl": "en-US", "gl": "US", "ceid": "US:en",
                 "queries": ["stock market", "Wall Street stocks", "S&P 500"]},
    },
    "tw": {
        "name": "台股",
        "index": "^TWII",
        "index_name": "台股加權指數",
        "tz": "Asia/Taipei",
        "lang": "zh",
        "news": {"hl": "zh-TW", "gl": "TW", "ceid": "TW:zh-Hant",
                 "queries": ["台股", "加權指數", "台股 盤勢"]},
    },
}

# 綜合分數：各項指標用過去多少個交易日計算百分位
PERCENTILE_WINDOW = 504          # 約 2 年
MOMENTUM_MA = 125                # 股價 vs 125 日均線
HIGH_WINDOW = 252                # 距 52 週高點
REALIZED_VOL_WINDOW = 20         # 台股實際波動率
HEADLINE_SMOOTH_DAYS = 7         # 標題情緒取 7 日平均

SCORE_LABELS = [  # (上限, 標籤)
    (25, "極度恐懼"), (45, "恐懼"), (55, "中性"), (75, "貪婪"), (101, "極度貪婪"),
]

HOST, PORT = "127.0.0.1", 8765
AUTO_UPDATE_HOURS = (7, 18)      # 伺服器開著時，每天這兩個整點（台灣時間）自動更新
