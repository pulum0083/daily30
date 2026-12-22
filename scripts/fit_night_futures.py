# 하이퍼리퀴드 밤사이 선물(전날 15:30 → 07:25)이 코스피 시초가 방향을 지금 계산식보다 잘 맞히는지 재는 시험
"""python3 scripts/fit_night_futures.py            재보기만(약 1분, 네트워크 — 하이퍼리퀴드·네이버·야후)
   python3 scripts/fit_night_futures.py --write    결과를 scripts/config/kospi_night_prior.json에도 쓴다(방법론 페이지가 읽는다)
확률 계수는 leading_signal.NIGHT_A·NIGHT_B에 손으로 옮긴다 — 다시 재는 것만으로 예측식이 바뀌지 않게.

봉 간격마다 볼 수 있는 기간이 다르다(원천이 최근 5,000개만 준다).
  2시간봉  2026-02~   기준 15:00(장 마감 30분 전)  — 가장 길지만 기준 시각이 어긋난다
  1시간봉  2026-05-29~ 기준 16:00(마감 30분 뒤)
  30분봉   2026-09-10~ 기준 정확히 15:30
현재 값은 모두 07:25 전에 끝난 봉만 쓴다(미래 정보 없음). 미국장 식은 leading_signal의 가중치 그대로이고,
나스닥 선물(nq)의 07:25 과거값은 되살릴 수 없어 빠진다.
"""
import json, sys, time, urllib.request, warnings
from datetime import datetime, timedelta, timezone
from pathlib import Path
import numpy as np
import pandas as pd
warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parent))
from concurrent.futures import ThreadPoolExecutor
from fit_after_hours_signal import after_hours_drift
from fit_open_gap_prior import load_dataset, score
from leading_signal import AH_TICKERS, NIGHT_COINS as COINS, PROB_A, PROB_B, SIGNAL_WEIGHTS

KST = timezone(timedelta(hours=9))
OUT_PATH = Path(__file__).resolve().parent / "config" / "kospi_night_prior.json"
IV = {"2h": (7200, (15, 0)), "1h": (3600, (16, 0)), "30m": (1800, (15, 30))}


def candles(a):
    coin, iv = a
    now = int(time.time() * 1000)
    body = json.dumps({"type": "candleSnapshot", "req": {"coin": f"xyz:{coin}", "interval": iv, "startTime": now - 400 * 86400000, "endTime": now}}).encode()
    r = json.load(urllib.request.urlopen(urllib.request.Request("https://api.hyperliquid.xyz/info", data=body, headers={"Content-Type": "application/json"}), timeout=40))
    return a, np.array([c["t"] / 1000 + IV[iv][0] for c in r]), np.array([float(c["c"]) for c in r])


