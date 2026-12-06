# data.json으로 브로드컴 실적 이벤트 페이지 시안(docs/prototypes)을 만드는 스크립트
"""python3 build_proto.py → docs/prototypes/2026-12-06-avgo-earnings-event.html"""

import json
import os
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
OUT = os.path.join(ROOT, "docs", "prototypes", "2026-12-06-avgo-earnings-event.html")
WD = "월화수목금토일"

# 공시·공식 공지에서 옮긴 값(context-notes.md에 출처) — 데이터 파일이 아니라 시안용 고정값
SCHEDULE = {"us": "2026-12-09", "kr": "2026-12-10"}
CONSENSUS = {"eps": 3.83, "eps_lo": 3.53, "eps_hi": 3.91,
             "rev": 348.9, "rev_lo": 344.5, "rev_hi": 355.9}            # 야후 집계, 억 달러 단위는 아래 표기
GUIDE = {"rev": 348, "ai": 217}                                       # 9/2 공시, 억 달러
LAST_Q = {"date": "2026-09-02", "rev": 296, "rev_yoy": 86, "eps": 3.32, "eps_est": 3.24,
          "ai": 167, "ai_yoy": 221}


def kd(s):
    d = date.fromisoformat(s)
    return f"{d.year % 100:02d}.{d.month}.{d.day}"


def kday(s):
    d = date.fromisoformat(s)
    return f"{d.month}/{d.day}({WD[d.weekday()]})"


def p(x, b=False):
    if x is None:
        return '<span class="na">—</span>'
    cls = "up" if x > 0 else "dn" if x < 0 else "flat"
    sign = "+" if x > 0 else "−" if x < 0 else ""
    v = f"{sign}{abs(x):.2f}%"
    return f'<span class="{cls}">{"<b>" + v + "</b>" if b else v}</span>'


def same(a, b):
    return a is not None and b is not None and a != 0 and b != 0 and (a > 0) == (b > 0)


def main():
    d = json.load(open(os.path.join(HERE, "data.json")))
    rows = d["rows"]
    assert rows[0]["date"] == LAST_Q["date"], "표 첫 줄이 직전 분기여야 한다"
    n = len(rows)
    beat = sum(r["eps_act"] > r["eps_est"] for r in rows)
    up = sum(r["avgo_pct"] > 0 for r in rows)
    ah_rows = [r for r in rows if r["avgo_ah"] is not None]
    ah_same = sum(same(r["avgo_ah"], r["hynix_pct"]) for r in ah_rows)
    gap_same = sum(same(r["avgo_ah"], r["kospi_gap"]) for r in ah_rows)

    trs = []
    for r in rows:
        trs.append(
            f'<tr><th>{kd(r["date"])}</th>'
            f'<td>{p(r["avgo_ah"], True)}</td>'
            f'<td class="kr">{p(r["hynix_pct"])}</td><td>{p(r["sec_pct"])}</td><td>{p(r["kospi_gap"])}</td>'
            f'<td class="kr">{p(r["avgo_pct"])}</td>'
            f'<td class="eps">{r["eps_est"]:.2f} → <b>{r["eps_act"]:.2f}</b></td></tr>')

    summary = (
        f"<li>{n}번 모두 EPS가 예상보다 높았지만, 다음 날 브로드컴 주가는 <b>{up}번 오르고 {n - up}번 내렸어요.</b> "
        f"예상을 넘었는지만으로는 주가 방향을 알 수 없었어요.</li>"
        f"<li>한국 시간 오전 7시 시간외 방향과 그날 SK하이닉스 방향이 같았던 건 <b>{len(ah_rows)}번 중 {ah_same}번</b>이에요. "
        f"코스피 시초가와 같았던 건 {len(ah_rows)}번 중 {gap_same}번이에요.</li>"
        f"<li>브로드컴 실적 하나로 한국 반도체 방향을 점치긴 어려웠어요.</li>")

    html = TEMPLATE
    for k, v in {
        "{{STYLE}}": open(os.path.join(ROOT, "web", "assets", "style.css"), encoding="utf-8").read(),
        "{{ROWS}}": "\n".join(trs), "{{SUMMARY}}": summary, "{{N}}": str(n), "{{NAH}}": str(len(ah_rows)),
        "{{ASOF}}": kday(d["asof"]), "{{CLOSE}}": f'{d["avgo_close"]:,.2f}', "{{LASTPCT}}": p(d["avgo_last_pct"], True),
        "{{EPS}}": f'{CONSENSUS["eps"]:.2f}', "{{EPSLO}}": f'{CONSENSUS["eps_lo"]:.2f}', "{{EPSHI}}": f'{CONSENSUS["eps_hi"]:.2f}',
        "{{REV}}": f'{CONSENSUS["rev"]:.0f}', "{{REVLO}}": f'{CONSENSUS["rev_lo"]:.0f}', "{{REVHI}}": f'{CONSENSUS["rev_hi"]:.0f}',
        "{{QNEXT}}": p(rows[0]["avgo_pct"]), "{{QAH}}": p(rows[0]["avgo_ah"]),
        "{{GREV}}": str(GUIDE["rev"]), "{{GAI}}": str(GUIDE["ai"]),
        "{{QREV}}": str(LAST_Q["rev"]), "{{QREVYOY}}": str(LAST_Q["rev_yoy"]), "{{QEPS}}": f'{LAST_Q["eps"]:.2f}',
        "{{QEPSEST}}": f'{LAST_Q["eps_est"]:.2f}', "{{QAI}}": str(LAST_Q["ai"]), "{{QAIYOY}}": str(LAST_Q["ai_yoy"]),
    }.items():
        html = html.replace(k, v)
    open(OUT, "w", encoding="utf-8").write(html)
    print("→", OUT)


