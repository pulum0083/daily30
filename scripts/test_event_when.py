# 미국 이벤트 시각 표기('오늘/내일 새벽')를 KST 기준으로 고치는지 — 2026-10-28 FOMC 실사고 리플레이
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import event_when as ew
import validate_analysis as va
import call_claude as cc

CAL = {"today": [], "upcoming": [
    {"title": "FOMC Statement", "country": "USD", "date_kst": "2026-10-29 03:00 KST"},
    {"title": "Federal Funds Rate", "country": "USD", "date_kst": "2026-10-29 03:00 KST"},
    {"title": "Advance GDP q/q", "country": "USD", "date_kst": "2026-10-29 21:30 KST"},
    {"title": "BOJ Policy Rate", "country": "JPY", "date_kst": "2026-10-30 12:00 KST"},
]}
TODAY = date(2026, 10, 28)
EVS = ew.us_events(CAL)


def test_incident_sentence_becomes_tomorrow_dawn():
    s = "오늘 새벽 FOMC 결과 발표(기준금리 동결 전망, 예상 <b>4.00%</b>)가 예정돼 있어요 — 발표 전까지는 관망 심리가 상단을 누를 수 있어요."
    assert ew.fix_day_words(s, EVS, TODAY).startswith("내일 새벽 FOMC 결과 발표")


def test_correct_and_unrelated_words_are_kept():
    assert ew.fix_day_words("내일 새벽 FOMC를 봐요.", EVS, TODAY) == "내일 새벽 FOMC를 봐요."
    assert ew.fix_day_words("오늘 새벽 엔비디아가 올랐어요.", EVS, TODAY) == "오늘 새벽 엔비디아가 올랐어요."
    assert ew.fix_day_words("오늘 밤 FOMC 결과가 나와요.", EVS, TODAY) == "오늘 밤 FOMC 결과가 나와요."   # 내일 새벽 3시를 '오늘 밤'이라 부르는 건 자연스럽다


def test_evening_event_day_is_fixed_and_nearest_event_wins():
    assert ew.fix_day_words("오늘 밤 GDP 발표와 내일 새벽 FOMC를 봐요.", EVS, TODAY) == "내일 밤 GDP 발표와 내일 새벽 FOMC를 봐요."


def test_released_today_event_stays_today():
    cal = {"today": [{"title": "FOMC Statement", "country": "USD", "date_kst": "2026-10-28 03:00 KST", "status": "released"}]}
    assert ew.fix_day_words("오늘 새벽 FOMC는 동결했어요.", ew.us_events(cal), TODAY) == "오늘 새벽 FOMC는 동결했어요."


def test_non_us_events_are_ignored_and_labels():
    assert all(e["title"] != "BOJ Policy Rate" for e in EVS)
    assert ew.when_label("2026-10-29 03:00 KST", TODAY) == "내일 새벽 3시"
    assert ew.when_label("2026-10-29 21:30 KST", TODAY) == "내일 밤 9시 30분"
    assert ew.when_label("2026-11-02 03:00 KST", TODAY) == "11/2(월) 새벽 3시"


def test_gate_corrects_nested_outlook(monkeypatch):
    import datetime as _d

    class _Fixed(_d.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 10, 28, 7, 25, tzinfo=tz)
    monkeypatch.setattr(_d, "datetime", _Fixed)
    a = {"todays_view": {"outlook": [{"tag": "event", "text": "오늘 새벽 FOMC 결과 발표가 예정돼 있어요."}]}}
    corrections = []
    assert va.fix_event_day_words(a, CAL, corrections) == 1
    assert a["todays_view"]["outlook"][0]["text"] == "내일 새벽 FOMC 결과 발표가 예정돼 있어요."
    assert corrections


def test_prompt_directive_lists_korean_time():
    d = cc._event_when_directive("2026-10-28", {"economic_calendar": CAL})
    assert "FOMC Statement (2026-10-29 03:00 KST) → '내일 새벽 3시'" in d
    assert "BOJ" not in d
    assert cc._event_when_directive("2026-10-28", {"economic_calendar": {}}) == ""


# ── FOMC 의사록은 회의 달로 부른다(2026-11-18 실사고) ─────────────────────────────
MIN_CAL = {"today": [], "upcoming": [
    {"title": "FOMC Meeting Minutes", "country": "USD", "date_kst": "2026-11-19 04:00 KST"},
    {"title": "FOMC Member Daly Speaks", "country": "USD", "date_kst": "2026-11-19 02:15 KST"},
]}
MIN_EVS = ew.us_events(MIN_CAL)
INCIDENT = "내일 새벽 4시 FOMC 11월 의사록이 공개돼요. 금리 경로에 대한 힌트가 나오면 환율·외국인 수급 방향이 다시 흔들릴 수 있어요."


def test_minutes_month_incident_replay():
    out = ew.fix_minutes_month(INCIDENT, MIN_EVS)
    assert out.startswith("내일 새벽 4시 FOMC 10월 회의 의사록이 공개돼요.")
    assert ew.fix_day_words(out, MIN_EVS, date(2026, 11, 18)) == out    # '내일 새벽'은 맞으니 그대로


def test_minutes_month_keeps_meeting_month_and_needs_calendar():
    assert ew.fix_minutes_month("10월 FOMC 의사록이 나와요.", MIN_EVS) == "10월 FOMC 의사록이 나와요."
    assert ew.fix_minutes_month("11월 FOMC 의사록이 나와요.", MIN_EVS) == "10월 FOMC 회의 의사록이 나와요."
    assert ew.fix_minutes_month(INCIDENT, EVS) == INCIDENT                # 의사록 이벤트가 없는 주엔 판단하지 않는다
    assert ew.minutes_meeting_month(ew._parse_kst("2026-12-31 04:00 KST")) == 12   # 12/8~9 회의 → 12/30 ET 공개


