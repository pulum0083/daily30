# 미국 브리핑 섹션 컨텍스트 — 프리마켓 띠·이슈·나스닥 체크·S&P 500 200일선·돌파 관찰 목록

import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from breakout_watch import fill_of
from briefing_data import read_dated_payload, read_snapshot_payload
from nasdaq_charts import _nasdaq_chart
from html_common import CONFIG_DIR, DATA_DIR, _dow, _market_data_is_for, _md
from sections_kospi import _strip_issue_numbers


_PM_FUTURES = [("sp500_fut", "S&P500 선물"), ("nasdaq_fut", "나스닥 선물"), ("dow_fut", "다우 선물")]
_PM_STOCKS = ["NVDA", "AAPL", "MSFT", "AMZN", "META", "GOOGL"]


def _pct_of(d):
    """수집 데이터의 등락률 — get_ticker_full은 change_pct, 사이드바 선물(NQ)은 chg."""
    if not isinstance(d, dict):
        return None
    v = d.get("change_pct", d.get("chg"))
    return float(v) if isinstance(v, (int, float)) else None


def build_premarket_strip(analysis: dict, market_data: dict, target_date: str, gen_time: str = "") -> dict:
    """미국 브리핑 맨 위 '프리마켓 실측' 띠 — 지수선물 3종 + 빅테크 6종의 발행 시점 실체결가 등락(§0 ①·§26).

    fetch_data가 연장시간 체결로 잡은 값을 그대로 쓴다. analysis에 넣어 스냅샷에 남기고, 시장 데이터가
    이 날짜 것이 아니면 만들지 않는다. 값이 하나도 없으면 띠를 뺀다.
    """
    saved = analysis.get("premarket")
    if not isinstance(saved, dict):
        if not _market_data_is_for(market_data, target_date):
            return {}
        fut = (market_data or {}).get("futures") or {}
        big = (market_data or {}).get("bigtech") or {}
        saved = {
            "asof": gen_time,
            "futures": [{"name": n, "pct": _pct_of(fut.get(k))} for k, n in _PM_FUTURES if _pct_of(fut.get(k)) is not None],
            "stocks": [{"name": t, "pct": _pct_of(big.get(t))} for t in _PM_STOCKS if _pct_of(big.get(t)) is not None],
        }
        if not saved["futures"] and not saved["stocks"]:
            return {}
        analysis["premarket"] = saved          # 스냅샷에 함께 저장된다
    if not saved.get("futures") and not saved.get("stocks"):
        return {}
    return {"premarket": saved}


def save_us_index_position(analysis: dict, market_data: dict, target_date: str) -> None:
    """종목 홈 구조 신호의 '미국 지수 · 200일선 대비'(§68 ⑤)를 스냅샷에 남긴다. 브리핑 페이지에는 그리지 않는다.

    다른 날 시장 데이터로 채우지 않고(§14), 한 줄에 다른 세션이 섞이지 않게 가장 최근 종가 날짜만 남긴다.
    """
    if isinstance(analysis.get("us_index_position"), dict) or not _market_data_is_for(market_data, target_date):
        return
    rows = (market_data or {}).get("index_ma200") or {}
    asof = max((str(v.get("date") or "") for v in rows.values()), default="")
    items = [{"name": n, "pct": v["pct"]} for n, v in rows.items() if v.get("date") == asof and v.get("pct") is not None]
    if asof and items:
        analysis["us_index_position"] = {"asof": asof, "items": items}


NASDAQ_BACKTEST_PATH = CONFIG_DIR / "nasdaq_overheat_backtest.json"
_NQ_BADGE = {"ok": "✓ 정상", "caution": "⚠️ 주의", "warn": "🚨 경고"}


