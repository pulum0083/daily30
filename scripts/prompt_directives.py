# 그날 데이터로 만드는 프롬프트 지시문 — 세션 라벨·지수 위치·현직 인물·날짜별 일지·이벤트 시제·KST 날짜

from __future__ import annotations
import json
import re
from datetime import datetime
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from claude_common import BASE_DIR


def _investor_to_eok(it: dict) -> dict:
    """investor_trading.net(백만원)을 프롬프트용 억원으로 바꾼 사본. 원본은 그대로 둔다(supply_history·화면이 백만원을 쓴다).

    2026-11-10 실사고 — 코스피 아침 프롬프트가 백만원 그대로 받아, 모델이 100으로 나눈 숫자에 '백만원'을 붙여
    "외국인 6,895백만원 순매도"(실제 6,895억원)가 나갔다. 마감 브리핑과 같은 단위(억원)로 맞춘다.
    """
    import copy
    out = copy.deepcopy(it or {})
    for actor in ("foreign", "institution", "individual"):
        if isinstance(out.get(actor), dict) and isinstance(out[actor].get("net"), (int, float)):
            out[actor]["net"] = round(out[actor]["net"] / 100)
    if out:
        out["_unit"] = "억원"
    return out


def _us_news_session_directive(date_str: str, news_summary: dict | None) -> str:
    """미국 브리핑 — 뉴스가 다루는 세션을 못박는다.

    미국 브리핑은 프리마켓(21:15 KST)에 나가는데 RSS로 모은 기사는 **직전 정규장 마감**을
    다룬다. 그 등락을 "지금·프리마켓"으로 옮겨 쓰면 §26 재발이다(직전 정규장 종가를
    프리마켓 실체결가인 양 실은 사고).

    세션 날짜는 fetch_news가 계산해 `news_session`으로 넘긴 값만 쓴다 — 여기서 다시
    계산하면 판정이 두 곳에 생긴다(§30).
    """
    session = (news_summary or {}).get("news_session") or {}
    prev = session.get("date")
    if not prev:
        return ""
    return (
        f"## 뉴스 세션 기준 (중요)\n"
        f"이 브리핑은 {date_str} **미국 프리마켓** 시간에 발행된다. 함께 제공된 뉴스"
        f"(catalysts·catalyst_sources)는 모두 **직전 정규장({prev}) 마감**을 다룬 기사다.\n"
        f"- 뉴스에서 온 등락·수치는 **\"직전 정규장에서\"**로 서술한다. "
        f"**\"지금·현재·프리마켓에서\"라고 쓰지 않는다.**\n"
        f"- 프리마켓 현재 상태는 뉴스가 아니라 **시장 데이터 실측**에서만 가져온다.\n"
        f"- 개별 종목의 지금 등락은 `us_candidates`의 `change_pct`(발행 시점 프리마켓 체결가)다. 어제 밀린 종목이 지금"
        f" 오르고 있으면 \"눌리고 있어요\"라고 쓰지 않는다 — 발행 전 검증이 그 문장을 실측으로 바꾼다.\n\n"
    )


# 반도체 계열 타이틀 판정 — 섹터 이름·지수·대표 종목. 새 이름이 자주 나오면 여기에 더한다.
_SEMI_TITLE_RE = re.compile(
    r"반도체|메모리|HBM|D램|DRAM|낸드|파운드리|SOX|SK하이닉스|하이닉스|삼성전자|삼성·|엔비디아|마이크론|브로드컴|AMD|TSMC|ASML|인텔|샌디스크",
    re.I)
TITLE_LOOKBACK = 6      # 최근 타이틀 몇 개를 보나(세 브리핑 합쳐 이틀치)
TITLE_SEMI_MAX = 2      # 그중 반도체 타이틀이 이 수에 닿으면 이번엔 다른 주인공을 고른다


def is_semi_title(title: str) -> bool:
    return bool(_SEMI_TITLE_RE.search(title or ""))


