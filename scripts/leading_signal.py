# 코스피 시초가 방향 예측용 선행신호 prior를 결정론적으로 계산하는 순수 모듈
"""
latest_kospi.json의 선행신호 등락률에서 방향 prior(상승/하락/중립)와 강도를 계산한다.
SOX·나스닥·NQ선물은 market_data_js.*.chg, EWY·VIX는 최상위 *.change_pct 에 있다.
가중치·임계값은 scripts/diagnose_direction_signals.py 백테스트로 확정한다(초기값은 74일 진단 기반).
"""
import json
from pathlib import Path

# 시초가 갭 기준 재점검(2026-10-12, scripts/fit_open_gap_prior.py — 713거래일 2023-11~2026-10).
#  · 이 가중치는 갭 방향을 전체 72.7%·2026년 76.1% 맞혔고, 다시 맞춘 회귀 가중치가 검증 구간에서 이기지 못해 그대로 둔다.
#  · 원/달러(-0.8)는 뺐다 — 갭 방향 적중 46.7%로 예측력이 없고, 빼도 성적이 같거나 조금 낫다(전체 72.5→72.7%).
#    값은 계속 수집해 프롬프트·기록에 남긴다(가중 합산에서만 제외).
#  · EWY는 잔차(EWY − 직전 코스피)를 쓴다. 긴 표본에선 잔차가 원본보다 갭과 더 맞는다(상관 0.53 vs 0.49).
#  · ai_ah(2026-11-18 추가) — 미국 장 마감 뒤 07:25까지 AI 반도체(엔비디아·마이크론·브로드컴·TSMC·AMD) 시간외 평균 등락.
#    scripts/fit_after_hours_signal.py — 704거래일(2023-12~2026-11, 야후 1시간봉 2년치): 전체 72.6→74.0%, Brier 0.1776→0.1739,
#    빅테크·AI 장 마감 뒤 실적 밤 96일 75.0→80.2%, 시간외 |평균|≥1% 60일 68.3→81.7%. 시기를 앞뒤로 나눠도 두 구간 모두
#    w=1.0을 고르고 검증 구간이 나아졌다(75.0→75.3%, 70.2→72.7%). 계기: 11/18 엔비디아 실적 밤 예측 하락 57% → 시초가 +2.62%.
SIGNAL_WEIGHTS = {"sox": 1.5, "nasdaq": 0.5, "nq": 0.3, "ewy": 0.3, "vix": -0.2, "ai_ah": 1.0}
AH_TICKERS = ("NVDA", "MU", "AVGO", "TSM", "AMD")   # ai_ah 평균 대상 — fit_after_hours_signal.AH_TICKERS와 같아야 한다
# score → '시초가가 전일 종가보다 높게 열릴' 확률. 로지스틱 P = 1/(1+exp(-(A + B·score))), 713거래일 적합.
# 2025년까지로 맞춰 2026년(188일)에 검증: 예측 80%↑ 구간 실제 87%, 20%↓ 구간 실제 14%, Brier 0.167(기저율 0.247).
PROB_A, PROB_B = 0.422, 0.244
P_STRONG_UP, P_STRONG_DN = 0.80, 0.25   # strong 자격 확률 — 이 구간 갭 방향 적중 88.1%
P_MID_UP, P_MID_DN = 0.65, 0.40         # mid — 실제 위로 열림 72.8% / 26.9%
# 비대칭 데드밴드: 상승 드리프트(base 63% up)를 내장 — 하락 판정에 더 강한 음의 증거를 요구.
# 레짐 전환(하락장) 시 DN_BAND 재점검 필요.
UP_BAND =  0.3    # score >  UP_BAND → 상승
DN_BAND = -1.2    # score <  DN_BAND → 하락, 그 사이는 중립
# 미국만 쉰 다음 날 점수에서 빼는 신호(2026-11-25) — 직전 미국장 정규장·시간외 값이라 그 사이 코스피 세션이 이미 반영했다.
# 나스닥 선물(nq)만 남긴다 — 휴장일에도 거래돼 마지막까지 새 정보를 담는다. 계기: 9/8(노동절 다음 날) 묵은 신호로 상승 74% → 빗나감.
STALE_ON_US_HOLIDAY = ("sox", "nasdaq", "ewy", "vix", "ai_ah")
# 밤사이 한국 주식 선물(2026-12-23부터 이쪽이 1순위) — 하이퍼리퀴드 코스피200·삼성전자·SK하이닉스·EWY의 전날 정규장 마감 → 07:25 등락 평균.
# scripts/fit_night_futures.py — 1시간봉 141일: 위 미국장 식 73.8% → 넷 평균 83.7%, 앞·뒤 절반 모두 낫다. 섞어도 나아지지 않아 바꿔 쓴다.
# 넷이 다 있을 때만 쓴다(시험과 같은 조건). 하나라도 없으면 위 미국장 식으로 돌아간다.
NIGHT_COINS = ("KR200", "SMSN", "SKHX", "EWY")
NIGHT_A, NIGHT_B = -0.143, 0.919   # P(위로 열림) = 1/(1+exp(-(A + B·평균)))
NIGHT_MAX_ABS = 25.0               # 한 종목이라도 이보다 크면 시세 이상으로 보고 쓰지 않는다
VIX_CONTRA = 10.0    # 방향과 반대인 VIX 급변동(%) → strong 강등


