# 모건스탠리 반도체 겨울(ms_winter.py) — 경고 뒤 등락 계산, 종가 쌓기, 홈 줄
import json
import re

import ms_winter as mw

CONF, FROZEN = mw.load()
PX = mw.merged(FROZEN, None)


def _m(k, n):
    return mw.measure(PX[k], next(c["d"] for c in CONF["calls"] if c["n"] == n))


def test_경고_뒤_등락은_시안과_같다():
    r1, r2, r3 = (_m("h", n) for n in "123")
    assert (r1["base"], round(r1["h"][6], 1), round(r1["h"][12], 1)) == (105500, 25.1, -11.6)
    assert (r1["low"]["d"], round(r1["low"]["pct"], 1), r1["low"]["td"]) == ("2022-12-29", -28.9, 341)
    assert round(r2["h"][12]) == 103 and round(r2["low"]["pct"], 1) == -6.1
    assert r3["h"][6] is None and round(r3["low"]["pct"], 1) == -56.0
    assert round(_m("s", "2")["low"]["pct"], 1) == -22.5
    assert next(d for d, v in PX["h"] if d > "2021-08-11" and v <= 80000) == "2022-12-07"      # 카드 1의 '8만원에 닿은 날'


def test_글에_손으로_적은_목표가가_설정과_같다():
    t = (mw.ROOT / "scripts" / "templates" / "pages" / "ms_winter.html").read_text(encoding="utf-8")
    for k, i in (("h", 0), ("h", 1), ("s", 0), ("s", 1)):
        g = CONF["targets"][k][i]
        assert re.search(re.escape(mw.won(g["from"])) + r" → (<b>)?" + re.escape(mw.won(g["to"])) + "원", t)
    assert max(g["to"] for g in CONF["targets"]["h"]) == 2600000
    assert all(s["url"].startswith("https://") for s in CONF["sources"])


def test_새_종가만_더하고_이상하면_쓰지_않는다():
    f = {"h": [("2026-12-22", 1.0), ("2026-12-23", 1177000), ("2026-12-24", 1200000)], "s": [("2026-12-24", 182000)], "k": [("2026-12-24", 5261.75)]}
    got = mw.append_new({}, FROZEN, f, "2026-12-24")
    assert got == {"asof": "2026-12-24", "h": [["2026-12-24", 1200000]], "s": [["2026-12-24", 182000]], "k": [["2026-12-24", 5261.75]]}
    assert mw.append_new(got, FROZEN, f, "2026-12-24") == got                                  # 다시 돌려도 같다
    assert mw.append_new({}, FROZEN, {**f, "s": []}, "2026-12-24") is None                     # 한 종목이라도 아직이면 쓰지 않는다
    assert mw.append_new({}, FROZEN, {**f, "h": [("2026-12-24", 235000)]}, "2026-12-24") is None    # 액면분할처럼 튀면 멈춘다
    late = {k: v + [("2026-12-28", v[-1][1])] for k, v in f.items()}
    assert mw.append_new({}, FROZEN, late, "2026-12-24") == got                                # 아직 안 끝난 날은 넣지 않는다


def test_화면은_날이_지나도_그려진다():
    base = {k: FROZEN[k][-1][1] for k in "hsk"}
    for mul, n in ((1, 1), (2.6, 30), (.5, 30), (1.4, 400)):
        import datetime as dt
        days = [(dt.date(2026, 12, 24) + dt.timedelta(days=i)).isoformat() for i in range(n)]
        data = {"asof": days[-1], **{k: [[d, round(base[k] * mul, 2)] for d in days] for k in "hsk"}}
        px = mw.merged(FROZEN, data)
        c = mw.context(CONF, px, days[-1])
        for k in "hs":
            pts = [(l["x"], l["y"]) for l in c["ov"][k]["lines"]] + [(d["x"], d["y"]) for d in c["tg"][k]["dots"]] + [(c["tg"][k]["now"]["x"], c["tg"][k]["now"]["y"])]
            assert all(0 <= a <= 100 and 0 <= b <= 100 for a, b in pts)
        assert c["none_over"] == (mul in (1, .5)) or mul == 1.4
        assert ("넘었어요" in c["now_say"]) == (not c["none_over"])


def test_홈_줄은_자기_줄만_바꾼다(tmp_path, monkeypatch):
    f = tmp_path / "views-home.json"
    monkeypatch.setattr(mw, "HOME_FILE", f)
    row = mw.home_row(CONF, PX, "2026-12-23")
    assert row["since"] == -49.8 and len(row["marks"]) == 3 and all(m["i"] < len(row["spark"]) for m in row["marks"])
    mw.put_home_row(row)
    assert not f.exists()
    f.write_text(json.dumps({"asof": "2026-12-22", "next": "", "rows": [{"id": "a"}, {"id": "b"}]}), encoding="utf-8")
    mw.put_home_row(row)
    mw.put_home_row({**row, "since": 1.0})
    d = json.loads(f.read_text(encoding="utf-8"))
    assert [r["id"] for r in d["rows"]] == ["a", CONF["id"], "b"] and d["rows"][1]["since"] == 1.0 and d["asof"] == "2026-12-22"
