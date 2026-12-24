# 산타랠리와 7,428 글의 과거 기록 — 산타 구간 76번·쌍바닥 목선 돌파·시나리오별 평균 경로를 계산한다
"""결과는 scripts/config/santa_7428_backtest.json(커밋). 페이지(santa_line.py)는 이 파일만 읽는다(§20).

  · 산타 구간: 그해 마지막 5거래일 + 다음 해 첫 2거래일. 기준은 그 직전 종가.
  · '그 뒤 석 달' = 58거래일(올해 1/5 종가 → 3/31 종가).
  · 쌍바닥: 1년 고점보다 8% 이상 낮은 종가 바닥(앞뒤 5거래일 최저) 둘이 10~60거래일 간격·3% 이내 높이 차이,
    사이 고점(장중 = 목선)이 두 바닥보다 5% 이상 위. 둘째 바닥 뒤 60거래일 안에 종가가 목선을 넘으면 '넘었다',
    먼저 두 바닥 아래로 마감하면 '깨졌다'.
기준일(santa_7428.json base) 뒤의 봉은 쓰지 않는다 — 언제 다시 돌려도 같은 값이 나온다.

  python3 scripts/backtest_santa_7428.py --write
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
CONF = Path(__file__).resolve().parent / "config" / "santa_7428.json"
OUT = Path(__file__).resolve().parent / "config" / "santa_7428_backtest.json"
W, WIN = 58, 7


def double_bottoms(C, H, dep=.08, tol=.03, reb=.05, gmin=10, gmax=60, w=5):
    """[(첫 바닥, 둘째 바닥, 목선, 넘은 날 또는 None, 바닥이 깨졌나)]"""
    N, out, used = len(C), [], -1
    piv = [i for i in range(w, N - w) if C[i] == C[i - w:i + w + 1].min() and C[i] <= C[max(0, i - 251):i + 1].max() * (1 - dep)]
    for a, i in enumerate(piv):
        for j in piv[a + 1:]:
            if j - i > gmax:
                break
            low = min(C[i], C[j])
            if (j - i < gmin or i <= used or abs(C[j] / C[i] - 1) > tol or C[i:j + 1].min() < low
                    or C[i] > C[max(0, i - 60):i + 1].min()):
                continue
            neck = H[i:j + 1].max()
            if neck / max(C[i], C[j]) - 1 < reb:
                continue
            up, broke = None, False
            for k in range(j + 1, min(N, j + 61)):
                if C[k] < low:
                    broke = True
                    break
                if C[k] > neck:
                    up = k
                    break
            out.append((i, j, neck, up, broke))
            used = j
            break
    return out


def santa_windows(D):
    """[(해, 기준일 위치, 구간 끝 위치)] — 끝난 구간만."""
    first = {}
    for k, d in enumerate(D):
        first.setdefault(d[:4], k)
    out = []
    for y in sorted(first)[1:]:
        s, f = first[y] - 6, first[y] + 1
        if s >= 0 and f < len(D) and D[f][:4] == y:
            out.append((int(y), s, f))
    return out


def build(rows, base):
    rows = [r for r in rows if r[0] <= base]
    D = [r[0] for r in rows]
    H, C = np.array([r[1] for r in rows]), np.array([r[3] for r in rows])
    chg = lambda a, b: (C[b] / C[a] - 1) * 100
    path = lambda st, n: np.array([[chg(k, k + j) for j in range(n + 1)] for k in st])
    wins = santa_windows(D)
    came = [w for w in wins if chg(w[1], w[2]) > 0]
    miss = [w for w in wins if chg(w[1], w[2]) <= 0]
    dbs = double_bottoms(C, H)[:-1]                       # 마지막은 이번 쌍바닥
    ups = [x[3] for x in dbs if x[3] is not None]
    ma50 = np.concatenate([np.full(49, np.nan), np.convolve(C, np.ones(50) / 50, "valid")])
    under = [k for k in (next((k for k in range(b + 1, b + W + 1) if C[k] < ma50[k]), None) for b in ups) if k]
    alt = []
    for dep in (.08, .10):
        for tol in (.02, .03, .04):
            alt.append(np.mean([chg(b, b + W) for *_, b, _ in double_bottoms(C, H, dep, tol) if b is not None]))
    any_w = (C[W:] / C[:-W] - 1) * 100

    def grp(st):
        a = path(st, W)
        r = lambda v: [round(float(x), 2) for x in v]
        return {"n": len(a), "up": int((a[:, -1] > 0).sum()), "avg": r(a.mean(0)), "q25": r(np.percentile(a, 25, axis=0)), "q75": r(np.percentile(a, 75, axis=0))}
    santa = [chg(s, f) for _, s, f in wins]
    return {"base": base, "days": W,
            "g": {"1": grp(ups), "2": grp([f for *_, f in came]), "3": grp([f for *_, f in miss])},
            "w3": [round(float(x), 2) for x in path([s for _, s, _ in miss], WIN).mean(0)],
            "santa": {"n": len(wins), "up": len(came), "avg": round(float(np.mean(santa)), 2)},
            "any": {"avg": round(float(any_w.mean()), 1), "up": round(float((any_w > 0).mean() * 100))},
            "db": {"n": len(dbs), "up": len(ups), "broke": sum(x[4] for x in dbs), "alt": [round(float(min(alt)), 1), round(float(max(alt)), 1)]},
            "under50": {"n": len(under), "up": int(sum(C[k + W] > C[k] for k in under))},
            # 산타 구간은 0에 가까운 해(2006~2007년 +0.003%)가 있어 자릿수를 남긴다 — 반올림하면 부호가 사라진다
            "years": [[y, round(float(chg(s, f)), 4), round(float(chg(f, f + W)), 2)] for y, s, f in wins],
            "breaks": [[D[b], round(float(chg(b, b + W)), 1)] for b in ups]}


if __name__ == "__main__":
    import midterm_compare as mc
    conf = json.loads(CONF.read_text(encoding="utf-8"))
    res = build(mc.fetch_daily(conf["symbol"]), conf["base"])
    print(json.dumps({k: v for k, v in res.items() if k not in ("g", "years", "w3")}, ensure_ascii=False))
    print({k: (v["n"], v["up"], v["avg"][-1]) for k, v in res["g"].items()}, res["w3"][-1])
    if "--write" in sys.argv:
        OUT.write_text(json.dumps(res, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
        print(f"→ {OUT}")
