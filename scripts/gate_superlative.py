# 지수 최상급 주장(사상 최고 등) 실측 대조와 예측 확률을 선행 신호 범위로 당기는 게이트

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import scripts.superlative_subject as _ss
except ImportError:
    import superlative_subject as _ss
from gate_text import strip_tags
from gate_prose import _INDEX_NAME_SYMBOL


# ── 정성 최상급 주장 게이트 (2026-07-29 실사고 §28) ─────────────────────────────
# "나스닥이 사상 최고치를 경신"처럼 **숫자가 하나도 없는** 주장은 등락률 게이트
# (_index_figure_wrong·_us_figure_stale)가 구조적으로 발화할 수 없다 — 인접 수치가 있어야
# 비교가 성립하기 때문이다. 실제로 그날 나스닥은 -0.22% 하락 마감이었고, 같은 페이지
# 사이드바(실측)에 -0.22%가 찍혀 있는데도 본문만 "사상 최고"로 나갔다.
_SUPERLATIVE_HIGH_RE = _ss.HIGH_RE
_SUPERLATIVE_LOW_RE = _ss.LOW_RE
# 최상급 주장은 이 리스트 필드에서 발견되면 항목을 제거하고, 그 밖(스칼라 산문)에서
# 발견되면 발행을 차단한다 — 산문은 자동 수정이 불가능하고, 틀린 전제 위에 쓰인 글이라
# 문장 하나만 지워도 나머지 서사가 그대로 남기 때문이다.
_SUPERLATIVE_LIST_FIELDS = (
    "key_drivers", "watch_items", "telegram_signals", "reasons", "issues",
)


def _index_extremes(symbol):
    """지수 실측 스냅샷 {level, change_pct, high_52w, low_52w}. 실패 시 None(fail-open)."""
    closes = []
    try:
        import scripts.toss_client as tc
    except ImportError:
        try:
            import toss_client as tc
        except ImportError:
            tc = None
    if tc:
        try:
            candles = tc.get_candles(symbol, interval="1d", count=300)
            closes = [float(c["closePrice"]) for c in candles or [] if c.get("closePrice")]
        except Exception:
            closes = []
    if len(closes) < 2:
        try:
            import yfinance as yf
            hist = yf.Ticker(symbol).history(period="1y").dropna(subset=["Close"])
            closes = [float(x) for x in hist["Close"].tolist()]
        except Exception as e:
            print(f"[validate] {symbol} 실측 조회 실패(최상급 대조 생략): {e}", file=sys.stderr)
            return None
    if len(closes) < 2:
        return None
    return {
        "level": closes[-1],
        "change_pct": round((closes[-1] / closes[-2] - 1) * 100, 2),
        "high_52w": max(closes),
        "low_52w": min(closes),
    }


def find_superlative_violations(text, idx_real):
    """text의 '지수명 + 사상 최고/최저' 주장 중 실측과 어긋나는 것들의 사유 목록.

    최상급 표현마다 같은 문장 안의 주어를 하나만 정한다(superlative_subject, §59).
    앞뒤 25자 창으로 판정하던 때는 문장 경계를 넘어 "국채금리는 … 최고치를 기록했어요.
    이 금리 부담이 다우를 끌어내렸어요"를 다우의 주장으로 오판해 발행을 막았다.
    """
    plain = strip_tags(text or "")
    hits = []
    sym_of = dict(_INDEX_NAME_SYMBOL)
    for name, kind in _ss.attributed_superlatives(plain, _INDEX_NAME_SYMBOL):
        snap = idx_real.get(sym_of.get(name))
        if not snap:
            continue
        if kind == "high":
            if snap["change_pct"] < 0:
                hits.append(f"{name} '최고' 주장이나 실측 {snap['change_pct']:+.2f}% 하락")
            elif snap["level"] < snap["high_52w"] * 0.99:
                hits.append(f"{name} '최고' 주장이나 실측 {snap['level']:,.0f} "
                            f"< 52주 고점 {snap['high_52w']:,.0f}")
        else:
            if snap["change_pct"] > 0:
                hits.append(f"{name} '최저' 주장이나 실측 {snap['change_pct']:+.2f}% 상승")
            elif snap["level"] > snap["low_52w"] * 1.01:
                hits.append(f"{name} '최저' 주장이나 실측 {snap['level']:,.0f} "
                            f"> 52주 저점 {snap['low_52w']:,.0f}")
    return hits


