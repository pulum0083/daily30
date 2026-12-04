# '달러 강세·약세' 주장을 달러 인덱스 방향과 대조하는 게이트 테스트 (2026-12-04 점검)
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from gate_superlative import fix_dollar_direction_claims

INCIDENT = "국채금리·달러 강세 속 금값도 뛴다 — 안전자산 선호 재부각"


def _run(a, chg):
    c, b = [], []
    fix_dollar_direction_claims(a, c, b, chg=chg)
    return c, b


def test_incident_issue_removed_when_dollar_fell():
    a = {"issues": [{"title": INCIDENT, "body": "금리와 금이 함께 올랐어요."}, {"title": "엔비디아 실적", "body": "올랐어요."}]}
    c, b = _run(a, -0.32)
    assert [i["title"] for i in a["issues"]] == ["엔비디아 실적"] and len(c) == 1 and b == []


def test_true_claim_kept():
    a = {"issues": [{"title": INCIDENT}]}
    c, b = _run(a, 0.40)
    assert len(a["issues"]) == 1 and c == [] and b == []


def test_scalar_blocks():
    a = {"todays_view": {"dek": "달러 약세가 위험자산을 밀어 올렸어요."}}
    c, b = _run(a, 0.5)
    assert len(b) == 1 and "dek" in b[0]


def test_won_dollar_and_easing_and_small_move_skipped():
    a = {"dek": "원/달러 강세 흐름이에요. 달러 강세가 진정되며 숨을 골랐어요. 원달러 약세예요."}
    assert _run(a, -0.6) == ([], [])
    assert _run({"dek": "달러 강세예요."}, -0.1) == ([], [])


def test_no_claim_no_fetch(monkeypatch):
    import gate_superlative
    monkeypatch.setattr(gate_superlative, "_dxy_change", lambda: (_ for _ in ()).throw(AssertionError("조회하면 안 된다")))
    c, b = [], []
    fix_dollar_direction_claims({"dek": "금리가 올랐어요."}, c, b)
    assert c == [] and b == []


def test_fetch_failure_fail_open():
    a = {"dek": "달러 강세예요."}
    assert _run(a, None) == ([], [])


def test_incident_snapshot_replay():
    snap = Path(__file__).resolve().parent.parent / "web/briefings/2026-09-09/us/analysis_snapshot.json"
    if not snap.exists():
        return
    a = json.loads(snap.read_text(encoding="utf-8"))
    titles = [i.get("title", "") for i in a.get("issues", [])]
    if INCIDENT not in titles:   # 정정된 뒤엔 해당 없음
        return
    c, b = _run(a, -0.32)
    assert INCIDENT not in [i.get("title", "") for i in a["issues"]]
