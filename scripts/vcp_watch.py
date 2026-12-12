# VCP(흔들림이 줄어드는 자리) 관찰 목록 — 미너비니 VCP를 일봉 규칙으로 옮긴 돌파 관찰 목록의 두 번째 탭(결정론·LLM 없음)
"""
돌파 관찰 목록(§88)의 'VCP' 탭. breakout_watch.py가 같은 일봉(OHLCV 15개월)으로 부른다.
정의는 2026-11-29 백테스트(docs/plans/2026-11-29-vcp-watch/vcp.py)와 같다 — 바꾸면 그 성적이 이 화면의 근거가 아니게 된다.

추세(그날 종가): 종가 > 200일선 · 200일선이 21거래일 전보다 높음 · 50일선 > 200일선 ·
  52주 고점의 75% 이상 · 52주 저점의 130% 이상.
흔들림: 고가·저가 3% 지그재그로 고점·바닥을 잡는다. 최근 130거래일 안 가장 높은 고점부터 고점→바닥 흔들림이 2번 이상,
  매번 앞의 85% 이하로 얕아지고(처음 40% 이하·마지막 10% 이하), 그 뒤 고점이 첫 고점의 102%를 넘지 않으며,
  지금 가격이 마지막 흔들림 안(바닥 < 종가 < 고점)에 있다.
거래량: 최근 10일 평균 < 50일 평균(쉬는 동안 거래량이 마름).
돌파: 조건을 채운 날로부터 5거래일 안에 마지막 흔들림의 고점(기준선)을 넘은 날. 산 가격 = max(기준선, 그날 시가).
  넘기 전에 저가가 마지막 바닥 아래로 내려가면 무효. 손절선 = 마지막 바닥 × 0.995, 산 가격에서 8%보다 멀면 사지 않는다
  (미너비니의 손절 상한 7~8%, 2026-12-04 — 10%에서 줄임. 같은 시험에서 성적은 거의 같았다).
돌파한 날 거래량(50일 평균 대비 배수)은 기록·표시만 하고 거르지 않는다 — 1.4배 이상만 남기면 2016~ 시험에서
  235건으로 줄고 성적도 나빠졌다(+0.09R vs +0.16R). 150일선 정렬·상대강도 70 이상을 더한 시험도 나빠져 넣지 않았다
  (docs/plans/2026-12-04-vcp-minervini/).
결과: 손절선 이탈 또는 20일 최저가 이탈(산 다음 날부터)로 끝난다. 돌파한 날 저가가 손절선 아래면 그날 손절로 본다.
"""
from __future__ import annotations

import numpy as np

ZIGZAG = 0.03
BASE_DAYS = 130
MAX_FIRST = 0.40
MAX_LAST = 0.10
SHRINK = 0.85
MAX_STOP = 0.08
STOP_PAD = 0.995
WINDOW = 5
LOOKBACK = 60
SHOW_ENDED = 5


def market_up_series(spy_close):
    """SPY 종가 시계열 → 그날 '상승 국면'(종가 > 200일선 · 50일선 > 200일선) 여부. 200일선이 없는 날은 False."""
    s50, s200 = spy_close.rolling(50).mean(), spy_close.rolling(200).mean()
    return ((spy_close > s200) & (s50 > s200)).fillna(False)


def market_state(spy_close, session) -> dict | None:
    """직전 정규장(session) 종가 기준 시장 국면. 그날 SPY 봉이 없거나 200일선이 아직 없으면 None(표시하지 않는다)."""
    import pandas as pd
    s = spy_close.dropna()
    s = s[s.index <= pd.Timestamp(session)]
    if len(s) < 200 or s.index[-1] != pd.Timestamp(session):
        return None
    s50, s200 = s.rolling(50).mean().iloc[-1], s.rolling(200).mean().iloc[-1]
    c = float(s.iloc[-1])
    return {"up": bool(c > s200 and s50 > s200), "close": round(c, 2), "ma50": round(float(s50), 2),
            "ma200": round(float(s200), 2), "above200": bool(c > s200), "cross": bool(s50 > s200)}