def ai_after_hours(latest: dict):
    """AI 반도체 5종의 '직전 정규장 종가 대비 지금 시간외' 평균(%) — price_quotes가 낸 since_close_pct.

    since_close_pct가 없는 종목은 마감 뒤 체결이 정규장 종가와 같았다는 뜻이라 0으로 센다(백테스트와 같다).
    한 종목도 시세가 없으면(예전 데이터 파일·수집 실패) None — 그날 이 신호는 점수에서 빠진다.
    """
    pool = {**(latest.get("bigtech") or {}), **(latest.get("ai_infra") or {})}
    vals = []
    for t in AH_TICKERS:
        d = pool.get(t)
        if not isinstance(d, dict) or "error" in d or d.get("price") is None:
            continue
        v = d.get("since_close_pct")
        vals.append(float(v) if isinstance(v, (int, float)) else 0.0)
    return round(sum(vals) / len(vals), 3) if vals else None


def extract_signals(latest: dict) -> dict:
    """latest_kospi.json에서 선행신호 등락률을 추출. 누락 필드는 None."""
    mdj = latest.get("market_data_js") or {}

    def from_mdj(key):   # market_data_js.{key}.chg
        v = mdj.get(key)
        return v.get("chg") if isinstance(v, dict) else None

    def from_top(key):   # 최상위 {key}.change_pct
        v = latest.get(key)
        return v.get("change_pct") if isinstance(v, dict) else None

    def from_fut(key):   # futures.{key}.change_pct
        v = (latest.get("futures") or {}).get(key)
        return v.get("change_pct") if isinstance(v, dict) else None

    return {
        "sox":    from_mdj("sox"),
        "nasdaq": from_mdj("nasdaq"),
        "nq":     from_mdj("nq"),
        "ewy":    from_top("ewy"),
        "ai_ah":  ai_after_hours(latest),   # 미국 장 마감 뒤 AI 반도체 시간외 평균(2026-11-18)
        "vix":    from_top("vix"),
        "usdkrw": from_mdj("usd"),   # market_data_js.usd.chg (원/달러 등락률, 원화 약세=하락 압력)
        # 아래 둘은 가중 합산에 직접 쓰지 않고 EWY 잔차 계산에만 쓴다
        "kospi":  from_mdj("kospi"),               # 직전 코스피 세션 등락률
        "post_holiday": bool(latest.get("post_holiday_catchup")),
        "us_stale": bool(latest.get("us_signals_stale")),
        # 실시간 미 지수선물 — 아직 score에 넣지 않는다(가중치 미피팅). 프롬프트 참고용.
        "es":     from_fut("sp500_fut"),
        "ym":     from_fut("dow_fut"),
    }


