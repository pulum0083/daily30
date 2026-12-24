# 글 페이지마다 상단 공유 버튼이 정확히 하나씩 있는지 지키는 테스트
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LONGTERM = ("ndx-bear", "midterm-2018", "monthly-ma5", "nasdaq-check", "sp500-200")
TEMPLATES = ("santa_7428", "ms_winter", "street_targets", "investor_view", "ndx_bear", "midterm_2018", "monthly_ma5",
             "nasdaq_check", "sp500_200", "earnings", "earnings_hub", "weekly_report")


def test_발행된_글마다_공유_버튼이_하나():
    pages = [*ROOT.glob("web/views/*/index.html"), *ROOT.glob("web/guides/*/index.html"),
             *ROOT.glob("web/earnings/**/index.html"), *ROOT.glob("web/weekly/2*/index.html"),
             *(ROOT / f"web/stocks/{d}/index.html" for d in LONGTERM)]
    assert len(pages) >= 39
    for p in pages:
        t = p.read_text()
        assert t.count("data-share") == 1 and t.count("/assets/share-btn.js") == 1, p
        assert t.index("data-share") < t.index("<h1"), p
        assert 'rel="canonical"' in t and 'property="og:title"' in t, p


def test_글_템플릿은_공유_조각을_쓴다():
    for name in TEMPLATES:
        t = (ROOT / f"scripts/templates/pages/{name}.html").read_text()
        assert t.count("sections/_share.html") == 1, name
    assert "sections/_share.html" in (ROOT / "scripts/build_guides.py").read_text()
