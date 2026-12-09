# 연준 금리 방향 전망 게이트(gate_fed) 테스트 — 2026-12-08 미국 브리핑 'FOMC 금리 인하 폭' 실사고 리플레이
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gate_fed as G  # noqa: E402

NEWS_NO_FOMC = '{"catalysts": ["오픈AI·엔비디아 동맹"], "headlines": ["반도체 급락"]}'


def _a():
    return {
        "issues": [
            {"title": "반도체 대학살", "body": "엔비디아가 밀렸어요."},
            {"title": "모레 새벽 FOMC, 금리 인하 폭이 최대 변수",
             "body": "금리 선물은 인하를 기정사실화하고 있는데 워시 의장 발언에 따라 변동성이 커질 수 있어요."},
        ],
        "todays_view": {"dek": "반도체가 밀렸어요. 연준의 금리 인하 기대가 커지고 있어요."},
    }


def test_unsourced_cut_issue_removed_and_sentence_dropped():
    a, cor, blk = _a(), [], []
    G.drop_unsourced_fed_direction(a, NEWS_NO_FOMC, cor, blk)
    assert [i["title"] for i in a["issues"]] == ["반도체 대학살"]
    assert a["todays_view"]["dek"] == "반도체가 밀렸어요."
    assert not blk


def test_sourced_direction_kept():
    a, cor, blk = _a(), [], []
    G.drop_unsourced_fed_direction(a, '{"catalysts": ["Fed expected to cut rates next week"]}', cor, blk)
    assert len(a["issues"]) == 2 and "인하 기대" in a["todays_view"]["dek"]


def test_past_decision_and_other_central_bank_untouched():
    for t in ("연준은 지난 9월 금리를 인상했어요.", "한은의 금리 인하 기대가 커졌어요.", "FOMC 금리 결정을 앞두고 관망했어요."):
        assert G.claimed_directions(t) == set(), t


def test_only_sentence_blocks():
    a, cor, blk = {"todays_view": {"view_title": "연준 금리 인하 기대에 랠리"}}, [], []
    G.drop_unsourced_fed_direction(a, NEWS_NO_FOMC, cor, blk)
    assert blk


def test_no_news_file_skips():
    a, cor, blk = _a(), [], []
    assert G.drop_unsourced_fed_direction(a, None, cor, blk) == 0 and len(a["issues"]) == 2


def test_directive_states_last_hike():
    out = G.fed_directive({"upper": 4.0, "lower": 3.75, "last": ["2026-09-16", 4.0, 1]})
    assert "3.75~4.00%" in out and "9월 16일 인상" in out