def ewy_residual(sig: dict):
    """EWY 등락률에서 '이미 실현된 코스피 등락분'을 뺀 잔차.

    EWY(iShares MSCI Korea)는 같은 날 코스피 종가를 그대로 반영한다. 그래서 EWY 등락률을
    통째로 선행신호로 쓰면 **어제 이미 일어난 하락을 오늘 악재로 두 번 세게 된다.**
    (2026-07-24: 코스피 -5.72%, EWY -6.27% → 실제 신규 정보는 잔차 -0.55%뿐인데
     기존 계산은 -6.27×0.3 = -1.88을 통째로 넣어 그것만으로 DN_BAND(-1.2)를 넘겼다.)
    §24가 서사 차원에서 명시한 방지 룰을 prior 계산에도 적용한 것이다.

    잔차 = EWY% − 직전 코스피 세션% — 즉 **미국 시간대에 새로 매겨진 한국 가격**만 남긴다.
    환율 조정은 하지 않는다. usdkrw가 이미 별도 항(가중 -0.8)으로 들어가 있어
    여기서 또 반영하면 FX를 이중 계상한다.

    두 경우엔 잔차를 쓰지 않고 원본 EWY를 그대로 돌려준다.
      · 코스피 등락률이 없을 때 — 뺄 기준이 없다
      · 한국만 단독 휴장한 다음날(post_holiday_catchup) — 두 값의 세션 날짜가 어긋난다.
        이때 EWY 등락은 코스피에 아직 반영된 적 없는 '진짜 신규 정보'가 맞다.
    """
    ewy = sig.get("ewy")
    if ewy is None:
        return None
    kospi = sig.get("kospi")
    if kospi is None or sig.get("post_holiday"):
        return ewy
    return round(ewy - kospi, 3)


def up_probability(score: float) -> float:
    """score가 뜻하는 시초가 상승(전일 종가보다 높게 개장) 확률 0~1."""
    import math
    return 1.0 / (1.0 + math.exp(-(PROB_A + PROB_B * score)))


def _strength(sig: dict, direction: str, p_up: float) -> str:
    """prior 강도. 확률이 극단이고 SOX·EWY 잔차가 같은 방향일 때만 strong.

    713거래일 실측: 확률 80%↑/25%↓ 구간에서 SOX와 EWY 잔차 부호가 같으면 갭 방향 적중 94.1%(202일),
    엇갈리면 59.5%(42일)다. 그래서 확률만으로 strong을 주지 않는다. 엇갈리는 날은 mid로 내린다.
    """
    if direction == "중립":
        return "weak"
    extreme = (direction == "상승" and p_up >= P_STRONG_UP) or (direction == "하락" and p_up <= P_STRONG_DN)
    middle = (direction == "상승" and p_up >= P_MID_UP) or (direction == "하락" and p_up <= P_MID_DN)
    if not extreme:
        return "mid" if middle else "weak"
    if sig.get("stale_keys"):
        return "mid"          # SOX·EWY가 빠진 날은 strong 자격(두 신호 같은 방향)을 따질 수 없다
    sox, resid, vix = sig.get("sox"), sig.get("ewy_resid"), sig.get("vix")
    agree = sox is not None and resid is not None and sox != 0 and resid != 0 and (sox > 0) == (resid > 0)
    vix_contra = vix is not None and (
        (direction == "상승" and vix > VIX_CONTRA) or
        (direction == "하락" and vix < -VIX_CONTRA)
    )
    return "strong" if (agree and not vix_contra) else "mid"


def night_moves(latest: dict):
    """밤사이 선물 네 종목의 등락(%). 하나라도 없거나 값이 이상하면 None — 그날은 미국장 식을 쓴다."""
    moves = (latest.get("night_futures") or {}).get("moves") or {}
    vals = {c: moves.get(c) for c in NIGHT_COINS}
    ok = all(isinstance(v, (int, float)) and abs(v) <= NIGHT_MAX_ABS for v in vals.values())
    return vals if ok else None


def compute_prior(latest: dict) -> dict:
    """코스피 시초가 prior — 밤사이 선물이 있으면 그 평균으로, 없으면 미국장 식으로 정한다(§103).

    `source`는 어느 쪽을 썼는지("night"|"us"), `base_up_pct`는 미국장 식의 확률(비교 기록용)이다.
    score는 늘 미국장 식의 점수다.
    """
    import math
    prior = _compute_us_prior(latest)
    prior.update(source="us", base_up_pct=prior["up_pct"])
    moves = night_moves(latest)
    if moves is None:
        return prior
    avg = sum(moves.values()) / len(moves)
    up = min(99, max(1, round(100 / (1 + math.exp(-(NIGHT_A + NIGHT_B * avg))))))
    prior.update(source="night", up_pct=up, night_avg=round(avg, 2), night_moves=moves,
                 direction="상승" if up >= SIDE_UP else ("하락" if up <= SIDE_DN else "중립"),
                 strength="strong" if (up >= 80 or up <= 20) else ("mid" if (up >= 65 or up <= 35) else "weak"))
    return prior