def _superlative_texts(obj):
    """dict/list를 재귀 순회하며 최상급 표현이 든 문자열만 모은다(실측 조회 전 사전 필터)."""
    found = []
    if isinstance(obj, str):
        if _SUPERLATIVE_HIGH_RE.search(obj) or _SUPERLATIVE_LOW_RE.search(obj):
            found.append(obj)
    elif isinstance(obj, dict):
        for v in obj.values():
            found += _superlative_texts(v)
    elif isinstance(obj, list):
        for v in obj:
            found += _superlative_texts(v)
    return found


def clamp_prediction_to_prior(analysis: dict, prior: dict, corrections: list) -> None:
    """prediction.up_pct를 prior 확률 ±10%p 안으로 당기고 down_pct를 맞춘다. 고치면 corrections에 적는다.

    AI 방향이 prior가 가리키는 방향과 다르면(재생성 실패로 남은 경우) 손대지 않는다 —
    '하락 우위'라고 쓰고 상승 확률 60%를 붙이면 한 화면에서 방향과 숫자가 어긋난다.
    """
    from leading_signal import clamp_up_pct, direction_breaks_prior
    pred = analysis.get("prediction")
    if not isinstance(pred, dict) or (prior or {}).get("up_pct") is None:
        return
    if direction_breaks_prior(prior, pred.get("direction", "")):
        return
    up = pred.get("up_pct")
    fixed = clamp_up_pct(up, prior["up_pct"])
    if fixed is None or fixed == up:
        return
    pred["up_pct"], pred["down_pct"] = fixed, 100 - fixed
    corrections.append(f"up_pct {up}% → {fixed}% (prior 시초가 상승 확률 {prior['up_pct']}% ±10%p 밖)")


def clamp_us_prediction_to_prior(analysis: dict, prior: dict, corrections: list) -> None:
    """미국 up_pct를 S&P 선물 구간표 ±10%p 안으로 당기고 방향은 뒤집지 못하게 한다. 구간표 값이 없으면 두고 넘어간다."""
    from leading_signal import clamp_us_up_pct
    pred = analysis.get("prediction")
    if not isinstance(pred, dict) or (prior or {}).get("up_pct") is None:
        return
    up = pred.get("up_pct")
    fixed = clamp_us_up_pct(up, prior["up_pct"])
    if fixed is None or fixed == up:
        return
    pred["up_pct"], pred["down_pct"] = fixed, 100 - fixed
    corrections.append(f"미국 up_pct {up}% → {fixed}% (S&P 선물 구간표 {prior['up_pct']}% ±10%p 밖)")