def frames(H, L, C, V):
    """날짜 × 종목 DataFrame에서 추세 조건·거래량 마름·20일 최저가(전날까지)."""
    s50, s200 = C.rolling(50).mean(), C.rolling(200).mean()
    trend = ((C > s200) & (s200 > s200.shift(21)) & (s50 > s200)
             & (C >= H.rolling(252).max() * 0.75) & (C >= L.rolling(252).min() * 1.3))
    dry = V.rolling(10).mean() < V.rolling(50).mean()
    return trend, dry, L.rolling(20).min().shift(1), V.rolling(50).mean()


def signal_at(piv: list, up: bool, ext: float, exi: int, i: int, c_i: float):
    """i일 종가로 VCP 조건을 채우면 {pivot, floor, dep}, 아니면 None. piv = 확정된 지그재그 꼭짓점 [(H|L, 날, 값)]."""
    P = [p for p in piv if p[1] >= i - BASE_DAYS]
    hs = [k for k, p in enumerate(P) if p[0] == "H"]
    if not hs:
        return None
    k0 = max(hs, key=lambda k: P[k][2])
    seq = P[k0:]
    if not up:
        seq = seq + [("L", exi, ext)]                 # 진행 중인 흔들림
    if seq[-1][0] != "L" or i - seq[0][1] < 15:
        return None
    pairs = [(seq[m][2], seq[m + 1][2]) for m in range(0, len(seq) - 1, 2)
             if seq[m][0] == "H" and seq[m + 1][0] == "L"]
    if len(pairs) < 2:
        return None
    dep = [(a - b) / a for a, b in pairs]
    if dep[0] > MAX_FIRST or dep[-1] > MAX_LAST or any(dep[m + 1] > dep[m] * SHRINK for m in range(len(dep) - 1)):
        return None
    if any(a > pairs[0][0] * 1.02 for a, _ in pairs[1:]):
        return None
    pivot, floor = pairs[-1]
    if not (floor < c_i < pivot):
        return None
    return {"pivot": pivot, "floor": floor, "dep": [round(x * 100, 1) for x in dep]}


def scan(o, h, l, c, v, trend, dry, lo20, v50, I: int, min_volx=None):
    """한 종목 배열(0..I) — 돌파 기록과 아직 넘지 않은 마지막 조건(기다리는 중)."""
    sigs, piv, up, ext, exi = [], [], True, 0.0, 0
    for i in range(1, I + 1):
        if np.isnan(h[i]):
            continue
        if up:
            if h[i] > ext:
                ext, exi = h[i], i
            elif l[i] <= ext * (1 - ZIGZAG):
                piv.append(("H", exi, ext)); up = False; ext, exi = l[i], i
        else:
            if l[i] < ext:
                ext, exi = l[i], i
            elif h[i] >= ext * (1 + ZIGZAG):
                piv.append(("L", exi, ext)); up = True; ext, exi = h[i], i
        if trend[i] and dry[i]:
            s = signal_at(piv, up, ext, exi, i, c[i])
            if s:
                sigs.append(dict(s, i=i))
    trades, pending, busy = [], None, -1
    for s in sigs:
        i = s["i"]
        if i <= busy:
            continue
        hit = None
        for j in range(i + 1, min(i + WINDOW + 1, I + 1)):
            if l[j] < s["floor"]:
                break
            if h[j] > s["pivot"]:
                hit = j
                break
        if hit is None:
            if i >= I - WINDOW + 1 and not (l[i + 1:I + 1] < s["floor"]).any() and not (h[i + 1:I + 1] > s["pivot"]).any():
                pending = s
            continue
        j = hit
        ent, stop = max(s["pivot"], o[j]), s["floor"] * STOP_PAD
        if (ent - stop) / ent > MAX_STOP:
            continue
        volx = (v[j] / v50[j - 1]) if v50[j - 1] else None
        if min_volx is not None and not (volx is not None and volx >= min_volx):
            continue
        state, ex_i, ex = "live", None, None
        if l[j] <= stop:
            state, ex_i, ex = "stop", j, stop
        else:
            for k in range(j + 1, I + 1):
                if l[k] <= stop:
                    state, ex_i, ex = "stop", k, min(o[k], stop); break
                if l[k] < lo20[k]:
                    state, ex_i, ex = "exit", k, min(o[k], lo20[k]); break
        trades.append(dict(s, j=j, entry=ent, stop=stop, state=state, ex_i=ex_i, ex=ex, volx=volx))
        busy = ex_i if ex_i is not None else I + 1
    if pending and any(t["state"] == "live" or t["j"] >= pending["i"] for t in trades):
        pending = None
    return trades, pending


