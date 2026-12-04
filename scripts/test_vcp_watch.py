# 돌파 관찰 목록 VCP 탭(§88) 테스트 — 흔들림 판정·11/25 실데이터 재현·탭/설명 창 렌더·과거 성적 게이트
import json
import sys
from datetime import date
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_html as gh  # noqa: E402
import vcp_watch as vw  # noqa: E402
from gen_testkit import gen_patch  # noqa: E402

FIX = Path(__file__).resolve().parent / "fixtures" / "vcp_watch_20261125.json"
SNAP = Path(__file__).resolve().parents[1] / "web/briefings/2026-11-27/us/analysis_snapshot.json"


def _frames():
    d = json.loads(FIX.read_text())
    idx = pd.to_datetime(d["days"])
    return [pd.DataFrame(d[k], index=idx, dtype=float) for k in ("Open", "High", "Low", "Close", "Volume")]


def test_signal_needs_shrinking_contractions():
    """흔들림 20% → 8% → 4%처럼 줄어들고 지금 가격이 마지막 흔들림 안이면 조건을 채운다."""
    piv = [("H", 0, 100.0), ("L", 5, 80.0), ("H", 10, 98.0), ("L", 15, 90.0), ("H", 20, 97.0)]
    s = vw.signal_at(piv, up=False, ext=93.0, exi=24, i=25, c_i=95.0)
    assert s and s["pivot"] == 97.0 and s["floor"] == 93.0 and s["dep"] == [20.0, 8.2, 4.1]
    # 흔들림이 다시 커지면(8% → 9%) 조건이 아니다
    assert vw.signal_at(piv, up=False, ext=88.0, exi=24, i=25, c_i=95.0) is None
    # 지금 가격이 마지막 고점 위면(이미 넘음) 기다리는 중이 아니다
    assert vw.signal_at(piv, up=False, ext=93.0, exi=24, i=25, c_i=98.0) is None


def test_signal_rejects_deep_first_contraction():
    piv = [("H", 0, 100.0), ("L", 5, 55.0), ("H", 10, 98.0), ("L", 15, 90.0), ("H", 20, 97.0)]
    assert vw.signal_at(piv, up=False, ext=93.0, exi=24, i=25, c_i=95.0) is None     # 첫 흔들림 45% > 40%


def test_replay_20261125():
    """11/25 종가 기준 백테스트 계산(docs/plans/2026-11-29-vcp-watch/state.py)과 같은 결과."""
    r = vw.compute(*_frames(), date(2026, 11, 25))
    assert [x["t"] for x in r["today"]] == ["TRGP"]
    t = r["today"][0]
    assert t["pivot"] == 285.71 and t["stop"] == 271.62 and t["dep"] == [17.5, 7.8, 4.5]
    assert [x["t"] for x in r["wait"]] == ["CVX"]
    w = r["wait"][0]
    assert (w["pivot"], w["stop"], w["to_pivot"], w["stop_pct"]) == (218.22, 204.31, 3.4, 6.4)
    trk = {x["t"]: (x["state"], x["pct"]) for x in r["track"]}
    assert trk == {"LLY": ("live", 17.3), "BNY": ("stop", -3.5)}


def test_missing_session_returns_none():
    assert vw.compute(*_frames(), date(2026, 11, 26)) is None


def _payload():
    snap = json.loads(SNAP.read_text())["breakout_watch"]
    v = vw.compute(*_frames(), date(2026, 11, 25))
    for k in ("today", "wait", "track"):
        for x in v[k]:
            x["name"] = x["t"]
    v["wait_more"] = 0
    return dict(snap, vcp=json.loads(json.dumps(v, default=float)))


def test_render_tabs_and_guide():
    ctx = gh.build_breakout_watch({"breakout_watch": _payload()})
    b = ctx["bw"]
    assert b["vcp"] and b["vcp"]["bt"]["trades"] == 1190
    env = gh.make_env()
    html = env.get_template("sections/breakout_watch.html").render(**ctx)
    assert html.count("data-bw-tab=") == 2 and 'data-bw-pane="q" hidden' in html          # VCP가 앞 탭(2026-12-02)
    assert html.index('data-bw-tab="v"') < html.index('data-bw-tab="q"') and html.index('data-bw-pane="v"') < html.index('data-bw-pane="q"')
    assert 'data-modal-open="bw-guide"' in html and "bw2-how" not in html
    assert "흔들림 18 → 8 → 4%" in html and "(−6.4%)" in html                 # TRGP 흔들림·CVX 손절폭
    assert "흔들림 18 → 8 → 4% · 돌파한 날 거래량 평소의 1.0배" in html                                       # 돌파한 날 거래량은 보여주기만(2026-12-04)
    assert "(+0.10R, 29%)보다 나았어요" in html and "2021년 이후만 보면 +0.05R로 아무 날(+0.07R)과 거의 같았어요" in html
    modal = env.get_template("sections/_modals.html").render(**ctx)
    assert 'id="bw-guide"' in modal and "흔들림 줄어든 종목(VCP)" in modal


