# 월가 연말 목표치 페이지(street_targets.py) — 개수·가운데값·지난 기록·해가 바뀔 때·홈 줄
import copy
import json
from datetime import date
from pathlib import Path

import street_targets as st

ROOT = Path(__file__).resolve().parent.parent


def _data():
    return json.loads((ROOT / "web" / "views" / "wall-street-2027" / "data.json").read_text(encoding="utf-8"))


def _frozen(close=7349.16, asof="2026-12-21"):
    """2026-12-21 종가로 고정 — 매일 아침 갱신돼도 테스트 값이 바뀌지 않게."""
    d = copy.deepcopy(_data())
    d.update({"asof": asof, "close": close})
    d["closes"]["2026"] = close
    d["daily"] = [p for p in d["daily"] if p[0] <= "2026-12-21"]
    return d


def test_설정_모든_목표치와_예상에_출처가_있다():
    c = st.load()
    names = [f["name"] for f in c["firms"]]
    assert len(names) == len(set(names)) == 20
    for f in c["firms"]:
        assert f["source"]["url"].startswith("https://") and f["when"]
        if f.get("range"):
            assert f["target"] == sum(f["range"]) / 2 and f["was"] == sum(f["was_range"]) / 2
    assert all(h["url"].startswith("https://") for h in c["history"])
    assert all(v["firm"] in names for v in c["views"])


def test_손으로_쓴_문장의_숫자가_목표치와_같다():
    c = st.load()
    by = {f["name"]: f for f in c["firms"]}
    for n in ("제프리스", "JP모건"):
        assert f"{n}은 {by[n]['was']:,}에서 {by[n]['target']:,}으로" in c["cut_note"].replace("제프리스는", "제프리스은")
    for x in c["eps"]["cases"]:
        assert by[x["name"]]["target"] == x["target"] and abs(x["eps"] * x["pe"] / x["target"] - 1) < .01
        assert c["eps"]["lo"] <= x["eps"] <= c["eps"]["hi"]


def test_2026년_12월_21일_요약():
    s = st.summary(st.load(), _frozen())
    assert (s["n"], s["up"], s["median"], s["lo"], s["hi"]) == (20, 19, 8450, 7000, 9000)
    assert (s["hn"], s["said_up"], s["above"]) == (17, 17, 12)
    assert s["fell"] == [2008, 2015, 2018, 2022]          # 2011년 −0.003%는 제자리
    assert s["near"] == [2010, 2016, 2025]
    assert round(s["miss"]) == 13


def test_주의할_점의_가장_크게_빗나간_두_해():
    hist = [h for h in st.history(st.load(), _frozen()) if h["done"]]
    assert sorted(h["year"] for h in sorted(hist, key=lambda h: -abs(h["miss"]))[:2]) == [2008, 2022]


def test_타이틀():
    c, d = st.load(), _frozen()
    assert st.headline(c, st.summary(c, d)) == ("월가 20곳 중 19곳이 “2027년도 오른다”", "지난 17번도 전부 그렇게 말했다")
    assert st.headline(c, st.summary(c, _frozen(6900)))[0] == "월가 20곳 모두 “2027년도 오른다”"


def test_해가_바뀌면_2026년이_지난_기록으로_들어간다():
    c, d = st.load(), _frozen()
    d.update({"asof": "2027-01-15", "close": 7800.0})     # 지금은 7,800이어도 '오른다' 기준은 2026년 마지막 종가
    ctx = st.context(c, d)
    assert ctx["s"]["hn"] == 18 and ctx["s"]["base"] == 7349.16 and ctx["s"]["up"] == 19
    assert ctx["ly"]["title"] == "2026년은 어땠나"
    assert "2026년 말보다" in ctx["consensus_line"]
    assert not any("live" in y["cls"] for y in ctx["years"]["cols"])


def test_화면_값():
    ctx = st.context(st.load(), _frozen())
    rows = ctx["firms"]["rows"]
    assert [r["name"] for r in rows if r["med"]] == ["시포트 리서치"]      # 가운데값 줄은 8,500과 8,400 사이
    assert rows[-1]["cls"] == "dn" and all(r["cls"] == "up" for r in rows[:-1])
    assert all(0 <= r["x"] <= 100 for r in rows)
    live = ctx["years"]["cols"][-2]
    assert "live" in live["cls"] and "진행 중" in live["tip"][0]
    assert ctx["years"]["cols"][-1]["next"] and "8,250" in ctx["years"]["cols"][-1]["tip"][1]
    assert [y for y in ctx["years"]["cols"] if y["label"] == "11"][0]["cls"] == "flat"
    stifel = [v for v in ctx["views"] if v["name"] == "스티펠"][0]
    assert stifel["text"].startswith("20곳 가운데 유일하게 지금보다 낮아요.")


def test_홈_줄():
    r = st.home_row(st.load(), _frozen())
    assert r["title"] == "20곳 중 19곳이 “2027년도 오른다”" and sum(r["bins"]) == 20
    assert r["since"] == 14.98 and r["now"] == 1.75


def test_마지막_종가가_직전_미국장이_아니면_쓰지_않는다(monkeypatch):
    import midterm_compare as mc
    monkeypatch.setattr(mc, "fetch_daily", lambda s: [("2026-12-17", 1.0, 1.0, 1.0)])
    assert st.collect(st.load(), date(2026, 12, 22)) is None


def test_해마다_마지막_종가만_모은다():
    c = {"id": "x", "history": [{"year": 2025}, {"year": 2026}], "last_year": {"year": 2026}}
    rows = [("2024-12-30", 1.0), ("2024-12-31", 2.0), ("2025-06-02", 3.0), ("2025-12-31", 4.0), ("2026-01-02", 5.0), ("2027-01-04", 6.0)]
    d = st.build(c, rows)
    assert d["closes"] == {"2024": 2.0, "2025": 4.0, "2026": 5.0}
    assert d["daily"] == [["2025-12-31", 4.0], ["2026-01-02", 5.0]] and d["close"] == 6.0