def recent_titles(date_str: str, briefing_type: str, n: int = TITLE_LOOKBACK) -> list:
    """이번 브리핑보다 먼저 발행된 타이틀 [(날짜, 종류, 제목)] — 최신 먼저. 원본은 디스크의 발행본이다(§4)."""
    from site_index import _archive_headline
    from html_common import BRIEFINGS_DIR
    order = ["us", "close", "kospi"]                       # 하루 안에서 늦게 나온 것부터
    me = "close" if briefing_type == "kospi-close" else briefing_type
    out = []
    days = sorted((p.name for p in BRIEFINGS_DIR.glob("20??-??-??") if p.name <= date_str), reverse=True)
    for d in days:
        for t in (order[order.index(me) + 1:] if d == date_str else order):
            title = _archive_headline(d, t)
            if title:
                out.append((d, t, title))
            if len(out) >= n:
                return out
    return out


def _title_variety_directive(date_str: str, briefing_type: str) -> str:
    """타이틀이 반도체로 쏠리지 않게 최근 타이틀을 보여준다(2026-12-28 사용자 요청 — 12월 타이틀 57개 중 39개가 반도체).
    타이틀의 주인공만 정한다. 예측·이슈·본문에서 반도체를 다루는 양은 바꾸지 않는다."""
    try:
        rows = recent_titles(date_str, briefing_type)
    except Exception as e:
        print(f"[call_claude] 최근 타이틀 지시 생략: {e}", file=sys.stderr)
        return ""
    if not rows:
        return ""
    semi = sum(is_semi_title(t) for _, _, t in rows)
    print(f"[call_claude] 최근 타이틀 {len(rows)}개 중 반도체 {semi}개")
    field = "market_title" if briefing_type == "kospi-close" else "todays_view.view_title"
    ko = {"kospi": "코스피 아침", "close": "코스피 마감", "us": "미국"}
    s = (f"## 최근 타이틀 — {field}은 이것들과 겹치지 않게 쓴다\n"
         + "".join(f"- {d[5:]} {ko[t]}: {title}\n" for d, t, title in rows)
         + "위 목록은 피하라고 주는 것이다. 문장을 베끼지 말고, 여기 나온 비유(예: 잔치·숙취·몸살·산타)와 문장 틀을 다시 쓰지 않는다.\n")
    if semi >= TITLE_SEMI_MAX:
        s += (f"**최근 {len(rows)}개 중 {semi}개가 반도체 이야기다. 이번 {field}에는 반도체·메모리·SOX와 반도체 기업 이름"
              "(삼성전자·SK하이닉스·엔비디아·마이크론·브로드컴·AMD·TSMC 등)을 넣지 않는다.** 오늘 데이터에서 반도체를 뺀 가장 새로운 사실"
              "(수급 주체·다른 섹터·금리·환율·지표·정책·다른 기업·시장 폭)로 쓴다.\n"
              "예외는 하나다 — 지수가 하루 3% 이상 움직였고 그 원인이 반도체인 날. 반도체 주가가 크게 움직였다는 것만으로는 예외가 아니다.\n"
              "이 규칙은 타이틀에만 적용한다. 보조 문장·본문·이슈·예측에서는 반도체를 평소대로 다루고, 타이틀 때문에 사실을 바꾸지 않는다.\n")
    return s + "\n"


def warn_semi_title(date_str: str, briefing_type: str, analysis: dict) -> bool:
    """반도체를 빼라고 한 날 타이틀에 그대로 들어왔으면 로그를 남긴다. 지수 급변일 예외가 있어 고치지는 않는다."""
    title = (analysis.get("todays_view") or {}).get("view_title") or analysis.get("market_title") or ""
    if not is_semi_title(title):
        return False
    try:
        semi = sum(is_semi_title(t) for _, _, t in recent_titles(date_str, briefing_type))
    except Exception:
        return False
    if semi >= TITLE_SEMI_MAX:
        print(f"[call_claude] ⚠️ 최근 반도체 타이틀 {semi}개인데 또 반도체 타이틀: {title}", file=sys.stderr)
        return True
    return False