def test_minutes_gate_and_directive(monkeypatch):
    a = {"todays_view": {"outlook": [{"tag": "event", "text": INCIDENT}]}}
    corrections = []
    assert va.fix_fomc_minutes_month(a, MIN_CAL, corrections) == 1
    assert "FOMC 10월 회의 의사록" in a["todays_view"]["outlook"][0]["text"] and corrections
    d = cc._event_when_directive("2026-11-18", {"economic_calendar": MIN_CAL})
    assert "FOMC Meeting Minutes (2026-11-19 04:00 KST) → '내일 새벽 4시' — 10월 회의 의사록이다" in d
    assert "'11월 의사록'이라 쓰지 않는다" in d


# ── '이번 주/다음 주'도 KST 주로 판정한다(2026-12-08 실사고) ────────────────────────
# 12/7(월) 21:15 미국 브리핑이 "다음 주 FOMC·CPI를 앞두고"라고 썼다 — 실제는 12/10(목) 04:00·22:30 KST, 이번 주.
WK_CAL = {"today": [], "upcoming": [
    {"title": "FOMC Statement", "country": "USD", "date_kst": "2026-12-10 04:00 KST"},
    {"title": "Federal Funds Rate", "country": "USD", "date_kst": "2026-12-10 04:00 KST"},
    {"title": "CPI m/m", "country": "USD", "date_kst": "2026-12-10 22:30 KST"},
]}
WK_EVS = ew.us_events(WK_CAL)
WK_INCIDENT = "VIX는 다시 들썩이고, 20일선 아래로 밀린 S&P500은 다음 주 <b>FOMC·CPI</b>를 앞두고 체력을 시험받고 있어요."


def test_week_word_kst_weeks():
    mon = date(2026, 12, 7)
    from datetime import datetime as _dt
    assert ew.week_word(_dt(2026, 12, 10, 4), mon) == "이번 주"
    assert ew.week_word(_dt(2026, 12, 13, 22), mon) == "이번 주"        # 일요일까지 이번 주
    assert ew.week_word(_dt(2026, 12, 14, 4), mon) == "다음 주"
    assert ew.week_word(_dt(2026, 12, 14, 4), date(2026, 12, 11)) == "다음 주"   # 금요일 기준 다음 월요일
    assert ew.week_word(_dt(2026, 12, 22, 4), mon) is None


def test_week_incident_replay():
    out = ew.fix_week_words(WK_INCIDENT, WK_EVS, date(2026, 12, 7))
    assert "이번 주 <b>FOMC·CPI</b>" in out and "다음 주" not in out


def test_week_words_kept_when_right_or_unrelated():
    today = date(2026, 12, 7)
    ok = "이번 주 FOMC를 앞두고 관망 심리가 짙어요."
    assert ew.fix_week_words(ok, WK_EVS, today) == ok
    other = "다음 주에는 엔비디아 실적이 기다리고 있어요. FOMC는 목요일 새벽이에요."   # 주 표현이 이벤트에 붙지 않았다
    assert ew.fix_week_words(other, WK_EVS, today) == other
    nxt = "다음 주 PPI도 남아 있어요."   # 캘린더(이번 주치)에 없는 이벤트 — 판단하지 않는다
    assert ew.fix_week_words(nxt, WK_EVS, today) == nxt


def test_week_gate_and_directive(monkeypatch):
    import datetime as _d

    class _Fixed(_d.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, 7, 21, 15, tzinfo=tz)
    monkeypatch.setattr(_d, "datetime", _Fixed)
    a = {"todays_view": {"dek": WK_INCIDENT}}
    corrections = []
    assert va.fix_event_day_words(a, WK_CAL, corrections) == 1
    assert "이번 주 <b>FOMC·CPI</b>" in a["todays_view"]["dek"]
    d = cc._event_when_directive("2026-12-07", {"economic_calendar": WK_CAL})
    assert "FOMC Statement (2026-12-10 04:00 KST) → '12/10(목) 새벽 4시' — 이번 주" in d
    assert "CPI m/m (2026-12-10 22:30 KST) → '12/10(목) 밤 10시 30분' — 이번 주" in d


# ── 기업 실적(2026-12-09 점검: '브로드컴이 오늘 실적 발표' — 미국 장 마감 뒤라 한국은 내일 새벽) ──
def _earn():
    return ew.earnings_events([{"name": "브로드컴", "ticker": "AVGO", "us_date": "2026-12-09"}])


def test_earnings_today_becomes_tomorrow_dawn():
    out = ew.fix_earnings_day_words("브로드컴이 오늘 실적 발표를 앞두고 있어요 — AI 반도체 수요.", _earn(), date(2026, 12, 9))
    assert out.startswith("브로드컴이 내일 새벽 실적 발표를")


def test_earnings_right_or_natural_words_kept():
    ev = _earn()
    for t in ("내일 새벽 브로드컴 실적이 나와요.", "오늘 밤 브로드컴 실적이 나와요.",
              "오늘 코스피는 브로드컴 실적을 기다리며 관망했어요."):
        assert ew.fix_earnings_day_words(t, ev, date(2026, 12, 9)) == t
    assert ew.fix_earnings_day_words("오늘 새벽 브로드컴 실적이 나왔어요.", ev, date(2026, 12, 10)) == "오늘 새벽 브로드컴 실적이 나왔어요."
