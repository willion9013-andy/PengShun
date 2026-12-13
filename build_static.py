"""把儀表板與最新資料匯出成靜態網站（docs/），供 GitHub Pages 部署。

用法：python3 build_static.py
"""
import json, os, shutil, sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)

from config import MARKETS, STATIC_DIR  # noqa: E402
import server  # noqa: E402

OUT_DIR = os.path.join(BASE, "docs")
API_DIR = os.path.join(OUT_DIR, "api")


def write_json(name, obj):
    path = os.path.join(API_DIR, name)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))


def build():
    if os.path.exists(OUT_DIR):
        shutil.rmtree(OUT_DIR)
    shutil.copytree(STATIC_DIR, OUT_DIR)
    os.makedirs(API_DIR, exist_ok=True)

    # 切換成靜態模式，讓前端改讀 docs/api/*.json 並隱藏「立即更新」按鈕
    with open(os.path.join(OUT_DIR, "mode.js"), "w", encoding="utf-8") as f:
        f.write("window.STATIC_MODE = true;\n")
    open(os.path.join(OUT_DIR, ".nojekyll"), "w").close()

    write_json("summary.json", server.api_summary({}))
    for m in MARKETS:
        write_json(f"history_{m}.json", server.api_history({"market": m}))
        write_json(f"stats_{m}.json", server.api_stats({"market": m}))
        write_json(f"headlines_{m}.json", server.api_headlines({"market": m, "limit": "300", "filter": "all"}))

    size_kb = sum(
        os.path.getsize(os.path.join(r, fn))
        for r, _, fns in os.walk(OUT_DIR)
        for fn in fns
    ) / 1024
    print(f"靜態網站已建立：{OUT_DIR}（共 {size_kb:.0f} KB）")


if __name__ == "__main__":
    build()
