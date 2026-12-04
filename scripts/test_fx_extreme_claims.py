# 환율 '최고·최저' 주장을 원/달러 실측과 대조하는 게이트 테스트 (2026-12-04 실사고)
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from gate_superlative import fix_fx_extreme_claims, fx_claim_state

# 600거래일: 1,550원에서 1,317원까지 내려온 흐름 — 지금이 26개월 만의 최저
FALLING = [1550 - i * (233 / 599) for i in range(600)]
RISING = list(reversed(FALLING))
MIDDLE = FALLING[:300] + [1450] * 300


def _run(analysis, closes):
    c, b = [], []
    fix_fx_extreme_claims(analysis, c, b, closes=closes)
    return c, b


def test_incident_title_and_dek_flip_to_won_value():
    a = {"todays_view": {
        "view_title": "수출 1,216억 달러 찍은 날, 환율도 26개월 최고를 찍었다",
        "dek": "같은 날 원/달러 환율이 26개월 만에 최고 수준으로 올랐는데, 이건 '좋은 강세'예요."}}
    c, b = _run(a, FALLING)
    assert a["todays_view"]["view_title"] == "수출 1,216억 달러 찍은 날, 원화 가치도 26개월 최고를 찍었다"
    assert a["todays_view"]["dek"].startswith("같은 날 원화 가치가 26개월 만에 최고 수준으로")
    assert len(c) == 2 and b == []


def test_true_claim_untouched():
    a = {"dek": "원/달러 환율이 26개월 만에 최고 수준으로 올랐어요."}
    c, b = _run(a, RISING)
    assert a["dek"] == "원/달러 환율이 26개월 만에 최고 수준으로 올랐어요." and c == [] and b == []


def test_low_claim_flip_when_actually_high():
    a = {"dek": "환율은 1년 만에 최저로 내려왔어요."}
    _run(a, RISING)
    assert a["dek"] == "원화 가치는 1년 만에 최저로 내려왔어요."


def test_middle_blocks_scalar_and_drops_list_item():
    a = {"dek": "환율이 26개월 최고를 찍었어요.",
         "key_drivers": [{"text": "환율이 26개월 최고예요."}, {"text": "반도체가 올랐어요."}]}
    c, b = _run(a, MIDDLE)
    assert len(b) == 1 and "dek" in b[0]
    assert a["key_drivers"] == [{"text": "반도체가 올랐어요."}]


def test_won_subject_and_other_sentence_untouched():
    a = {"dek": "원화 가치가 26개월 만에 최고예요.",
         "x": "환율이 내렸어요. 코스피는 사상 최고를 썼어요."}
    c, b = _run(a, FALLING)
    assert c == [] and b == []


def test_no_claim_no_fetch(monkeypatch):
    import gate_superlative
    monkeypatch.setattr(gate_superlative, "_fx_closes", lambda: (_ for _ in ()).throw(AssertionError("조회하면 안 된다")))
    c, b = [], []
    fix_fx_extreme_claims({"dek": "환율이 내렸어요."}, c, b)
    assert c == [] and b == []


def test_fetch_failure_fail_open():
    a = {"dek": "환율이 26개월 최고를 찍었어요."}
    c, b = _run(a, [])
    assert a["dek"] == "환율이 26개월 최고를 찍었어요." and c == [] and b == []


def test_state_window_uses_months():
    assert fx_claim_state("high", 26, FALLING) == "flip"
    assert fx_claim_state("low", 26, FALLING) == "ok"