def _session_label_directive(date_str: str, briefing_type: str,
                             news_summary: dict | None = None) -> str:
    """'간밤' 표기 지시문 — 월요일·휴일 다음날은 직전 미국장이 어제가 아니다.

    2026-07-27 실사고: 월요일 브리핑이 지난 금요일(7/24) 미국장을 "간밤"으로 서술.
    프롬프트만으로는 새므로 validate_analysis.fix_overnight_labels가 발행 직전 한 번 더 잡는다.

    미국 브리핑은 성격이 다르다 — '간밤'이 아니라 '뉴스가 어느 세션 것인가'가 쟁점이라
    별도 지시문으로 갈라 처리한다.
    """
    if briefing_type == "us":
        return _us_news_session_directive(date_str, news_summary)
    if briefing_type != "kospi":
        return ""
    try:
        from datetime import date as _d
        from session_label import prev_us_session, us_session_label
        y, m, dd = (int(x) for x in date_str.split("-"))
        today = _d(y, m, dd)
        prev = prev_us_session(today)
        label = us_session_label(today)
    except Exception:
        return ""
    if label == "간밤":
        return ""
    return (
        f"## 직전 미국장 표기 (중요)\n"
        f"오늘({date_str})이 참조하는 직전 미국장은 **{prev} ({label})**이다. "
        f"어젯밤 미국장은 열리지 않았으므로 **'간밤'·'어젯밤'·'밤사이'라고 쓰지 말고 "
        f"'{label}'로 쓴다.** 국내 직전 거래일도 같은 날이다.\n\n"
    )


def _index_position_directive(analysis_data: dict | None) -> str:
    """주요 지수가 52주 고·저 대비 어디에 있는지를 프롬프트에 명시한다.

    등락률만 보면 "+0.32% 상승"에서 "사상 최고 수준을 다시 확인했다"로 넘어가는 비약을
    막을 근거가 모델에게 없다. 2026-08-24·2026-08-26 코스피 아침 브리핑이 둘 다 이
    비약을 저질렀고(실측 S&P500은 52주 고점 대비 -1.6%), §28 게이트가 스칼라 산문에서
    잡아 **발행을 통째로 차단**했다 — 그날 브리핑이 아예 안 나갔다.

    게이트는 최종 방어선이라 그대로 두고(자동 교정이 불가능한 산문은 차단이 맞다),
    애초에 모델이 그 주장을 안 하도록 실측 위치를 미리 준다. 임계 1%는 게이트의
    `snap["level"] < snap["high_52w"] * 0.99` 와 같은 값이다 — 두 곳이 어긋나면
    프롬프트가 허용한 표현을 게이트가 막는 모순이 생기므로 함께 바꾼다.
    """
    idx = (analysis_data or {}).get("index_52w") or {}
    rows = []
    for label, d in idx.items():
        if not isinstance(d, dict):
            continue
        price, hi, lo = d.get("price"), d.get("high_52w"), d.get("low_52w")
        if not (price and hi and lo):
            continue
        from_hi = d.get("pct_from_52w_high")
        if from_hi is None:
            from_hi = (price - hi) / hi * 100
        near_high = price >= hi * 0.99
        near_low = price <= lo * 1.01
        verdict = ("52주 고점권 — 최고 표현 가능" if near_high
                   else "52주 저점권 — 최저 표현 가능" if near_low
                   else "고점도 저점도 아님 — 최상급 표현 금지")
        rows.append(f"- {label}: 현재 {price:,.2f} / 52주 고점 {hi:,.2f} "
                    f"({from_hi:+.2f}%) / 52주 저점 {lo:,.2f} → {verdict}")
    if not rows:
        return ""

    return (
        "## 지수 최상급 표현 규칙 (반드시 지킬 것)\n\n"
        "'사상 최고'·'최고치 경신'·'신고가'·'역대 최고' 같은 표현은 그 지수가 **52주 고점의 "
        "99% 이상**일 때만 쓴다. '사상 최저'·'신저가'도 52주 저점의 101% 이하일 때만 쓴다.\n"
        "그날 올랐다는 사실만으로 최고 표현을 쓰지 않는다 — 상승과 신고가는 다른 주장이다.\n\n"
        + "\n".join(rows) +
        "\n\n위 실측이 '최상급 표현 금지'인 지수에 최고·최저 표현을 쓰면 발행 검증에서 "
        "차단돼 브리핑이 아예 나가지 못한다. 대신 '상승 마감'·'고점권에서 버티는 중'처럼 "
        "실측이 뒷받침하는 표현을 쓴다.\n\n"
    )


