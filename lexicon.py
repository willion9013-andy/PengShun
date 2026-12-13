"""財經標題情緒字典與評分（英文 + 繁體中文）。

評分方式：
  - 先比對較長的詞，已比對到的字不重複計算（例如「大漲」不會再算一次「漲」）。
  - 前面有否定詞（not / no / 不 / 未 ...）時，正負反轉。
  - 標題分數 = (正面數 - 負面數) / (正面數 + 負面數)，範圍 -1 ~ +1；沒有命中任何詞為 0。
可以直接在下面的清單增減詞彙。
"""
import re

# ---------------- English ----------------
EN_POS = """
surge surges surged surging soar soars soared soaring rally rallies rallied rallying
jump jumps jumped jumping climb climbs climbed climbing rise rises rising rose risen
gain gains gained gaining advance advances advanced rebound rebounds rebounded rebounding
recover recovers recovered recovery boom booming bull bullish upbeat optimism optimistic
strong stronger strength beat beats outperform outperforms upgrade upgraded upgrades
higher record-high best boost boosts boosted lift lifts lifted rallying gains
profit profits growth grow grows growing expand expands expansion robust confidence
win wins winning winner winners breakout high-flying cheer cheers relief buoyed
""".split()
EN_POS_PHRASES = ["record high", "all-time high", "all time high", "new high", "new highs",
                  "bull market", "beats estimates", "beat estimates", "soft landing",
                  "rate cut", "rate cuts", "best day", "best week", "best month"]

EN_NEG = """
plunge plunges plunged plunging slump slumps slumped tumble tumbles tumbled tumbling
fall falls fell falling drop drops dropped dropping sink sinks sank sinking slide slides slid sliding
crash crashes crashed crashing selloff sell-off sell-offs selloffs rout routs losses loss lose loses losing lost
decline declines declined declining slip slips slipped slipping retreat retreats retreated
fear fears feared worry worries worried concern concerns anxiety panic turmoil chaos
recession downturn slowdown crisis bear bearish pessimism pessimistic gloom gloomy
weak weaker weakness miss misses missed downgrade downgraded downgrades warn warns warning
lower worst bubble default defaults layoffs layoff cut cuts volatile volatility uncertainty
threat threatens risk risks risky hit hits struggle struggles struggling plummet plummets plummeted
""".split()
EN_NEG_PHRASES = ["bear market", "record low", "new low", "new lows", "trade war", "worst day",
                  "worst week", "worst month", "misses estimates", "rate hike", "rate hikes",
                  "hard landing", "correction territory"]

EN_NEGATORS = {"not", "no", "never", "without", "fail", "fails", "failed", "barely", "isn't",
               "aren't", "won't", "don't", "doesn't", "didn't", "can't", "cannot"}


def _build_en():
    entries = [(p, 1) for p in EN_POS_PHRASES] + [(p, -1) for p in EN_NEG_PHRASES]
    entries += [(w, 1) for w in EN_POS] + [(w, -1) for w in EN_NEG]
    entries.sort(key=lambda e: -len(e[0]))
    return [(re.compile(r"(?<![\w-])" + re.escape(p) + r"(?![\w-])"), p, w) for p, w in entries]


_EN = _build_en()

# ---------------- 繁體中文 ----------------
ZH_POS = """
大漲 暴漲 狂漲 飆漲 勁揚 大揚 上揚 走揚 揚升 上漲 走高 收高 收紅 翻紅 開紅 長紅 紅盤 創新高 新高 歷史高
攻高 攻上 站上 站回 突破 噴出 噴發 反彈 回升 回溫 彈升 反攻 強彈 強勢 強攻 漲停 漲 飆 升 揚 攀升
樂觀 看好 看多 偏多 利多 多頭 牛市 買超 加碼 吸金 熱絡 暢旺 旺 成長 獲利 賺 創高 優於預期 超預期
報喜 好轉 復甦 降息 解封 激勵 提振 撐盤 護盤 甜蜜 大賺 紅包 慶 亮眼 強勁 勁升
""".split()
ZH_NEG = """
大跌 暴跌 狂跌 重挫 急跌 崩跌 崩盤 慘跌 走跌 下跌 下挫 下滑 下探 走低 收低 收黑 翻黑 開黑 長黑 綠盤 跌停 跌破 失守
破底 新低 回檔 修正 拉回 摜壓 殺盤 賣壓 拋售 出脫 撤離 逃離 賣超 減碼 失血 縮水 蒸發 跳水 跌 挫 崩 殺 黑
悲觀 看壞 看空 偏空 利空 空頭 熊市 恐慌 恐懼 憂 擔憂 疑慮 警訊 警示 示警 風暴 危機 衰退 虧損 虧 賠
不如預期 低於預期 降評 疲弱 疲軟 低迷 萎縮 震盪 動盪 黑天鵝 泡沫 升息 關稅 戰爭 制裁 裁員 慘 重創 衝擊 拖累 壓抑 失色
""".split()
ZH_NEUTRAL = ["漲跌互見", "漲跌", "漲價", "漲聲", "黑馬", "殺價"]  # 這些詞吃掉字元但不計分
ZH_NEGATORS = ("不", "未", "沒", "無", "難", "免", "止")


def _build_zh():
    d = {w: 1 for w in ZH_POS}
    d.update({w: -1 for w in ZH_NEG})
    d.update({w: 0 for w in ZH_NEUTRAL})
    return sorted(d.items(), key=lambda e: -len(e[0]))


_ZH = _build_zh()


def _finish(pos, neg, hits):
    total = pos + neg
    return {"score": round((pos - neg) / total, 3) if total else 0.0, "pos": pos, "neg": neg, "hits": hits}


def score_en(text):
    low = text.lower()
    used = [False] * len(low)
    pos = neg = 0
    hits = []
    for rx, phrase, w in _EN:
        for m in rx.finditer(low):
            s, e = m.span()
            if any(used[s:e]):
                continue
            for i in range(s, e):
                used[i] = True
            before = re.findall(r"[a-z']+", low[max(0, s - 30):s])[-3:]
            if any(b in EN_NEGATORS for b in before):
                w2 = -w
                phrase_out = "not " + phrase
            else:
                w2, phrase_out = w, phrase
            if w2 > 0:
                pos += 1
            elif w2 < 0:
                neg += 1
            hits.append(("+" if w2 > 0 else "-") + phrase_out)
    return _finish(pos, neg, hits)


def score_zh(text):
    used = [False] * len(text)
    pos = neg = 0
    hits = []
    for word, w in _ZH:
        start = 0
        while True:
            i = text.find(word, start)
            if i < 0:
                break
            start = i + 1
            e = i + len(word)
            if any(used[i:e]):
                continue
            for k in range(i, e):
                used[k] = True
            if w == 0:
                continue
            w2, label = w, word
            if i > 0 and text[i - 1] in ZH_NEGATORS and not used[i - 1]:
                w2, label = -w, text[i - 1] + word
            if w2 > 0:
                pos += 1
            else:
                neg += 1
            hits.append(("+" if w2 > 0 else "-") + label)
    return _finish(pos, neg, hits)


def score(text, lang):
    return score_zh(text) if lang == "zh" else score_en(text)


if __name__ == "__main__":
    for t, l in [("Stocks surge to record high as Fed signals rate cuts", "en"),
                 ("Wall Street tumbles on recession fears; Nasdaq not recovering", "en"),
                 ("台股大漲300點 站上兩萬三創新高", "zh"),
                 ("外資賣超 台股重挫失守月線 漲跌互見", "zh"),
                 ("台股不跌反漲 電子股撐盤", "zh")]:
        print(t, score(t, l))
