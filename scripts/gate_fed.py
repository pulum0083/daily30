# 미국 금리 결정(FOMC)의 방향 전망(인상·인하)을 그날 수집한 뉴스와 대조하고, 프롬프트에 실제 기준금리를 주는 게이트
"""2026-12-09 점검: 12/8 미국 브리핑이 "모레 새벽 FOMC, 금리 인하 폭이 최대 변수 — 금리 선물은 인하를
기정사실화"라고 썼다. 기준금리는 9/17에 4.00%로 올랐고, 시장은 12/9 회의 인상을 90% 넘게 반영하고 있었다.
뉴스 요약에 FOMC 항목이 아예 없었으니 분석 단계에서 모델이 지어낸 방향이다. 이 제목이 다음 날 코스피
브리핑 '간밤 미국' 카드로 그대로 옮겨 갔다.

수치 게이트는 숫자만 본다 — 방향만 있는 문장은 무엇도 잡지 못했다(§28 '숫자 없는 주장'과 같은 계열).
- 프롬프트: 실제 기준금리와 마지막 결정 방향을 못박고, 다음 결정의 방향은 뉴스 근거가 있을 때만 쓰게 한다.
- 발행 직전: '연준·FOMC + 인상/인하 + 전망 말'이 한 문장에 있는데 그날 뉴스 요약에 같은 방향 말이 없으면
  리스트 항목은 빼고, 산문은 그 문장을 지운다(한 문장뿐이면 발행을 막는다).
"""
import json
import re
import sys
from pathlib import Path

from gate_text import strip_tags

ROOT = Path(__file__).resolve().parents[1]

_FED = re.compile(r"FOMC|연준|Fed\b|연방준비|워시\s*의장|미국\s*(기준)?금리")
_OTHER_CB = re.compile(r"한은|한국은행|금통위|ECB|유럽중앙은행|일본은행|BOJ|영란은행|BOE")
_DIR = {"인하": re.compile(r"인하"), "인상": re.compile(r"인상")}
# 다음 결정에 대한 전망을 말할 때 붙는 말 — 지난 결정('9월 인상 이후')만 말한 문장은 건드리지 않는다
_EXPECT = re.compile(r"기대|전망|예상|기정사실|가능성|폭이|폭을|여부|앞두고|베팅|반영|선물|변수|관측|점쳐|유력|단행할")
_NEWS_DIR = {
    "인하": re.compile(r"인하|rate cuts?\b|cut rates|cutting rates|\bcuts?\b.{0,20}\brates?\b", re.I),
    "인상": re.compile(r"인상|rate hikes?\b|hike rates|raise rates|raising rates|\bhikes?\b.{0,20}\brates?\b", re.I),
}
_SENT = re.compile(r"(?<=[.!?。])\s+|(?<=요\.)\s*|\n+")


def claimed_directions(sentence: str) -> set:
    """한 문장에서 연준의 다음 결정 방향 전망 {'인상','인하'}. 해당 없으면 빈 집합."""
    s = strip_tags(sentence or "")
    if not _FED.search(s) or _OTHER_CB.search(s) or not _EXPECT.search(s):
        return set()
    return {d for d, rx in _DIR.items() if rx.search(s)}


def news_directions(news_text: str) -> set:
    return {d for d, rx in _NEWS_DIR.items() if rx.search(news_text or "")}


def load_news_text(btype: str):
    """그날 뉴스 요약 전체 문자열. 파일이 없으면 None(판단하지 않는다)."""
    p = ROOT / "data" / f"news_summary_{btype}.json"
    try:
        return json.dumps(json.loads(p.read_text(encoding="utf-8")), ensure_ascii=False)
    except Exception:
        return None


def _unsourced(text: str, news_dirs: set) -> list:
    return sorted(d for d in claimed_directions(text) if d not in news_dirs)