def main():
    m = load_dataset()
    m["prev"] = m.kdate.shift(1)
    m = m[m.kdate >= "2026-02-20"].reset_index(drop=True)
    ah = [after_hours_drift(t, m.kdate, m.us_date) for t in AH_TICKERS]      # yfinance는 동시에 부르면 종목 값이 섞인다 — 차례로 받는다
    m["ai_ah"] = pd.concat(ah, axis=1).mean(axis=1).fillna(0)
    m["now"] = score(m, SIGNAL_WEIGHTS)
    assert m.ai_ah.abs().max() < 20, "시간외 값이 이상하다"
    with ThreadPoolExecutor(3) as ex:
        C = {a: (te, v) for a, te, v in ex.map(candles, [(c, iv) for c in COINS for iv in IV])}
    at = lambda d, h, mi: datetime(d.year, d.month, d.day, h, mi, tzinfo=KST).timestamp()
    for (c, iv), (te, v) in C.items():
        out = []
        for d, p in zip(m.kdate, m["prev"]):
            pick = lambda t: np.where((te <= t + 1) & (te > t - 9000))[0]
            a, n = pick(at(p, *IV[iv][1])), pick(at(d, 7, 25))
            out.append((v[n[-1]] / v[a[-1]] - 1) * 100 if len(a) and len(n) else np.nan)
        m[f"{c}_{iv}"] = out
    y = (m.gap > 0).to_numpy()
    p_now = 1 / (1 + np.exp(-(PROB_A + PROB_B * m.now)))
    res = {}
    for iv in IV:
        cols = [f"{c}_{iv}" for c in COINS]
        k = m[cols].notna().all(axis=1).to_numpy()
        avg = m[cols].mean(axis=1)
        half = m.kdate[k].iloc[k.sum() // 2]
        print(f"\n[{iv}] {k.sum()}일 {m.kdate[k].min().date()}~{m.kdate[k].max().date()} (앞/뒤 가름 {half.date()}) · 위로 열림 {y[k].mean() * 100:.0f}%")
        for name, s in {"지금 식": p_now - .5, **{c: m[f'{c}_{iv}'] for c in COINS}, "넷 평균": avg}.items():
            hit = lambda q: f"{int(((np.asarray(s) > 0) == y)[q].sum())}/{int(q.sum())} {((np.asarray(s) > 0) == y)[q].mean() * 100:.1f}%"
            f, b = k & (m.kdate < half).to_numpy(), k & (m.kdate >= half).to_numpy()
            print(f"  {name:6s} 전체 {hit(k)} · 앞 {hit(f)} · 뒤 {hit(b)} · 갭 상관 {np.corrcoef(np.asarray(s, float)[k], m.gap[k])[0, 1]:.2f}")
        dis = k & ((np.asarray(avg) > 0) != (np.asarray(p_now) > .5))
        ok_n, ok_u = (np.asarray(avg) > 0) == y, (np.asarray(p_now) > .5) == y
        res[iv] = {"days": int(k.sum()), "data_from": str(m.kdate[k].min().date()), "data_through": str(m.kdate[k].max().date()),
                   "hit_pct": round(ok_n[k].mean() * 100, 1), "us_hit_pct": round(ok_u[k].mean() * 100, 1), "base_up_pct": round(y[k].mean() * 100, 1),
                   "split_days": int(dis.sum()), "split_night": int(ok_n[dis].sum()), "split_us": int(ok_u[dis].sum())}
        print(f"  둘이 갈린 날 {dis.sum()}일 — 넷 평균이 맞음 {int(((np.asarray(avg) > 0) == y)[dis].sum())}, 지금 식이 맞음 {int(((np.asarray(p_now) > .5) == y)[dis].sum())}")
    # 확률식 — 1시간봉으로 앞 절반에서 맞춰 뒤 절반에 검증(반대로도)
    k = m[[f"{c}_1h" for c in COINS]].notna().all(axis=1).to_numpy()
    x, yy = m.loc[k, [f"{c}_1h" for c in COINS]].mean(axis=1).to_numpy(), y[k]
    def fit(x, t):
        w = np.zeros(2); X = np.c_[np.ones(len(x)), x]
        for _ in range(50):
            q = 1 / (1 + np.exp(-X @ w)); w -= np.linalg.solve((X * (q * (1 - q))[:, None]).T @ X + np.eye(2) * 1e-3, X.T @ (q - t))
        return w
    h = len(x) // 2
    brier = lambda w, x, t: np.mean((1 / (1 + np.exp(-(w[0] + w[1] * x))) - t) ** 2)
    pn = np.asarray(p_now)[k]
    print("\n확률(넷 평균 1시간봉) 계수 전체", fit(x, yy).round(3), "앞", fit(x[:h], yy[:h]).round(3), "뒤", fit(x[h:], yy[h:]).round(3))
    print("Brier(낮을수록 좋음) 뒤 절반 검증 %.3f (지금 식 %.3f) · 앞 절반 검증 %.3f (지금 식 %.3f)" % (brier(fit(x[:h], yy[:h]), x[h:], yy[h:]), np.mean((pn[h:] - yy[h:]) ** 2), brier(fit(x[h:], yy[h:]), x[:h], yy[:h]), np.mean((pn[:h] - yy[:h]) ** 2)))
    w = fit(x, yy)
    q = 1 / (1 + np.exp(-(w[0] + w[1] * x)))
    calib = []
    for lo, hi in ((0, .2), (.2, .4), (.4, .6), (.6, .8), (.8, 1.01)):
        z = (q >= lo) & (q < hi)
        if z.any():
            calib.append({"lo": lo, "hi": min(hi, 1), "days": int(z.sum()), "actual_up_pct": round(yy[z].mean() * 100)})
        print(f"  예측 {lo:.0%}~{min(hi, 1):.0%}: {z.sum()}일, 실제 위로 열림 {yy[z].mean() * 100 if z.any() else float('nan'):.0f}%")

    if "--write" in sys.argv:
        OUT_PATH.write_text(json.dumps({"a": round(float(w[0]), 3), "b": round(float(w[1]), 3), **{f"h{i}": r for i, r in res.items()}, "calib": calib},
                                       ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print("→", OUT_PATH)


if __name__ == "__main__":
    main()
