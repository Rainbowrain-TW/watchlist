"""v11 自製 K 線用：為每檔內建代號抓約 2 年日 K（OHLCV），寫入 history/<代號>.json。
來源：Yahoo Finance chart API（range=2y, interval=1d），失敗時改用 Stooq CSV。
代號清單與 update_prices.py 相同（從 index.html 的群組讀取，另加 GOOGL）。
某一檔抓取失敗時保留舊檔，不會用空資料覆蓋。"""
import json, re, urllib.request, datetime, pathlib, csv, io
ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "history"
UA = {"User-Agent": "Mozilla/5.0"}
def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30).read().decode()
def r4(x): return None if x is None else round(float(x), 4)
def yahoo(t):
    j = json.loads(get(f"https://query1.finance.yahoo.com/v8/finance/chart/{t}?range=2y&interval=1d"))["chart"]["result"][0]
    q = j["indicators"]["quote"][0]
    tz = datetime.timezone(datetime.timedelta(seconds=j["meta"].get("gmtoffset", 0)))
    bars = []
    for i, ts in enumerate(j["timestamp"]):
        o, h, l, c = q["open"][i], q["high"][i], q["low"][i], q["close"][i]
        if None in (o, h, l, c): continue
        d = datetime.datetime.fromtimestamp(ts, tz).date().isoformat()
        bars.append([d, r4(o), r4(h), r4(l), r4(c), int(q["volume"][i] or 0)])
    # 最新一根的 close 有時是 None（Yahoo 尚未回填），用 meta 的正盤價補
    m = j["meta"]; rp, rt = m.get("regularMarketPrice"), m.get("regularMarketTime")
    if rp is not None and rt and j["timestamp"]:
        d = datetime.datetime.fromtimestamp(rt, tz).date().isoformat()
        if bars and d > bars[-1][0]:
            o = m.get("regularMarketOpen") or rp; h = m.get("regularMarketDayHigh") or rp; l = m.get("regularMarketDayLow") or rp
            bars.append([d, r4(o), r4(max(h, rp)), r4(min(l, rp)), r4(rp), int(m.get("regularMarketVolume") or 0)])
    return bars, "yahoo"
def stooq(t):
    rows = list(csv.DictReader(io.StringIO(get(f"https://stooq.com/q/d/l/?s={t.lower()}.us&i=d"))))
    cut = (datetime.date.today() - datetime.timedelta(days=740)).isoformat()
    bars = [[r["Date"], r4(r["Open"]), r4(r["High"]), r4(r["Low"]), r4(r["Close"]), int(float(r["Volume"] or 0))] for r in rows if r["Date"] >= cut and r["Close"]]
    return bars, "stooq"
html = (ROOT / "index.html").read_text(encoding="utf-8")
syms = sorted({s.split(":")[-1] for s in re.findall(r'"[A-Z]+:([A-Z.]+)"', html)} | {"GOOGL"})
OUT.mkdir(exist_ok=True)
ok, fails = [], []
for t in syms:
    for f in (yahoo, stooq):
        try:
            bars, src = f(t)
            if not bars: raise ValueError("empty")
            break
        except Exception as e:
            bars = None
    if not bars:
        fails.append(t); continue
    (OUT / f"{t}.json").write_text(json.dumps({"symbol": t, "src": src, "updated": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "bars": bars}, ensure_ascii=False, separators=(",", ":")))
    ok.append(f"{t}:{len(bars)}")
print("history ok:", len(ok), "fail:", fails); print(" ".join(ok))