def _compute_us_prior(latest: dict) -> dict:
    """미국장 식 — 밤사이 선물을 못 받은 날의 대신이자 비교 기준.

    Returns: {"direction": "상승"|"하락"|"중립", "score": float,
              "strength": "strong"|"mid"|"weak", "signals": {...}}
    """
    sig = extract_signals(latest)
    # EWY는 원본이 아니라 잔차로 합산한다(이중 계상 제거). 표시용 원본은 signals에 그대로 남긴다.
    sig["ewy_resid"] = ewy_residual(sig)
    score = 0.0
    used = False
    stale = STALE_ON_US_HOLIDAY if sig.get("us_stale") else ()
    sig["stale_keys"] = list(stale) + (["ewy_resid"] if stale else [])
    for key, w in SIGNAL_WEIGHTS.items():
        if key in stale:
            continue
        v = sig["ewy_resid"] if key == "ewy" else sig.get(key)
        if v is not None:
            score += w * v
            used = True
    if not used:
        return {"direction": "중립", "score": 0.0, "strength": "weak", "up_pct": None, "signals": sig}
    if score > UP_BAND:
        direction = "상승"
    elif score < DN_BAND:
        direction = "하락"
    else:
        direction = "중립"
    p_up = up_probability(score)
    return {
        "direction": direction,
        "score": round(score, 3),
        "strength": _strength(sig, direction, p_up),
        "up_pct": round(p_up * 100),      # 이 score가 뜻하는 시초가 상승 확률(%) — 과거 실측 환산
        "signals": sig,
    }


def _format_night_prior(prior: dict) -> str:
    """밤사이 선물로 정한 날의 프롬프트 블록 — 미국장 숫자는 이미 여기 담겨 있으니 배경으로만 준다."""
    sig, m = prior["signals"], prior["night_moves"]
    fmt = lambda v: f"{v:+.2f}%" if isinstance(v, (int, float)) else "—"
    side = prior_side(prior)
    lines = [
        "\n## 🧭 시초가 방향 계산값 (Python 결정론 계산 — 우선 참고)",
        f"- **시초가 상승 확률: {prior['up_pct']}%** (계산 방향 {prior['direction']}, 강도 {prior['strength']}). "
        f"밤사이 24시간 거래된 한국 주식 선물 네 개의 전날 정규장 마감 대비 등락 평균 **{fmt(prior['night_avg'])}**로 정했다.",
        f"- 코스피200 선물 {fmt(m['KR200'])} · 삼성전자 선물 {fmt(m['SMSN'])} · SK하이닉스 선물 {fmt(m['SKHX'])} · 한국 ETF(EWY) 선물 {fmt(m['EWY'])}",
        "- **up_pct는 이 값에서 출발해 ±10%p 안에서만 조정한다** — 벗어나면 발행 전 검증이 범위 끝으로 되돌린다. "
        + (f"방향은 반드시 **{side} 우위**로 쓴다." if side else "45~55% 사이라 방향은 스스로 정한다."),
        "- 이 선물은 미국장 마감과 그 뒤 소식까지 이미 담은 가격이다. 미국 지수가 이 방향과 반대여도 방향을 뒤집지 말고, "
        "'미국은 올랐지만 밤사이 한국 주식 선물은 내렸다'처럼 **엇갈린 사실 자체를 근거로 쓴다.**",
        "- 본문에서는 '밤사이 거래된 한국 주식 선물'이라고 부르고, 숫자는 **네 개 평균만** 쓴다. 종목 이름에 위 등락을 붙이면 "
        "('삼성전자 -1.2%') 어제 주가 등락으로 읽히니 쓰지 않는다.",
        f"- 배경(직전 미국장): SOX {fmt(sig.get('sox'))} · 나스닥 {fmt(sig.get('nasdaq'))} · NQ선물 {fmt(sig.get('nq'))} · EWY {fmt(sig.get('ewy'))}"
        f" · 원/달러 {fmt(sig.get('usdkrw'))} · VIX {fmt(sig.get('vix'))} · AI 반도체 시간외 {fmt(sig.get('ai_ah'))}",
    ]
    if sig.get("ewy_resid") is not None and sig.get("kospi") is not None and sig["ewy_resid"] != sig.get("ewy"):
        lines.append(f"- EWY {fmt(sig.get('ewy'))} 중 직전 코스피 {fmt(sig['kospi'])}는 이미 실현된 등락이다. 새 정보는 {fmt(sig['ewy_resid'])}뿐이니 "
                     "EWY 등락 전체를 간밤 새로 나온 악재·호재로 쓰지 않는다.")
    if sig.get("stale_keys"):
        lines.append("- **미국만 쉰 다음 날이다.** 위 미국장 값은 그 뒤 열린 코스피가 이미 반영했다 — '간밤 새로 들어온 신호'로 쓰지 않는다.")
    lines.append("- 전일 국내 등락에 끌려가지 않는다. 계산값이 전일 방향과 다르면 계산값을 따른다.")
    return "\n".join(lines) + "\n"


