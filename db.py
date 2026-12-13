"""SQLite 資料庫。"""
import os, sqlite3
from config import DB_PATH, DATA_DIR

SCHEMA = """
CREATE TABLE IF NOT EXISTS prices (
    symbol TEXT, date TEXT, close REAL, PRIMARY KEY (symbol, date));
CREATE TABLE IF NOT EXISTS news_index (
    date TEXT PRIMARY KEY, value REAL);
CREATE TABLE IF NOT EXISTS headlines (
    id TEXT PRIMARY KEY, market TEXT, title TEXT, source TEXT, url TEXT,
    published TEXT, date TEXT, score REAL, pos INTEGER, neg INTEGER,
    hits TEXT, fetched_at TEXT);
CREATE INDEX IF NOT EXISTS idx_headlines_market_date ON headlines (market, date);
CREATE TABLE IF NOT EXISTS composite (
    market TEXT, date TEXT, score REAL, components TEXT, PRIMARY KEY (market, date));
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
"""


def connect():
    os.makedirs(DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def set_meta(conn, key, value):
    conn.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", (key, str(value)))


def get_meta(conn, key, default=None):
    r = conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    return r[0] if r else default
