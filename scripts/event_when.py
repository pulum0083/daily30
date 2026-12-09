# 미국 경제 이벤트 시각을 브리핑 날짜(KST) 기준 '오늘/내일 새벽'으로 바꾸는 단일 소스 — 프롬프트 지시와 발행 직전 교정이 함께 쓴다
"""2026-10-28 실사고: 07:25 코스피 아침 브리핑이 FOMC 결과(10/28 14:00 ET = 10/29 03:00 KST)를
"오늘 새벽 FOMC 결과 발표가 예정돼 있어요"라고 썼다. 07:25에 '오늘 새벽'은 이미 지났고,
실제로는 '내일 새벽'이다. 미국 날짜(ET) 기준으로 '오늘'을 쓴 것이다.

캘린더(fetch_data._bucket_calendar_events)는 이미 KST 시각(date_kst)을 갖고 있으므로
그 시각을 브리핑 날짜와 비교해 한국어 상대 표기를 결정론으로 만든다.
"""
import re
from datetime import date, datetime, timedelta

# 미국 이벤트 제목 조각 → 한국어 본문에서 그 이벤트를 가리키는 말
_ALIASES = [
    ("FOMC", ("FOMC", "연준")),
    ("Federal Funds", ("FOMC", "연준")),
    ("Non-Farm", ("고용", "비농업")),
    ("Unemployment", ("실업률",)),
    ("CPI", ("CPI", "소비자물가")),
    ("PPI", ("PPI", "생산자물가")),
    ("PCE", ("PCE",)),
    ("GDP", ("GDP",)),
    ("Retail Sales", ("소매판매",)),
    ("ISM", ("ISM",)),
]
_ACRONYM = re.compile(r"\b([A-Z]{3,5})\b")
_DAY_WORDS = ("오늘", "내일", "모레")
_EARLY_WORDS = ("새벽", "아침", "오전")
_DAY_TIME = re.compile(r"(오늘|금일|내일|모레)(\s*)(새벽|아침|오전|오후|저녁|밤)")
# 문장 경계 — 마침표 뒤 공백·줄바꿈. "4.00%" 같은 소수점에서 끊지 않는다
_SENT_SPLIT = re.compile(r"((?<=[.!?])\s+|\n+)")
_WD = "월화수목금토일"