def format_prior_for_prompt(prior: dict) -> str:
    """prior를 LLM 프롬프트에 주입할 한국어 텍스트 블록으로 포맷."""
    if prior.get("source") == "night":
        return _format_night_prior(prior)
    sig = prior["signals"]
    def fmt(v):
        return f"{v:+.2f}%" if isinstance(v, (int, float)) else "—"
    lines = [
        "\n## 🧭 선행신호 방향 prior (Python 결정론 계산 — 우선 참고)",
        f"- 계산 방향: **{prior['direction']}** (강도 {prior['strength']}, score {prior['score']})",
        *([f"- **이 score가 뜻하는 시초가 상승 확률: {prior['up_pct']}%** — 과거 713거래일에서 같은 score였던 날"
           " 실제로 전일 종가보다 높게 열린 비율로 환산한 값이다. **up_pct는 이 값에서 출발한다.**"
           " 뉴스·이벤트로 조정하되 **±10%p 안에서만** 한다 — 이 범위를 벗어난 값은 발행 전 검증 단계가"
           " 범위 끝으로 되돌린다. 이 확률이 55% 이상이면 방향은 상승 우위, 45% 이하면 하락 우위여야 하고,"
           " 다르게 내면 검증 단계가 그 방향으로 다시 쓰게 한다. 45~55%일 때만 방향을 스스로 정한다."
           " 근거가 빈약하면 이 값을 그대로 쓴다."]
          if prior.get("up_pct") is not None else []),
        f"- SOX {fmt(sig.get('sox'))} · 나스닥 {fmt(sig.get('nasdaq'))} · NQ선물 {fmt(sig.get('nq'))} "
        f"· EWY {fmt(sig.get('ewy'))} · 원/달러 {fmt(sig.get('usdkrw'))} · VIX {fmt(sig.get('vix'))}"
        f" · AI 반도체 시간외 {fmt(sig.get('ai_ah'))}",
        "- 이 값들은 직전 미국장 종가로, 전일 한국 마감 **이후** 정보를 반영한다. 단 'AI 반도체 시간외'는 미국 장 마감 뒤"
        " 지금까지(엔비디아·마이크론·브로드컴·TSMC·AMD 평균) 움직임이라 장 마감 뒤 실적 반응이 여기 들어 있다 — score에 반영돼 있다.",
    ]
    if sig.get("stale_keys"):
        lines.append(
            "- **미국만 쉰 다음 날이다.** 위 SOX·나스닥·EWY·VIX·AI 반도체 시간외는 직전 미국장 값이라 그 뒤 열린 코스피"
            " 세션이 이미 반영했다 — score에서 뺐고 나스닥 선물만 남겼다. 본문에서도 이 값들을 '간밤 새로 들어온 신호'로 쓰지 않는다."
        )
    live = [(n, sig.get(k)) for n, k in (("S&P선물", "es"), ("NQ선물", "nq"), ("다우선물", "ym"))
            if sig.get(k) is not None]
    if live:
        lines.append(
            "- **지금 이 순간 살아있는 유일한 신호 — 미 지수선물**: "
            + " · ".join(f"{n} {fmt(v)}" for n, v in live)
            + ". 위 SOX·나스닥·EWY는 전부 직전 미국장 **종가**라 6시간 이상 묵은 값이고, 선물은"
            " 브리핑 생성 시각까지 계속 거래된 값이다. **종가와 선물 방향이 엇갈리면 선물이 더 신선한"
            " 정보다.** (단 선물은 아직 score 가중 합산에 넣지 않았으므로 위 score에는 반영돼 있지 않다 —"
            " 판단할 때 별도로 감안하라.)"
        )
    resid = sig.get("ewy_resid")
    if resid is not None and sig.get("kospi") is not None and resid != sig.get("ewy"):
        lines.append(
            f"- **EWY 이중 계상 주의**: EWY {fmt(sig.get('ewy'))} 중 직전 코스피 {fmt(sig.get('kospi'))}는"
            f" **이미 실현된 하락/상승분**이다. 오늘 새로 들어온 정보는 잔차 **{fmt(resid)}**뿐이다."
            " prior는 이 잔차로 계산했다. 본문에서도 EWY 등락률 전체를 '간밤 새로 들어온 악재/호재'로"
            " 쓰지 말고, 쓰려면 반드시 직전 코스피 등락률과 함께 제시해 중복분을 드러내라."
        )
    lines += [
        "- **충돌 해소 규칙**: 전일 코스피가 ±3% 이상 크게 움직인 다음날, 위 선행신호가 전일 국내 방향과 "
        "모순되면 — 더 신선한 정보이므로 — **선행신호(prior) 방향을 따른다.** 전일 국내 등락에 앵커링하지 않는다.",
    ]
    return "\n".join(lines) + "\n"


