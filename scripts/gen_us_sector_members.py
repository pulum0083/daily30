# S&P 500 구성 종목 파일을 '지금 돈은 어디로' 영역 지도(api/_us-sector-flow.mjs)가 읽는 모듈로 옮긴다
"""data/sp500_constituents.json(us-briefing 잡이 갱신) → api/_sp500-sectors.mjs.

종목 툴팁에 쓰는 한글 회사명은 네이버 해외 종목 정보(stockName)에서 받아 data/sp500_names_ko.json에 쌓는다.
이미 받은 종목은 다시 부르지 않고, 못 받은 종목은 툴팁이 영문명을 쓴다(지어내지 않는다).

구성 종목이 바뀌면 다시 돌린다 — 분기 리밸런싱 정도라 손으로 돌려도 된다:
    python3 scripts/gen_us_sector_members.py
반도체는 여기서 나누지 않는다 — 로빈후드 종목 정보의 업종(Semiconductors)으로 API가 '기술'에서 떼어 낸다.
"""
import json
import concurrent.futures as cf
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GICS = {
    "Information Technology": "tech", "Communication Services": "comm", "Consumer Discretionary": "disc",
    "Consumer Staples": "stap", "Health Care": "health", "Financials": "fin", "Industrials": "ind",
    "Energy": "energy", "Materials": "mat", "Real Estate": "re", "Utilities": "util",
}


KO_FILE = ROOT / "data/sp500_names_ko.json"


def naver_codes(sym):
    # 네이버 해외 종목 코드 — 나스닥 .O, NYSE는 접미사 없음, 그 밖 .N·.K. 'BRK-B'는 'BRKb'(로이터 표기)
    if "-" in sym:
        a, b = sym.split("-", 1)
        return [a + b.lower()]
    return [sym + ".O", sym, sym + ".N", sym + ".K"]


def naver_name(sym):
    for code in naver_codes(sym):
        try:
            req = urllib.request.Request(f"https://api.stock.naver.com/stock/{code}/basic", headers={"User-Agent": "Mozilla/5.0"})
            name = json.load(urllib.request.urlopen(req, timeout=6)).get("stockName")
            if name:
                return name
        except Exception:
            pass
    return None


def korean_names(syms):
    have = json.loads(KO_FILE.read_text()) if KO_FILE.exists() else {}
    miss = [s for s in syms if s not in have]
    if miss:
        with cf.ThreadPoolExecutor(12) as ex:
            for sym, name in zip(miss, ex.map(naver_name, miss)):
                if name:
                    have[sym] = name
        KO_FILE.write_text(json.dumps(dict(sorted(have.items())), ensure_ascii=False, indent=0) + "\n")
    return have


def main():
    src = json.loads((ROOT / "data/sp500_constituents.json").read_text())
    rows, names = [], {}
    items = [it for it in src["items"] if it[0] != "GOOG"]   # 같은 회사의 두 주식 — GOOGL 하나만 남긴다
    ko = korean_names([it[0] for it in items])
    for sym, name, sector in items:
        rows.append(f'["{sym}","{GICS[sector]}"]')
        names[sym] = [ko.get(sym), name]
    body = ",\n".join(rows)
    out = (
        "// S&P 500 구성 종목과 영역(GICS) — scripts/gen_us_sector_members.py가 만든다. 손으로 고치지 않는다.\n"
        f"// 원본: data/sp500_constituents.json ({src['updated']})\n"
        f"export const SP500_UPDATED = '{src['updated']}';\n"
        f"export const SP500_MEMBERS = [\n{body},\n];\n"
        "// 종목 툴팁 이름 — [한글(네이버, 없으면 null), 영문]\n"
        f"export const SP500_NAMES = {json.dumps(names, ensure_ascii=False, separators=(',', ':'))};\n"
    )
    (ROOT / "api/_sp500-sectors.mjs").write_text(out)
    print(f"{len(rows)}종목, 한글명 {sum(1 for v in names.values() if v[0])}개")


if __name__ == "__main__":
    main()
