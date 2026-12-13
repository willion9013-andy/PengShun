# 市場情緒儀表板

研究美股（S&P 500）與台股（加權指數）的市場情緒。只用 Python 3 標準函式庫，不需要安裝任何套件。

## 快速開始

```bash
cd sentiment_app
python3 update.py        # 第一次：下載 2000 年至今的資料（約 10 秒）
python3 server.py        # 啟動儀表板
```
打開瀏覽器到 http://127.0.0.1:8765

## 綜合情緒分數（0～100）

| 指標 | 美股 | 台股 | 說明 |
|---|---|---|---|
| 股價動能 | ✓ | ✓ | 指數相對 125 日均線的乖離，取過去 2 年百分位 |
| 距 52 週高點 | ✓ | ✓ | 越接近高點越貪婪 |
| VIX 恐慌指數 | ✓ | ✓ | 反向，VIX 越低越貪婪（台股當成全球風險指標） |
| 實際波動率 | | ✓ | 台股 20 日波動率，反向 |
| SF Fed 新聞情緒 | ✓ | | 美國 24 家報紙的經濟新聞情緒 |
| 新聞標題情緒 | ✓ | ✓ | Google 新聞標題，用財經詞典評分，7 日平均 |

綜合分數＝可用指標的平均。0–25 極度恐懼、25–45 恐懼、45–55 中性、55–75 貪婪、75–100 極度貪婪。

## 每日自動更新

### 方式 A：放到 GitHub Pages（手機隨時看、Mac 關機也自動更新）
1. 在 GitHub 建立一個新的 repository（公開或私人皆可；若用免費帳號建立 GitHub Pages 請選 **Public**）。
2. 把 `sentiment_app` 推送到 GitHub：
   ```bash
   cd sentiment_app
   git init
   git add .
   git commit -m "init market sentiment dashboard"
   git branch -M main
   git remote add origin https://github.com/<你的帳號>/<repo名稱>.git
   git push -u origin main
   ```
3. 到 GitHub repo 的 **Settings → Pages**：
   - **Source** 選 `Deploy from a branch`
   - **Branch** 選 `main`，資料夾選 `/docs`，按 **Save**。
4. 等約 1 分鐘，打開頁面顯示的網址（`https://<你的帳號>.github.io/<repo名稱>/`），手機瀏覽器就能直接看，也可以「加入主畫面」當成 App 用。
5. `.github/workflows/update.yml` 會每天台灣時間 07:30、18:30 自動抓資料並更新網頁；也可到 GitHub 的 **Actions** 分頁手動按「Run workflow」立即更新。

### 方式 B：只在 Mac 本機跑
- **儀表板開著時**：`server.py` 每天 07:00、18:00 自動更新；啟動時若資料超過 12 小時也會先更新。時間可在 `config.py` 的 `AUTO_UPDATE_HOURS` 修改。
- **不開儀表板也要更新**：執行 `./install_autoupdate.sh`（移除：`./install_autoupdate.sh remove`）。
  macOS 會擋背景程式讀取「桌面」資料夾，所以需要擇一：
  1. 把 `sentiment_app` 資料夾移到桌面以外（例如 `~/sentiment_app`）再安裝；或
  2. 到「系統設定 → 隱私權與安全性 → 完整磁碟取用權限」加入 `python3`。

## 常用指令

```bash
python3 update.py --backfill-news 180   # 回補過去 180 天的新聞標題
python3 update.py --rescore             # 修改 lexicon.py 的詞典後重新評分
python3 lexicon.py                      # 測試詞典評分
```

## 檔案

| 檔案 | 用途 |
|---|---|
| `config.py` | 市場、新聞關鍵字、指標參數、自動更新時間 |
| `fetchers.py` | 抓取 Yahoo Finance、SF Fed、Google 新聞 |
| `lexicon.py` | 中英文財經情緒詞典與評分 |
| `composite.py` | 計算綜合情緒分數 |
| `update.py` | 更新資料（命令列） |
| `server.py` | 儀表板伺服器與 API |
| `static/` | 網頁前端 |
| `data/sentiment.db` | SQLite 資料庫；`data/update.log` 更新紀錄 |

## 限制

- 新聞標題情緒只從開始執行的那天起累積（可用 `--backfill-news` 回補），所以歷史分數在早期不含這一項。
- 詞典評分無法理解反諷或複雜語意，例如「台股大跌，名嘴喊別怕」只會被算成悲觀。
- 台股沒有免費的台指 VIX 歷史資料，改用實際波動率加上美國 VIX。
- 僅供研究，不構成投資建議。
