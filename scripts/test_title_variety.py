# 타이틀이 반도체로 쏠리지 않게 하는 지시문 테스트(2026-12-28)
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import html_common  # noqa: E402
import prompt_directives as pd  # noqa: E402
import site_index  # noqa: E402


def _put(root, d, t, title):
    p = root / d / t
    p.mkdir(parents=True)
    key = {"market_title": title} if t == "close" else {"todays_view": {"view_title": title}}
    (p / "analysis_snapshot.json").write_text(json.dumps(key, ensure_ascii=False), encoding="utf-8")


def _root(monkeypatch, tmp_path, rows):
    for r in rows:
        _put(tmp_path, *r)
    monkeypatch.setattr(html_common, "BRIEFINGS_DIR", tmp_path)
    monkeypatch.setattr(site_index, "BRIEFINGS_DIR", tmp_path)


DAY = [("2026-12-24", "kospi", "미 반도체 -2.91%에도, 코스피는 산타 썰매 시동"),
       ("2026-12-24", "close", "기관이 1.5조 담자 지수는 웃고, 490개 종목은 울었다"),
       ("2026-12-24", "us", "AI 거품이라더니, 돈은 데이터센터 앞에 줄 섰어요"),
       ("2026-12-28", "kospi", "뉴욕엔 산타가 왔는데, 반도체 양말은 비었다")]


def test_is_semi_title():
    assert all(pd.is_semi_title(t) for t in ("반도체가 다 했다", "산타 썰매에서 마이크론이 먼저", "美 규제에 삼성·SK하이닉스 급락"))
    assert not any(pd.is_semi_title(t) for t in ("현대차가 로봇 꿈꾸니 15% 급등", "기관이 9,592억 장바구니", "", "삼성바이오로직스 신고가"))


def test_order_and_only_earlier_briefings(monkeypatch, tmp_path):
    """먼저 나간 것만, 최신 먼저 — 같은 날 재실행이면 자기 타이틀은 보지 않는다."""
    _root(monkeypatch, tmp_path, DAY + [("2026-12-28", "close", "나중 마감")])
    assert [t for _, _, t in pd.recent_titles("2026-12-28", "kospi-close")][0].startswith("뉴욕엔")
    assert [(d, t) for d, t, _ in pd.recent_titles("2026-12-28", "kospi")] == [
        ("2026-12-24", "us"), ("2026-12-24", "close"), ("2026-12-24", "kospi")]


def test_ban_only_when_semis_are_frequent(monkeypatch, tmp_path):
    _root(monkeypatch, tmp_path, DAY)
    d = pd._title_variety_directive("2026-12-28", "kospi-close")          # 4개 중 2개
    assert "넣지 않는다.**" in d and "market_title" in d and "3% 이상" in d and "본문" in d
    d = pd._title_variety_directive("2026-12-28", "kospi")                # 3개 중 1개 — 목록만 보여준다
    assert "AI 거품이라더니" in d and "넣지 않는다.**" not in d
    assert pd.warn_semi_title("2026-12-28", "kospi-close", {"market_title": "반도체 또"}) is True
    assert pd.warn_semi_title("2026-12-28", "kospi", {"todays_view": {"view_title": "반도체 또"}}) is False


def test_no_history_is_silent(monkeypatch, tmp_path):
    _root(monkeypatch, tmp_path, [])
    assert pd._title_variety_directive("2026-12-28", "us") == ""


def test_prompt_examples_are_not_mostly_semis():
    from claude_prompts import HEADLINE_CRAFT
    import re
    ex = [q for q in re.findall(r'"([^"]{12,})"', HEADLINE_CRAFT.split("**주인공은")[0].replace("\n      ", " "))]
    assert len(ex) >= 5 and sum(pd.is_semi_title(q) for q in ex) <= 2