def drop_unsourced_fed_direction(analysis, news_text, corrections, blocks) -> int:
    """뉴스 근거 없는 연준 방향 전망을 뺀다. news_text가 None이면 판단하지 않는다(fail-open)."""
    if news_text is None or not isinstance(analysis, dict):
        return 0
    nd = news_directions(news_text)
    n = 0

    def texts(o):
        if isinstance(o, str):
            yield o
        elif isinstance(o, dict):
            for v in o.values():
                yield from texts(v)
        elif isinstance(o, list):
            for v in o:
                yield from texts(v)

    def walk(obj, path):
        nonlocal n
        if isinstance(obj, dict):
            for k in list(obj):
                obj[k] = walk(obj[k], f"{path}.{k}")
            return obj
        if isinstance(obj, list):
            kept = []
            for i, v in enumerate(obj):
                bad = sorted({d for t in texts(v) for sent in _SENT.split(t) for d in _unsourced(sent, nd)})
                if not bad:
                    kept.append(v)
                elif isinstance(v, str) and len([x for x in _SENT.split(v) if x.strip()]) > 1:
                    kept.append(walk(v, f"{path}[{i}]"))     # 여러 문장인 글은 그 문장만 지운다
                else:
                    corrections.append(f"{path}[{i}] 항목 제거 (뉴스 근거 없는 연준 {'·'.join(bad)} 전망): "
                                       f"{strip_tags(json.dumps(v, ensure_ascii=False))[:60]}")
                    n += 1
            return kept
        if isinstance(obj, str):
            parts = [p for p in _SENT.split(obj) if p.strip()]
            bad = [p for p in parts if _unsourced(p, nd)]
            if not bad:
                return obj
            if len(bad) == len(parts):
                blocks.append(f"{path}: 뉴스 근거 없는 연준 금리 방향 전망 — {strip_tags(obj)[:80]}")
                return obj
            out = obj
            for p in bad:
                out = out.replace(p, "").strip()
            out = re.sub(r"\s{2,}", " ", out)
            corrections.append(f"{path}: 뉴스 근거 없는 연준 방향 전망 문장 삭제 — {strip_tags(' '.join(bad))[:60]}")
            n += 1
            return out
        return obj

    for k in list(analysis):
        if k in ("prediction", "generated_at", "analysis_format"):
            continue
        analysis[k] = walk(analysis[k], k)
    return n


def fed_state():
    """FRED 연준 목표 범위 상단 → {upper, lower, last:[결정일, 새 값, +1|−1]}. 실패하면 None."""
    try:
        import midterm_compare as mc
        fed = mc.fred_upper()
    except Exception as e:
        print(f"[fed] FRED 조회 실패: {e}", file=sys.stderr)
        return None
    if not fed:
        return None
    ch = mc.rate_changes(fed, "2000-01-01", "9999-12-31")
    return {"upper": fed[-1][1], "lower": round(fed[-1][1] - 0.25, 2), "last": ch[-1] if ch else None}


def fed_directive(state) -> str:
    """프롬프트 지시 — 실제 기준금리와 마지막 결정 방향, 다음 결정 방향은 뉴스 근거가 있을 때만."""
    if not state:
        return ""
    lines = ["## 미국 기준금리 (실측 — 반드시 지킬 것)", "",
             f"지금 연준 기준금리 목표 범위는 {state['lower']:.2f}~{state['upper']:.2f}%다."]
    if state.get("last"):
        d, v, sign = state["last"]
        lines.append(f"마지막 결정은 {d[:4]}년 {int(d[5:7])}월 {int(d[8:10])}일 {'인상' if sign > 0 else '인하'}(상단 {v:.2f}%)이다.")
    lines.append("다음 FOMC가 인상할지 인하할지는 뉴스 요약에 그 방향의 근거가 있을 때만 쓴다. "
                 "근거가 없으면 방향을 쓰지 말고 'FOMC 금리 결정'으로만 쓴다. 마지막 결정과 반대 방향을 기정사실처럼 쓰지 않는다.")
    return "\n".join(lines) + "\n\n"