def validate_index_superlatives(analysis, corrections, warnings, blocks):
    """지수의 '사상 최고/최저' 주장을 실측과 대조해 리스트 항목은 제거, 산문은 발행 차단.

    최상급 표현이 아예 없으면 네트워크 조회 없이 즉시 반환한다(대부분의 날).
    실측 조회 실패 시엔 판단하지 않는다(fail-open) — 정상 항목 오제거·오차단을 막는다.
    """
    texts = _superlative_texts(analysis)
    if not texts:
        return
    symbols = {sym for name, sym in _INDEX_NAME_SYMBOL
               if sym and any(name in strip_tags(t) for t in texts)}
    if not symbols:
        return
    idx_real = {}
    for sym in symbols:
        snap = _index_extremes(sym)
        if snap:
            idx_real[sym] = snap
    if not idx_real:
        warnings.append("지수 최상급 주장 발견했으나 실측 조회 실패 — 대조 생략")
        return

    # 1) 리스트 필드는 위반 항목만 제거
    for fld in _SUPERLATIVE_LIST_FIELDS:
        items = analysis.get(fld)
        if not isinstance(items, list):
            continue
        kept = []
        for it in items:
            blob = json.dumps(it, ensure_ascii=False) if not isinstance(it, str) else it
            # 필드별로 따로 본다 — JSON으로 이어붙이면 제목의 지수명과 본문의 최상급이
            # 문장 경계 없이 붙어 주어가 엉킨다(§59)
            hits = [h for t in _superlative_texts(it)
                    for h in find_superlative_violations(t, idx_real)]
            if hits:
                corrections.append(f"{fld} 항목 제거 (실측 모순 {hits}): {strip_tags(blob)[:60]}")
            else:
                kept.append(it)
        analysis[fld] = kept

    # 2) 남은 곳(스칼라 산문 등)에 위반이 있으면 차단 — 산문은 자동 교정이 불가능하다
    for t in _superlative_texts(analysis):
        hits = find_superlative_violations(t, idx_real)
        if hits:
            blocks.append(f"지수 최상급 주장이 실측과 모순 ({hits}): {strip_tags(t)[:80]}")


# ── 환율 최고·최저 주장 실측 대조 (2026-12-04 실사고) ─────────────────────────────
# 뉴스 원문 "원화 가치 26개월 만에 최고"가 요약 단계에서 "원/달러 환율 26개월 만에 최고"로 바뀌어,
# 코스피 아침 타이틀이 "환율도 26개월 최고를 찍었다"로 나갔다. 실제 환율은 1,317원으로
# 26개월 만의 **최저**였다(원화 강세 = 환율 하락). 지수 최상급 게이트는 환율을 보지 않았다.
_FX_SUBJ_RE = re.compile(r"(?:원\s*/\s*달러|원·달러|달러\s*/\s*원|원달러)?\s*환율(이|은|을|과|도|의|만|이나)?")
_FX_HIGH_RE = re.compile(r"최고(?:치)?|고점")
_FX_LOW_RE = re.compile(r"최저(?:치)?|저점")
_FX_SENT_END_RE = re.compile(r"[.!?。]\s|[.!?。]$|\n")
_FX_SWAP_PARTICLE = {"이": "가", "은": "는", "을": "를", "과": "와", "이나": "나"}
_FX_GAP = 30   # 환율 → 최고/최저 사이 최대 글자 수(같은 문장 안)


def _fx_closes():
    """원/달러 일봉 종가(3년, 오래된→최신). 실패 시 []."""
    try:
        import yfinance as yf
        hist = yf.Ticker("KRW=X").history(period="3y").dropna(subset=["Close"])
        return [float(x) for x in hist["Close"].tolist()]
    except Exception as e:
        print(f"[validate] 원/달러 실측 조회 실패(환율 최상급 대조 생략): {e}", file=sys.stderr)
        return []


def _fx_claims(text):
    """text 안 '환율 … 최고/최저' 주장들. [(subj_match, kind, months)] — 같은 문장, 30자 안, 사이에 '원화'가 없을 때만."""
    plain = text or ""
    out = []
    for m in _FX_SUBJ_RE.finditer(plain):
        tail = plain[m.end():m.end() + _FX_GAP]
        cut = _FX_SENT_END_RE.search(tail)
        if cut:
            tail = tail[:cut.start()]
        hi, lo = _FX_HIGH_RE.search(tail), _FX_LOW_RE.search(tail)
        hit = min((x for x in (hi, lo) if x), key=lambda x: x.start(), default=None)
        if not hit or "원화" in tail[:hit.start()]:
            continue
        kind = "high" if hit is hi else "low"
        sentence = plain[max(0, m.start() - 40):m.end() + _FX_GAP]
        mm = re.search(r"(\d+)\s*(개월|년)", sentence)
        months = (int(mm.group(1)) * (12 if mm.group(2) == "년" else 1)) if mm else 12
        out.append((m, kind, months))
    return out


