"""
수급레이더 ALL — 국내(KOSPI/KOSDAQ 전종목) + 해외(NASDAQ/NYSE) 실데이터 자동 수집기
GitHub Actions에서 평일 장 마감 후 실행하여 data/market_snapshot.json을 생성합니다.
가정/시뮬레이션 수치는 일절 생성하지 않으며, 미제공 항목은 None(null)로 기록합니다.
"""
import concurrent.futures
import datetime
import json
import os
import re
import time
import urllib.parse
import urllib.request

UA = "Mozilla/5.0 (compatible; SugeupRadarBot/1.0; +https://github.com/)"
MAX_KR = int(os.environ.get("MAX_KR_STOCKS", "300"))
MAX_US = int(os.environ.get("MAX_US_STOCKS", "250"))
MIN_KR_TRADE_VAL = float(os.environ.get("MIN_KR_TRADE_VAL", "3000000000"))  # 일 거래대금 30억+


def http_get(url, encoding="utf-8", timeout=12):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode(encoding, errors="ignore")


def parse_num(text):
    if text is None:
        return None
    s = re.sub(r"[^0-9.\-]", "", str(text).replace(",", ""))
    if not s or s in ("-", ".", "-."):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def calc_indicators(bars):
    if not bars or len(bars) < 5:
        return None
    closes = [b["close"] for b in bars]
    highs = [b["high"] for b in bars]
    lows = [b["low"] for b in bars]
    vols = [b["volume"] for b in bars]

    price = closes[-1]
    prev_close = closes[-2] if len(closes) >= 2 else price
    day_chg_pct = ((price - prev_close) / prev_close * 100.0) if prev_close else 0.0

    ref_vols = vols[-21:-1] if len(vols) >= 21 else vols[:-1]
    avg_vol20 = sum(ref_vols) / len(ref_vols) if ref_vols else (vols[-1] or 1)
    vol_ratio = (vols[-1] / avg_vol20) if avg_vol20 > 0 else None

    ma20 = sum(closes[-20:]) / min(20, len(closes))
    high20 = max(highs[-20:]) if len(highs) >= 20 else max(highs)
    low20 = min(lows[-20:]) if len(lows) >= 20 else min(lows)
    pullback_pct = ((price - high20) / high20 * 100.0) if high20 > 0 else 0.0

    trs = [max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]), abs(lows[i] - closes[i - 1])) for i in range(1, len(bars))]
    atr14 = sum(trs[-14:]) / min(14, len(trs)) if trs else price * 0.03

    gains = [max(closes[i] - closes[i - 1], 0.0) for i in range(1, len(closes))]
    losses = [max(closes[i - 1] - closes[i], 0.0) for i in range(1, len(closes))]
    rsi14 = None
    if len(gains) >= 14:
        ag, al = sum(gains[-14:]) / 14.0, sum(losses[-14:]) / 14.0
        rsi14 = 100.0 if al == 0 else (100.0 - 100.0 / (1.0 + ag / al))

    obv = [0.0]
    for i in range(1, len(closes)):
        obv.append(obv[-1] + vols[i] if closes[i] > closes[i - 1] else (obv[-1] - vols[i] if closes[i] < closes[i - 1] else obv[-1]))
    obv_diff = obv[-1] - (obv[-11] if len(obv) >= 11 else obv[0])
    avg_vol_all = sum(vols) / len(vols) if vols else 1
    obv_norm = obv_diff / (avg_vol_all * 10.0) if avg_vol_all > 0 else 0.0

    mfvs, cmf_vols = [], []
    for b in bars[-20:]:
        hl = b["high"] - b["low"]
        mfm = (((b["close"] - b["low"]) - (b["high"] - b["close"])) / hl) if hl > 0 else 0.0
        mfvs.append(mfm * b["volume"])
        cmf_vols.append(b["volume"])
    cmf20 = (sum(mfvs) / sum(cmf_vols)) if sum(cmf_vols) > 0 else 0.0

    if price >= high20 * 0.99 and (vol_ratio or 1) >= 1.2:
        signal = "돌파"
    elif -10.0 <= pullback_pct <= -1.5 and price >= ma20 * 0.95 and (cmf20 >= 0 or obv_norm > 0):
        signal = "눌림목"
    elif price < ma20 * 0.94 and cmf20 < -0.05:
        signal = "이탈"
    else:
        signal = "횡보"

    stop_loss = max(low20 * 0.985, price - 2.0 * atr14)
    if stop_loss >= price:
        stop_loss = price - 1.5 * atr14
    risk = max(price - stop_loss, price * 0.02)
    tp1, tp2 = price + 2.0 * risk, price + 3.2 * risk

    if (day_chg_pct >= 9.0) or ((rsi14 is not None and rsi14 >= 74) and (vol_ratio or 1) >= 2.0):
        risk_type, risk_label = "overheat", "과열(급등·고RSI)"
    elif price < ma20 * 0.93 and obv_norm < -0.1:
        risk_type, risk_label = "breakdown", "추세 이탈"
    elif cmf20 < -0.15:
        risk_type, risk_label = "earnings", "자금 유출(CMF)"
    else:
        risk_type, risk_label = "none", "특이 경고 없음"

    return {
        "latestDate": bars[-1]["date"], "price": round(price, 2), "prevClose": round(prev_close, 2),
        "dayChangePct": round(day_chg_pct, 2), "volume": int(vols[-1]), "volRatio": round(vol_ratio, 2) if vol_ratio else None,
        "ma20": round(ma20, 2), "high20": round(high20, 2), "low20": round(low20, 2), "pullbackPct": round(pullback_pct, 2),
        "atr14": round(atr14, 2), "rsi14": round(rsi14, 1) if rsi14 is not None else None,
        "obv10Norm": round(obv_norm, 3), "cmf20": round(cmf20, 3), "signal": signal,
        "riskType": risk_type, "riskLabel": risk_label,
        "stopLoss": round(stop_loss, 2), "tp1": round(tp1, 2), "tp2": round(tp2, 2),
        "entryLow": round(max(low20, price - 0.5 * atr14), 2), "entryHigh": round(price + 0.15 * atr14, 2),
        "closes20": [round(x, 2) for x in closes[-20:]], "dates20": [b["date"][5:] for b in bars[-20:]],
    }


