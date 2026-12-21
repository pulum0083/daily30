# 나스닥 100 베어 마켓 전후 비교 — 지난 하락장을 고점·−20% 날에 맞춰 겹치고 지금 하락을 data/ndx_bear.json에 쓴다
"""
/stocks/ndx-bear/ 상세 페이지와 종목 홈 '장기 신호' 둘째 줄의 원천(2026-12-01 사용자 결정,
시안 docs/prototypes/2026-12-01-ndx-bear.html — S&P 500 200일선 줄을 대체).
숫자는 전부 야후 ^NDX 일봉 종가다(§0). 기준은 직전 미국장 종가(session_label.prev_us_session)이고,
그 날짜 봉이 없으면 파일을 쓰지 않는다(§45). LLM 없음.

정의(바꾸면 페이지 문장·평균이 함께 바뀐다)
  · 하락장: 그때까지의 고점에서 종가가 20% 넘게 빠진 때. 바닥에서 20% 넘게 오르면 끝으로 본다.
  · 앞 하락장 바닥 뒤 252거래일 안에 다시 −20%면 같은 하락장으로 묶는다(2000~2002·2008·2022).
  · 경기 침체: 미국 NBER 판정. 고점 ~ −20% 날 뒤 252거래일 사이에 겹치면 '경기 침체 때'.

  python3 scripts/ndx_bear.py --date 2026-12-01     # KST 날짜 → 직전 미국장(11/30) 기준
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from session_label import prev_us_session  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "ndx_bear.json"

# NBER 경기 침체(정점 달 ~ 저점 달). 새 판정이 나오면 여기에 더한다.
NBER = (("1990-07-01", "1991-03-31"), ("2001-03-01", "2001-11-30"),
        ("2007-12-01", "2009-06-30"), ("2020-02-01", "2020-04-30"))
MERGE = 252      # 바닥 뒤 이 거래일 안에 다시 −20%면 같은 하락장
NA = 260         # 고점 기준 경로 길이(0~259)
PRE, POST = 60, 200   # −20% 날 기준 경로(−60 ~ +200)


def episodes(d: list, c: list) -> list:
    """스윙 방식 하락장 목록. 끝나지 않은 하락장은 open=True."""
    eps, rm, rmi, inb = [], c[0], 0, False
    hit = tr = tri = 0
    for i, v in enumerate(c):
        if not inb:
            if v > rm:
                rm, rmi = v, i
            if v <= rm * 0.8:
                inb, hit, tr, tri = True, i, v, i
        else:
            if v < tr:
                tr, tri = v, i
            if v >= tr * 1.2:
                eps.append({"pi": rmi, "hi": hit, "ti": tri})
                inb, rm, rmi = False, v, i
    if inb:
        eps.append({"pi": rmi, "hi": hit, "ti": tri, "open": True})
    return eps


def merged(eps: list) -> list:
    keep, last = [], -10 ** 9
    for e in eps:
        if keep and e["hi"] - last < MERGE:
            last = max(last, e["ti"])
            keep[-1]["ti2"] = max(keep[-1].get("ti2", keep[-1]["ti"]), e["ti"])
            keep[-1]["open"] = e.get("open", False)
            continue
        keep.append(dict(e))
        last = e["ti"]
    return keep


def _avg(paths: list, n: int) -> list:
    out = []
    for k in range(n):
        v = [p[k] for p in paths if k < len(p) and p[k] is not None]
        out.append(round(sum(v) / len(v), 2) if v else None)
    return out


def build(rows: list, session: str) -> dict | None:
    rows = [r for r in rows if r[0] <= session]
    if not rows or rows[-1][0] != session:
        print(f"[ndx_bear] ^NDX {session} 종가 없음(마지막 {rows[-1][0] if rows else '-'}) — 쓰지 않는다", file=sys.stderr)
        return None
    d, c = [r[0] for r in rows], [r[1] for r in rows]
    past = []
    for e in merged(episodes(d, c)):
        if e.get("open"):
            continue   # 끝나지 않은 하락장은 평균에 넣지 않는다
        pi, hi = e["pi"], e["hi"]
        end = d[min(hi + MERGE, len(d) - 1)]
        rec = next((j for j in range(e["ti"], len(c)) if c[j] >= c[pi]), None)
        ppath = [round((c[j] / c[pi] - 1) * 100, 2) for j in range(pi, min(len(c), pi + NA))]
        past.append({
            "peak": d[pi], "hit": d[hi],
            "recession": any(not (b < d[pi] or a > end) for a, b in NBER),
            "days20": hi - pi,
            "mdd": round((min(c[pi:pi + 390]) / c[pi] - 1) * 100, 1),
            "ret1y": round((c[hi + 252] / c[hi] - 1) * 100, 1) if hi + 252 < len(c) else None,
            "recover_days": (rec - pi) if rec else None,
            "ppath": ppath,
            "bpath": [round((c[j] / c[hi] - 1) * 100, 2) for j in range(hi - PRE, min(len(c), hi + POST + 1))] if hi >= PRE else None,
        })
    if not past:
        return None
    groups = {"all": past, "rec": [p for p in past if p["recession"]], "non": [p for p in past if not p["recession"]]}
    A = {k: _avg([p["ppath"] for p in g], NA) for k, g in groups.items()}
    B = {k: _avg([p["bpath"] for p in g if p["bpath"]], PRE + POST + 1) for k, g in groups.items()}
    rmi = max(range(len(c)), key=lambda i: (c[i], i))
    cur = {"peak": d[rmi], "last": d[-1], "days": len(c) - 1 - rmi, "dates": d[rmi:],
           "ppath": [round((c[j] / c[rmi] - 1) * 100, 2) for j in range(rmi, len(c))]}
    return {"asof": session, "past": past, "A": A, "B": B, "cur": cur}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", help="KST 날짜(YYYY-MM-DD). 직전 미국장 종가를 쓴다")
    args = ap.parse_args()
    sess = prev_us_session(date.fromisoformat(args.date) if args.date else date.today())
    if sess is None:
        return 1
    import midterm_compare as mc
    try:
        rows = [(r[0], r[3]) for r in mc.fetch_daily("^NDX")]
    except Exception as e:
        print(f"[ndx_bear] ^NDX 받기 실패({e})", file=sys.stderr)
        return 1
    data = build(rows, sess.isoformat())
    if not data:
        return 1
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, ensure_ascii=False) + "\n", encoding="utf-8")
    cu = data["cur"]
    print(f"[ndx_bear] {data['asof']} · 고점 {cu['peak']} 뒤 {cu['days']}거래일 {cu['ppath'][-1]:+.2f}% · 지난 하락장 {len(data['past'])}번")
    return 0


if __name__ == "__main__":
    sys.exit(main())


# ── 페이지 컨텍스트(/stocks/ndx-bear/) — 그래프는 HTML 문자열로 만든다(SVG는 늘려 그리고 글자는 HTML, 사이트 규칙) ──
EVENTS_PATH = Path(__file__).resolve().parent / "config" / "ndx_bear_events.json"
COL = {"non": "#D9508A", "all": "#21A39F", "rec": "#4A5BD8"}
NAMES = (("non", "침체 없던 때"), ("all", "전체 평균"), ("rec", "경기 침체 때"))
W, H = 1000, 300


def mn(s: str) -> str:
    return s.replace("-", "−")


def pct1(v: float) -> str:
    return mn(f"{v:+.1f}") if round(v, 1) else "0.0"


def md(s: str) -> str:
    d = date.fromisoformat(s)
    return f"{d.month}/{d.day}"


def ymd(s: str) -> str:
    d = date.fromisoformat(s)
    return f"{d.year}.{d.month}.{d.day}"


def _poly(vals: list, n: int, lo: float, hi: float) -> str:
    return " ".join(f"{k / n * W:.1f},{(hi - v) / (hi - lo) * H:.1f}" for k, v in enumerate(vals) if v is not None and k <= n)


def _spread(items: list, gap: float = 7.5) -> list:
    """끝 이름표가 서로 겹치지 않게 아래로 민다(세로 % 기준)."""
    items = sorted(items, key=lambda t: t[0])
    for i in range(1, len(items)):
        if items[i][0] - items[i - 1][0] < gap:
            items[i] = (items[i - 1][0] + gap,) + items[i][1:]
    over = items[-1][0] - 100
    return [(t[0] - over,) + t[1:] for t in items] if over > 0 else items


def _ends(avgs: dict, idx: int, lo: float, hi: float) -> str:
    items = [((hi - avgs[k][idx]) / (hi - lo) * 100, k, nm, avgs[k][idx]) for k, nm in NAMES if avgs[k][idx] is not None]
    return "".join(f'<span class="nb-el" style="top:{t:.2f}%;color:{COL[k]}">{nm} {mn(f"{v:+.0f}")}%</span>'
                   for t, k, nm, v in _spread(items)) if items else ""


def _grid(lo: int, hi: int, step: int) -> tuple:
    s = ax = ""
    for v in range(lo, hi + 1, step):
        y = (hi - v) / (hi - lo)
        s += f'<line x1="0" x2="{W}" y1="{y * H:.1f}" y2="{y * H:.1f}" class="{"z" if v == 0 else "g"}"/>'
        ax += f'<span class="nb-ax" style="top:{y * 100:.2f}%">{mn(f"{v:+d}") + "%" if v else "0"}</span>'
    return s, ax


def chart_peak(A: dict, cur: dict, evs: list, na: int, lo: int, hi: int, step: int, xts: tuple) -> str:
    """고점 = 0일. 지난 하락장 평균 세 선 + 이번 선 + 사건 번호."""
    g, ax = _grid(lo, hi, step)
    y20 = (hi + 20) / (hi - lo)
    s = f'<svg viewBox="0 0 {W} {H}" preserveAspectRatio="none">{g}<line x1="0" x2="{W}" y1="{y20 * H:.1f}" y2="{y20 * H:.1f}" class="b20"/>'
    for k, _nm in NAMES:
        s += f'<polyline points="{_poly(A[k][:na + 1], na, lo, hi)}" style="stroke:{COL[k]}" class="ln"/>'
    s += f'<polyline points="{_poly(cur["ppath"][:na + 1], na, lo, hi)}" class="ln cur"/></svg>'
    for e in evs:
        if e["k"] is not None and 0 <= e["k"] <= na:
            x = e["k"] / na * 100
            s += f'<span class="nb-evl" style="left:{x:.2f}%"></span><b class="nb-evn" style="left:{x:.2f}%" data-n="{e["n"]}">{e["n"]}</b>'
    s += f'<span class="nb-b20l" style="top:{y20 * 100:.2f}%">−20% 베어 마켓 선</span>'
    n = len(cur["ppath"]) - 1
    if n <= na:
        cx, cy = n / na * 100, (hi - cur["ppath"][-1]) / (hi - lo) * 100
        s += (f'<i class="nb-dot" style="left:{cx:.2f}%;top:{cy:.2f}%"></i>'
              f'<span class="nb-dl{" l" if cx > 70 else ""}" style="left:{cx:.2f}%;top:{cy:.2f}%">지금 {pct1(cur["ppath"][-1])}%</span>')
    s += _ends(A, na, lo, hi)
    xt = "".join(f'<span style="left:{d / na * 100:.2f}%">{d}</span>' for d in xts)
    return f'<div class="nb-plot">{ax}<div class="nb-in">{s}</div></div><div class="nb-xt">{xt}</div>'


def chart_hit(B: dict, cur_b: list | None) -> str:
    """블룸버그 방식 — −20%에 닿은 날 = 0일, 그날 종가 = 0%. 이번이 아직 −20% 전이면 이번 선이 없다."""
    lo, hi, n = -25, 40, PRE + POST
    # 눈금은 −20~+40이고 그림 범위는 −25~+40이다
    g = ""
    ax = ""
    for v in range(-20, 41, 10):
        y = (hi - v) / (hi - lo)
        g += f'<line x1="0" x2="{W}" y1="{y * H:.1f}" y2="{y * H:.1f}" class="{"z" if v == 0 else "g"}"/>'
        ax += f'<span class="nb-ax" style="top:{y * 100:.2f}%">{mn(f"{v:+d}") + "%" if v else "0"}</span>'
    x0 = PRE / n
    s = f'<svg viewBox="0 0 {W} {H}" preserveAspectRatio="none">{g}<line x1="{x0 * W:.1f}" x2="{x0 * W:.1f}" y1="0" y2="{H}" class="vd"/>'
    for k, _nm in NAMES:
        s += f'<polyline points="{_poly(B[k], n, lo, hi)}" style="stroke:{COL[k]}" class="ln"/>'
    if cur_b:
        s += f'<polyline points="{_poly(cur_b, n, lo, hi)}" class="ln cur"/>'
    s += f'</svg><span class="nb-vl" style="left:{x0 * 100:.2f}%">고점 대비 −20% 날</span>' + _ends(B, n, lo, hi)
    xt = "".join(f'<span style="left:{(d + PRE) / n * 100:.2f}%">{mn(f"{d:+d}") if d else "0"}</span>' for d in (-60, -30, 0, 30, 60, 90, 120, 150, 200))
    return f'<div class="nb-plot">{ax}<div class="nb-in">{s}</div></div><div class="nb-xt">{xt}</div>'


def load_events() -> list:
    try:
        return json.loads(EVENTS_PATH.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"[ndx_bear] 사건 목록 없음({e})", file=sys.stderr)
        return []


def event_list(cur: dict, events: list) -> list:
    """이번 하락에서 지나온 일 — 고점·가장 낮은 종가는 일봉에서 계산하고, 나머지는 설정 파일의 확인된 사건(고점 뒤만)."""
    dates, pp = cur["dates"], cur["ppath"]
    rows = [{"date": cur["peak"], "t": "나스닥 100 고점", "sub": f"{ymd(cur['peak'])} 종가"}]
    if len(pp) > 1:
        di = min(range(len(pp)), key=lambda k: (pp[k], -k))
        if di > 0:
            gap = round(pp[di] + 20, 1)
            sub = (f"−20%까지 {gap}%p 남기고 멈춤" if gap > 0 and di < len(pp) - 1 else
                   "지금이 이번 하락의 가장 낮은 종가예요" if di == len(pp) - 1 else "")
            rows.append({"date": dates[di], "t": "이번 하락의 가장 낮은 종가", "sub": sub})
    for e in events:
        if e.get("date", "") > cur["peak"]:
            rows.append({"date": e["date"], "t": e["t"], "sub": e.get("sub") or ""})
    rows.sort(key=lambda r: r["date"])
    out = []
    for i, r in enumerate(rows, 1):
        k = dates.index(r["date"]) if r["date"] in dates else None
        done = r["date"] <= cur["last"]
        out.append({"n": i, "md": md(r["date"]), "t": r["t"], "sub": r["sub"] if done else (r["sub"] or "예정"),
                    "done": done, "k": k, "v": pct1(pp[k]) + "%" if k is not None else ""})
    return out


def _sg0(v) -> str | None:
    return None if v is None else mn(f"{v:+.0f}")


def _recover(d) -> str:
    if not d:
        return "—"
    return f"{d}일" if d < 1000 else f"약 {round(d / 252, 1)}년"


def context(data: dict, events: list | None = None) -> dict:
    past, A, B, cur = data["past"], data["A"], data["B"], data["cur"]
    pp = cur["ppath"]
    now, deep_i = pp[-1], min(range(len(pp)), key=lambda k: (pp[k], -k))
    deep = pp[deep_i]
    evs = event_list(cur, load_events() if events is None else events)
    # 이번이 −20%에 닿았으면 블룸버그 방식 그림에도 이번 선을 그린다
    hit = next((k for k, v in enumerate(pp) if v <= -20), None)
    cur_b = None
    if hit is not None:
        base = 1 + pp[hit] / 100
        cur_b = [None] * PRE + [round(((1 + v / 100) / base - 1) * 100, 2) for v in pp[hit:]]
        lead = pp[max(0, hit - PRE):hit]
        cur_b[PRE - len(lead):PRE] = [round(((1 + v / 100) / base - 1) * 100, 2) for v in lead]
    n_rec = sum(p["recession"] for p in past)
    tbl = [{"y": p["peak"][:4], "peak": ymd(p["peak"]), "rec": p["recession"], "days20": p["days20"], "mdd": f"{p['mdd']:.0f}".replace("-", "−") + "%",
            "r1": None if p["ret1y"] is None else mn(f"{p['ret1y']:+.0f}") + "%", "r1up": (p["ret1y"] or 0) > 0,
            "recover": _recover(p["recover_days"])} for p in sorted(past, key=lambda p: p["peak"], reverse=True)]
    tip = {"A": {k: [None if v is None else round(v, 1) for v in A[k][:251]] for k in A},
           "B": {k: [None if v is None else round(v, 1) for v in B[k]] for k in B},
           "cur": [round(v, 1) for v in pp], "dates": cur["dates"],
           "curB": None if cur_b is None else [None if v is None else round(v, 1) for v in cur_b]}
    in_bear = deep <= -20
    if now <= -20:
        state = "지금은 <b>베어 마켓 안</b>이에요."
    elif in_bear:
        state = f"{md(cur['dates'][deep_i])}에 {pct1(deep)}%까지 빠져 베어 마켓에 들어갔다가 지금은 {pct1(now)}%예요."
    elif now < -15:   # '문턱 앞'은 지금 자리로만 말한다(2026-12-21 — 바닥에서 되돌아온 뒤에도 '지금은 문턱 앞'이라고 했다)
        state = "지금은 <b>베어 마켓 문턱 앞</b>이에요. 고점 뒤 가장 낮은 자리예요." if deep_i == len(pp) - 1 \
            else f"지금은 <b>베어 마켓 문턱 앞</b>이에요. {md(cur['dates'][deep_i])}엔 {pct1(deep)}%까지 내려갔어요."
    elif deep < -15:
        state = (f"{md(cur['dates'][deep_i])}에 {pct1(deep)}%까지 빠져 베어 마켓 기준(−20%)을 "
                 f"{round(deep + 20, 1):.1f}%p 앞두고 되돌아섰어요. 지금은 <b>고점에서 {pct1(now)}%</b>예요.")
    elif cur["days"] == 0:
        state = "지금 나스닥 100은 <b>고점</b>이에요."
    else:
        state = f"지금은 고점에서 {pct1(now)}% 아래예요. 베어 마켓(−20%)과는 거리가 있어요."
    return {"nb": {
        "asof": data["asof"], "last_md": md(cur["last"]), "peak": ymd(cur["peak"]), "peak_md": md(cur["peak"]),
        "days": cur["days"], "now": pct1(now), "deep": pct1(deep), "deep_md": md(cur["dates"][deep_i]),
        "gap20": f"{round(deep + 20, 1):.1f}" if deep > -20 else None,
        "now_x": f"{(25 - min(abs(now), 25)) / 25 * 100:.1f}", "deep_x": f"{(25 - min(abs(deep), 25)) / 25 * 100:.1f}",   # 왼쪽 −25% → 오른쪽 고점 0(2026-12-02 사용자 결정)
        "avg20": round(sum(p["days20"] for p in past) / len(past)),
        "a_rec": _sg0(A["rec"][250]), "a_non": _sg0(A["non"][250]), "state": state,
        "n": len(past), "n_rec": n_rec, "n_non": len(past) - n_rec, "has_cur_b": cur_b is not None,
        "chart_r": chart_peak(A, cur, evs, 60, -25, 5, 5, (0, 10, 20, 30, 40, 50, 60)),
        "chart_a": chart_peak(A, cur, evs, 250, -30, 10, 10, (0, 50, 100, 150, 200, 250)),
        "chart_b": chart_hit(B, cur_b), "events": evs, "table": tbl, "tip": json.dumps(tip, ensure_ascii=False, separators=(",", ":")),
    }}


def home(data: dict) -> dict:
    """종목 홈 '장기 신호' 줄용 작은 파일 — 페이지와 같은 값. 작은 그래프는 고점 뒤 이번 하락의 깊이(과거 평균선은 넣지 않는다)."""
    cur = data["cur"]
    pp = cur["ppath"]
    di = min(range(len(pp)), key=lambda k: (pp[k], -k))
    return {"asof": data["asof"], "peak": cur["peak"], "days": cur["days"], "now": pp[-1], "deep": pp[di],
            "deep_date": cur["dates"][di], "cur": [round(v, 1) for v in pp]}
