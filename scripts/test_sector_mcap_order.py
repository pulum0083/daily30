# 섹터 페이지 종목 순서(시가총액 큰 순)와 시총 표기 해석을 검증한다
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from build_stocks_snapshot import parse_mcap_eok


def test_parse_mcap_eok():
    assert parse_mcap_eok("17조 8,139억") == 178139
    assert parse_mcap_eok("9,876억") == 9876
    assert parse_mcap_eok("1,234조") == 12340000
    assert parse_mcap_eok("N/A") is None
    assert parse_mcap_eok("") is None
    assert parse_mcap_eok(None) is None


def test_sector_pages_sorted_by_mcap(tmp_path, monkeypatch):
    import sector_pages

    web = tmp_path / "web"
    (web / "data").mkdir(parents=True)
    uni = {"sectors": {"semicon": {"label": "반도체", "stocks": [
        {"code": "A", "name": "작은"}, {"code": "B", "name": "큰"}, {"code": "C", "name": "모름"},
        {"code": "D", "name": "중간"}]}}}
    base = {"sector": "semicon", "close": 1000, "wk52_high": 1200, "wk52_low": 800, "spark20": [1, 2]}
    snap = {"generated_at": "2026-12-03T16:30:00+09:00", "stocks": {
        "A": {**base, "name": "작은", "change_pct": 9.0, "mcap": 100},
        "B": {**base, "name": "큰", "change_pct": -3.0, "mcap": 9000},
        "C": {**base, "name": "모름", "change_pct": 5.0},
        "D": {**base, "name": "중간", "change_pct": 1.0, "mcap": 500}}}
    (web / "data" / "stocks-snapshot.json").write_text(json.dumps(snap, ensure_ascii=False), encoding="utf-8")
    cfg = tmp_path / "config"
    cfg.mkdir()
    (cfg / "stock_universe.json").write_text(json.dumps(uni, ensure_ascii=False), encoding="utf-8")
    captured = {}

    class Tpl:
        def render(self, **ctx):
            captured.update(ctx)
            return ""

    class Env:
        def get_template(self, name):
            return Tpl()

    monkeypatch.setattr(sector_pages, "WEB_DIR", web)
    monkeypatch.setattr(sector_pages, "make_env", lambda: Env())
    monkeypatch.setattr(sector_pages, "CONFIG_DIR", cfg)
    sector_pages.build_sector_pages()
    names = [s["name"] for s in captured["stocks"]]
    assert names == ["큰", "중간", "작은", "모름"]


def test_template_label():
    t = (Path(__file__).parent / "templates/pages/stock_sector.html").read_text(encoding="utf-8")
    assert "시가총액 순" in t and "등락률 높은 순" not in t