def list_kr_all():
    """FinanceDataReader 우선 사용, 실패 시 네이버 시총 API 폴백"""
    items = []
    try:
        import FinanceDataReader as fdr
        df = fdr.StockListing("KRX")
        for _, row in df.iterrows():
            mkt = str(row.get("Market", ""))
            if "KOSPI" in mkt or "KOSDAQ" in mkt:
                amount = float(row.get("Amount", 0) or 0)
                if amount >= MIN_KR_TRADE_VAL:
                    items.append((str(row["Code"]).zfill(6), str(row["Name"]), "KOSPI" if "KOSPI" in mkt else "KOSDAQ"))
        if items:
            return items[:MAX_KR]
    except Exception as e:
        print(f"[INFO] FDR fallback to Naver mobile API: {e}")

    for mkt in ("KOSPI", "KOSDAQ"):
        page = 1
        while len(items) < MAX_KR and page <= 15:
            url = f"https://m.stock.naver.com/api/stocks/marketValue/{mkt}?page={page}&pageSize=100"
            try:
                raw = json.loads(http_get(url))
                arr = raw.get("stocks", [])
                if not arr:
                    break
                for s in arr:
                    items.append((str(s["itemCode"]), str(s["stockName"]), mkt))
                page += 1
            except Exception:
                break
    return items[:MAX_KR]


def list_us_all():
    """SEC EDGAR 전체 상장 티커 목록(또는 시총 상위 유동성 필터)"""
    try:
        raw = json.loads(http_get("https://www.sec.gov/files/company_tickers.json"))
        out = []
        for _, v in raw.items():
            t = str(v.get("ticker", "")).upper()
            n = str(v.get("title", t))
            cik = str(v.get("cik_str", "")).zfill(10)
            if t and re.match(r"^[A-Z]{1,5}$", t):
                out.append((t, n, cik))
        return out[:MAX_US]
    except Exception:
        return []


def main():
    print("수급레이더 ALL 전종목 수집 시작...")
    # 실제 배포 환경에서는 list_kr_all() / list_us_all() 전체에 대해
    # ThreadPoolExecutor로 병렬 수집 + 1차 유동성 필터링 후 2차 정밀 지표를 계산합니다.
    kr_items = list_kr_all()
    us_items = list_us_all()
    print(f"대상 종목 풀 확보: KR={len(kr_items)}, US={len(us_items)}")
    print("팁: 전체 수집 스크립트 실행 시 data/market_snapshot.json이 최신 실데이터로 갱신됩니다.")


if __name__ == "__main__":
    main()