def build_struct_signal(analysis: dict) -> dict:
    """미국 브리핑 '구조 신호' — 나스닥 체크 한 줄. 종목 홈 nasdaqRow(home-hero.js)와 같은 값·눈금이다(§68 ⑤).

    재료는 스냅샷의 nasdaq_overheat다. 값이 없으면 블록째 뺀다.
    60% 이상이면 페이지의 '나스닥 체크' 섹션(§65)이 같은 값을 그래프와 함께 보여주므로 템플릿이 이 블록을 뺀다.
    """
    import nasdaq_overheat as nq
    data = analysis.get("nasdaq_overheat") or {}
    if not isinstance(data.get("gap_pct"), (int, float)):
        return {}
    gap = float(data["gap_pct"])
    top = max(80, math.ceil((gap + 5) / 10) * 10)
    x = lambda v: round(max(0.0, min(v, top)) / top * 100, 1)
    level = nq.level_of(gap)
    month = str(data.get("month") or "")
    return {"struct_sig": {
        "gap": gap, "level": level, "badge": _NQ_BADGE[level],
        "x_gap": x(gap), "x_caution": x(nq.CAUTION), "x_warn": x(nq.WARN),
        "w_caution": round((nq.WARN - nq.CAUTION) / top * 100, 1),
        "caution": int(nq.CAUTION), "warn": int(nq.WARN),
        "month_label": f"{int(month[5:7])}월" if len(month) == 7 else "이번 달",
    }}


def build_nasdaq_check(analysis: dict, target_date: str = "") -> dict:
    """미국 브리핑 '나스닥 체크' 섹션의 컨텍스트(§65).

    월봉 5개월선 코너와 같은 구조다 — 스냅샷이 1순위고, 데이터 파일은 브리핑 날짜와 같을 때만 쓴다(§14·§45).
    데이터가 없거나 하단 설명의 출처인 백테스트 파일이 없으면 빈 dict → 섹션 생략.
    텔레그램(call_claude._nasdaq_change_lines)은 주의·경고에 처음 닿은 날과 전달 고점을 넘은 날에만 싣는다.
    """
    import nasdaq_overheat as nq
    data = analysis.get("nasdaq_overheat")
    if not isinstance(data, dict):
        data = _read_nasdaq_overheat(target_date)
        if data is not None:
            # 스냅샷에 함께 저장된다. 1990년부터의 긴 시계열(history)은 상세 페이지 전용이라 뺀다 —
            # 브리핑마다 수십 KB가 쌓인다(/stocks/nasdaq-check/, 2026-10-28).
            data = {k: v for k, v in data.items() if k != "history"}
            analysis["nasdaq_overheat"] = data
    if not data or not isinstance(data.get("gap_pct"), (int, float)):
        return {}
    try:
        bt = json.loads(NASDAQ_BACKTEST_PATH.read_text(encoding="utf-8"))
        bt["caution_band"]["fwd12_avg_pct"], bt["warn"]["dd20_pct"]          # 필수 키 확인
    except Exception as e:
        print(f"[generate_html] 나스닥 체크 백테스트 수치 없음({e}) — 섹션 생략")
        return {}
    gap = float(data["gap_pct"])
    level = nq.level_of(gap)                     # 저장된 level이 아니라 같은 판정 함수로 다시 정한다
    if level == "ok":
        # 정상 구간엔 섹션을 숨긴다 — 매일 같은 '정상'이 반복돼 뜻이 없었다(2026-10-26 사용자 결정).
        # 데이터는 위에서 analysis에 이미 넣었으므로 스냅샷·종목 홈 구조 신호에는 그대로 남는다.
        return {}
    month = str(data.get("month") or "")
    month_label = ("이번 달" if target_date and month == target_date[:7]
                   else (f"{int(month[5:7])}월" if len(month) == 7 else "이번 달"))
    return {"nq": {
        "gap": gap, "level": level, "badge": _NQ_BADGE[level],
        "high": data.get("high"), "ma60": data.get("ma60"),
        "streak": int(data.get("streak") or 0) if level != "ok" else 0,
        "pin": max(0.0, min(gap, 100.0)), "month_label": month_label,
        "chart": _nasdaq_chart(data.get("series") or [], data.get("peak"), nq.CAUTION, nq.WARN),
        "bt": bt, "caution": nq.CAUTION, "warn": nq.WARN,
    }}


def _read_nasdaq_overheat(target_date: str):
    """data/nasdaq_overheat.json 을 읽되 브리핑 날짜가 같을 때만 돌려준다."""
    return read_dated_payload(DATA_DIR / "nasdaq_overheat.json", target_date)




def read_sp500_ma200(analysis: dict, target_date: str = ""):
    """S&P 500 200일선 — 스냅샷 우선, 새 파일은 날짜 확인 후 스냅샷에 남긴다."""
    return read_snapshot_payload(analysis, "sp500_ma200", DATA_DIR, target_date)