TEMPLATE = r"""<!doctype html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>브로드컴 실적 발표일 12월 10일(한국 시간) — 예상치·지난 반응 | 더블샷(Double-Shot)</title>
<meta name="description" content="브로드컴(AVGO) 2026 회계연도 4분기 실적은 미국 12월 9일 장 마감 뒤, 한국 시간 12월 10일(목) 새벽 발표돼요. 예상치, 회사 가이던스, 지난 12번 발표 뒤 브로드컴·SK하이닉스·삼성전자·코스피 반응을 실측으로 정리했어요.">
<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/static/pretendard.min.css">
<style>{{STYLE}}</style>
<style>
.ev{max-width:760px;margin:0 auto;padding:20px 16px 48px}
.ev-crumb{font-size:12.5px;color:var(--muted);margin-bottom:10px}
.ev-crumb a{text-decoration:underline}
.ev h1{font-size:23px;line-height:1.35;font-weight:800;letter-spacing:-.02em}
.ev-lead{font-size:14.5px;line-height:1.65;color:var(--ink);margin-top:10px}
.ev-chips{display:flex;gap:6px;flex-wrap:wrap;margin-top:12px}
.ev-chip{font-size:12px;font-weight:700;padding:4px 9px;border-radius:999px;background:var(--surface-inset);color:var(--ink)}
.ev-chip.dday{background:var(--ink);color:var(--canvas)}
.ev-card{background:var(--canvas);border:1px solid var(--hairline);border-radius:12px;padding:16px;margin-top:14px}
.ev-h{display:flex;align-items:center;gap:8px;font-size:15px;font-weight:800;margin-bottom:12px}
.ev-h::before{content:"";width:3px;height:15px;border-radius:2px;background:var(--primary)}
.ev-h small{margin-left:auto;font-size:11.5px;font-weight:500;color:var(--muted)}
.tl{list-style:none;display:grid;gap:10px}
.tl li{display:grid;grid-template-columns:118px 1fr;gap:10px;font-size:14px;line-height:1.5}
.tl .t{font-weight:800}
.tl .s{color:var(--muted);font-size:12.5px}
.tl li.hl .t{color:var(--primary)}
.kv{display:grid;grid-template-columns:repeat(2,1fr);gap:10px}
.kv>div{background:var(--surface-soft);border-radius:10px;padding:12px}
.kv .k{font-size:12px;color:var(--muted)}
.kv .v{font-size:20px;font-weight:800;margin-top:4px;letter-spacing:-.01em}
.kv .r{font-size:12px;color:var(--muted);margin-top:2px}
.src{font-size:11.5px;color:var(--muted);margin-top:10px;line-height:1.5}
.tbl-wrap{overflow-x:auto;margin:0 -16px;padding:0 16px}
table.rx{border-collapse:collapse;width:100%;min-width:600px;font-size:13px;font-variant-numeric:tabular-nums}
.rx th,.rx td{padding:9px 6px;text-align:right;border-bottom:1px solid var(--hairline);white-space:nowrap}
.rx thead th{font-size:11.5px;color:var(--muted);font-weight:600;vertical-align:bottom;line-height:1.35;white-space:normal}
.rx tbody th{text-align:left;font-weight:700;position:sticky;left:0;background:var(--canvas)}
.rx thead th:first-child{text-align:left;position:sticky;left:0;background:var(--canvas)}
.rx .eps{color:var(--muted)} .rx .eps b{color:var(--ink)}
.rx .grp{border-left:1px dashed var(--hairline)}
.rx td.kr{border-left:1px dashed var(--hairline)}
.up{color:var(--up)} .dn{color:var(--dn)} .flat,.na{color:var(--muted)}
.sum{margin-top:12px;padding:12px 14px;background:var(--surface-soft);border-radius:10px;list-style:none;display:grid;gap:8px}
.sum li{font-size:13.5px;line-height:1.6;padding-left:14px;position:relative}
.sum li::before{content:"";position:absolute;left:2px;top:9px;width:5px;height:5px;border-radius:50%;background:var(--muted)}
.after{border:1.5px dashed var(--hairline);background:var(--surface-soft)}
.after .kv>div{background:var(--canvas)}
.after .v{color:var(--muted)}
.proto{font-size:11.5px;font-weight:700;color:var(--gold);background:var(--gold-bg);padding:3px 8px;border-radius:6px;margin-left:auto}
.why p{font-size:14px;line-height:1.7}
.why p+p{margin-top:8px}
.faq details{border-bottom:1px solid var(--hairline);padding:12px 0}
.faq details:last-child{border-bottom:0}
.faq summary{font-size:14.5px;font-weight:700;cursor:pointer;list-style:none}
.faq summary::after{content:"+";float:right;color:var(--muted)}
.faq details[open] summary::after{content:"−"}
.faq p{font-size:13.5px;line-height:1.65;margin-top:8px;color:var(--ink)}
.foot{font-size:12px;color:var(--muted);line-height:1.7;margin-top:18px}
@media (max-width:520px){.ev h1{font-size:20px}.kv .v{font-size:18px}.tl li{grid-template-columns:96px 1fr}}
</style></head>
<body>
<main class="ev">
  <div class="ev-crumb"><a href="#">실적 일정</a> › 브로드컴(AVGO)</div>
  <h1>브로드컴 실적 발표일 — 한국 시간 12월 10일(목) 새벽</h1>
  <p class="ev-lead">브로드컴의 2026 회계연도 4분기 실적은 미국 12월 9일(수) 장 마감 뒤에 나와요.
    한국 시간으로는 12월 10일(목) 새벽이라, 그날 아침 코스피가 열리기 전에 결과를 알 수 있어요.</p>
  <div class="ev-chips"><span class="ev-chip dday" id="dday">D-3</span><span class="ev-chip">AI 반도체</span>
    <span class="ev-chip">12/4(금) 종가 {{CLOSE}}달러 {{LASTPCT}}</span></div>

  <section class="ev-card">
    <div class="ev-h">언제 나오나요<small>한국 시간</small></div>
    <ul class="tl">
      <li class="hl"><span class="t">12/10(목) 06시 무렵</span><span>실적 발표 — 미국 12/9(수) 장 마감(16:00) 뒤<br><span class="s">정확한 공개 시각은 회사가 따로 밝히지 않았어요</span></span></li>
      <li><span class="t">12/10(목) 07:00</span><span>컨퍼런스콜 — 미국 12/9 오후 5시(동부)<br><span class="s">회사 투자자 사이트에서 생중계·다시 듣기</span></span></li>
      <li><span class="t">12/10(목) 07:25</span><span>더블샷 코스피 시초가 예측 브리핑</span></li>
      <li><span class="t">12/10(목) 09:00</span><span>코스피 개장 — 한국 반도체가 처음 반응하는 시각</span></li>
      <li><span class="t">12/10(목) 23:30</span><span>미국 정규장 개장 — 브로드컴 주가가 본격적으로 반응</span></li>
    </ul>
    <p class="src">출처: Broadcom 투자자 공지(2026-11-09) “after the close of the U.S. trading session”, 콜 2:00 p.m. PT</p>
  </section>

  <section class="ev-card">
    <div class="ev-h">무엇을 기대하나요</div>
    <div class="kv">
      <div><div class="k">EPS 시장 예상(조정)</div><div class="v">{{EPS}}달러</div><div class="r">범위 {{EPSLO}}~{{EPSHI}}달러</div></div>
      <div><div class="k">매출 시장 예상</div><div class="v">{{REV}}억 달러</div><div class="r">범위 {{REVLO}}~{{REVHI}}억 달러</div></div>
      <div><div class="k">회사가 낸 매출 전망</div><div class="v">약 {{GREV}}억 달러</div><div class="r">9월 2일 실적 발표 때</div></div>
      <div><div class="k">회사가 낸 AI 반도체 매출 전망</div><div class="v">{{GAI}}억 달러</div><div class="r">CEO 발언, 1년 전보다 +236%</div></div>
    </div>
    <p class="src">시장 예상: 야후 파이낸스 애널리스트 집계(12/6 조회) · 회사 전망: 2026-09-02 실적 발표문(SEC 8-K)</p>
  </section>

  <section class="ev-card">
    <div class="ev-h">지난 분기는 어땠나요<small>3분기, 9/2 발표</small></div>
    <div class="kv">
      <div><div class="k">매출</div><div class="v">{{QREV}}억 달러</div><div class="r">1년 전보다 +{{QREVYOY}}%</div></div>
      <div><div class="k">EPS(조정)</div><div class="v">{{QEPS}}달러</div><div class="r">예상 {{QEPSEST}}달러</div></div>
      <div><div class="k">AI 반도체 매출</div><div class="v">{{QAI}}억 달러</div><div class="r">1년 전보다 +{{QAIYOY}}%</div></div>
      <div><div class="k">다음 날 주가</div><div class="v">{{QNEXT}}</div><div class="r">한국 7시 시간외는 {{QAH}}</div></div>
    </div>
    <p class="src">출처: Broadcom 2026 회계연도 3분기 실적 발표문(SEC 8-K, 2026-09-02) · 주가는 야후 일봉·1시간봉</p>
  </section>

  <section class="ev-card">
    <div class="ev-h">지난 {{N}}번, 발표 뒤 어떻게 움직였나</div>
    <div class="tbl-wrap"><table class="rx">
      <thead><tr><th>발표일<br>(미국)</th><th>브로드컴<br>시간외<br>(한국 07시)</th>
        <th class="grp">SK<br>하이닉스</th><th>삼성<br>전자</th><th>코스피<br>시초가</th>
        <th class="grp">브로드컴<br>다음 날</th><th>EPS<br>예상 → 실제</th></tr></thead>
      <tbody>{{ROWS}}</tbody></table></div>
    <ul class="sum">{{SUMMARY}}</ul>
    <p class="src">시간외는 한국 시간 오전 7시에 끝나는 1시간봉 기준이라 2024년 12월 이후 {{NAH}}번만 있어요(야후 1시간봉 2년치).
      한국 세 칸은 발표 다음 한국 거래일 — SK하이닉스·삼성전자는 전일 종가 대비, 코스피는 전일 종가 대비 시가예요.
      EPS는 조정 EPS, 2024년 7월 10:1 주식 분할을 반영한 값이에요.</p>
  </section>

  <section class="ev-card after">
    <div class="ev-h">발표 뒤 결과<span class="proto">시안 — 발표 뒤 실측이 채워질 자리</span></div>
    <div class="kv">
      <div><div class="k">EPS · 예상 대비</div><div class="v">12/10 06시 뒤</div></div>
      <div><div class="k">매출 · AI 반도체 매출</div><div class="v">12/10 06시 뒤</div></div>
      <div><div class="k">다음 분기 전망</div><div class="v">12/10 06시 뒤</div></div>
      <div><div class="k">시간외(한국 07시)</div><div class="v">12/10 07시 뒤</div></div>
      <div><div class="k">SK하이닉스 · 삼성전자</div><div class="v">12/10 장 마감 뒤</div></div>
      <div><div class="k">코스피 시초가</div><div class="v">12/10 09시 뒤</div></div>
    </div>
    <p class="src">발표 전에는 이 칸을 비워 둬요. 숫자는 회사 발표문과 실제 시세로만 채워요.</p>
  </section>

  <section class="ev-card why">
    <div class="ev-h">한국 반도체는 왜 이 발표를 보나요</div>
    <p>브로드컴은 구글 같은 빅테크가 쓰는 맞춤형 AI 칩을 설계해요. AI 칩이 많이 팔릴수록 그 옆에 붙는 고대역폭 메모리(HBM)도 더 필요해서,
      HBM을 만드는 SK하이닉스·삼성전자가 함께 거론돼요.</p>
    <p>다만 위 표처럼 브로드컴 반응과 한국 반도체 방향이 늘 같았던 건 아니에요. 한국 장에는 같은 날 다른 소식도 함께 반영돼요.</p>
  </section>

  <section class="ev-card faq">
    <div class="ev-h">자주 묻는 질문</div>
    <details open><summary>브로드컴 실적 발표일은 언제예요?</summary>
      <p>미국 시간 2026년 12월 9일(수) 장 마감 뒤예요. 한국 시간으로는 12월 10일(목) 새벽 6시 무렵이에요.</p></details>
    <details><summary>컨퍼런스콜은 한국 시간 몇 시예요?</summary>
      <p>12월 10일(목) 오전 7시예요(미국 동부 12월 9일 오후 5시). 브로드컴 투자자 사이트에서 생중계로 듣고, 1년 동안 다시 들을 수 있어요.</p></details>
    <details><summary>시장은 얼마를 예상하나요?</summary>
      <p>조정 EPS {{EPS}}달러, 매출 {{REV}}억 달러 안팎이에요(야후 파이낸스 집계, 12월 6일 기준). 회사는 9월에 매출 약 {{GREV}}억 달러를 내다봤어요.</p></details>
    <details><summary>예상보다 잘 나오면 주가가 오르나요?</summary>
      <p>지난 {{N}}번은 모두 예상보다 EPS가 높았지만, 다음 날 주가는 오른 날과 내린 날이 반반이었어요. 결과만으로 방향을 말하긴 어려워요.</p></details>
  </section>

  <p class="foot">기준: 주가는 12/4(금) 종가까지, 시장 예상은 12/6 조회값이에요. 이 페이지는 일정과 지난 기록을 정리한 것으로 투자 권유가 아니에요.</p>
</main>
<script>
(function(){var k=new Date(Date.now()+9*36e5),today=Date.UTC(k.getUTCFullYear(),k.getUTCMonth(),k.getUTCDate()),
d=Math.round((Date.UTC(2026,11,10)-today)/864e5),e=document.getElementById('dday');
if(!e)return;e.textContent=d>0?'D-'+d:d===0?'D-day':'발표 끝남';})();
</script>
</body></html>
"""

if __name__ == "__main__":
    main()