def fx_claim_state(kind, months, closes):
    """'ok'(주장 맞음) · 'flip'(정반대 끝 — 원화 가치 주장으로 바꾸면 맞다) · 'wrong' · None(판단 불가)."""
    n = max(2, min(len(closes), round(months * 21) + 1))
    win = closes[-n:]
    if len(win) < 2:
        return None
    now, top, bottom = win[-1], max(win), min(win)
    at_high, at_low = now >= top * 0.99, now <= bottom * 1.01
    if kind == "high":
        return "ok" if at_high else ("flip" if at_low else "wrong")
    return "ok" if at_low else ("flip" if at_high else "wrong")


def _fx_swap(m):
    """'환율이' → '원화 가치가' (받침 따라 조사 맞춤)."""
    p = m.group(1) or ""
    return "원화 가치" + _FX_SWAP_PARTICLE.get(p, p)


def _fx_fix_text(text, closes):
    """(고친 text, 사유 목록, 고칠 수 없는 사유 목록)."""
    fixed, notes, bad = text, [], []
    for m, kind, months in reversed(_fx_claims(text)):
        st = fx_claim_state(kind, months, closes)
        if st == "flip":
            fixed = fixed[:m.start()] + (" " if m.group(0).startswith(" ") else "") + _fx_swap(m) + fixed[m.end():]
            notes.append(f"환율 '{'최고' if kind == 'high' else '최저'}' 주장이 실측과 반대({months}개월 기준 "
                         f"지금 {closes[-1]:,.1f}원) → 주어를 '원화 가치'로")
        elif st == "wrong":
            bad.append(f"환율 '{'최고' if kind == 'high' else '최저'}' 주장이 실측과 다름({months}개월 기준 지금 {closes[-1]:,.1f}원)")
    return fixed, notes, bad


def fix_fx_extreme_claims(analysis, corrections, blocks, closes=None):
    """환율의 '(N개월 만) 최고·최저' 주장을 원/달러 실측과 대조한다(전 타입).

    정반대 끝(환율 최저인데 '환율 최고')이면 주어를 '원화 가치'로 바꾼다 — 환율 최저 = 원화 가치 최고라
    한 단어로 사실이 된다. 어느 끝도 아니면 리스트 항목은 빼고, 스칼라 산문은 발행을 막는다(§28).
    주장이 없으면 조회하지 않고, 조회에 실패하면 판단하지 않는다(fail-open).
    """
    def has_claim(obj):
        if isinstance(obj, str):
            return bool(_fx_claims(obj))
        if isinstance(obj, dict):
            return any(has_claim(v) for v in obj.values())
        if isinstance(obj, list):
            return any(has_claim(v) for v in obj)
        return False

    if not has_claim(analysis):
        return
    if closes is None:
        closes = _fx_closes()
    if len(closes) < 30:
        return

    def walk(obj, path, in_list):
        if isinstance(obj, str):
            fixed, notes, bad = _fx_fix_text(obj, closes)
            for n in notes:
                corrections.append(f"{path}: {n}")
            if bad:
                return fixed, (bad if in_list else None), (None if in_list else bad)
            return fixed, None, None
        if isinstance(obj, dict):
            drop_any, block_any = [], []
            for k in list(obj):
                obj[k], d, b = walk(obj[k], f"{path}.{k}", in_list)
                drop_any += d or []
                block_any += b or []
            return obj, (drop_any or None), (block_any or None)
        if isinstance(obj, list):
            kept = []
            for i, v in enumerate(obj):
                v2, d, b = walk(v, f"{path}[{i}]", True)
                if d:
                    corrections.append(f"{path}[{i}] 항목 제거 ({d}): {strip_tags(json.dumps(v, ensure_ascii=False))[:60]}")
                    continue
                kept.append(v2)
            return kept, None, None
        return obj, None, None

    for k in list(analysis):
        analysis[k], _, b = walk(analysis[k], k, False)
        for r in b or []:
            blocks.append(f"{k}: {r}")