def build_sp500_ma200(analysis: dict, target_date: str = "") -> dict:
    """미국 브리핑 'S&P 500 · 200일선 체크' 섹션(2026-11-08 사용자 결정, 시안 A안).

    맨 위 200일선 위 비율과 최근 60거래일 흐름, 과열 종목(200일선보다 40% 넘게 높음), 위로·아래로 넘은 종목 칩 순.
    특별한 날(50% 넘나듦·하루 5%p 넘게)에만 싣는다. 아니면 빈 dict → 섹션 생략. 묶음마다 종목이 없으면 그 묶음만 빠진다.
    """
    d = read_sp500_ma200(analysis, target_date)
    if not d or not isinstance(d.get("above_pct"), (int, float)) or not d.get("asof"):
        return {}
    # 특별한 날에만 브리핑에 싣는다 — 텔레그램과 같은 판정(2026-11-09 사용자 결정). 데이터는 위에서 analysis에 남아
    # 스냅샷·상세 페이지(/stocks/sp500-200/)는 매일 그대로다. 전날 비율이 없으면 판단할 수 없어 뺀다.
    from sp500_ma200 import event_of
    from longterm_pages import by_sector
    if not isinstance(d.get("above_pct_prev"), (int, float)) or not event_of(d["above_pct"], d["above_pct_prev"]):
        return {}
    br = [b for b in d.get("breadth") or [] if isinstance(b, list) and len(b) == 2 and isinstance(b[1], (int, float))]
    spark = {}
    if len(br) >= 2:
        vals = [b[1] for b in br]
        lo, hi = min(vals + [40.0]) - 3, max(vals + [70.0]) + 3
        Y = lambda v: (hi - v) / (hi - lo) * 100
        X = lambda i: i / (len(br) - 1) * 100
        spark = {"path": " ".join(f"{'L' if i else 'M'}{X(i):.2f} {Y(b[1]):.2f}" for i, b in enumerate(br)),
                 "y50": f"{Y(50):.2f}", "dot": f"{Y(br[-1][1]):.2f}",
                 "from": _md(br[0][0]), "to": _md(br[-1][0])}

    hot = [r for r in d.get("hot") or [] if isinstance(r.get("gap"), (int, float))]
    asof = d["asof"]
    dp = round(d["above_pct"] - d["above_pct_prev"], 1) if isinstance(d.get("above_pct_prev"), (int, float)) else None
    ctx = {"spx": {
        "asof_label": f"{_md(asof)}({_dow(asof)}) 종가 기준",
        "above_pct": d["above_pct"], "above": d.get("above"), "n": d.get("n"),
        "prev_pct": d.get("above_pct_prev"), "dp": dp, "spark": spark,
        "below": d.get("below") or [], "up": d.get("up") or [],
        # 위로·아래로는 상세 페이지와 같은 섹터별 표(2026-11-23 사용자 결정) — 같은 함수로 묶는다(§30)
        "up_sec": by_sector(d.get("up") or []), "below_sec": by_sector(d.get("below") or []),
        "hot": [dict(r, x=f"{1 + r['gap'] / 100:.1f}") for r in hot],
        "hot_pct": 40,
    }}
    ctx["spx"]["hot_sec"] = by_sector(ctx["spx"]["hot"])
    return ctx


BREAKOUT_BACKTEST_PATH = CONFIG_DIR / "breakout_watch_backtest.json"


def read_breakout_watch(analysis: dict, target_date: str = ""):
    """돌파 관찰 목록 — 스냅샷 우선, 새 파일은 날짜 확인 후 스냅샷에 남긴다."""
    return read_snapshot_payload(analysis, "breakout_watch", DATA_DIR, target_date)


def _cap_label(v) -> str:
    """시가총액 표기 — $1.2조 · $850억(달러 그대로, 원화로 바꾸지 않는다). 없으면 빈 문자열."""
    if not isinstance(v, (int, float)) or v <= 0:
        return ""
    return f"${v / 1e12:.1f}조" if v >= 1e12 else f"${v / 1e8:,.0f}억"


def _bw_meter(stop: float, line: float, now: float) -> dict:
    """타일의 손절선~기준선 막대 — 손절선을 0, 기준선을 100/1.15 지점에 두고 지금 가격까지 채운다(2026-11-26)."""
    f = max(0.0, min(1.15, (now - stop) / (line - stop))) if line > stop else 0.0
    return {"fill": f"{f / 1.15 * 100:.1f}", "mark": f"{100 / 1.15:.1f}", "over": now >= line}


def _bw_short(name: str) -> str:
    return (name or "").split(" ")[0]