def _parse_kst(s):
    try:
        return datetime.strptime(str(s)[:16], "%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        return None


def part_of_day(hour: int) -> str:
    if hour < 6:
        return "새벽"
    if hour < 9:
        return "아침"
    if hour < 12:
        return "오전"
    if hour < 18:
        return "오후"
    if hour < 21:
        return "저녁"
    return "밤"


def day_word(dt: datetime, today: date):
    """브리핑 날짜 기준 '오늘'·'내일'·'모레'. 그 밖이면 None."""
    diff = (dt.date() - today).days
    return _DAY_WORDS[diff] if 0 <= diff < len(_DAY_WORDS) else None


def when_label(date_kst: str, today: date):
    """'2026-10-29 03:00 KST' → '내일 새벽 3시'. 사흘 넘게 떨어지면 '10/31(토) 새벽 3시'."""
    dt = _parse_kst(date_kst)
    if not dt:
        return None
    clock = f"{dt.hour if dt.hour <= 12 else dt.hour - 12}시" + (f" {dt.minute}분" if dt.minute else "")
    if dt.hour == 0:
        clock = "0시" + (f" {dt.minute}분" if dt.minute else "")
    head = day_word(dt, today) or f"{dt.month}/{dt.day}({_WD[dt.weekday()]})"
    return f"{head} {part_of_day(dt.hour)} {clock}"


def keywords(title: str) -> set:
    kws = set(_ACRONYM.findall(title or ""))
    for frag, words in _ALIASES:
        if frag in (title or ""):
            kws.update(words)
    return kws


# '이번 주/다음 주'도 한국 시간 주(월~일)로 판정한다(2026-12-08 실사고: 12/7(월) 미국 브리핑이
# 12/10(목) 04:00 KST FOMC·22:30 CPI를 "다음 주 FOMC·CPI를 앞두고"라고 썼다). 프롬프트 지시는 이틀 안
# 이벤트만 주고 있었고, 주 표현은 발행 직전 교정도 보지 않았다.
_WEEK_WORDS = ("이번 주", "다음 주")
_WEEK_RE = re.compile(r"(이번|다음)(\s?)주(?!말|식|가|간)")
_WEEK_AFTER, _WEEK_BEFORE = 20, 12   # 주 표현과 이벤트 이름 사이 최대 거리(글자) — 그보다 멀면 다른 얘기일 수 있다


def week_word(dt: datetime, today: date):
    """브리핑 날짜 기준 그 이벤트가 '이번 주'인지 '다음 주'인지(한국 시간, 월요일 시작). 그 밖이면 None."""
    diff = (dt.date() - timedelta(days=dt.weekday()) - (today - timedelta(days=today.weekday()))).days // 7
    return _WEEK_WORDS[diff] if 0 <= diff < len(_WEEK_WORDS) else None


def fix_week_words(text: str, events: list, today: date) -> str:
    """'다음 주 FOMC'처럼 미국 이벤트 바로 앞(뒤)에 붙은 주 표현이 실제 KST 주와 다르면 고친다.

    같은 문장 안에서 이벤트 이름이 주 표현 뒤 20자·앞 12자 안에 있을 때만 본다. 그 안에 든 이벤트들의
    실제 주가 서로 다르거나, 캘린더(이번 주치)에 없는 이벤트면 판단하지 않는다.
    """
    if not text or not events or "주" not in text:
        return text

    def fix_sentence(sent):
        hits = []
        for ev in events:
            for k in ev["kws"]:
                for km in re.finditer(re.escape(k), sent):
                    hits.append((km.start(), km.end(), ev))
        if not hits:
            return sent

        def repl(m):
            near = [ev for st, en, ev in hits
                    if 0 <= st - m.end() <= _WEEK_AFTER or 0 <= m.start() - en <= _WEEK_BEFORE]
            rights = {week_word(ev["dt"], today) for ev in near}
            if len(rights) != 1:
                return m.group(0)
            right = rights.pop()
            if not right or right.startswith(m.group(1)):
                return m.group(0)
            return right.replace(" ", m.group(2))
        return _WEEK_RE.sub(repl, sent)

    parts = _SENT_SPLIT.split(text)
    return "".join(fix_sentence(p) if i % 2 == 0 else p for i, p in enumerate(parts))


# FOMC 의사록은 회의 3주 뒤에 공개된다 — 공개되는 달로 'N월 의사록'이라 부르면 틀린다(2026-11-18 실사고:
# 10/27~28 회의 의사록을 11/19 04:00 KST 공개라 "FOMC 11월 의사록"이라고 썼다).
MINUTES_LAG_DAYS = 21
_MINUTES_MONTH = re.compile(r"(\d{1,2})월(\s*)(FOMC\s*)?(회의\s*)?의사록")


def is_minutes(title: str) -> bool:
    return "FOMC" in (title or "") and "Minutes" in (title or "")


def minutes_meeting_month(dt: datetime) -> int:
    """의사록 공개 시각(KST) → 그 의사록의 회의 달. 11/19 04:00 KST 공개 → 10월(10/27~28 회의)."""
    return (dt - timedelta(days=MINUTES_LAG_DAYS)).month


def fix_minutes_month(text: str, events: list) -> str:
    """'FOMC 11월 의사록'처럼 공개 달을 회의 달로 쓴 표기를 '10월 회의 의사록'으로 고친다.

    캘린더에 FOMC 의사록 이벤트가 있을 때만 본다. 이미 회의 달을 쓴 표기('10월 의사록')는 그대로 둔다.
    """
    mins = [e for e in events if is_minutes(e.get("title"))]
    if not text or not mins or "의사록" not in text:
        return text
    month = minutes_meeting_month(mins[0]["dt"])

    def repl(m):
        if int(m.group(1)) == month:
            return m.group(0)
        return f"{month}월{m.group(2)}{m.group(3) or ''}회의 의사록"
    return _MINUTES_MONTH.sub(repl, text)


def us_events(calendar) -> list:
    """캘린더(today+upcoming)에서 미국 이벤트만 [{title, dt, kws}]로."""
    out = []
    for bucket in ("today", "upcoming"):
        for e in ((calendar or {}).get(bucket) or []):
            if not isinstance(e, dict) or e.get("country") != "USD":
                continue
            dt = _parse_kst(e.get("date_kst"))
            kws = keywords(e.get("title", ""))
            if dt and kws:
                out.append({"title": e.get("title", ""), "dt": dt, "date_kst": e.get("date_kst"), "kws": kws})
    return out


def fix_day_words(text: str, events: list, today: date) -> str:
    """문장 안 '오늘/내일 새벽·아침·오전'이 같은 문장의 미국 이벤트 실제 KST 날짜와 다르면 고친다.

    한 문장에 이벤트가 여럿이면 그 표현에 가장 가까운 이벤트를 기준으로 삼는다.
    시간대 말과 이벤트 시각이 오전/오후로 엇갈리면(예: '오늘 새벽'인데 가장 가까운 이벤트가 밤 9시) 판단하지 않는다.
    '오늘 밤'이 다음 날 새벽 이벤트를 가리키는 건 우리말로 자연스러우니 그대로 둔다.
    """
    if not text or not events:
        return text

    def fix_sentence(sent):
        hits = []   # (위치, 이벤트)
        for ev in events:
            for k in ev["kws"]:
                for km in re.finditer(re.escape(k), sent):
                    hits.append((km.start(), ev))
        if not hits:
            return sent

        def repl(dm):
            pos = dm.start()
            ev = min(hits, key=lambda h: abs(h[0] - pos))[1]
            hour, tw = ev["dt"].hour, dm.group(3)
            word = "오늘" if dm.group(1) == "금일" else dm.group(1)
            right = day_word(ev["dt"], today)
            if tw in ("밤", "저녁") and hour < 6 and right and _DAY_WORDS.index(right) == _DAY_WORDS.index(word) + 1:
                return dm.group(0)   # '오늘 밤'(= 내일 새벽 3시) — 자연스러운 말투
            if (hour < 12) != (tw in _EARLY_WORDS):
                return dm.group(0)   # 시간대가 엇갈리면 다른 이벤트 얘기일 수 있다
            if not right or right == word:
                return dm.group(0)
            return right + dm.group(2) + part_of_day(hour)
        return _DAY_TIME.sub(repl, sent)

    parts = _SENT_SPLIT.split(text)   # 짝수 칸이 문장, 홀수 칸이 경계
    return "".join(fix_sentence(p) if i % 2 == 0 else p for i, p in enumerate(parts))


# 기업 실적 — 2026-12-09 점검: 07:25 코스피 브리핑이 "브로드컴이 오늘 실적 발표를 앞두고 있어요"라고 썼다.
# 브로드컴은 미국 12/9 장 마감 뒤(한국 12/10 새벽) 발표다. 실적 이벤트 설정(scripts/config/earnings_events.json)은
# 회사 공지로 확인한 미국 날짜만 두고 "모두 미국 장 마감 뒤 발표"다 — 한국 시각은 다음 날 새벽 6시 무렵이다.
_EARN_DAY = re.compile(r"(오늘|금일|내일|모레)(\s*)(새벽|아침|오전|오후|저녁|밤)?(\s*)")


def earnings_events(events: list) -> list:
    """실적 이벤트 설정 → [{title, dt(KST), date_kst, kws}]. 미국 장 마감(16:00 ET) 뒤라 한국 시각은 다음 날 새벽이다."""
    try:
        import pytz
        ny, seoul = pytz.timezone("America/New_York"), pytz.timezone("Asia/Seoul")
    except Exception:
        return []
    out = []
    for e in events or []:
        try:
            d = datetime.strptime(e["us_date"], "%Y-%m-%d")
        except (KeyError, TypeError, ValueError):
            continue
        dt = ny.localize(d.replace(hour=16)).astimezone(seoul).replace(tzinfo=None)
        kws = {k for k in (e.get("name"), e.get("ticker")) if k}
        if kws:
            out.append({"title": f"{e.get('name') or e.get('ticker')} 실적", "dt": dt,
                        "date_kst": dt.strftime("%Y-%m-%d %H:%M KST"), "kws": kws, "earnings": True})
    return out


def fix_earnings_day_words(text: str, events: list, today: date) -> str:
    """'브로드컴이 오늘 실적 발표'처럼 같은 문장에 회사 이름·'실적'과 함께 나온 오늘/내일/모레가
    실제 한국 날짜와 다르면 '내일 새벽'처럼 고친다. '오늘 밤'(= 내일 새벽)은 자연스러운 말투라 둔다."""
    if not text or not events or "실적" not in text:
        return text

    def fix_sentence(sent):
        if "실적" not in sent:
            return sent
        hits = [(km.start(), ev) for ev in events for k in ev["kws"] for km in re.finditer(re.escape(k), sent)]
        if not hits:
            return sent

        def repl(m):
            pos, ev = min(hits, key=lambda h: abs(h[0] - m.start()))
            # '오늘 코스피는 브로드컴 실적을 기다리며'처럼 날짜 말이 다른 일을 가리킬 수 있다 —
            # 회사 이름 가까이(12자)·'실적'이 바로 뒤(10자 안)일 때만 실적 날짜로 본다
            if abs(pos - m.start()) > 12 or "실적" not in sent[m.end():m.end() + 10]:
                return m.group(0)
            word = "오늘" if m.group(1) == "금일" else m.group(1)
            right = day_word(ev["dt"], today)
            if not right or right == word:
                return m.group(0)
            tw = m.group(3)
            if tw in ("밤", "저녁") and _DAY_WORDS.index(right) == _DAY_WORDS.index(word) + 1:
                return m.group(0)
            return f"{right} 새벽" + (m.group(4) or " ")   # 장 마감 뒤 발표 = 한국 새벽 5~6시
        return _EARN_DAY.sub(repl, sent)

    parts = _SENT_SPLIT.split(text)
    return "".join(fix_sentence(p) if i % 2 == 0 else p for i, p in enumerate(parts))


def earnings_label(dt: datetime, today: date) -> str:
    """실적 발표 한국 시각 표기 — 발표 시각이 정확하지 않아 '내일 새벽(미국 장 마감 뒤)'까지만 쓴다."""
    head = day_word(dt, today) or f"{dt.month}/{dt.day}({_WD[dt.weekday()]})"
    return f"{head} 새벽(미국 장 마감 뒤 발표)"
