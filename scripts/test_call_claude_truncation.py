# 응답 잘림 감지 — 2026-09-04 max_tokens=4096 truncation 사고 방지.
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import call_claude as cc  # noqa: E402


def test_max_tokens_headroom():
    """분석 호출의 max_tokens가 관측된 출력(4096 상한 도달)보다 넉넉해야 한다.

    2026-09-04 이전엔 4096이었고, 성공한 실행조차 Output=4096으로 정확히 상한에
    붙어 있었다 — JSON이 우연히 닫히면 통과하고 아니면 터지는 상태였다.
    """
    src = (Path(__file__).parent / "call_claude.py").read_text()
    import re
    vals = [int(m) for m in re.findall(r"max_tokens=(\d+)", src)]
    assert vals, "max_tokens 호출이 없습니다"
    assert min(vals) >= 8192, f"분석 호출 max_tokens가 너무 작습니다: {vals}"
    assert 4096 not in vals, f"4096은 실측으로 부족한 값입니다: {vals}"


def test_truncation_is_reported_as_truncation(monkeypatch):
    """잘림을 JSON 파싱 오류로 위장하지 않고 명시적으로 보고한다."""
    src = (Path(__file__).parent / "call_claude.py").read_text()
    assert 'stop_reason", None) == "max_tokens"' in src
    assert "max_tokens에서 잘렸습니다" in src


# ── 모델 전환(2026-12-22) — Sonnet 5.6이 막힌 날 이전 모델로라도 브리핑이 나가는지 ──
class _Resp:
    def __init__(self, text, stop="end_turn"):
        from types import SimpleNamespace as N
        self.content = [N(type="thinking", thinking=""), N(type="text", text=text)]
        self.stop_reason, self.usage = stop, N(input_tokens=1, output_tokens=1)


def _client(monkeypatch, answers):
    calls = []

    class C:
        def __init__(self, **k): self.messages = self
        def create(self, **k):
            calls.append(k)
            a = answers[len(calls) - 1]
            if isinstance(a, Exception):
                raise a
            return a
    monkeypatch.setattr(cc.anthropic, "Anthropic", C)
    monkeypatch.setattr(cc, "get_anthropic_api_key", lambda: "test")
    return calls


def _api_error():
    import httpx
    return cc.anthropic.APIError("rejected", httpx.Request("POST", "http://x"), body=None)


def test_new_model_is_called_without_thinking_off(monkeypatch):
    calls = _client(monkeypatch, [_Resp('{"a": 1}')])
    assert cc.ask_claude("s", "u")["a"] == 1                       # 생각 블록을 건너뛰고 글 블록을 읽는다
    assert calls[0]["model"] == cc.MODEL and "thinking" not in calls[0]   # 5.6은 끄면 400이다


def test_rejected_or_broken_answers_fall_back_to_old_model(monkeypatch):
    calls = _client(monkeypatch, [_api_error(), _Resp('{"a": 2}')])
    assert cc.ask_claude("s", "u")["a"] == 2
    assert [c["model"] for c in calls] == [cc.MODEL, cc.FALLBACK_MODEL] and calls[1]["thinking"] == {"type": "disabled"}
    calls = _client(monkeypatch, [_Resp('{"a":', "max_tokens"), _Resp("", "refusal"), _Resp('{"a": 3}')])
    assert cc.ask_claude("s", "u")["a"] == 3 and len(calls) == 3


def test_error_on_both_models_is_raised(monkeypatch):
    import pytest
    _client(monkeypatch, [_api_error(), _api_error()])
    with pytest.raises(cc.anthropic.APIError):
        cc.ask_claude("s", "u")


def test_compact_json_drops_only_chart_arrays():
    d = {"sp500": {"price": 7349.16, "sparkline": [1, 2], "ma20": 7216.0, "ma20_sparkline": [3]}, "l": [{"sparkline": [1], "x": 1}]}
    assert cc.compact_json(d) == '{"sp500":{"price":7349.16,"ma20":7216.0},"l":[{"x":1}]}'