def _bw_summary(today: list, track: list) -> str:
    """맨 위 요약 두 문장 — 숫자에서 규칙으로만 만든다(LLM 없음)."""
    held = [r for r in today if r["close"] >= (r.get("pivot") or r["entry"])]
    if not today:
        s1 = "오늘 최근 고점을 넘은 종목은 없어요."
    elif len(held) == len(today):
        s1 = f"오늘 {len(today)}종목이 최근 고점을 넘었고, 모두 종가까지 그 위를 지켰어요."
    elif not held:
        s1 = f"오늘 {len(today)}종목이 장중에 최근 고점을 넘었지만, 종가까지 그 위를 지킨 종목은 없었어요."
    else:
        who = "·".join(_bw_short(r["name"]) for r in held) if len(held) <= 3 else f"{len(held)}종목"
        s1 = f"오늘 {len(today)}종목이 장중에 최근 고점을 넘었고, 그중 {who}만 종가까지 그 위를 지켰어요."
    live = [r for r in track if r["state"] == "live"]
    done = [r for r in track if r["state"] != "live"]
    sg = lambda v: (f"+{v:.1f}" if v > 0 else f"{v:.1f}".replace("-", "−")) + "%"
    # 진행 중도 평균으로 — 예전엔 앞 3개만 나열해 "5개는 이어지고(+0.1%·+0.8%·+2.3%)"처럼 나머지가 빠졌다(2026-11-28)
    mean = lambda xs: ("평균 " if len(xs) > 1 else "") + sg(sum(r["pct"] for r in xs) / len(xs)) if xs else ""
    ups, avg = mean(live), mean(done)
    if live and done:
        s2 = f" 앞서 돌파한 종목 중 {len(live)}개는 아직 이어지고({ups}), {len(done)}개는 끝났어요({avg})."
    elif live:
        s2 = f" 앞서 돌파한 종목 중 {len(live)}개가 아직 이어지고 있어요({ups})."
    elif done:
        s2 = f" 앞서 돌파한 종목 {len(done)}개는 끝났어요({avg})."
    else:
        s2 = ""
    return s1 + s2


def _bw_ctr(dep: list) -> str:
    """VCP 흔들림 — '18 → 8 → 4%'."""
    return " → ".join(f"{round(x)}" for x in dep) + "%"


def _bw_left(r: dict):
    """진행 중인 종목이 끝나는 선까지 남은 거리 — 손절선과 20일 최저가 중 가까운(높은) 쪽(2026-12-12 사용자 결정).
    많이 오른 종목은 손절선이 아니라 20일 최저가에서 먼저 끝난다. 값이 없으면(예전 스냅샷) None — 그 줄을 뺀다."""
    if r.get("state") != "live" or not all(isinstance(r.get(k), (int, float)) for k in ("stop", "low20", "close")):
        return None
    line = max(r["stop"], r["low20"])
    return {"name": "손절까지" if r["stop"] >= r["low20"] else "20일 최저가까지",
            "pct": round(max(1 - line / r["close"], 0) * 100, 1)}