def test_no_vcp_without_backtest_numbers(tmp_path, monkeypatch):
    """과거 성적 파일에 vcp가 없으면 VCP 탭을 붙이지 않는다(성적 없이 종목만 보이면 '사라'로 읽힌다)."""
    bt = json.loads(gh.BREAKOUT_BACKTEST_PATH.read_text())
    bt.pop("vcp")
    p = tmp_path / "bt.json"
    p.write_text(json.dumps(bt))
    gen_patch(monkeypatch, "BREAKOUT_BACKTEST_PATH", p)
    ctx = gh.build_breakout_watch({"breakout_watch": _payload()})
    assert ctx["bw"]["vcp"] is None
    html = gh.make_env().get_template("sections/breakout_watch.html").render(**ctx)
    assert "data-bw-tab" not in html and 'data-modal-open="bw-guide"' in html
    modal = gh.make_env().get_template("sections/_modals.html").render(**ctx)
    assert "VCP" not in modal


def test_section_kept_when_only_vcp_has_rows():
    d = _payload()
    d.update(today=[], wait=[], track=[])
    ctx = gh.build_breakout_watch({"breakout_watch": d})
    html = gh.make_env().get_template("sections/breakout_watch.html").render(**ctx)
    assert "지금 이 조건에 맞는 종목이 없어요." in html and "흔들림 18 → 8 → 4%" in html


def test_modal_absent_without_section():
    assert 'id="bw-guide"' not in gh.make_env().get_template("sections/_modals.html").render()


def test_comparison_words_follow_numbers():
    """고지의 '나았어요·거의 같았어요·못했어요'는 숫자에서 정해진다(±0.05R 안이면 거의 같음)."""
    ctx = gh.build_breakout_watch({"breakout_watch": _payload()})
    for a, b, word in ((0.20, 0.09, "나았어요"), (0.10, 0.12, "거의 같았어요"), (-0.02, 0.17, "못했어요")):
        ctx["bw"]["bt"] = dict(ctx["bw"]["bt"], avg_r_ex2025=a, random_r_ex2025=b)
        html = gh.make_env().get_template("sections/breakout_watch.html").render(**ctx)
        assert word in html.split("근거와 면책 고지")[2].split("</div>")[0]              # 쿨라매기 고지는 둘째(VCP가 앞 탭)


def test_wait_drops_stop_beyond_cap(monkeypatch):
    """넘어도 손절선이 상한보다 멀어 사지 않을 종목은 '기다리는 중'에 두지 않는다(2026-12-04, 상한 8%)."""
    assert vw.MAX_STOP == 0.08
    v = vw.compute(*_frames(), date(2026, 11, 25))
    assert [r["t"] for r in v["wait"]] == ["CVX"]                            # 손절폭 6.4%
    monkeypatch.setattr(vw, "MAX_STOP", 0.05)
    v = vw.compute(*_frames(), date(2026, 11, 25))
    assert v["wait"] == []


def _spy(days, closes):
    return pd.Series(closes, index=pd.to_datetime(days), dtype=float)


def test_market_state_up_down_and_missing():
    """지금 시장 국면 — SPY 종가 > 200일선 · 50일선 > 200일선이면 상승 국면. 그날 봉이 없거나 200일이 안 되면 None."""
    days = pd.bdate_range("2025-01-01", periods=260)
    up = vw.market_state(_spy(days, [100 + i * 0.1 for i in range(260)]), days[-1].date())
    assert up["up"] and up["above200"] and up["cross"]
    down = vw.market_state(_spy(days, [100 + i * 0.1 for i in range(240)] + [100 - i for i in range(20)]), days[-1].date())
    assert down["up"] is False and down["above200"] is False
    assert vw.market_state(_spy(days[:-1], [100.0] * 259), days[-1].date()) is None      # 그날 봉 없음
    assert vw.market_state(_spy(days[:150], [100.0] * 150), days[149].date()) is None     # 200일 안 됨


def test_market_line_render():
    """VCP 탭 맨 위 '지금 시장' 한 줄 — 국면이 없으면 빠지고, 아닐 때는 이유와 그 국면의 과거 성적을 적는다(2026-12-04 가안)."""
    p = _payload()
    html = lambda ctx: gh.make_env().get_template("sections/breakout_watch.html").render(**ctx)
    assert "bw-mkt" not in html(gh.build_breakout_watch({"breakout_watch": p}))
    p["vcp"]["market"] = {"up": True, "above200": True, "cross": True}
    h = html(gh.build_breakout_watch({"breakout_watch": p}))
    assert 'class="bw-mkt up"' in h and "지금 시장 · 상승 국면</b>" in h and "1,103번, 한 번 평균 +0.20R이었어요" in h
    p["vcp"]["market"] = {"up": False, "above200": False, "cross": True}
    h = html(gh.build_breakout_watch({"breakout_watch": p}))
    assert 'class="bw-mkt down"' in h and "상승 국면 아님" in h
    assert "S&amp;P 500(SPY)이 200일선 아래예요. 이런 때 돌파 87번은 한 번 평균 −0.22R, 이긴 비율 30%로 성적이 나빴어요." in h
