# 나스닥 100 베어 마켓 전후 비교 — 계획

종목 홈 장기 신호의 'S&P 500 · 200일선 위 종목 비율' 줄을 '나스닥 100 · 고점에서 20% 빠지면 그다음은?' 줄로 바꾸고,
블룸버그 'NASDAQ100 지수의 베어 마켓 전후 주가 추이 비교' 그림을 본뜬 상세 페이지 `/stocks/ndx-bear/`를 만든다(사용자 요청 2026-12-01).
시안 `docs/prototypes/2026-12-01-ndx-bear.html`.

- 수집 `scripts/ndx_bear.py` → `data/ndx_bear.json`(야후 ^NDX 일봉, 직전 미국장 종가)
- 페이지 `generate_html.py --ndx-page --date {KST}` → `web/stocks/ndx-bear/` + `web/data/ndx-bear-home.json`
- 갱신 평일 07:25 us-longterm-morning 잡 · 토요일 주간 리포트
