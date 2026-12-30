# 휴장일 목록 네 벌(브리핑 작업·서버 2개·종목 홈)이 서로 같은지 지킨다
import re
from datetime import date, timedelta
from pathlib import Path

import holiday_check as hc

ROOT = Path(__file__).resolve().parent.parent
YEARS = ("2026", "2027")


def _js(path):
    src = re.search(r"HOLIDAYS = new Set\(\[(.*?)\]\)", (ROOT / path).read_text(encoding="utf-8"), re.S)[1]
    return {d for d in re.findall(r"'(\d{4}-\d{2}-\d{2})'", src)
            if d[:4] in YEARS and date.fromisoformat(d).weekday() < 5}


def _py(is_open, monkeypatch):
    monkeypatch.setattr(hc, "check_with_pandas_calendars", lambda *a: None)   # 운영 서버엔 그 패키지가 없다
    d, out = date(int(YEARS[0]), 1, 1), set()
    while d.year <= int(YEARS[-1]):
        if d.weekday() < 5 and not is_open(d):
            out.add(d.isoformat())
        d += timedelta(days=1)
    return out


def test_korean_lists_match(monkeypatch):
    py = _py(hc.check_kospi_open, monkeypatch)
    assert py == _js("api/_market-calendar.mjs")
    line = next(l for l in (ROOT / "web/assets/stocks-home.js").read_text(encoding="utf-8").splitlines() if "var H=new Set(" in l)
    assert py == {d for d in re.findall(r"'(\d{4}-\d{2}-\d{2})'", line) if d[:4] in YEARS and date.fromisoformat(d).weekday() < 5}
    assert len([d for d in py if d.startswith("2027")]) == 16


def test_us_lists_match(monkeypatch):
    py = _py(hc.check_us_open, monkeypatch)
    assert py == _js("api/_us-market-calendar.mjs")
    assert len([d for d in py if d.startswith("2027")]) == 10


def test_new_year_and_first_session(monkeypatch):
    monkeypatch.setattr(hc, "check_with_pandas_calendars", lambda *a: None)
    assert not hc.check_kospi_open(date(2027, 1, 1)) and not hc.check_us_open(date(2027, 1, 1))
    assert hc.check_kospi_open(date(2027, 1, 4)) and hc.check_us_open(date(2027, 1, 4))
    assert hc.us_close_minutes(date(2027, 11, 26)) == 13 * 60