# ── prior 구속 게이트(2026-10-12) — AI가 계산값을 뒤집으면 더 틀렸다(시초가 기준 prior 73.5% vs AI 68.2%, 라이브 49일) ──
UP_PCT_TOLERANCE = 10      # AI의 up_pct가 prior 확률에서 벗어날 수 있는 폭(%p)
SIDE_UP, SIDE_DN = 55, 45  # prior 확률이 이 밖이면 방향이 정해진 것으로 본다. 45~55는 동전 던지기라 AI 판단에 맡긴다


def prior_side(prior: dict):
    """prior 확률이 가리키는 방향. 확률이 없거나 45~55 사이면 None(구속하지 않는다)."""
    up = (prior or {}).get("up_pct")
    if up is None:
        return None
    return "상승" if up >= SIDE_UP else ("하락" if up <= SIDE_DN else None)


def direction_breaks_prior(prior: dict, llm_direction: str) -> bool:
    """AI 방향이 prior 확률이 가리키는 방향과 다른가. '중립·혼조'도 다른 것으로 본다 —
    prior가 한쪽을 가리키는데 판단을 보류한 날은 한 번도 맞히지 못했다(6일 중 0일)."""
    side = prior_side(prior)
    return side is not None and side not in (llm_direction or "")


def clamp_up_pct(llm_up, prior_up, tol: int = UP_PCT_TOLERANCE):
    """AI의 up_pct를 prior 확률 ±tol 안으로 당긴다. 구속할 근거(prior 확률)가 없으면 그대로 둔다."""
    if prior_up is None or not isinstance(llm_up, (int, float)):
        return llm_up
    lo, hi = max(1, prior_up - tol), min(99, prior_up + tol)
    return int(min(max(round(llm_up), lo), hi))


def prior_contradicts_direction(prior: dict, llm_direction: str) -> bool:
    """strong prior가 LLM 방향과 정반대인지. (오버라이드 발동 조건)"""
    if prior.get("strength") != "strong":
        return False
    pd = prior.get("direction")
    if pd == "상승" and "하락" in (llm_direction or ""):
        return True
    if pd == "하락" and "상승" in (llm_direction or ""):
        return True
    return False


# ── 미국 브리핑용 prior ──────────────
# 21:15 KST에 살아 있는 값으로 S&P500 상승 마감 확률을 정한다. 593거래일에서 어제 SOX·VIX를 섞으면 방향 적중이
# 57.7%로 떨어지고 S&P 선물 단독이 65.8%였다(2026-11-03) — SOX·VIX는 표시·기록용으로만 남긴다.
US_PRIOR_PATH = Path(__file__).resolve().parent / "config" / "us_close_prior.json"
T_FUT_US = 0.5          # strength 표기용 선물 임계 (%) — advisory라 게이트 아님


def us_up_pct(es_change):
    """S&P 선물 등락이 속한 구간의 과거 상승 마감 비율(%). 구간표나 선물 값이 없으면 None."""
    if not isinstance(es_change, (int, float)):
        return None
    try:
        rows = json.loads(US_PRIOR_PATH.read_text(encoding="utf-8"))["bands"]
    except (OSError, ValueError, KeyError):
        return None
    for b in rows:
        if (b["lo"] is None or es_change >= b["lo"]) and (b["hi"] is None or es_change < b["hi"]):
            return b["up_pct"]
    return None


