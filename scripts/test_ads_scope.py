# 애드센스 코드가 정해진 페이지(홈·해설 글·성적표·방법론)에만 있는지 지키는 테스트(2026-12-13, §70)
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KEEP = re.compile(r"^(stocks/index\.html|guides/.*|accuracy/index\.html|methodology/index\.html)$")


def test_published_pages():
    web = ROOT / "web"
    for p in web.rglob("*.html"):
        rel, s = p.relative_to(web).as_posix(), p.read_text(encoding="utf-8")
        if KEEP.match(rel):
            assert s.count("pagead/js/adsbygoogle.js") == 1, rel
        else:
            assert "adsbygoogle" not in s, rel


def test_templates():
    """새로 만드는 페이지 — 성적표·방법론 템플릿만 로더를 켠다."""
    tpl = ROOT / "scripts/templates"
    on = {p.stem for p in tpl.rglob("*.html") if "_ads_loader.html" in p.read_text(encoding="utf-8").split("{% block", 1)[-1]
          and not p.name.startswith("_ad")}
    assert on == {"accuracy", "methodology"}
    assert "adsbygoogle" not in (tpl / "base.html").read_text(encoding="utf-8")
    assert not any("_ad_multiplex.html" in p.read_text(encoding="utf-8") for p in (tpl / "briefings").glob("*.html"))
