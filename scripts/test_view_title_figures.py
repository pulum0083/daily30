# 헤드라인(view_title)의 등락률이 근거(key_drivers·recap·실측)에 없으면 그 숫자만 지우는 게이트 테스트
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import validate_analysis as va

KD = [{"text": "<b>메타발 AI 투자 공포가 반도체 전반을 짓눌렀어요.</b> 필라델피아 반도체지수가 <b>-6.72%</b> 급락했어요.", "codes": []}]
RECAP = [{"text": "코스피가 기관 매도에 <b>-3.52%</b> 급락했어요.", "codes": []}]


def _run(title, kd=KD, recap=RECAP, btype="kospi", latest=None):
    a = {"todays_view": {"view_title": title, "recap": recap}, "key_drivers": kd}
    corr = []
    va.fix_view_title_figures(a, btype, corr, latest)
    return a["todays_view"]["view_title"], corr


def test_figures_found_in_evidence_keep_title():
    t = "어제 -3.52% 맞았는데 또? 메타發 반도체 -6.72% 2차 충격"
    assert _run(t) == (t, [])


def test_sign_is_ignored():
    t = "반도체 6.72% 추락, 메타가 쏘아 올린 공포"
    assert _run(t)[0] == t


def test_unverified_figure_stripped_keeping_wit():
    """2026-12-09 점검 — 근거 없는 숫자 하나 때문에 재치 있는 제목이 근거 문장으로 통째로 바뀌었다. 이제 숫자만 지운다."""
    title, corr = _run("메타發 쇼크, 반도체 -9.10% 붕괴")
    assert title == "메타發 쇼크, 반도체 붕괴"
    assert corr and "9.10" in corr[0]


def test_measured_data_backs_rounded_figure():
    """실측(시장 데이터·간밤 미국장 표)에 있으면 둔다 — 반올림한 숫자도('-9.4%' = 실측 -9.37%)."""
    latest = {"us_session_map": {"ai": [{"name": "오라클", "pct": -9.37}, {"name": "MS", "pct": 3.99}]}}
    for t in ("오라클 -9.4%, AI 랠리 주연이 가장 많이 울었다", "MS +3.99%가 지수를 끌고, 반도체는 숨 고르기"):
        assert _run(t, latest=latest) == (t, [])
    assert _run("오라클 -9%, AI 랠리 주연이 울었다", latest=latest)[1] == []
    assert "9.3" not in _run("오라클 -9.3% 급락", latest=latest)[0]


def test_strip_fixes_particles():
    from gate_format import strip_title_figures as S
    assert S("MS +3.99%가 지수를 끌고", ["3.99"]) == "MS가 지수를 끌고"
    assert S("반도체 ETF는 -7.8%로 증폭됐다", ["7.8"]) == "반도체 ETF는 증폭됐다"
    assert S("마이크론 +7.6%로 돌아왔어요", ["7.6"]) == "마이크론으로 돌아왔어요"


def test_no_figures_untouched():
    t = "메타가 AI에 돈 쏟자 반도체가 울었다"
    assert _run(t) == (t, [])


def test_other_briefing_types_skipped():
    t = "반도체 -9.10% 붕괴"
    assert _run(t, btype="us") == (t, [])


def test_validate_runs_gate_after_key_drivers():
    src = Path(va.__file__).read_text(encoding="utf-8")
    assert src.index("validate_key_drivers(a, btype") < src.index("fix_view_title_figures(a, btype")
