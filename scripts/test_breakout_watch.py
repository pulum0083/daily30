# 돌파 관찰 목록(§88) 테스트 — 돌파 판정·결과 추적·렌더 게이트·11/5 실데이터 렌더
import json
import sys
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parent))
import breakout_watch as bw  # noqa: E402
import generate_html as gh  # noqa: E402
from gen_testkit import gen_patch  # noqa: E402

TODAY = {"t": "A", "name": "에이", "close": 103.0, "chg": 1.0, "pivot": 100.0, "entry": 100.0, "stop": 95.0}


def build(d: dict, **kw) -> dict:
    """오늘 돌파·기다림·결과만 주면 수집 파일 모양으로 감싸 그린다."""
    return gh.build_breakout_watch({"breakout_watch": {"asof": d["asof"], "vcp": d}}, **kw)


def test_build_checks_date_and_backtest_file(tmp_path, monkeypatch):
    p = tmp_path / "data"
    p.mkdir()
    d = {"asof": "2026-11-05", "date": "2026-11-06", "vcp": {"today": [TODAY], "wait": [], "track": []}}
    (p / "breakout_watch.json").write_text(json.dumps(d, ensure_ascii=False))
    gen_patch(monkeypatch, "DATA_DIR", p)
    assert gh.build_breakout_watch({}, "2026-11-07") == {}
    a = {}
    assert gh.build_breakout_watch(a, "2026-11-06")["bw"]["asof_label"] == "11/5(목) 종가 기준"
    assert a["breakout_watch"]["asof"] == "2026-11-05"          # 스냅샷에 남는다
    gen_patch(monkeypatch, "BREAKOUT_BACKTEST_PATH", tmp_path / "none.json")
    assert gh.build_breakout_watch({}, "2026-11-06") == {}




def test_us_template_includes_section_after_sp500():
    src = (Path(gh.TEMPLATES_DIR) / "briefings" / "us.html").read_text()
    assert src.index("sp500_ma200.html") < src.index("breakout_watch.html") < src.index('class="divider"')


def test_order_by_cap_sorts_all_lists_and_trims():
    r = {"today": [{"t": "S"}, {"t": "B"}],
         "wait": [{"t": f"W{i}", "close": 96.0 + i / 2, "stop": 95.0, "pivot": 100.0} for i in range(8)],
         "track": [{"t": "X"}, {"t": "Y"}, {"t": "Z"}]}
    # 기다리는 중은 시총이 아니라 막대가 많이 찬 순(2026-12-12) — 개수도 그 순서로 자른다
    caps = {"B": 3e12, "S": 1e10, "W7": 9e11, "W3": 5e11, "Y": 2e11, "Z": 1e11}
    bw.order_by_cap(r, caps)
    assert [x["t"] for x in r["today"]] == ["B", "S"]
    assert [x["t"] for x in r["wait"]][:2] == ["W7", "W6"] and len(r["wait"]) == 6 and r["wait_more"] == 2
    assert [x["t"] for x in r["track"]] == ["Y", "Z", "X"]          # 시총을 못 읽은 X는 뒤로
    assert r["track"][2]["cap"] is None and r["today"][0]["cap"] == 3e12


def test_cap_label():
    assert gh._cap_label(3.92e12) == "$3.9조" and gh._cap_label(8.5e10) == "$850억" and gh._cap_label(None) == ""


def test_render_closed_below_entry_1124():
    """2026-11-24 — 장중에 기준선을 넘었다가 그 아래로 끝난 종목을 '넘었어요'로 쓰지 않고, 요약도 그 수를 센다(2026-11-26)."""
    snap = json.loads((Path(__file__).resolve().parents[1] / "web/briefings/2026-11-25/us/analysis_snapshot.json").read_text())
    ctx = build(snap["breakout_watch"])
    b = ctx["bw"]
    assert (len(b["today"]), b["n_held"], b["n_live"], b["n_done"]) == (6, 2, 2, 3)
    assert b["summary"] == ("오늘 6종목이 장중에 최근 고점을 넘었고, 그중 리제네론·펜테어만 종가까지 그 위를 지켰어요. "
                            "앞서 돌파한 종목 중 2개는 아직 이어지고(평균 +5.7%), 3개는 끝났어요(평균 −6.4%).")
    html = gh.make_env().get_template("sections/breakout_watch.html").render(**ctx)
    assert "기준선 $980.55" in html and "손절까지 6.5%" in html     # REGN 종가 987.09
    assert "장중만 · 종가가 기준선보다 3.6% 아래" in html                              # GEN 29.95
    assert "장중만 · 종가가 기준선 바로 아래" in html                                   # TSCO 39.45
    assert html.count(' weak">') == 4 + 3                              # 장중만 4 + 끝난 결과 3


def test_summary_sentences():
    from sections_us import _bw_summary
    t = lambda c, e, n="가 나": {"name": n, "close": c, "entry": e}
    assert _bw_summary([], []) == "오늘 최근 고점을 넘은 종목은 없어요."
    assert _bw_summary([t(2, 1)], []).endswith("모두 종가까지 그 위를 지켰어요.")
    assert "지킨 종목은 없었어요" in _bw_summary([t(1, 2)], [])
    assert _bw_summary([], [{"state": "live", "pct": 3.0}]).endswith("1개가 아직 이어지고 있어요(+3.0%).")
    # 진행 중이 여럿이면 앞 몇 개만 나열하지 않고 평균 하나로(2026-11-28 — 5개 중 3개만 보였다)
    live = [{"state": "live", "pct": v} for v in (0.1, 0.8, 2.3, 5.9, 3.2)]
    assert _bw_summary([], live).endswith("5개가 아직 이어지고 있어요(평균 +2.5%).")