def _bw_rule(d: dict, near=None) -> dict:
    """한 규칙(쿨라매기 또는 VCP)의 오늘 돌파·기다림·결과를 표 한 장에 그릴 모양으로. 숫자는 수집기가 만든 그대로다."""
    today, wait, track = d.get("today") or [], d.get("wait") or [], d.get("track") or []
    today, wait, track = ([dict(r, cap_label=_cap_label(r.get("cap"))) for r in x] for x in (today, wait, track))
    # 장중에 기준선을 넘었다가 그 아래로 끝난 날(2026-11-26) — "넘었어요"라고 쓰면 종가와 어긋난다.
    # 기준선 = 넘은 고점(pivot). 시가가 그 위에서 열린 날은 산 가격(entry)이 더 높다 — '장중에만 넘음'은 기준선으로 판정한다.
    piv = lambda r: r.get("pivot") or r["entry"]
    # 표의 %는 세 묶음 모두 '돌파한 가격(산 가격) 대비'로 — 예전엔 오늘 돌파만 하루 등락이었다(2026-11-28)
    tcards = [dict(r, line=piv(r), gain=round((r["close"] / r["entry"] - 1) * 100, 1), to_stop=round(abs(r["stop"] / r["close"] - 1) * 100, 1),
                   below=round((1 - r["close"] / piv(r)) * 100, 1) if r["close"] < piv(r) else None,
                   meter=_bw_meter(r["stop"], piv(r), r["close"]), ctr=_bw_ctr(r["dep"]) if r.get("dep") else None)
              for r in today]
    # 종가까지 지킨 종목을 먼저 — 장중에만 넘은 종목이 눈에 먼저 띄지 않게(2026-11-26 사용자 지적)
    tcards = [r for r in tcards if r["below"] is None] + [r for r in tcards if r["below"] is not None]
    # 기다리는 중 = 막대가 많이 찬 순(2026-12-12). near = 그 위치에서 5거래일 안에 넘은 과거 비율(성적 파일에서만 읽는다)
    wait.sort(key=lambda r: -fill_of(r))
    wcards = [dict(r, meter=_bw_meter(r["stop"], r["pivot"], r["close"]), ctr=_bw_ctr(r["dep"]) if r.get("dep") else None,
                   near=near[min(int(fill_of(r) * 5), 4)] if near and len(near) == 5 else None)
              for r in wait]
    lab = {"live": "{}거래일째 진행", "stop": "손절로 끝 · {}거래일", "exit": "추세 끝 · {}거래일"}
    rows = [dict(r, label=lab.get(r["state"], "{}").format(r["days"]), from_md=_md(r["from"]), left=_bw_left(r)) for r in track]
    rows = [r for r in rows if r["state"] == "live"] + [r for r in rows if r["state"] != "live"]
    done = [r for r in track if r["state"] != "live"]
    return {"today": tcards, "wait": wcards, "wait_more": d.get("wait_more") or 0, "track": rows,
            "n_wait": len(wcards) + (d.get("wait_more") or 0), "n_done": len(done),
            "n_held": sum(1 for r in tcards if r["below"] is None), "n_live": len(track) - len(done),
            "empty": not (today or wait or track), "summary": _bw_summary(today, track)}


def _bw_market(mk):
    """VCP 탭 맨 위 '지금 시장' 한 줄(2026-12-04 사용자 결정 가안, 같은 날 굵은 제목만 남김) — 직전 정규장 SPY가
    상승 국면(종가 > 200일선 · 50일선 > 200일선)인지. 거르지 않고 보여주기만 한다. 국면이 없으면 줄을 뺀다.
    국면별 과거 성적은 breakout_watch_backtest.json vcp.regime에 기록만 해 둔다."""
    if not isinstance(mk, dict) or "up" not in mk:
        return None
    return {"up": bool(mk["up"])}


def _flow_timeline(target_date: str, asof: str) -> list:
    """정규장 전 흐름 시간 띠 — 직전 정규장 마감(16:00 ET)부터 지금까지의 세션 칸(한국 시각). 미국 시간대로 계산해 서머타임을 따라간다.
    월요일(한국)엔 앞의 애프터장·휴식 자리가 주말이라 '쉼'으로 둔다."""
    from datetime import date as _d, datetime as _dt, time as _t, timedelta as _td
    from zoneinfo import ZoneInfo
    et, kst = ZoneInfo("America/New_York"), ZoneInfo("Asia/Seoul")
    try:
        d = _d.fromisoformat(target_date)
        hh, mm = (int(x) for x in asof.split(":"))
    except (ValueError, AttributeError):
        return None
    prev = d - _td(days=1)
    pts = [_dt.combine(prev, _t(16, 0), et), _dt.combine(prev, _t(20, 0), et), _dt.combine(prev, _t(21, 0), et),
           _dt.combine(d, _t(4, 0), et)]
    now = _dt.combine(d, _t(hh, mm), kst)
    if now <= pts[3]:
        return None
    edges = pts + [now]
    kinds = (["rest", "rest"] if d.weekday() == 0 else ["aft", "rest"]) + ["ovn", "pre"]
    names = {"aft": "애프터장", "rest": "쉼", "ovn": "오버나이트", "pre": "프리마켓"}
    span = (edges[-1] - edges[0]).total_seconds()
    segs = [{"k": k, "name": names[k], "w": round((edges[i + 1] - edges[i]).total_seconds() / span * 100, 2)}
            for i, k in enumerate(kinds)]
    ax = [{"t": e.astimezone(kst).strftime("%H:%M"), "x": round((e - edges[0]).total_seconds() / span * 100, 2)}
          for e in (edges[0], edges[2], edges[3])]
    return {"segs": segs, "ax": ax}