def _officeholder_directive() -> str:
    """현직 인물(연준 의장 등)을 프롬프트에 못박는다 — 모델은 학습 시점 인물을 쓴다.

    2026-10-26 코스피 브리핑이 '파월 발언 톤'이라고 썼다(실제 의장은 2026-05-22부터 워시, §29에서도 같은 오류).
    발행 직전 validate_analysis.fix_officeholder_names()가 한 번 더 교정한다(프롬프트는 새기 때문이다).
    """
    try:
        table = json.loads((BASE_DIR / "scripts" / "config" / "officeholders.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    rows = []
    for key, o in table.items():
        if key.startswith("_") or not isinstance(o, dict):
            continue
        former = "·".join(o.get("former") or [])
        rows.append(f"- 현재 {o['role']}: **{o['full_name']}**({o['since']} 취임)"
                    + (f" — {former}는 현직이 아니다. {o.get('former_note', '')}" if former else ""))
    if not rows:
        return ""
    return ("## 현직 인물 (반드시 지킬 것)\n" + "\n".join(rows) +
            "\nFOMC 기자회견·의장 발언 등 그 자리의 역할을 쓸 때는 반드시 현직 이름을 쓴다.\n\n")


def _us_session_log_directive(date_str: str, analysis_data: dict | None) -> str:
    """최근 미국 세션 일지(날짜별 등락) — 사건을 실제로 일어난 날짜에 붙이게 한다.

    2026-10-26(월) 브리핑이 목요일(10/22) 메타 충격을 '지난 금요일 미 증시는 메타 우려로 흔들렸다'로 썼다
    (금요일 SOX +0.44%·DRAM +3.02% 반등). 직전 세션 일봉만 받던 모델에겐 날짜를 가를 근거가 없었다.
    """
    log = (analysis_data or {}).get("us_recent_sessions") or {}
    if not log:
        return ""
    try:
        from datetime import date as _d
        from session_label import prev_us_session, us_session_label
        y, m, dd = (int(x) for x in date_str.split("-"))
        today = _d(y, m, dd)
        prev, label = str(prev_us_session(today)), us_session_label(today)
    except Exception:
        prev, label = "", ""
    dows = "월화수목금토일"
    by_date = {}
    for name, rows in log.items():
        for r in rows or []:
            if isinstance(r, dict) and r.get("date") and isinstance(r.get("pct"), (int, float)):
                by_date.setdefault(r["date"], []).append(f"{name} {r['pct']:+.2f}%")
    if not by_date:
        return ""
    lines = []
    for ds in sorted(by_date, reverse=True):
        d = _d(*(int(x) for x in ds.split("-")))
        tag = f" ← 직전 미국장({label})" if ds == prev and label else ""
        lines.append(f"- {d.month}/{d.day}({dows[d.weekday()]}){tag}: " + ", ".join(by_date[ds]))
    return ("## 최근 미국 세션 일지 (사건 날짜 확인용)\n" + "\n".join(lines) +
            "\n뉴스의 사건(실적 충격·급락·반등)은 위 일지에서 **실제로 그 움직임이 있었던 날짜**로 쓴다. "
            "직전 미국장보다 앞선 날의 일을 직전 미국장의 일처럼 쓰지 않는다 — 그날을 '목요일'처럼 명시한다.\n\n")


_AFTER_HOURS_NAMES = {"NVDA": "엔비디아", "AAPL": "애플", "MSFT": "마이크로소프트", "AMZN": "아마존",
                      "META": "메타", "GOOGL": "알파벳", "MU": "마이크론", "AVGO": "브로드컴", "TSM": "TSMC",
                      "DELL": "델", "VRT": "버티브", "AMD": "AMD", "ORCL": "오라클"}
AFTER_HOURS_MIN_PCT = 1.0   # 마감 뒤 이만큼 넘게 움직인 종목만 적는다


def _after_hours_directive(analysis_data: dict | None) -> str:
    """미국 정규장 마감 뒤(시간외) 움직임을 정규장 등락과 떼어 적는다 — 코스피 아침(2026-11-18 실사고).

    엔비디아가 06:20 KST 실적 발표 뒤 시간외 +3%였는데, 데이터엔 '어제 종가 대비 지금'
    한 숫자만 있어 브리핑이 정규장 하락 서사('전 CEO 사임 여진')만 썼다. 값은 price_quotes가
    직전 정규장 종가와 지금 체결가로 계산한 since_close_pct다.
    """
    near = [e for e in ((analysis_data or {}).get("earnings_near") or []) if isinstance(e, dict) and e.get("ticker")]
    near_txt = ""
    if near:
        near_txt = ("## 직전 미국장 전후로 실적을 냈을 수 있는 회사 (야후 실적 일정 — 발표 여부 미확인)\n" +
                    "\n".join(f"- {_AFTER_HOURS_NAMES.get(e['ticker'], e['ticker'])}({e['ticker']}): 일정 {e.get('calendar_date', '')}"
                               for e in near) +
                    "\n이 회사들의 실적 결과(매출·가이던스·AI 설비투자)와 발표 뒤 주가 반응을 뉴스 요약에서 찾아, 삼성전자·SK하이닉스"
                    "(HBM·메모리 수요)로 이어지는 흐름을 먼저 다룬다. 야후 일정은 하루 어긋나거나 아직 발표 전일 수 있다 — 뉴스에서 결과가"
                    " 확인되지 않으면 발표됐다고 쓰지 않는다.\n\n")
    rows = []
    for grp in ("bigtech", "ai_infra"):
        for t, d in ((analysis_data or {}).get(grp) or {}).items():
            pct = (d or {}).get("since_close_pct")
            if isinstance(pct, (int, float)) and abs(pct) >= AFTER_HOURS_MIN_PCT:
                reg = d.get("regular_change_pct")
                reg_txt = f"정규장 {reg:+.2f}% 마감 → " if isinstance(reg, (int, float)) else ""
                rows.append((abs(pct), f"- {_AFTER_HOURS_NAMES.get(t, t)}({t}): {reg_txt}마감 뒤 시간외 {pct:+.2f}%"))
    etf = []   # EWY·DRAM ETF는 크기와 상관없이 늘 나눠 적는다 — 07:25 시간외 값을 정규장 등락으로 쓰지 않게(2026-12-09 점검: EWY -2.82% vs 정규장 -2.65%)
    for key, name in (("ewy", "EWY(한국 ETF)"), ("dram_etf", "DRAM ETF")):
        d = (analysis_data or {}).get(key) or {}
        reg, pct = d.get("regular_change_pct"), d.get("since_close_pct")
        if isinstance(reg, (int, float)) and isinstance(pct, (int, float)):
            etf.append(f"- {name}: 정규장 {reg:+.2f}% 마감 → 마감 뒤 시간외 {pct:+.2f}% (시장 데이터의 change_pct {d.get('change_pct', 0):+.2f}%는 둘을 합친 값)")
    if etf:
        near_txt += ("## ETF 정규장 등락과 시간외를 나눠 쓴다\n" + "\n".join(etf) +
                     "\n본문에 이 ETF의 등락을 쓸 땐 정규장 등락을 쓰고, 시간외 움직임은 따로 '시간외에서'라고 적는다.\n\n")
    if not rows:
        return near_txt
    rows.sort(reverse=True)
    return near_txt + ("## 미국 장 마감 뒤 움직임 (지금 시간외 체결 기준)\n" + "\n".join(r for _, r in rows) +
            "\n정규장 등락과 마감 뒤 움직임은 서로 다른 사건이다 — 섞지 않는다. 마감 뒤에 크게 움직였으면 그 원인"
            "(장 마감 뒤 실적·가이던스·발표)을 뉴스 요약에서 찾아 **간밤 정규장 서사보다 먼저** 다룬다. 원인이 뉴스에 없으면"
            " 원인을 지어내지 말고 '시간외에서 올랐다/내렸다'까지만 쓴다.\n\n")


def _calendar_tense_directive(analysis_data: dict | None) -> str:
    """이미 끝난 고영향 경제 이벤트를 예고형으로 쓰지 않도록 발행 시점 시제를 주입한다.

    코스피 아침(07:25)·미국(21:15) 브리핑은 그날 03:00 KST FOMC보다 뒤에 나가는데,
    캘린더 소스가 `actual`을 절대 채우지 않아 모델에겐 모든 이벤트가 "미발표"로 보였다
    (2026-07-30 실사고 — SERVICE_RULES §29). fetch_data가 시각을 비교해 붙인
    `status`가 유일한 근거이므로, 그 결과를 프롬프트에 명시적으로 넣는다.

    US 프롬프트에는 economic_calendar 설명 자체가 없었으므로 이 지시가 세 브리핑
    모두를 한 번에 덮는다.
    """
    cal = (analysis_data or {}).get("economic_calendar") or {}
    today = [e for e in (cal.get("today") or []) if isinstance(e, dict)]
    released = [e for e in today if e.get("status") == "released"]
    if not released:
        return ""

    def _fmt(e):
        return f"- {e.get('title', '')} ({e.get('date_kst', '')})"

    lines = [
        "## 경제 이벤트 시제 (반드시 지킬 것)",
        "",
        "아래 이벤트는 이 브리핑이 나가는 시점에 **이미 끝났다**. "
        "'예정'·'앞두고'·'대기'·'유력하지만'처럼 예고형으로 쓰지 말고 결과로 서술한다.",
        *[_fmt(e) for e in released],
        "",
        "결과 수치는 **뉴스 요약에 실제로 있을 때만** 쓴다. 없으면 발표됐다는 사실만 적거나 "
        "아예 언급하지 않는다 — 결과를 추정·생성하지 않는다.",
        "forecast는 시장 예상치일 뿐이므로 이미 끝난 이벤트에 결과처럼 쓰지 않는다.",
    ]

    upcoming = [e for e in today if e.get("status") == "upcoming"]
    if upcoming:
        lines += ["", "반면 아래는 아직 발표 전이므로 예고형으로 쓴다.",
                  *[_fmt(e) for e in upcoming]]

    return "\n".join(lines) + "\n\n"


def _event_when_directive(date_str: str, analysis_data: dict | None) -> str:
    """미국 경제 이벤트의 한국 시각을 '오늘/내일 새벽' 표기로 못박는다(2026-10-28 실사고).

    07:25 코스피 아침 브리핑이 FOMC 결과(10/29 03:00 KST)를 "오늘 새벽 … 예정"이라 썼다 —
    미국 날짜(ET) 기준 '오늘'이었다. 캘린더의 KST 시각을 브리핑 날짜와 비교한 표기를 그대로 주고,
    발행 직전 validate_analysis.fix_event_day_words()가 같은 계산(event_when)으로 한 번 더 고친다.
    사흘 안 미국 이벤트가 없으면 아무것도 넣지 않는다.
    """
    try:
        from event_when import day_word, earnings_label, is_minutes, minutes_meeting_month, us_events, week_word, when_label
        today = datetime.strptime(date_str, "%Y-%m-%d").date()
    except Exception:
        return ""
    evs = [e for e in us_events((analysis_data or {}).get("economic_calendar"))
           if 0 <= (e["dt"].date() - today).days <= 6]   # 이틀 안만 주던 것을 한 주로 넓혔다 — 사흘 뒤 FOMC를 '다음 주'로 썼다(2026-12-08)
    try:   # 기업 실적(미국 장 마감 뒤 = 한국 다음 날 새벽) — '브로드컴이 오늘 실적'을 막는다(2026-12-09 점검)
        from gate_events import _earnings_events
        evs += [e for e in _earnings_events() if 0 <= (e["dt"].date() - today).days <= 6]
    except Exception:
        pass
    if not evs:
        return ""
    lines = ["## 미국 이벤트 시각 (한국 시간 — 반드시 지킬 것)", "",
             "미국 이벤트는 아래 한국 시간 표기를 그대로 쓴다. 미국 날짜(ET)로 '오늘'이라 쓰지 않는다 — "
             "예를 들어 미국 시간 오늘 오후 2시 FOMC는 한국 시간 '내일 새벽 3시'다. "
             "'이번 주'·'다음 주'도 아래 한국 시간 주(월~일) 표기를 따른다."]
    for e in evs:
        wk = None if day_word(e["dt"], today) else week_word(e["dt"], today)   # 오늘·내일·모레면 주 표기는 군더더기
        label = earnings_label(e["dt"], today) if e.get("earnings") else when_label(e["date_kst"], today)
        line = f"- {e['title']} → '{label}'" + (f" — {wk}" if wk else "") if e.get("earnings") else \
            f"- {e['title']} ({e['date_kst']}) → '{label}'" + (f" — {wk}" if wk else "")
        if is_minutes(e["title"]):   # 공개 달이 아니라 회의 달로 부른다(2026-11-18 실사고)
            line += (f" — {minutes_meeting_month(e['dt'])}월 회의 의사록이다(의사록은 회의 약 3주 뒤 공개). "
                     f"공개되는 달로 '{e['dt'].month}월 의사록'이라 쓰지 않는다")
        lines.append(line)
    return "\n".join(lines) + "\n\n"