def test_gap_up_day_judged_by_pivot_not_entry():
    """시가가 기준선 위에서 열린 날 — 종가가 산 가격(시가)보다 낮아도 기준선 위면 '장중에만 넘음'이 아니다(2026-11-26)."""
    d = {"asof": "2026-11-24", "today": [{"t": "A", "name": "에이", "close": 103.0, "chg": 1.0, "pivot": 100.0,
                                         "entry": 105.0, "stop": 95.0}], "wait": [], "track": []}
    b = build(d)["bw"]
    assert b["today"][0]["below"] is None and b["n_held"] == 1


def test_today_percent_is_vs_breakout_price():
    """오늘 돌파의 %도 그 뒤 결과처럼 돌파한 가격 대비다 — 11/25 차터는 하루 +8.4%지만 돌파 가격 대비 +3.3%(2026-11-28)."""
    d = {"asof": "2026-11-25", "today": [{"t": "CHTR", "name": "차터", "close": 147.27, "chg": 8.39, "pivot": 142.6,
                                         "entry": 142.6, "stop": 129.44}], "wait": [], "track": []}
    ctx = build(d)
    assert ctx["bw"]["today"][0]["gain"] == 3.3
    html = gh.make_env().get_template("sections/breakout_watch.html").render(**ctx)
    assert "+3.3%" in html and "+8.4%" not in html and "돌파한 가격 대비 · 종가도 넘음 1" in html


def test_live_result_shows_distance_to_nearer_exit_line():
    """진행 중인 종목은 손절선과 20일 최저가 중 가까운(높은) 쪽까지 남은 거리를 보인다(2026-12-12)."""
    base = {"from": "2026-12-02", "days": 6, "pct": -2.8, "entry": 460.54, "close": 447.6}
    d = {"asof": "2026-12-10", "today": [], "wait": [], "track": [
        dict(base, t="CPAY", name="콜페이", state="live", stop=444.45, low20=430.0),
        dict(base, t="LLY", name="릴리", state="live", stop=400.0, low20=425.22),
        dict(base, t="END", name="끝", state="stop", stop=444.45, low20=430.0),
        {"t": "OLD", "name": "옛", "from": "2026-12-02", "state": "live", "days": 6, "pct": 1.0}]}
    ctx = build(d)
    html = gh.make_env().get_template("sections/breakout_watch.html").render(**ctx)
    assert "· 손절까지 0.7%" in html and "· 20일 최저가까지 5.0%" in html
    assert [bool(r["left"]) for r in ctx["bw"]["track"]] == [True, True, False, False]       # 옛 스냅샷·끝난 종목은 뺀다


def test_meter_says_above_or_below_in_words():
    """초록이 '오를 종목'으로 읽혀 중립색 + 글자로 바꿨다(2026-12-12)."""
    r = {"chg": 1.0, "pivot": 100.0, "entry": 100.0, "stop": 95.0}
    d = {"asof": "2026-12-10", "wait": [], "track": [],
         "today": [dict(r, t="A", name="에이", close=103.0), dict(r, t="B", name="비", close=99.0)]}
    html = gh.make_env().get_template("sections/breakout_watch.html").render(**build(d))
    assert html.count("종가가 기준선 위") == 1 and html.count("종가가 기준선보다 1.0% 아래") == 1
    assert 'class="abv"' in html and 'class="over"' not in html


def test_wait_sorted_by_fill_with_past_ratio():
    """기다리는 중은 막대가 많이 찬 순, 과거 비율은 성적 파일의 near에서만 읽는다(2026-12-12)."""
    w = lambda t, c: {"t": t, "name": t, "close": c, "pivot": 100.0, "stop": 90.0, "to_pivot": round(100 / c * 100 - 100, 1)}
    d = {"asof": "2026-12-10", "today": [], "track": [], "wait": [w("LOW", 91.0), w("HIGH", 99.0)]}
    ctx = build(d)
    assert [(r["t"], r["near"]) for r in ctx["bw"]["wait"]] == [("HIGH", 83), ("LOW", 7)]
    html = gh.make_env().get_template("sections/breakout_watch.html").render(**ctx)
    assert "과거 5일 안에 넘은 비율 83%" in html and "넘은 뒤 이긴 비율은 막대 위치에 따라" in html


def test_tail_loss_sentence_from_backtest_file():
    """손절선보다 더 잃은 기록은 성적 파일 값으로만 쓰고, 값이 없으면 문장을 뺀다(2026-12-12)."""
    ctx = build({"asof": "2026-11-05", "today": [TODAY], "wait": [], "track": []})
    t = gh.make_env().get_template("sections/breakout_watch.html")
    assert "100번 중 4번쯤" in t.render(**ctx) and "3.1배" in t.render(**ctx)
    ctx["bw"]["bt"] = {k: v for k, v in ctx["bw"]["bt"].items() if k != "tail"}
    assert "손절선보다 더 잃은" not in t.render(**ctx)