def clamp_us_up_pct(llm_up, prior_up, tol: int = UP_PCT_TOLERANCE):
    """AI의 미국 up_pct를 구간표 ±tol 안으로 당긴다. 코스피와 달리 미국엔 방향 재생성이 없어 50%는 넘지 못하게 한다
    — AI와 선물이 갈린 11일 중 AI가 맞힌 건 4일이었다(2026-11-03)."""
    fixed = clamp_up_pct(llm_up, prior_up, tol)
    if prior_up is None or not isinstance(fixed, int):
        return fixed
    return min(fixed, 49) if prior_up < 50 else max(fixed, 51) if prior_up > 50 else fixed


def extract_signals_us(latest: dict) -> dict:
    """latest_us.json에서 미국 선행신호 등락률을 추출. 누락 필드는 None."""
    futures = latest.get("futures") or {}
    mdj = latest.get("market_data_js") or {}

    def from_fut(key):   # futures.{key}.change_pct
        v = futures.get(key)
        return v.get("change_pct") if isinstance(v, dict) else None

    sox = mdj.get("sox")
    vix = latest.get("vix")
    return {
        "sp500_fut":  from_fut("sp500_fut"),
        "nasdaq_fut": from_fut("nasdaq_fut"),
        "dow_fut":    from_fut("dow_fut"),
        "sox":        sox.get("chg") if isinstance(sox, dict) else None,
        "vix":        vix.get("change_pct") if isinstance(vix, dict) else None,
    }


def _strength_us(sig: dict, direction: str) -> str:
    """미국 prior 강도 (표기용 — 오버라이드 게이트 아님)."""
    prim = [x for x in (sig.get("sp500_fut"), sig.get("nasdaq_fut")) if x is not None and x != 0]
    if direction == "중립" or not prim:
        return "weak"
    agree = all((x > 0) == (prim[0] > 0) for x in prim)
    if not agree:
        return "weak"
    vix = sig.get("vix")
    vix_contra = vix is not None and (
        (direction == "상승" and vix > VIX_CONTRA) or
        (direction == "하락" and vix < -VIX_CONTRA)
    )
    if any(abs(x) >= T_FUT_US for x in prim) and not vix_contra:
        return "strong"
    return "mid"


def compute_prior_us(latest: dict) -> dict:
    """미국 브리핑 prior — S&P 선물 구간표로 상승 마감 확률을 정한다. 선물이 없으면 판단하지 않는다."""
    sig = extract_signals_us(latest)
    up = us_up_pct(sig.get("sp500_fut"))
    if up is None:
        return {"direction": "중립", "score": 0.0, "strength": "weak", "up_pct": None, "signals": sig}
    direction = "상승" if up > 50 else "하락" if up < 50 else "중립"
    return {
        "direction": direction,
        "score": round(sig["sp500_fut"], 3),
        "strength": _strength_us(sig, direction),
        "up_pct": up,
        "signals": sig,
    }


def format_prior_for_prompt_us(prior: dict) -> str:
    """미국 prior를 LLM 프롬프트에 주입할 한국어 텍스트 블록으로 포맷."""
    sig = prior["signals"]
    def fmt(v):
        return f"{v:+.2f}%" if isinstance(v, (int, float)) else "—"
    lines = [
        "\n## 🧭 선행신호 방향 prior (Python 결정론 계산 — 우선 참고)",
        f"- 지금 선물: S&P {fmt(sig.get('sp500_fut'))} · 나스닥 {fmt(sig.get('nasdaq_fut'))} · 다우 {fmt(sig.get('dow_fut'))}",
        *([f"- **S&P 선물이 이 구간일 때 그날 S&P500이 오른 비율은 {prior['up_pct']}%다(과거 약 600거래일 실측).**"
           " up_pct는 이 값에서 출발한다. 뉴스·실적으로 조정하되 **±10%p 안에서만** 하고 50%를 넘겨 방향을 뒤집지 않는다"
           " — 벗어나면 발행 전 검증이 되돌린다."]
          if prior.get("up_pct") is not None else []),
        f"- 참고: SOX {fmt(sig.get('sox'))}는 **직전 정규장** 등락이고 프리마켓 정보가 아니다. 다음 날 S&P 방향과 상관이"
        " 거의 없어(5년 -0.01) 확률 근거로 쓰지 않는다.",
    ]
    return "\n".join(lines) + "\n"