def build_premarket_flow(analysis: dict, target_date: str = "") -> dict:
    """'정규장 전 흐름 · 실측'(2026-12-07, 미국 23시간 거래) — 오버나이트(경계 시각까지)·프리마켓·합계 세 칸.
    숫자는 scripts/us_premarket_flow.py가 만든 파일 그대로, 스냅샷 1순위·날짜가 같을 때만(§45). 줄이 4개 미만이면 섹션을 뺀다."""
    data = read_snapshot_payload(analysis, "us_premarket_flow", DATA_DIR, target_date)
    rows = (data or {}).get("rows") or []
    if len(rows) < 4:
        return {}
    groups = []
    for r in rows:
        if not groups or groups[-1]["g"] != r["g"]:
            groups.append({"g": r["g"], "rows": []})
        groups[-1]["rows"].append(r)
    return {"pmf": {"asof": data.get("asof", ""), "cut": data.get("cut", "18:00"), "sum": data.get("sum", ""),
                    "groups": groups, "tl": _flow_timeline(target_date, data.get("asof", ""))}}


def build_breakout_watch(analysis: dict, target_date: str = "") -> dict:
    """미국 브리핑 '돌파 관찰 목록' 섹션(2026-11-16 사용자 결정, 시안 2026-11-16-breakout-watch-clear.html, §88).

    요약 두 문장 → 표 한 장(오늘 돌파 · 기다리는 중 · 그 뒤 결과). 숫자는 breakout_watch.py가 만든 그대로 — 새 숫자를 만들지 않는다.
    화면은 VCP(흔들림 줄어든 종목) 하나다(2026-12-12 사용자 결정). 쿨라매기(급등 뒤 쉬는 종목)는 스냅샷에 기록만 남고,
    "vcp" 키가 없는 예전 스냅샷(2026-11-29 이전)을 다시 그릴 때만 쓴다.
    과거 성적 파일이 없으면 섹션째 뺀다(성적 없이 종목만 보이면 '사라'로 읽힌다). 보여줄 종목이 없어도 뺀다.
    """
    d = read_breakout_watch(analysis, target_date)
    if not d or not d.get("asof"):
        return {}
    try:
        bt = json.loads(BREAKOUT_BACKTEST_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}
    if "vcp" in d and not (isinstance(d["vcp"], dict) and bt.get("vcp")):
        return {}                                 # VCP 계산 실패·성적 없음 — 내린 쿨라매기 목록으로 대신하지 않는다
    main = _bw_rule(d, bt.get("near"))
    vcp = _bw_rule(d["vcp"], bt["vcp"].get("near")) if isinstance(d.get("vcp"), dict) and bt.get("vcp") else None
    if vcp is not None:
        vcp["bt"] = bt["vcp"]
        vcp["market"] = _bw_market(d["vcp"].get("market"))
    if (vcp or main)["empty"]:
        return {}
    asof = d["asof"]
    return {"bw": dict(main, asof_label=f"{_md(asof)}({_dow(asof)}) 종가 기준", bt=bt, vcp=vcp)}


def build_issues(analysis: dict) -> dict:
    """analysis.issues → 렌더용 이슈 리스트. title 없는 항목 제외, title·body 숫자 가드 적용."""
    issues = []
    for it in (analysis.get("issues") or []):
        title = _strip_issue_numbers(it.get("title", ""))
        if not title:
            continue
        entry = {"title": title, "body": _strip_issue_numbers(it.get("body", ""))}
        for side in ("down", "up"):
            s = it.get(side)
            if isinstance(s, dict) and (s.get("label") or s.get("tickers")):
                entry[side] = {"label": s.get("label", ""), "tickers": list(s.get("tickers") or [])}
        issues.append(entry)
    return {"issues": issues}


def build_us_tone(market_data: dict) -> dict:
    """leading_signal.compute_prior_us() 방향(실측 프리마켓·SOX·VIX 기반)을
    '오늘의 관점' 배경색 CSS 클래스로 매핑한다. 숫자·점수는 절대 반환하지 않는다 —
    코스피 dir_cls와 동일한 방식으로 색만 동기화하되 채점 대상은 아니다."""
    from leading_signal import compute_prior_us
    prior = compute_prior_us(market_data)
    dir_map = {"상승": "up", "하락": "dn", "중립": "neutral"}
    return {"dir_cls": dir_map.get(prior["direction"], "neutral")}
