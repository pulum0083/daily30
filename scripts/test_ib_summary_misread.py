# 외국계 시각 요약이 기사를 잘못 옮겼는지 거르는 게이트 테스트(2026-12-08 실사고)
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_ib_korea_views as ib  # noqa: E402

TITLE = "모건스탠리, 코스피 목표치 2000p 뚝…9000→7000"


def test_point_cut_read_as_index_level_is_dropped():
    """'2000p 뚝'(목표치 하향 폭)을 '코스피 2000선'으로 옮긴 요약은 버린다."""
    assert ib._summary_misread("모건스탠리는 코스피가 2000선까지 하락할 거라고 봤어요.", TITLE, "", 5100.0)


def test_faithful_summary_kept():
    assert ib._summary_misread("모건스탠리는 내년 말 코스피 목표치를 9000에서 7000으로 낮췄어요.", TITLE, "", 5100.0) == ""


def test_number_not_in_article_dropped():
    assert "숫자" in ib._summary_misread("모건스탠리는 목표치를 8000으로 낮췄어요.", TITLE, "", None)


def test_comma_numbers_match():
    assert ib._summary_misread("목표치를 9,000에서 7,000으로 낮췄어요.", TITLE, "", 5100.0) == ""
