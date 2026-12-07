# S&P 500 구성 종목 파일을 '지금 돈은 어디로' 영역 지도(api/_us-sector-flow.mjs)가 읽는 모듈로 옮긴다
"""data/sp500_constituents.json(us-briefing 잡이 갱신) → api/_sp500-sectors.mjs.

구성 종목이 바뀌면 다시 돌린다 — 분기 리밸런싱 정도라 손으로 돌려도 된다:
    python3 scripts/gen_us_sector_members.py
반도체는 여기서 나누지 않는다 — 로빈후드 종목 정보의 업종(Semiconductors)으로 API가 '기술'에서 떼어 낸다.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GICS = {
    "Information Technology": "tech", "Communication Services": "comm", "Consumer Discretionary": "disc",
    "Consumer Staples": "stap", "Health Care": "health", "Financials": "fin", "Industrials": "ind",
    "Energy": "energy", "Materials": "mat", "Real Estate": "re", "Utilities": "util",
}


def main():
    src = json.loads((ROOT / "data/sp500_constituents.json").read_text())
    rows = []
    for sym, _name, sector in src["items"]:
        if sym == "GOOG":          # 같은 회사의 두 주식 — GOOGL 하나만 남긴다
            continue
        rows.append(f'["{sym}","{GICS[sector]}"]')
    body = ",\n".join(rows)
    out = (
        "// S&P 500 구성 종목과 영역(GICS) — scripts/gen_us_sector_members.py가 만든다. 손으로 고치지 않는다.\n"
        f"// 원본: data/sp500_constituents.json ({src['updated']})\n"
        f"export const SP500_UPDATED = '{src['updated']}';\n"
        f"export const SP500_MEMBERS = [\n{body},\n];\n"
    )
    (ROOT / "api/_sp500-sectors.mjs").write_text(out)
    print(f"{len(rows)}종목")


if __name__ == "__main__":
    main()