# ── 달러 강세·약세 주장 실측 대조 (2026-12-04 점검 — 9/9 미국 브리핑 '국채금리·달러 강세') ────────
# 달러 인덱스는 직전 정규장 99.16 → 98.84(−0.32%)로 내렸는데 이슈 제목이 '달러 강세'였다.
# '원/달러'·'원달러'는 환율이라 대상이 아니다(위 환율 게이트). 강세가 진정·꺾임처럼 끝나는 말이나
# 조건·전망이 바로 붙으면 판단하지 않는다.
_DOLLAR_RE = re.compile(r"(?<!원/)(?<!원·)(?<!원)달러\s*(?:가|는|도|의|화)?\s*(강세|약세)")
_DOLLAR_SKIP_RE = re.compile(r"진정|꺾|완화|둔화|주춤|멈|되돌|반납|약해|누그러|끝|우려|가능|경계|리스크|부담|"
                             r"전망|예상|경우|라면|되면|이면|시 ")
_DOLLAR_MIN_MOVE = 0.15   # %, 이보다 작게 움직였으면 판단하지 않는다


def _dxy_change():
    """달러 인덱스 마지막 봉의 전 봉 대비 등락(%). 07:25엔 직전 미국장, 21:15엔 그날 진행 중인 봉. 실패 시 None."""
    try:
        import yfinance as yf
        h = yf.Ticker("DX-Y.NYB").history(period="10d").dropna(subset=["Close"])["Close"]
        if len(h) < 2:
            return None
        return (float(h.iloc[-1]) / float(h.iloc[-2]) - 1) * 100
    except Exception as e:
        print(f"[validate] 달러 인덱스 조회 실패(달러 방향 대조 생략): {e}", file=sys.stderr)
        return None


def _dollar_wrong(text, chg):
    """text 안 '달러 강세/약세' 주장 중 실측과 반대인 것의 사유 목록."""
    plain = strip_tags(text or "")
    out = []
    for m in _DOLLAR_RE.finditer(plain):
        if _DOLLAR_SKIP_RE.search(plain[m.end():m.end() + 10]):
            continue
        claim = m.group(1)
        if (claim == "강세" and chg <= -_DOLLAR_MIN_MOVE) or (claim == "약세" and chg >= _DOLLAR_MIN_MOVE):
            out.append(f"'달러 {claim}' 주장이나 달러 인덱스 실측 {chg:+.2f}%")
    return out


def fix_dollar_direction_claims(analysis, corrections, blocks, chg="fetch"):
    """'달러 강세·약세' 주장을 달러 인덱스 방향과 대조한다(전 타입).

    반대면 리스트 항목(이슈·근거 등)은 빼고, 스칼라 산문(타이틀·보조 문장)은 발행을 막는다(§28과 같다).
    주장이 없으면 조회하지 않고, 조회 실패·움직임이 작으면 판단하지 않는다.
    """
    def texts(o):
        if isinstance(o, str):
            yield o
        elif isinstance(o, dict):
            for v in o.values():
                yield from texts(v)
        elif isinstance(o, list):
            for v in o:
                yield from texts(v)

    if not any(_DOLLAR_RE.search(strip_tags(t)) for t in texts(analysis)):
        return
    if chg == "fetch":
        chg = _dxy_change()
    if chg is None or abs(chg) < _DOLLAR_MIN_MOVE:
        return

    def walk(obj, path):
        if isinstance(obj, dict):
            for k in list(obj):
                obj[k] = walk(obj[k], f"{path}.{k}")
            return obj
        if isinstance(obj, list):
            kept = []
            for i, v in enumerate(obj):
                hits = [h for t in texts(v) for h in _dollar_wrong(t, chg)]
                if hits:
                    corrections.append(f"{path}[{i}] 항목 제거 ({hits}): "
                                       f"{strip_tags(json.dumps(v, ensure_ascii=False))[:60]}")
                    continue
                kept.append(v)
            return kept
        if isinstance(obj, str):
            for h in _dollar_wrong(obj, chg):
                blocks.append(f"{path}: {h} — {strip_tags(obj)[:80]}")
        return obj

    for k in list(analysis):
        analysis[k] = walk(analysis[k], k)