def compute(O, H, L, C, V, session) -> dict | None:
    """직전 정규장(session)까지의 OHLCV로 VCP 탭의 오늘 돌파·기다림·결과. 그날 봉이 없으면 None."""
    import pandas as pd
    ts = pd.Timestamp(session)
    keep = [d <= ts for d in C.index]
    O, H, L, C, V = O[keep], H[keep], L[keep], C[keep], V[keep]
    if not len(C) or C.index[-1] != ts:
        return None
    trend, dry, lo20, v50 = frames(H, L, C, V)
    I = len(C) - 1
    days = [d.date().isoformat() for d in C.index]
    today, wait, track = [], [], []
    for t in C.columns:
        o, h, l, c, v = (x[t].to_numpy(dtype=float) for x in (O, H, L, C, V))
        if np.isnan(c[I]):
            continue
        trades, pending = scan(o, h, l, c, v, trend[t].to_numpy(), dry[t].to_numpy(),
                               lo20[t].to_numpy(dtype=float), v50[t].to_numpy(dtype=float), I)
        for r in trades:
            cur = r["ex"] if r["ex"] is not None else c[I]
            row = {"t": t, "pivot": round(r["pivot"], 2), "entry": round(r["entry"], 2), "stop": round(r["stop"], 2),
                   "dep": r["dep"], "volx": round(r["volx"], 1) if r["volx"] else None}
            if r["j"] == I and r["state"] == "live":
                today.append(dict(row, close=round(c[I], 2), chg=round((c[I] / c[I - 1] - 1) * 100, 2),
                                  open=round(o[I], 2)))
            elif r["j"] >= I - LOOKBACK and (r["state"] == "live" or I - r["ex_i"] <= SHOW_ENDED):
                track.append(dict(row, **{"from": days[r["j"]], "state": r["state"],
                                          "days": (r["ex_i"] if r["ex_i"] is not None else I) - r["j"],
                                          "pct": round((cur / r["entry"] - 1) * 100, 1),
                                          # 진행 중인 종목이 끝나는 선까지 남은 거리용(2026-12-12) — 다음 거래일에 볼 20일 최저가
                                          "low20": round(float(np.nanmin(l[max(I - 19, 0):I + 1])), 2), "close": round(c[I], 2)}))
        if pending and (1 - pending["floor"] * STOP_PAD / pending["pivot"]) > MAX_STOP:
            pending = None                            # 넘어도 손절선이 너무 멀어 사지 않을 종목은 기다림에 두지 않는다
        if pending:
            stop = pending["floor"] * STOP_PAD
            wait.append({"t": t, "close": round(c[I], 2), "pivot": round(pending["pivot"], 2), "stop": round(stop, 2),
                         "to_pivot": round((pending["pivot"] / c[I] - 1) * 100, 1),
                         "stop_pct": round((1 - stop / pending["pivot"]) * 100, 1), "dep": pending["dep"],
                         "since": days[pending["i"]]})
    wait.sort(key=lambda r: r["to_pivot"])
    track.sort(key=lambda r: r["from"], reverse=True)
    return {"asof": days[I], "today": today, "wait": wait, "track": track}
