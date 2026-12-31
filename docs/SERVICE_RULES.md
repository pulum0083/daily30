# Double-Shot 운영 규칙

## AI 파이프라인

### 뉴스 수집 — `fetch_news.py`

- `google_search` tool로 그 시점 최신 뉴스를 직접 검색·요약 (1회 호출). RSS 파싱 제거됨.
- 브리핑 타입별 검색 프롬프트 (KOSPI / KOSPI_CLOSE / US) 로 검색 키워드 지시.
- 결과: `data/news_summary_{type}.json`

### 분석·예측 — `call_claude.py`

- Claude Sonnet 5.6, 막히면 Sonnet 5로 한 번 더(§103). 프롬프트 캐시는 쓰지 않는다
- 출력: JSON only (`analysis_{type}.json`) → HTML 생성은 `generate_html.py`가 담당
- 생성 항목: `prediction` (direction / up_pct / confidence), `reasons`, `reason_title`, `stock_picks`

### 데이터 검증 게이트 — `validate_analysis.py`

- `call_claude --no-html` → **validate_analysis** → `call_claude --render` → telegram 순으로 동작.
- 픽 종목 실측 주입 + 본문 금지패턴·환율·지수%·수급 스케일 교정.
- 치명적 오류 시 발행 중단 + 관리자 텔레그램 알림.

### 월가 애널리스트 발언 수집 — `fetch_analyst_quotes.py`

- Gemini 2.5 Flash Lite + `google_search` tool로 12명 애널리스트의 48시간 이내 실발언 수집.
- 발언이 없으면 `[]` 저장 후 exit 0 — 파이프라인 보호. 섹션만 생략됨.
- 출력: `data/analyst_quotes.json` (최대 4건, 최신순 정렬)
- 감성 분류: `bull` / `bear` / `neu` (Gemini가 검색·추출 동시에 자동 분류)
- us-briefing job에서 `fetch_news.py` 직후, `call_claude.py` 직전에 실행. `continue-on-error: true`.
- 대상 애널리스트 (12명): Tom Lee, Ed Yardeni, Dan Ives, Mike Wilson, Savita Subramanian, Bill Ackman, Stan Druckenmiller, Mohamed El-Erian, Jeff Gundlach, Ray Dalio, Cathie Wood, Michael Burry

### 외국계 IB 코멘트 수집 — `fetch_ib_korea_views.py`

- Google News 한국어 RSS로 화이트리스트 IB(골드만·모건스탠리·JP모건·UBS·씨티·노무라·맥쿼리·HSBC·CLSA·번스타인·BofA·바클레이스) × 코스피/대형주 쿼리로 **최근 24시간** 국내 2차 보도를 실수집.
- 제목/요약에 화이트리스트 IB명이 실제로 있어야 채택(귀속 불가 시 제외). IB당 1건, 최대 3건.
- 원문 링크: Google News 링크를 batchexecute로 발행사 원문 URL로 리졸브, 실패 시 Google News 링크 폴백(둘 다 실기사 연결).
- Gemini는 **요약·분류만** — 날짜·URL·출처는 RSS 실데이터라 생성 불가. 목표가·지수 숫자는 제목·요약에 있으면 허용, 없으면 생성 금지. 해요체 고정.
- **다이제스트 방식**: 원문 발언 전문을 갖고 있지 않으므로 큰따옴표 버바텀 인용을 하지 않고 스탠스 요약 + 원문 링크로 제시.
- 출력: `data/ib_korea_views.json`. 대상 없으면 `views: []` → 섹션 생략(파이프라인 보호).
- 표시: 코스피 오전 브리핑 "🏦 외국계 시각" 섹션(reasons 뒤·stock_picks 앞). `generate_html.build_ib_korea_views()`가 url 없는 항목 제외.
- kospi-briefing job에서 `fetch_news.py` 직후, `call_claude.py` 직전 실행. `continue-on-error: true`.

**⚠️ Google News RSS의 `pubDate`는 신뢰하지 않는다 — 실제 발행일시로 재검증한다 (2026-07-13·2026-07-14 두 차례 실사고로 확정된 방지 룰):**

Google이 오래된 기사(특히 MSN 등 리스티클성 기사)를 몇 주 뒤에 재크롤링하면서 RSS `pubDate`를 현재 시각 근처로 다시 찍어주는 경우가 있다. 24시간 필터는 이 조작된 `pubDate`를 통과시킨다. 2026-07-13에는 "골드만삭스 코스피 1만2000" 옛 기사가, 2026-07-14에는 그 재발 형태인 "JP모건 코스피 15,000"(실제 발행일 2026-06-25 — 약 19일 전)가 같은 방식으로 통과했다. 첫 사고 때 지수 레벨 정규식(`_is_stale_index_level`)으로 막았지만, 두 번째 사고는 그 정규식이 커버하지 못하는 표기("15,000 간다" — 콤마 표기·만/선/포인트 접미사 없음)라서 뚫렸다.

- **1차 방어(저비용 사전 필터)**: `_extract_index_levels()`가 제목·요약에서 지수 레벨(만/선/포인트 접미사 + 콤마·접미사 없는 예측 동사 패턴 "간다"·"가능"·"돌파"·"도달")을 추출하고, `_is_stale_index_level()`이 실제 코스피(yfinance) 대비 ±30%를 벗어나면 네트워크 호출 전에 후보를 버린다. 이 정규식은 앞으로도 새 표기 변형에 뚫릴 수 있으므로 **최종 방어선이 아니다**.
- **2차 방어(최종 판정, 반드시 통과해야 채택)**: `_select_verified_candidates()`가 각 후보의 Google News 링크를 원문 URL로 리졸브한 뒤, 원문 페이지의 **실제 발행일시**(JSON-LD `datePublished`, `article:published_time`/`og:published_time` meta, 또는 MSN은 `assets.msn.com/content/view/v2/Detail/{market}/{id}` 콘텐츠 API의 `publishedDateTime`)를 다시 조회해 그 값이 24시간 이내인지로 **최종 판정**한다. RSS `pubDate`는 하우스별 후보를 최신순으로 시도하는 순서 결정에만 쓰고, 채택 여부 판정에는 쓰지 않는다.
- **실제 발행일 추출 실패 시 후보를 버린다** (표시하지 않는다). 완전성보다 정합성을 우선한다 — 검증 불가한 기사를 "일단 보여주고" 나중에 걸러내지 않는다.
- **원문 URL 리졸브 버그(2026-07-14 동시 발견·수정)**: `_resolve_gnews_url()`이 Google `batchexecute` 응답을 파싱할 때, 쿼리스트링에 `=`·`&`가 있으면 응답이 `=`·`&`로 이중 이스케이프되는데 기존 정규식이 첫 역슬래시에서 멈춰 URL이 잘렸다(`?no=104294` → `?no`). `_extract_resolved_url()`이 `\uXXXX`를 실제 문자로 복원한 뒤 반환하도록 수정됨 — 이 함수를 건드릴 때는 쿼리스트링 있는 URL로 반드시 재검증할 것.
- **재발 시 진단 순서**: ① 의심 항목의 `url`을 직접 열어 실제 발행일 확인(불가하면 사이트 자체가 정적 메타데이터 없는 SPA — MSN처럼 사이트별 API가 필요한지 검토). ② `_parse_real_published_at()`이 해당 사이트의 날짜 마크업을 못 찾는지 확인(신규 언론사 도메인마다 마크업이 다를 수 있음). ③ 두 방어선 모두 통과했는데도 옛 기사라면, `_is_stale_index_level`의 접미사 패턴이 아니라 **실제 발행일 검증 로직 자체의 버그**(파싱 실패를 조용히 통과시키는 등)를 의심할 것 — 정규식 표기 변형 추가만으로는 재발을 막지 못한다는 게 이번 두 번의 사고로 확인된 교훈이다.

### 오늘 증권가 시황 수집 — `fetch_research_reports.py`

- 네이버 금융 리서치 시황정보 게시판(`market_info_list.naver`)에서 **당일(KST) 발행 국내 시황 리포트**만 수집.
- **발행 시점 기준 최근 24시간 필터**: 네이버 게시판은 발행 "날짜"만 제공하고 "시각"은 노출하지 않음(원본 HTML에 시:분 정보 없음) — 시각 단위 필터는 소스상 불가능. 대신 **당일 날짜만 채택**하는 방식으로 근사한다. 잡이 16:25(KST) 실행되므로 당일자 리포트는 구조적으로 발행 후 0~16시간 이내이며 최근 24시간 이내임이 보장됨. 어제 날짜 리포트는 채택하지 않음(발행 시각을 알 수 없어 24시간 이내인지 판별 불가하므로 안전하게 제외).
- 제목에 박힌 날짜 표기(`YY.MM.DD`, `M/D`)가 당일과 다르면 전일자 내용 재게시로 간주해 제외 (예: 7/2에 올라온 "7/1 KB 리서치 장마감코멘트" — 게시일은 오늘이지만 내용은 어제자).
- 해외/글로벌/원자재 리포트 제외(코스피/국내/증시/시장/마켓/전략 키워드만), 증권사당 1건, 최대 3건.
- Gemini 요약(1~2문장, **해요체 고정**) — 프롬프트로 지수·등락률·목표가 등 숫자 언급을 금지하고, 생성 후 정규식으로 숫자 잔존 여부 재검증. 잔존 시 해당 리포트 폐기(섹션에서 빠짐) — 마감 브리핑 히어로 수치(실측)와 리포트 본문 수치(장중/구버전일 수 있음)가 충돌하는 것을 방지.
- 대상 리포트가 없으면 `reports: []` 저장 — 섹션 자체 생략, 파이프라인 보호.
- 출력: `data/research_reports.json`
- kospi-close-briefing job에서 `fetch_movers_why.py` 직후, `call_claude.py` 직전에 실행. `continue-on-error: true`.

### 마감 데이터 수집 — `fetch_closing_kospi.py`

- 장중 흐름 (intraday), 수급 (investor_trading), 시장 폭 (market_breadth), 섹터 (sectors)
- 거래대금 급증 × 수급 동반 종목 (dpick): 외국인·기관 동시 순매수 + 거래대금 1.5배↑
- 출력 필드: `market_breadth.up/down/unchanged/upper_limit/lower_limit`
- 원천은 `m.stock.naver.com/api` JSON이다. 수급만 1분 시계열의 15:31~15:40 행을 쓴다(애프터장 제외, §51·§56).

## API 키 / 환경변수

| 변수                   | 용도 |
| -------------------- | ---- |
| `ANTHROPIC_API_KEY`  | Claude Sonnet 5.6 |
| `GEMINI_API_KEY`     | Gemini 2.5 Flash |
| `TELEGRAM_BOT_TOKEN` | 텔레그램 봇 |
| `TELEGRAM_CHAT_ID`   | 텔레그램 채널 |
| `GH_PAT`             | Vercel → GitHub Actions dispatch |
| `TOSS_CLIENT_ID`     | 토스증권 Open API |
| `TOSS_CLIENT_SECRET` | 토스증권 Open API 시크릿 |

GitHub Actions Secrets에 모두 등록되어 있음.

### 토스증권 Open API (`scripts/toss_client.py`)

- **인증**: OAuth2 `client_credentials` 방식. `_get_token()`이 토큰을 캐싱(메모리, ~24h TTL).
- **엔드포인트**: `https://openapi.tossinvest.com`
  - `GET /api/v1/candles` — 일봉/1분봉 (1회 최대 200개, `nextBefore`로 페이지네이션)
  - `GET /api/v1/prices` — 현재가 일괄 (최대 200개)
  - `GET /api/v1/exchange-rate` — 환율 (`midRate`)
- **심볼 형식**: 한국 종목 6자리 코드 그대로, 미국 종목 티커 그대로 (`.KS`/`.KQ` 접미사 불필요)

### 실측 조회 우선순위 (`validate_analysis.py`)

| 종목    | 1순위           | 2순위 (폴백) |
| ----- | ------------- | ------------ |
| 한국 종목 | 네이버 일봉 — 15:30 뒤 오늘 봉은 15:30 1분봉으로 교정 (`kr_official_closes.py`) | 없음 — 실패 시 비운다. **토스 일봉은 공식 종가가 아니라 쓰지 않는다(§48)** |
| 미국 종목 | 토스증권 Open API | yfinance |
| 환율    | 토스증권 Open API | (없음 — 실패 시 `None` 반환) |

## Vercel 라우팅

```
/                              → landing.html
/briefings/                    → briefings/index.html
/briefings/{date}/kospi/       → briefings/{date}/kospi/index.html
/briefings/{date}/close/       → briefings/{date}/close/index.html
/briefings/{date}/us/          → briefings/{date}/us/index.html
/briefings/ko/{date}/          → 레거시 호환
/briefings/us/{date}/          → 레거시 호환
/briefings/ko-close/{date}/    → 레거시 호환
```

## GitHub Actions Workflow (`daily_report.yml`)

4개 job, 모두 `workflow_dispatch` 트리거 (Vercel Cron이 `/api/trigger`로 dispatch):

| job                    | 트리거 type      | 주요 스텝 |
| ---------------------- | ------------- | --------- |
| `kospi-briefing`       | `kospi`       | fetch_data → fetch_news → call_claude → generate_html → commit → telegram |
| `us-briefing`          | `us`          | fetch_data → fetch_news → **fetch_analyst_quotes** → call_claude → generate_html → commit → telegram |
| `kospi-close-briefing` | `kospi-close` | fetch_closing_kospi → fetch_news → call_claude → generate_html → commit → telegram |
| `kospi-accuracy`       | `accuracy`    | check_accuracy → commit |

---

## 운영 규칙

### 0. 데이터 정합성 — 자동 검증 파이프라인 (핵심)

> # 이 서비스의 제1원칙 — 다른 모든 규칙에 우선한다
>
> **① 브리핑은 발행 시점에 새로 수집한 데이터로 만든다.**
> **② 데이터가 없으면 그 섹션은 비운다. 절대 지어내지 않는다.**
>
> 이 둘을 어기면 브리핑을 정해진 시각에 내보내는 의미 자체가 사라진다.
> 할루시네이션 브리핑은 **서비스를 접어야 하는 수준의 사고**다 — 늦거나, 짧거나,
> 섹션이 비는 것은 모두 감수할 수 있지만 **틀린 것은 감수할 수 없다.**
>
> **① 발행 시점 데이터**
> - 주가·등락률·수급·종목 픽 등 모든 수치는 생성 당시 fetch_data / fetch_closing_kospi /
>   toss_client 등이 **그 시점에** 수집한 실측값만 허용한다.
> - **"지금"의 기준은 브리핑이 나가는 시각의 시장 상태다.** 미국 브리핑(21:15 KST)은
>   미국 프리마켓 한복판에 나가므로 **프리마켓 실체결가**가 "지금"이다. 직전 정규장 종가를
>   싣고 본문만 "프리마켓"이라 쓰면 위반이다(2026-07-27 실사고 → §26).
> - 벤더의 편의 필드를 그대로 믿지 않는다 — `fast_info.last_price`는 연장시간대를 반영하지 않고,
>   `fast_info.previous_close`는 직전이 아닌 과거 세션을 준다(§24·§26). 실제 시계열로 교차 검증한다.
>
> **② 없으면 비운다**
> - 수집에 실패했거나 검색되지 않은 데이터는 표시하지 않는다. 빈 값으로 두거나 섹션을 생략한다.
> - 어떤 이유로도 데이터를 억지로 생성(추론·추정·보간·하드코딩)하지 않는다. LLM이 만든 숫자,
>   캐시된 이전 세션 데이터, 출처 불명의 값은 사용 금지.
> - **실명 없는 사건은 발행하지 않는다** — "B사가…"처럼 익명화된 서술은 검증 자체가 불가능하다(§25).
> - **뉴스 수집이 빈손이면 이슈 섹션을 비운 채로 발행한다.** 빈 섹션을 채우려고 분석 단계에서
>   소재를 만들어내는 것이 이 서비스에서 가장 위험한 실패 모드다.
>
> **화면에 표시되는 모든 수치는 실측이어야 한다. LLM이 생성한 숫자는 신뢰하지 않고, 발행 전 실제 시장 데이터로 덮어쓴다.**
>
> **완전성보다 정합성이 우선이다.** 이 문장이 §0부터 §26까지 모든 규칙의 요약이다.

**파이프라인 순서 (절대 바꾸지 말 것):**

```
call_claude --no-html   분석 JSON만 (HTML·텔레그램 생성 안 함)
      → validate_analysis   픽 실측 주입 + 본문 교정
      → call_claude --render   교정된 데이터로 웹 페이지·텔레그램 메시지 생성
      → send_telegram   웹 페이지 생성 후 발송
```

LLM 출력(HTML·텔레그램)이 검증 이전에 만들어지면 교정이 반영되지 않는다. 새 출력물을 추가할 때도 반드시 `--render`(검증 이후) 단계에서 생성한다.

**종목 픽 실측 주입 (`enrich_picks_with_realdata`):**

- 미국 종목 → 토스증권 Open API 우선, 실패 시 yfinance 폴백.
- 한국 종목 → 토스증권 Open API 우선 (6자리 코드 그대로), 실패 시 네이버 일봉 폴백. **6자리 코드만 사용, `.KS`/`.KQ` 접미사 금지.**
  - ⚠️ yfinance에 `.KS`를 붙이면 KOSDAQ 종목이 유령 데이터(하루 stale·틀린 가격)를 반환한다.
- **기준은 브리핑 발행 시각의 시장 상태에 따라 다르다** (`_fetch_pick_realdata`):
  - **미국 브리핑(21:15 KST = 미국 프리마켓)** → `live=True`. 현재가 = **프리마켓 실체결가**,
    기준가 = 직전 정규장 종가. 발행 시점 데이터 원칙(§0 ①) 그대로다.
  - **코스피 아침(07:25 = 한국·미국 모두 휴장)** → 직전 완료 세션 종가 대비(`close[-1] vs close[-2]`).
    (2026-10-25 코스피 아침 종목 픽은 제거됐다 — 지금 픽 주입은 미국 브리핑에만 쓰인다. §61)
    이 시각엔 그게 곧 "가장 최신 실측"이라 §0과 충돌하지 않는다.
  - ⚠️ 2026-07-27까지 이 자리에 "실시간 장중가 아님"이 무조건 규칙으로 적혀 있었고,
    그게 §0 ①을 정면으로 부정해 미국 브리핑의 구조적 위반을 제도화했다(§26). 다시 되돌리지 말 것.

**실측 소스가 없는 영역은 수치를 표시하지 않는다:**
- 미국 프리장 신고가(`premarket_highs`) → 정성 정보만, 숫자 제거.

**검증 범위 (현재):** 픽·사이드바·마감 카드는 실측. 본문 산문은 금지단위·환율·지수%·수급 100배 스케일만 검증 — 산문 내 개별 종목 수치는 구조적 미검증이므로 수동 점검 시 주의.

### 1. 브리핑 데이터 수동 검증

> **자동 게이트가 있어도, 수동 패치·재생성 시에는 LLM이 생성한 가격·수치를 실제 시장 데이터로 검증하고 반영한다.**

```python
# 가장 안전한 방법: validate_analysis의 함수 직접 재사용 (토스→폴백 자동 처리)
from scripts.validate_analysis import _fetch_kospi_realdata, _fetch_us_realdata
result = _fetch_kospi_realdata("005930")  # 한국: 6자리 코드
result = _fetch_us_realdata("BAC")        # 미국: 티커

# 토스 API 직접 사용
import scripts.toss_client as tc
candles = tc.get_candles("005930", interval="1d", count=300)
closes = [float(c["closePrice"]) for c in candles if c.get("closePrice")]

# 네이버 일봉 폴백 (토스 실패 시)
import urllib.request, json
from datetime import datetime, timedelta
code = "005930"
end = datetime.now().strftime("%Y%m%d") + "0000"
start = (datetime.now() - timedelta(days=420)).strftime("%Y%m%d") + "0000"
url = f"https://api.stock.naver.com/chart/domestic/item/{code}/day?startDateTime={start}&endDateTime={end}"
rows = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})).read())
closes = [r["closePrice"] for r in rows if r.get("closePrice")]

# yfinance 폴백 (미국, 토스 실패 시)
import yfinance as yf
hist = yf.Ticker("BAC").history(period="5d").dropna(subset=["Close"])
```

> ⚠️ 국내 종목에 `yf.Ticker("{code}.KS")`를 쓰지 말 것.

- 가격이 실제와 차이나면 → 가격·등락률·MA200·진입/목표/손절·sparkline 모두 일괄 수정.
- **sparkline 빈 배열** `drawMiniChart('mc-N', [], [], [])` → yfinance 20일 종가로 채운다.
- **MA200 계산**: `period="300d"` 필요. 최근 20개 slice 사용.

#### 코스피 마감 브리핑 3대 필수 확인 항목

마감 브리핑 생성·수정 시 `data/latest_kospi_close.json`에서 반드시 확인한다.

**① 시장 폭 (`market_breadth`)** — `up`·`down` 모두 0이면 데이터 미수집.

**② 수급 현황 (`investor_trading`)** — `net`이 null이거나 3개 모두 0이면 오류. 단위: 백만원 (억원 = net / 100).

**③ dpick** — 빈 배열은 네이버 업데이트 전일 수 있는 정상 동작. 16:30 이후 `fetch_closing_kospi.py` 재실행.

#### 데이터 확인 순서 (마감 브리핑 수동 패치 시)

```
1. data/latest_kospi_close.json 열어서 위 3개 필드 확인
2. 0 또는 누락 → python3 scripts/fetch_closing_kospi.py 재실행 (16:30 이후)
3. dpick 빈 배열 → 16:30 이후 재실행
4. 여전히 누락 → 네이버 금융 / KRX 웹에서 수동 확인
5. HTML 직접 수정 → 커밋
6. python3 scripts/generate_html.py --write-list-only 실행
```

### 2. generate_html.py — 분석 데이터 오염 방지 메커니즘

#### analysis_snapshot.json (핵심 보호 장치)

`generate_html.py`는 HTML 생성 시 `web/briefings/{date}/{type}/analysis_snapshot.json`을 함께 커밋한다.
이 스냅샷이 존재하면 이후 재생성 시 `data/analysis_{type}.json` 대신 스냅샷을 우선 사용한다.

```
1순위: web/briefings/{date}/{type}/analysis_snapshot.json  (git-committed, 날짜 고정)
2순위: data/analysis_{type}.json                           (gitignored, 다음 워크플로우가 덮어씀)
```

**날짜 검증 게이트**: 스냅샷 없이 `data/analysis_{type}.json`을 사용할 때,
`generated_at` 날짜가 `--date`와 다르면 즉시 RuntimeError로 발행 중단.
다른 워크플로우 실행으로 오염된 파일이 예측을 덮어쓰는 것을 차단한다.

**재생성 시 안전 순서:**
```bash
# 스냅샷이 있으면 자동으로 올바른 분석 데이터 사용
python3 scripts/generate_html.py --type kospi --date 2026-06-08 --data-file data/latest_kospi.json
```

**⚠️ 같은 날짜 재실행 시 스냅샷이 새 분석을 무음으로 덮는 함정 (2026-07-09 실제 사고, 수정 완료):**

스냅샷 우선 규칙은 "다른 날짜 워크플로우의 오염 방지"가 목적이지만, **같은 날짜에 정정 재실행**을 할 때도 그대로 적용돼 방금 새로 만든 분석이 항상 무시되고 옛 스냅샷이 계속 쓰이는 사고가 있었다(정정 재실행을 해도 데이터만 바뀌고 예측 문구는 옛날 그대로 남음). 원인은 `render_briefing()`이 스냅샷 존재 여부만 보고 무조건 우선했기 때문 — 재실행 의도(정정 vs 단순 재빌드)를 구분하지 못했다.

수정: 스냅샷을 무시하고 최신 `data/analysis_{type}.json`으로 강제 재생성하는 `--force` 플래그 추가. 스냅샷을 실제로 사용할 때는 이제 **경고 로그**를 출력한다(기존엔 완전 무음).

```
generate_html.py --force              스냅샷 무시, 최신 analysis_{type}.json 강제 사용
call_claude.py --render --force-refresh   위 --force를 generate_html.py 서브프로세스에 전달
GitHub Actions workflow_dispatch의 force_refresh=true   kospi/us/kospi-close 3개 잡의 --render 스텝에 --force-refresh 전달
```

**브리핑을 같은 날짜에 정정 재실행할 때는 반드시 `--force-refresh`(또는 GHA의 `force_refresh=true`)를 함께 써야 한다.** 안 쓰면 정정이 조용히 무시된다. 스냅샷 사용 로그(`⚠️ 기존 snapshot 사용`)가 뜨는데 정정을 의도한 상황이라면 플래그 누락을 의심할 것.

**스냅샷 수동 생성 (원복 후 등 스냅샷 없을 때):**
```python
import json
from pathlib import Path
analysis = json.load(open("data/analysis_kospi.json"))
analysis["prediction"] = {"direction": "하락 우위", "up_pct": 20, "confidence": 80}
analysis["generated_at"] = "2026-06-08T07:39:00+09:00"
snap = Path("web/briefings/2026-06-08/kospi/analysis_snapshot.json")
snap.write_text(json.dumps(analysis, ensure_ascii=False, indent=2))
```

#### HTML 재생성 시 덮어쓰기 주의

`generate_html.py --type kospi ...`를 실행하면 해당 날짜 브리핑 HTML이 완전히 재생성된다.
수동으로 가격·sparkline을 수정한 HTML이 있다면 반드시 확인 후 실행할 것.

브리핑 목록 JSON만 갱신할 때:
```bash
python3 scripts/generate_html.py --write-list-only
```

### 3. 에셋 경로 — /v2/ 경로는 완전 삭제됨

모든 CSS·JS·favicon은 `/assets/` 경로를 사용한다. `/v2/assets/`는 삭제됨.
생성된 HTML에서 `/v2/` 경로가 발견되면 즉시 수정한다.

### 4. 브리핑 목록 동적 재구성

`web/assets/main.js`의 `patchBriefingList()`가 페이지 로드 시 `/data/briefings-list.json`을 fetch해 목록 전체를 재구성한다.
- **현재 KST 날짜**를 오늘 카드로 잡는다 (DOM에 박힌 날짜를 쓰지 않는다).
- **오늘 카드는 타임라인**(2026-12-09 사용자 결정 A안, 시안 `docs/prototypes/2026-12-09-briefing-list-today.html`) — 세 브리핑을 시각 순서대로 세로 선에 꿴다. 나온 건 발행 시각·방향(마감은 종가·등락)·헤드라인, 안 나온 건 빈 동그라미와 '7시간 21분 뒤 나와요'(예정 시각이 지났는데 안 나왔으면 '곧 나와요'), 머리에 '1/3 나왔어요'. 남은 시간은 `main.js _blTodayCard()`가 붙이고, 정적 템플릿(`briefing_list.html`)은 '아직 안 나왔어요'만 둔다. 예정 시각은 `html_common.SCHEDULED_TIMES`(main.js `BL_SCHEDULE`도 같게). 마감 브리핑은 briefings.json에 기록이 없어 발행 시각을 스냅샷 `generated_at`에서 읽는다(`_snapshot_time`). 예전엔 '상승 우위'·'생성 예정'만 보여 무슨 날인지 알 수 없었다.
- 오늘 카드 + 과거 행(최근 10일, ready 1개 이상) 전체를 JSON에서 재구성.
- 현재 보고 있는 브리핑만 `is-current`로 강조.
- **지난 장은 날짜마다 카드 하나**(2026-11-12 사용자 결정 A안, 시안 `docs/prototypes/2026-11-12-close-leaders-past-list.html`) — 세 브리핑의 헤드라인(아카이브와 같은 `_archive_headline`, view_title 우선), 코스피 예측·미국 예측의 방향 ▲▼과 채점 ✓✗(`briefings.json` `is_correct`, 채점 전이면 비움), 카드 머리에 그날 코스피 등락(직전 마감 발행본 종가 대비 `_close_changes`, 직전 발행본이 없으면 비움). 정적 템플릿(`briefing_list.html`)과 `main.js _blDayCard()`가 같은 마크업을 쓴다. 예전엔 칸마다 ▲▼와 발행 시각뿐이라 무슨 날이었는지 알 수 없었다.
- 주말(토·일): 나온 브리핑이 없으면 오늘 카드에 '오늘은 브리핑이 쉬어요.' 한 줄만. '생성 예정'·'나와요' 같은 예정 문구는 절대 표시하지 않는다.

**`/briefings/` 는 정적 아카이브다 — 리다이렉트하지 않는다 (2026-09-02 변경).**

그 전까지는 `briefings-list.json`을 fetch해 가장 최근 `ready` 슬롯으로 `location.replace()` 하는 1.7KB 스텁이었다(본문 26자). 발행본이 81편 쌓였는데 **과거 브리핑을 훑어볼 경로가 사실상 없었고**(사이드바 목록은 최근 10일뿐), sitemap에는 그 스텁이 등재돼 크롤러에게 빈 페이지를 광고하고 있었다. 외부 진단이 "브리핑이 thin content"라고 본 것도 허브에서 막혀 본문(4,600자)에 도달하지 못했기 때문으로 보인다.

- `generate_html.write_briefings_index()` 가 `web/briefings/index.html` 을 정적 생성한다. 목록 JSON·sitemap과 **같은 자리에서 항상 함께** 갱신되므로 별도 스텝이 필요 없다(호출부 3곳).
- **목록의 원본은 `data/*.json`이 아니라 디스크에 커밋된 발행본이다.** 로컬 analysis 파일이 stale일 때 아카이브가 오염되는 것을 구조적으로 막는다(§23·§28). 헤드라인은 각 발행본 옆의 `analysis_snapshot.json`에서 `todays_view.view_title` → `reason_title` → `market_title` → meta description 순으로 찾고, **없으면 비운다**(지어내지 않는다).
- **생성물을 rebase로 합치면 조용히 어긋난다**(2026-09-04 실사고). 순서를 바꾼 내 커밋이
  같은 파일을 재생성한 마감 잡 커밋(`03def437`) 위로 rebase되면서, **충돌 없이** 날짜별로
  순서가 뒤섞인 하이브리드가 됐다(9/3은 새 순서, 9/4는 옛 순서). §43은 *충돌*이 나는 경우를
  다뤘지만 이건 그보다 나쁘다 — 아무 경고가 없어 배포까지 갔다. **아카이브를 손댄 뒤
  rebase했다면 push 전에 `--write-list-only`로 다시 생성한다.** 내 diff가 생성 시점의 디스크
  상태를 전제하기 때문이다.
  · 가드: `test_committed_archive_order_matches_archive_types` — 커밋된 HTML의 날짜별 순서가
    `ARCHIVE_TYPES`와 다르면 CI가 실패한다. 사고 당시 파일로 실제 검출을 확인했다.
- **하루 안에서도 최신 발행이 위다**(2026-09-04). `ARCHIVE_TYPES = ["us", "close", "kospi"]` —
  발행 시각이 코스피 예측 07:25 → 마감 16:25 → 미국 21:15이므로 역순으로 나열한다. 날짜가
  최신순인데 하루 안만 발행순이면 어긋난다. **이 순서가 곧 featured 선정 순서**이기도 하다
  (목록의 첫 항목이 featured). ⚠️ `build_list_context`의 `types`(사이드바 3열 목록)는 가로
  배치라 발행 순서대로 두는 게 자연스럽다 — **함께 뒤집지 말 것.**
- **맨 위 최신 1편만 서브타이틀까지 보여준다**(2026-09-04). 제목 아래 한 문단 요약이 붙고
  카드가 강조된다. 요약 출처는 `todays_view.dek`(코스피·미국) → `sc_summary`(마감) 순이고,
  **없으면 그 줄이 빠진다**(지어내지 않는다). 나머지는 제목만 — 전부 요약을 달면 86편이
  길어져 훑어보기 어려워진다. `featured`·`dek` 키는 `build_archive_context()`가 첫 항목에만
  붙인다.
- **타임라인 형식이고, 타이틀이 주인공이다**(2026-09-03). 좌측 레일에 날짜 노드를 꿰고 각
  날짜 아래 브리핑 카드를 쌓는다. 카드는 **헤드라인이 먼저(15px/600/ink), 유형 태그(코스피
  예측·마감·미국 시장)는 그 아래 작은 회색 보조 텍스트**다. 처음엔 태그를 파란 pill로 강조했는데
  83편이 전부 같은 라벨의 반복이라 정작 읽을 타이틀이 묻혔다 — **태그를 강조하지 말 것.**
- **상단 설명은 한 줄만 남기고 `<details>`로 기본 접힘**(2026-09-03) — 섹터 페이지와 같은 규칙.
  접혀 있어도 크롤러가 내용과 `/about/`·`/legal/disclaimer/` 링크를 읽으므로 본문·내부 링크에
  손해가 없다(측정: 4,042자 → 4,052자).
- **레일·마커 정렬은 계산으로 맞춘다**(2026-09-03 정정). 마커 중심을 레일 중심과 첫 줄 텍스트
  중심에 동시에 맞추려면 두 값이 고정이어야 해서 라벨에 `line-height`를 명시했다 — 기본
  line-height에 기대면 폰트가 바뀔 때 다시 어긋난다. 가로는 `마커 left = 레일 중심 - 지름/2`,
  세로는 `마커 top = (line-height - 지름) / 2`. 데스크톱·모바일 각각 4개 축을 브라우저에서
  실측해 오차 0px을 확인했다(수정 전엔 가로 1px·세로 3.25px 어긋나 있었다).
- **`.bottom-list` 클래스를 쓰지 말 것.** `main.js patchBriefingList()` 가 그 클래스를 찾아 **최근 10일치로 다시 그린다** — 아카이브가 그 클래스를 쓰면 81편이 10일로 잘린다. 아카이브는 `.arch-list`로 그 대상에서 벗어나 있다.
- day 딕셔너리의 브리핑 목록 키는 `briefings`다. **`items`로 되돌리지 말 것** — Jinja가 `dict.items` 메서드를 먼저 잡아 렌더가 `TypeError`로 깨진다(실제로 겪었다).
- 테스트: `scripts/test_briefings_archive.py`(7) — 월별 그룹·헤드라인 우선순위·미발행 제외·빈 아카이브·`items` 키 회귀 가드·리다이렉트 부재.

**sitemap 정리(같은 날):** `/` 는 `vercel.json`에서 `/stocks/`로 **301 리다이렉트**되므로 sitemap에서 뺐다 — 넣어두면 "리디렉션이 있는 페이지"로 색인에서 제외되고 신호만 흐려진다. 대신 손으로 만든 정적 페이지 `/about/`·`/legal/{disclaimer,privacy,terms}/` 4개를 명시적으로 넣었다(자동 수집 대상이 아니라 그동안 빠져 있었다).

### 5. 랜딩 페이지 CSS 변수 의존성

`landing.html`의 `:root`에 반드시 아래 매핑이 있어야 한다:

```css
:root {
  --gnb-height: var(--gnb-h, 52px);
}
```

이 변수가 없으면 `.stage-canvas` 높이가 0이 되어 랜딩 페이지 전체가 빈 화면이 된다.

### 6. 예측 섹션 — 항상 열린 상태 유지

`applyTimeCollapse()` 함수의 KST 9시 이후 자동 접힘 로직은 제거됨.
예측 섹션은 항상 열린 상태를 유지해야 한다. 다시 자동 접힘 로직을 추가하지 말 것.

### 7. AI 반도체 위젯 (칩보드)

`web/assets/main.js`의 `loadChipWidget()`이 `/chips/api/prices`를 fetch한다.
이 함수는 `window.addEventListener('load', ...)` 안에서 반드시 호출되어야 한다.

### 8. 텔레그램 발송 금지 조건

작업 완료 알림, 수동 테스트, 개발 중 임시 실행 시 텔레그램을 발송하지 않는다.
구독자 채널이므로 스케줄된 브리핑 외 ad-hoc 발송은 노이즈가 된다.

### 9. 예측 결과 위젯 — 대표/서브 타이틀 구조

`web/assets/main.js`의 장 마감 후 예측 결과 표시 규칙 (`isAfterMarket()` 블록):

- **대표 타이틀** (`lsb-head-em`): "오늘 장이 종료됐어요." 고정 문구 사용 금지.
- **서브 타이틀** (`lsb-sub`): `nn% 하락 마감이에요.` 형식.
- **hit.dn (하락 예측 적중)**: 아쉬움 표현 반드시 붙임. 예: "하락 예측이 맞았어요. 아쉬운 하루였어요."
- **hit.up (상승 예측 적중)**: "상승 예측이 맞았어요."로만.
- CLOSE_MSGS 구조: 각 케이스마다 `title` 배열과 `sub` 배열 분리 관리.

### 10. 브리핑 라이브 패널 — 구조와 운영 규칙

> **라이브 스코어보드는 2026-07-26에 코드째 제거됐다.** `initLiveScoreboard()`(413줄)와
> `sections/_live_scoreboard.html`이 있었지만, 그 섹션은 `scripts/config/*.json`의 섹션 목록에
> **한 번도 들어간 적이 없어**(`git log -S`로 확인) 발행 페이지에 `#live-scoreboard`가 생성되지
> 않았다. 즉 함수는 매 로드마다 조기 return만 하는 죽은 코드였고, 그 안에는 정의조차 없는
> `fetchNews()` 호출이 남아 있었다(되살렸다면 즉시 ReferenceError). 이 문서가 동작 명세를
> 상세히 적고 있어 살아 있는 기능처럼 보였던 것이 발견을 늦췄다 — **문서가 코드보다 오래
> 사는 상황을 경계할 것.** 복구가 필요하면 git 이력에서 꺼낸다.
>
> 현재 브리핑에서 실제로 동작하는 라이브 패널은 아래 셋이다.
> `initLiveMarketPanel()`(시장 지표), `initNowBand()`(지금 코스피 밴드).
> 코스피 브리핑 사이드바의 장중 '오늘의 특이 신호'(`initSidebarSignals()`·`sections/_signals_today.html`)는 2026-11-18 사용자 결정으로 화면·코드째 뺐다 — 장중에도 시장 지표 패널이 그대로 보인다. `/api/signals`는 종목 홈 특이 신호가 계속 쓰므로 남긴다. 이미 발행된 코스피 브리핑에 남은 위젯 자리는 `hidden`이라 더는 보이지 않는다.

#### 시장 지표 패널 (`initLiveMarketPanel()`)

| 영역                  | 데이터 소스 | 갱신 주기 |
| ------------------- | ----------- | ------- |
| 코스피 지수 · 등락률        | `/api/kospi-live` | 10초 |
| 코스피200 · 코스닥 · 원/달러 | `/api/market` | 60초 |
| 수급 (외국인·기관·개인)      | `/api/market` | 60초 |
| 장중 뉴스 이슈            | `/data/kospi-news-live.json` | 5분 |
| 스파크라인 그래프           | 인메모리 누적 + sessionStorage 복원 | 폴링 시 자동 |

**수급 표시 순서: 개인 → 기관 → 외국인 (변경 금지. 한국 투자자 관점 기준)**

#### 스파크라인 규칙

- 색상: 상승=빨강(`#E03131`), 하락=파랑(`#2775ED`) — 첫 값 대비 현재값으로 자동 결정
- 시작가 기준 점선을 그려 흐름 맥락 제공
- `sessionStorage('mkt-spark-v1')`에 저장 — 새로고침 후에도 즉시 복원
- 슬라이딩 윈도우 최대 30개 누적

#### 이슈 브리핑 수집 스케줄 (평일 기준, KST)

| 구간 | 주기 | 슬롯 |
| --- | --- | --- |
| 09:10 ~ 15:00 | 30분 | `MARKET` |
| 16:35 ~ 21:00 | 1시간 | `POST_MARKET` |
| 21:30 ~ 01:00 | 1시간 | `US_MARKET` |

총 22회/일. Vercel cron 사용 금지 (Hobby 플랜 cron 2개 제한).
트리거는 **cron-job.org → GitHub API dispatch**(`workflow_dispatch`). 2026-06-08에 GHA native schedule에서 전환됨([kospi-news-live.yml](../.github/workflows/kospi-news-live.yml) 헤더 주석이 정본).

#### 종목 뉴스(`fetch_stock_news.py`) 수집 스케줄 — 평일/주말 이원화

주도주 위젯 "관련 뉴스"(`web/data/stock-news.json`)는 **이슈 브리핑과 다른 스케줄**로 돈다. 평일은 이슈 브리핑 워크플로우에 얹혀 있고, 주말은 전용 워크플로우가 담당한다.

| 요일 | 구간 (KST) | 주기 | 담당 워크플로우 | 트리거 |
| --- | --- | --- | --- | --- |
| 평일 | 09:00 ~ 15:30 | 30분 | `kospi-news-live.yml` | cron-job.org |
| 평일 | 16:35 ~ 23:30 | 1시간 | `kospi-news-live.yml` | cron-job.org |
| **주말(토·일)** | **09:00 ~ 21:00** | **3시간** (09·12·15·18·21시, 5회/일) | **`stock-news-weekend.yml`** | **GHA native cron** |
| 주말 | 21:00 ~ 익일 09:00 | 수집 없음 | — | — |
| 공휴일(평일) | 종일 | 수집 없음 | — | — |

**주말 워크플로우가 `fetch_stock_news.py`만 실행하는 이유 (다른 스크립트를 추가하지 말 것):**

- `fetch_news_live.py` — `get_slot()`이 **시각만** 보고 요일을 안 본다. 토요일 12시에 `MARKET`을 반환해 **휴장일인데 "장중 이슈"를 발행**한다.
- `fetch_movers_why.py` — 요일 게이팅이 없어 주말에 movers 데이터를 덮어쓴다. 이 파일들의 소유자는 `kospi-news-live.yml`이다(§18 파일 소유권 충돌).

주말 워크플로우는 `git add web/data/stock-news.json` **한 파일만** 커밋한다. 넓은 경로를 통째로 add 하면 §18 사고가 재발한다.

**GHA cron 지연 발화 방어**: GHA native cron은 지연 발화가 잦아 평일 새벽으로 밀릴 수 있다. 워크플로우 첫 스텝에서 `TZ=Asia/Seoul date +%u`로 실제 실행 시점의 요일을 재확인하고, 주말이 아니면 이후 스텝을 전부 건너뛴다. **cron 표현식만 믿지 않는다.**

**화면 표기와 스케줄의 1:1 대응 (필수)**: `web/stocks/index.html`의 `setNight()`이 `#lw-upd`에 갱신 주기를 표기한다. 위 표가 정본이며, **스케줄을 바꾸면 이 표기도 같이 바꾼다.** 수집이 없는 구간(주말 심야·공휴일)에는 주기를 적지 않고 "최신순"만 표기한다 — 실제로 돌지 않는 주기를 광고하지 않는다(운영 규칙 0). 2026-07-18 실사고: 주말에 수집이 0건인데 "1시간 주기"가 그대로 떠 있었다.

**`get_slot()` 시간대 경계값:**
```
09:00~15:29 KST → MARKET
16:35~21:29 KST → POST_MARKET
21:30~01:00 KST → US_MARKET
```

#### 이슈 브리핑 섹션 — 브리핑 페이지에서는 제거됨 (수집은 계속한다)

> **브리핑 페이지의 이슈 브리핑 섹션은 2026-07-26에 코드째 제거됐다.** `initIssueBriefing()`(160줄)과
> `sections/_issue_briefing.html`이 있었지만, 마감 브리핑에서 include를 뺀 2026-07-10 이후
> **어느 템플릿에서도 include되지 않아** `#issue-briefing-wrap`이 생성되지 않았다(라이브 코스피
> 브리핑 HTML에서 0건 확인). 스코어보드와 같은 죽은 코드 상태였다.
>
> **⚠️ 수집 파이프라인(`fetch_news_live.py`, 하루 22회)은 계속 필요하다 — 끄지 말 것.**
> 산출물 `kospi-news-{date}.json`·`kospi-news-live.json`을 아래가 실제로 소비한다.
> - `main.js` `initNowBand()` — 브리핑 상단 "지금 코스피" 밴드의 장중 뉴스 이슈
> - `stocks-home.js` / `web/stocks/index.html` — 종목 홈 브리핑 스트립(§13 `issue` 슬롯)
>
> `fetch_news_live.py`는 `slot == "POST_MARKET"`이면 RSS 수집·Gemini 호출 없이 즉시 종료한다
> (2026-07-10, API 비용 차단). 같은 job의 `fetch_movers_why.py`(사이드바 "코스피 주도주" 위젯
> 데이터)는 계속 정상 실행 — 스케줄 자체(cron-job.org "장 후" 트리거)를 끄면 그 데이터도 같이
> 끊기므로 유지한다.

**수집 구조 — RSS 기반 2단계 파이프라인 (2026-06-16 적용):**

1단계: Google News RSS로 오늘 날짜 기사 실수집 (날짜·제목 실데이터).
2단계: Gemini(`google_search` 미사용)가 목록에서 선별 + 요약만 담당.

- 날짜 세탁 원천 차단: pub_date 는 RSS 가 보장 → Gemini 가 날짜를 만들 수 없음.
- 슬롯별 RSS 소스: `_GN_KR` (한국어 Google News RSS), `_GN_EN` (영어 Google News RSS).
- 오늘 날짜 기사가 2건 미만이면 발행 생략 (exit 0).

**이슈 중복 방지**: 오늘 기발행 타이틀 목록을 Gemini 프롬프트에 주입해 동일 주제를 피하도록 유도.

**[상시 룰] 새 이슈가 없으면 콘텐츠는 그대로, 최신 항목의 시각만 현재화한다 (2026-07-23 도입):**

기존엔 신규 기사가 없으면(①RSS 자체가 2건 미만 ②기존 발행분과 55% 이상 유사해 중복 제거 후 2건 미만 ③Gemini 4회 재시도까지 전부 중복) `sys.exit(0)`으로 조용히 발행을 생략했다. 이 자체는 §0(없는 이슈를 지어내지 않는다) 원칙상 맞는 동작이지만, 부작용으로 "오늘 장중 이슈" 목록이 마지막 발행 시각에 몇 시간씩 멈춰 있어 사용자에게는 파이프라인이 죽은 것처럼 보였다(2026-07-23 실사고 조사 — 12:30 이후 15:00까지 세 차례 정상 실행됐으나 전부 스킵, 국내 언론이 같은 "외국인 순매수·7000선 회복" 서사를 반복 재보도했을 뿐 실제 신규 소재가 없었음이 확인됨).

- 해결: `_bump_latest_time()` — 위 세 스킵 지점 모두에서 새 history 항목을 추가하지 않고, **`history[0]`(최신 항목)의 `time`과 최상위 `updated_at`만 현재 시각으로 덮어쓴다.** `market`/`stock`의 제목·본문 등 콘텐츠는 절대 건드리지 않는다 — "이 시각까지 확인했지만 여전히 같은 이슈가 최신"이라는 사실만 반영한다.
- `kospi-news-live.json`뿐 아니라 소비처(`initNowBand()`·종목 홈 브리핑 스트립)가 우선 읽는 날짜별 아카이브 `kospi-news-{date}.json`도 함께 갱신한다 — live만 갱신하면 화면엔 여전히 옛 시각으로 남는다.
- 오늘자 데이터 자체가 없으면(당일 첫 발행 전) 아무것도 하지 않는다 — 갱신할 대상이 없다.
- 워크플로우(`kospi-news-live.yml`)의 커밋 스텝은 이미 두 파일을 전부 `git add` 대상에 포함하고 `git diff --cached`가 비어있지 않으면 커밋하므로, 이 변경만으로 스킵 시에도 "시각 갱신" 커밋이 자동으로 만들어진다(워크플로우 수정 불필요).
- 테스트: `scripts/test_bump_latest_time.py` — 오늘자 없음(False)·오늘자 있음(시각만 갱신, 콘텐츠·seen_titles 불변, history 개수 불변)·아카이브 동시 갱신·날짜 다름(안 건드림)·history 없음(False) 5케이스.

**코스피 지수 레벨 자동 검증 (MARKET 슬롯)**: 기사 수집 후 yfinance `^KS11`으로 코스피 직전 종가를 조회해, 기사 제목에 언급된 지수 레벨이 실제 수준의 ±30% 이탈하면 재시도한다.
- 구현: `_get_kospi_ref()` + `_is_wrong_index_level()`.
- 패턴: `(\d{3,4})[선포]` (예: "2600선", "8700포인트") 추출 후 비교.

**잘못된 이슈 수동 삭제**: `kospi-news-{date}.json` 및 `kospi-news-live.json`의 `history` 배열에서 오래된 날짜·잘못된 수치를 담은 항목은 즉시 삭제 후 커밋한다.
- 삭제 기준: 날짜가 틀렸거나, 지수·가격이 당일 실제 수준과 현저히 다른 항목.
- `history` 항목 삭제 후 JSON 문법(trailing comma) 반드시 확인.

**데이터 아카이브 파이프라인:**
```
fetch_news_live.py → web/data/kospi-news-live.json (당일 갱신)
                   → web/data/kospi-news-{date}.json (날짜별 아카이브)

check_accuracy.py → data/briefings.json (actual_change_pct 기록)
                  → web/briefings/{date}/kospi/index.html (data-actual-pct 주입)
                  → web/data/market-{date}.json (코스피·코스닥·코스피200·수급)
```

### 11. 월가 코멘트 섹션 (`analyst_quotes`) — 운영 규칙

미국 시장 브리핑 전용 섹션. 발언이 없으면 섹션 전체 생략 (빈 상태 표시 금지).

- **발언 생성·추론 금지.** `fetch_analyst_quotes.py`가 google_search에서 실제로 찾은 발언만 표시한다.
- **URL hallucination 금지.** Gemini에게 URL을 직접 생성하도록 시키지 않는다. URL은 반드시 Gemini `grounding_metadata.grounding_chunks`에서 추출한다. 프롬프트에 URL 필드를 요청하면 존재하지 않는 URL이 생성된다.
- **grounding URL은 반드시 즉시 리졸브한다.** `grounding_chunks[].web.uri`는 `vertexaisearch.cloud.google.com/grounding-api-redirect/...` 형태의 **임시 리다이렉트 토큰**이라 시간이 지나면(정적 페이지를 나중에 열람할 때) 만료되어 존재하지 않는 페이지로 뜬다. `fetch_analyst_quotes.py`의 `_resolve_redirect()`가 수집 시점에 즉시 한 번 따라가 실제 최종 기사 URL(예: `yna.co.kr/view/...`)로 치환해 저장한다 — 링크가 영구적이고 브라우저에 목적지 도메인이 명확히 보인다. 리졸브 실패(타임아웃·차단 등) 시 해당 URL은 버리고(빈 문자열) 폴백으로 넘어간다 — 깨진 링크를 저장하지 않는다.
- **출처 링크 우선순위**: `url` 필드(리졸브된 원본 링크)가 있으면 그 링크, 없으면 `이름 + source + time_label` 구글 검색 폴백. `generate_html.py`의 `build_analyst_quotes()`가 처리.
- **수동 재수집**: `python3 scripts/fetch_analyst_quotes.py` 실행 후 `generate_html.py`로 재생성.
- **발언이 없는 날**: `data/analyst_quotes.json`이 `[]`이면 섹션이 자동으로 생략된다. 정상 동작.
- **감성 뱃지**: `bull`(강세) / `bear`(약세) / `neu`(중립) 세 가지만 허용. 다른 값은 스크립트가 자동으로 `neu`로 정규화한다.
- **섹션 순서**: 미국 브리핑 기준 reasons → 구분선 → `analyst_quotes` → `watchpoints` → `stock_picks`.

### 12. 커밋 단위

- 한 논리적 변경 = 한 커밋. 여러 파일을 고쳤더라도 같은 목적이면 하나로 묶는다.
- HTML 수동 패치(가격 보정, sparkline 추가 등)는 커밋 메시지에 종목명·수정 내용을 명시한다.
- 브리핑 자동 생성 커밋(`📊 코스피 브리핑: ...`)과 수동 수정 커밋은 구분한다.

### 13. 종목 시그널 첫 화면 — 시간대 카드 타임테이블 (2026-10-26 개편, §68)

`web/stocks/index.html` 맨 위 `#home-hero`(시간대 카드)를 `home-hero.js`의 `homeSlot()` 하나가 판정한다. 5분마다 다시 판정한다.
예전 브리핑 스트립(`#brief-strip`, 한 줄 링크)과 맨 위 제목 "어제랑 비교해서"는 이 카드로 바뀌었다.

| 시각 (KST) | 슬롯 | 첫 카드 |
| --- | --- | --- |
| 평일 07:30 ~ 09:00 | `morning` | 코스피 시초가 예측(방향·확률·신뢰도·view_title·dek·브리핑 버튼·시초가 적중 한 줄) |
| 09:00 ~ 15:30 | `intraday` | 어제랑 비교 곡선 — 기존 대결판(`#vs-root`, §49·§54) 그대로 |
| 15:31 ~ 미국 브리핑 발행 전 | `close` | 코스피 마감(market_title·reason_title·dek·📝 아침 예측 채점·마감 브리핑 버튼). 마감 브리핑이 ready 되기 전엔 기존 마감 곡선(§54)이 첫 카드 |
| 미국 브리핑 발행 후 ~ 다음 날 07:30 | `evening` | 미국 브리핑(큰 쪽 확률·view_title·dek·나스닥 체크 칩·버튼) |
| 주말 · 한국 휴장일 | `weekend` | 이번 주 정리 |

- **stale 날짜 폴백 금지.** 카드는 그 슬롯 날짜의 브리핑이 `briefings-list.json`에서 `state==='ready'`일 때만 그린다. 아니면 카드를 뺀다(§16).
- **휴일**: 한국 휴장일엔 코스피 카드(`morning`·`intraday`·`close`)를 빼고, 미국 브리핑이 그날 나오면 미국 카드를 그린다(미국장은 한국 공휴일에도 열린다 — 2026-07-17 제헌절). 월요일 07:30 전은 일요일 밤 미국 브리핑이 없어 `weekend`.
- 헤드라인·보조 문장은 그날 스냅샷(`/briefings/{date}/{type}/analysis_snapshot.json`) 그대로다. 새 문장을 만들지 않는다.
- 경계 테스트 `web/assets/home-hero.test.mjs`(07:29/07:30 · 08:59/09:00 · 15:30/15:31 · 미국 발행 전후 · 주말 · 공휴일).
- 개발용 `?slot=morning|intraday|close|evening|weekend&d=YYYY-MM-DD` — 표시만 바뀐다.

### 14. 코스피 마감 브리핑 — 증권가 시황 섹션

`close.html` 템플릿의 "오늘 증권가 시황"(`close_research.html`) 섹션.

- `research_reports.json` 기반. 발행 시점 필터·숫자 가드는 위 `fetch_research_reports.py` 규칙 참조. **해요체 고정**.
- `generate_html.py`에서 날짜 불일치 시(`date != target_date`) 표시하지 않는다 — 이전 실행의 잔존 파일이 다른 날짜 브리핑을 오염시키는 것을 방지.
- `kospi-close-briefing` job 순서: `fetch_closing_kospi.py` → `fetch_news.py` → `fetch_movers_why.py` → `fetch_research_reports.py` → `call_claude.py`. `fetch_research_reports.py`는 `continue-on-error: true` — 실패해도 마감 브리핑 발행 자체는 막지 않는다.

> "오늘의 화제 종목"(`close_movers.html`, `movers-why-{date}.json` 기반) 섹션은 2026-07-03 제거됨 — 모든 브리핑 사이드바의 "코스피 주도주" 위젯(main.js `loadLeadersWidget()`)이 같은 데이터로 실시간 곡선·뉴스 핀을 이미 보여주고 있어 본문 중복이었다. `fetch_movers_why.py`와 그 데이터 파일은 그대로 유지 — 사이드바 위젯이 계속 소비한다.

### 15. 배포 사고 대응 — Vercel 자동배포 조용한 취소 (2026-07-03)

**증상**: `git push`는 성공하고 `data/*.json`·커밋 내역도 정상인데, `doubleshot.space`에는 반영이 안 됨. `vercel ls`로 보면 최근 프로덕션 배포들이 빌드 없이(`Build [0ms]`) 곧바로 `Canceled` 상태로 끝나 있음 — 에러도 아니고 조용히 실패해서 알아차리기 어렵다.

**발견한 원인 한 가지**: `.github/workflows/deploy.yml`의 주석("`web/data/` 변경은 제외 — kospi-news-live.yml이 직접 배포")과 실제 `paths` 목록이 어긋나 있었다 — `web/data/**`가 여전히 트리거 경로에 남아 있어서, `kospi-news-live.yml`이 데이터 커밋을 푸시할 때마다 **같은 push에 대해 배포 이벤트가 중복 발생**했다. 이 커밋(2026-07-03)에서 `paths`에서 `web/data/**`를 제거해 주석과 일치시켰다. 다만 이게 Vercel 취소의 유일한 원인인지는 대시보드 접근 없이 100% 확정하지 못했다 — 재발 가능성 있음.

**재발 감지 — 자동화됨**: `kospi-news-live.yml`에 "🔍 프로덕션 배포 반영 확인" 스텝 추가. 푸시 후 30초 대기, `doubleshot.space/data/kospi-news-live.json`의 `updated_at`을 방금 커밋한 로컬 값과 대조. 불일치 시 `VERCEL_TOKEN` 시크릿이 있으면 `vercel deploy --prod`로 자동 복구 시도, 그리고 `TELEGRAM_ADMIN_CHAT_ID`로 관리자 알림 발송. `VERCEL_TOKEN`을 GitHub Secrets에 추가하면 자동 복구까지 되고, 없으면 알림만 온다(Vercel 계정 설정 → Tokens에서 발급).

**두 번째 근본 원인 확정 (2026-07-06)**: 위 자동 복구가 매번 실패해 텔레그램 알림이 계속 반복 발송되는 사고 발생. 원인은 **자동 복구가 엉뚱한 Vercel 프로젝트에 배포하고 있었기 때문**이다. 이 GitHub 저장소의 실제 이름은 `pulum0083/daily30`인데(로컬 디렉터리명 `double-shot`과 다름), `kospi-news-live.yml`의 복구 스텝은 매번 새 체크아웃에서 `VERCEL_ORG_ID`/`VERCEL_PROJECT_ID` 없이 `vercel deploy --prod`를 돌렸다. 프로젝트 링크가 없는 상태에서 Vercel CLI는 저장소/디렉터리 이름으로 프로젝트를 자동 매칭하는데, 이때 `daily30`이라는 이름의 (실제로는 `doubleshot.space`와 무관한) 별개 프로젝트로 연결돼버렸다. 즉 복구 배포가 `daily30-seven.vercel.app`에는 매번 성공하면서 정작 `doubleshot.space`(별도 프로젝트 `double-shot`, ID `prj_XRVsCkXlroRpbd9WVPgtH3OiE6Fo`, org `team_iPwo9taZIskxdoXOJu9assy2` 소속)는 전혀 갱신되지 않아, 미반영이 영구화되고 알림이 매 실행마다 반복됐다. 해결: 복구 스텝 env에 `VERCEL_ORG_ID`/`VERCEL_PROJECT_ID`를 `double-shot` 프로젝트로 명시 고정 + 복구 시도 후 재확인해서 실제 반영됐으면 알림을 생략하도록 수정. **Vercel 프로젝트/도메인 관련 자동화를 새로 추가할 때는 항상 프로젝트를 명시적으로 고정할 것 — 저장소 이름과 도메인이 연결된 프로젝트명이 다르면 CLI의 자동 매칭을 신뢰하지 말 것.**

**수동 복구 (알림 받았을 때)**:
```bash
vercel ls                 # 최근 배포가 Canceled인지 확인
vercel --prod --yes       # CLI로 강제 배포 — git 웹훅 우회, 즉시 반영됨
curl -s https://doubleshot.space/data/kospi-news-live.json | python3 -m json.tool  # 반영 확인
```

**점검 순서**: ① `git log origin/main` — 커밋이 실제로 푸시됐는지. ② `vercel ls` — 최근 배포 상태(Canceled/Ready/Error). ③ Canceled면 위 수동 복구. ④ 반복되면 `.github/workflows/*.yml`에서 같은 push 경로에 걸리는 다른 워크플로우가 늘었는지(중복 트리거) 확인.

**세 번째·최종 근본 원인 확정 (2026-07-07) — git-트리거 자동배포는 항상 BLOCKED된다**: "가끔 취소된다"가 아니라, **git 커밋으로 트리거되는 Vercel 자동배포는 예외 없이 매번 막힌다**는 사실을 Vercel API로 직접 확인했다(`vercel inspect <url> --json`의 `readyState`가 `BLOCKED`, GitHub 체크에는 "Vercel - No GitHub account was found matching the commit author email address"). 최근 배포 40개를 `GET /v6/deployments`로 조회한 결과 27개가 `BLOCKED`, 나머지 13개는 전부 사람이 CLI로 수동 `vercel --prod`를 돌린 것이었다 — 즉 지금까지 사이트가 갱신된 적은 전부 수동 복구 덕분이었고, 자동배포는 단 한 번도 성공한 적이 없었다.

원인: 이 저장소의 모든 자동 커밋이 봇 이메일(`dailyb-bot@users.noreply.github.com`)로 이뤄지는데, 이 이메일이 어떤 Vercel 계정과도 연결돼 있지 않다. Vercel은 git 커밋 작성자를 계정과 매칭하지 못하면 배포를 자동으로 `BLOCKED` 처리한다(빌드 성공 여부와 무관 — 애초에 빌드가 시작되지도 않는 경우가 대부분). 반면 `vercel deploy --token=...`(CLI/API 토큰 기반 배포)는 이 커밋-작성자 검증을 받지 않으므로 항상 정상 배포된다.

**조치 (2026-07-07)**:
- `.github/workflows/vercel-deploy.yml` 신설 — `main`에 대한 **모든 push**(경로 제한 없음, 어떤 워크플로우/수동 push든 상관없이)에서 무조건 `vercel deploy --prod --yes --token "$VERCEL_TOKEN"` 실행. `VERCEL_ORG_ID`/`VERCEL_PROJECT_ID`를 `double-shot` 프로젝트로 명시 고정(위 문단과 동일 이유). 실패 시에만 관리자 텔레그램 알림.
- `kospi-news-live.yml`의 자체 "확인 후 복구" 스텝은 제거 — 위 워크플로우가 모든 push를 공용으로 처리하므로 중복 배포를 막기 위함.
- `scripts/vercel-ignore-build.sh`를 항상 `exit 0`(배포 스킵)으로 변경 — git-트리거 배포는 이제 시도해봐야 항상 BLOCKED로 낭비될 뿐이라(무료 플랜 "일 100회 배포" 한도 소모), 아예 시도하지 않도록 껐다. 프로덕션 배포는 100% `vercel-deploy.yml`이 담당한다.
- **향후 이 저장소에 새 자동 커밋 워크플로우를 추가할 때, 별도로 Vercel 배포 스텝을 넣을 필요 없다** — `main` push만 되면 `vercel-deploy.yml`이 알아서 배포한다.

### 16. 텔레그램 "지난 예측" 배지 — 미채점 예측을 옛 결과로 대체하지 않는다 (2026-07-14 실사고)

**증상**: 2026-07-14 07:28 KST 코스피 예측 브리핑 텔레그램에 "지난 예측 ✓ 적중" 배지가 떴지만, 실제 어제(2026-07-13) 예측은 "상승 우위"(신뢰도 66%)였고 코스피는 "검은 월요일" **-8.95% 급락**(6806.93, 서킷브레이커 7회)으로 마감해 명백히 빗나갔다. 배지는 거짓이 아니라 **오래된(2026-07-10) 채점 결과를 조용히 대신 보여준 것**이었다.

**근본 원인**: `check_accuracy.py --backfill`은 매일 09:10 KST(화~토)에 실행되는데, 코스피 아침 브리핑·텔레그램 발송은 07:25~07:30 KST — **항상 그보다 먼저** 나간다. 즉 텔레그램이 만들어지는 시점엔 어제 예측이 구조적으로 항상 미채점(`is_correct: None`) 상태다. `scripts/call_claude.py`의 `_last_scored_result()`는 원래 "가장 최근 **채점된**" 항목을 찾도록 짜여 있어서, 어제 항목이 미채점이면 그보다 더 과거의 채점된 항목으로 조용히 건너뛰고, 그 결과를 날짜 구분 없이 그냥 "지난 예측"이라는 이름으로 표시했다.

**수정**: `_last_scored_result()`가 "가장 최근 **항목**"(채점 여부 무관)만 보도록 바꿨다. 그 항목이 아직 미채점이면 `None`을 반환하고, `save_telegram_message()`는 `None`일 때 배지 자체를 생략한다 — 옛 결과로 대체하지 않는다. 테스트: `scripts/test_last_scored_result.py`.

- **방지 룰**: "지난 예측" 류의 배지·요약 문구를 만들 때는 반드시 "그 라벨이 가리키는 대상이 실제로 최근 항목인지"를 확인하고, 최근 항목이 없거나 조건(채점 완료 등)을 못 채우면 **더 오래된 데이터로 대체 표시하지 말고 생략**한다. 스케줄 순서상 특정 데이터가 항상 늦게 채워지는 구조(이 경우 accuracy 체크가 항상 아침 브리핑보다 늦음)라면, 그 사실을 코드 주석에 명시하고 "아직 없음"과 "오래된 값으로 대체"를 절대 혼동하지 않는다.
- **재발 시 진단 순서**: ① 텔레그램에 나온 배지·수치가 정말 "가장 최근" 데이터를 가리키는지 `data/briefings.json`(또는 해당 데이터 소스)에서 날짜를 직접 대조. ② 가장 최근 항목이 미채점/미생성 상태인데 배지가 떴다면, 그 배지를 만드는 함수가 조건 미충족 시 조용히 더 과거 데이터로 폴백하는지 확인. ③ 폴백 로직이 있다면 제거하고 "생략"으로 바꾼다 — 완전성보다 정합성이 우선이다(운영 규칙 0).
- **범위**: 이미 발송된 2026-07-14 07:28 텔레그램 메시지 자체는 되돌릴 수 없다(텔레그램은 정해진 스케줄에만 발송 — ad-hoc 정정 메시지를 임의로 보내지 않는다). 다음 발송부터 정상화된다.
- **2026-10-25**: 코스피 텔레그램 새 형식(§62)에서 "지난 예측" 배지 자체를 뺐고 `_last_scored_result()`도 함께 지웠다. 배지를 되살릴 때는 위 방지 룰을 그대로 지킨다.

### 17. 코스피 마감 브리핑 발행 파이프라인 완전 정지 (2026-07-14 실사고, 수정 완료)

**증상**: 16:25 KST에 시작한 `kospi-close-briefing` 잡이 데이터 수집·분석·검증·HTML 생성까지 전부 정상 완료했는데도, "🔎 상세 페이지 라이브 확인" 스텝에서 20분 이상 멈춰 텔레그램·이메일이 발송되지 않았다. 이 스텝은 재시도 상한이 없어 방치하면 GitHub Actions 기본 잡 타임아웃(6시간)까지 계속 돌 수 있었다.

**근본 원인 두 가지가 겹침:**

1. **커밋 push 실패가 조용히 무시됨**: "💾 HTML & 데이터 커밋 → main 푸시" 스텝의 5회 재시도 루프(`for i in 1 2 3 4 5`)가 실패 후 `exit 1` 없이 끝나는 구조라, 5번 다 실패해도 스텝이 성공 처리됐다. 오늘 실제로 같은 워크플로우 실행 안에서 동시에 돌던 "코스피 장중 뉴스 갱신" 잡의 16:36 push와 경합해 5회 모두 실패했다. 결과: 마감 브리핑 커밋이 `origin/main`에 올라가지 못했다.
2. **존재하지 않는 SHA로 Vercel 배포 시도**: 다음 스텝이 `git rev-parse HEAD`(원격에 없는 로컬 전용 커밋)로 `vercel-deploy.yml`을 dispatch했고, 체크아웃이 `fatal: remote error: upload-pack: not our ref ...`로 실패했다 — `doubleshot.space`는 갱신되지 않음.
3. **GitHub Pages 자체가 이 저장소에서 비활성화 상태**(`gh api repos/pulum0083/daily30 -q .has_pages` → `false`)인데, `check_page_live.py`는 `pulum0083.github.io/daily30` URL이 "CDN 반영 지연"인 줄 알고 무제한(10초 간격) 재시도했다. `gh-pages` 브랜치(peaceiris 배포는 git push 성공 여부와 무관하게 직접 파일시스템에서 푸시됨)에는 오늘자 콘텐츠가 정상적으로 있었지만, Pages 사이트 자체가 꺼져 있어 그 URL은 영원히 404였다.

**복구**: `gh-pages` 브랜치에서 오늘자 `web/briefings/2026-07-14/close/`(index.html + analysis_snapshot.json)와 관련 데이터 파일을 로컬로 가져와 `main`에 커밋·푸시 → `vercel deploy --prod`로 수동 배포 → 텔레그램은 로컬 네트워크(사내 프록시)가 Telegram API TLS를 막고 있어 1회성 GitHub Actions 워크플로우로 발송(사용 후 삭제).

**수정** (재발 방지):
- `daily_report.yml`의 커밋-push 재시도 루프 5곳(코스피/미국/마감 브리핑, 정확도 백필, 장중 뉴스 갱신) 모두 5회 실패 시 `exit 1`로 명시적으로 중단하도록 수정 — 무음 실패로 다음 스텝(존재하지 않는 SHA로 배포 트리거)이 이어지는 것을 차단.
- `check_page_live.py`: 확인 대상을 죽은 GitHub Pages URL 대신 실제 서비스 URL(`doubleshot.space`)로 변경, 재시도 상한을 최대 10분(60회)으로 둠. 상한 초과 시 `exit 1`로 명시 실패(무음 스킵 아님).

- **방지 룰**: 커밋 push를 재시도 루프로 감쌀 때는 반드시 루프 종료 후 성공 여부를 확인하고 실패 시 잡을 중단한다(다음 스텝이 그 커밋의 SHA를 전제로 동작하는 한 특히). "무제한 재시도로 조기 포기를 막는다"는 설계(2026-07-06 사고 방지용)를 적용할 때는, 그 대상이 애초에 살아날 수 있는 것인지(예: Pages가 활성화돼 있는지) 먼저 확인 — 상한 없는 재시도는 "느린 성공"과 "영원한 실패"를 구분하지 못한다.
- **재발 시 진단 순서**: ① `gh run view <run-id>`로 어느 스텝에서 멈췄는지 확인. ② 그 스텝이 재시도 루프면 대상 URL/리소스가 원리적으로 존재하는지 직접 확인(`curl`, `gh api repos/.../has_pages` 등). ③ 커밋 push 스텝이 ✓(성공)인데 이후 스텝이 이상하면 `git log origin/main`으로 실제로 반영됐는지 직접 대조 — 스텝의 성공 표시를 신뢰하지 않는다.

### 18. 마감 브리핑 커밋이 movers-why 파일 경합으로 재차 발행 중단 (2026-07-15 실사고, 수정 완료)

**증상**: 16:25 KST `kospi-close-briefing` 잡이 데이터 수집·분석·검증·HTML 생성까지 전부 정상 완료했는데, "💾 HTML & 데이터 커밋 → main 푸시" 스텝이 5회 rebase 재시도 모두 동일하게 실패 → §17에서 추가한 `exit 1` 가드가 정상 작동해 잡이 깨끗하게 중단됐지만, 그 결과로 **그날 마감 브리핑(HTML·텔레그램·이메일)이 통째로 발행되지 못하고 유실**됐다(`doubleshot.space/briefings/2026-07-15/close/` → 404로 확인).

**근본 원인**: `kospi-close-briefing` 잡의 "🗞️ 코스피 주도주 뉴스 근거(종가 기준)" 스텝이 `fetch_movers_why.py`로 `web/data/movers-why-{date}.json`·`movers-why-live.json`을 직접 재생성하고, 이후 "💾 HTML & 데이터 커밋" 스텝이 `git add web/ data/`로 이 파일들을 같이 커밋했다. 그런데 같은 시각(16:35~) cron-job.org가 트리거하는 별도 워크플로우 [kospi-news-live.yml](../.github/workflows/kospi-news-live.yml)("이슈 브리핑 수집")도 **같은 파일들**을 독립적으로 `fetch_movers_why.py`로 재수집·커밋한다(POST_MARKET 슬롯, §10 참조). 두 워크플로우가 매번 같은 JSON 파일을 통째로 다른 값으로 재작성하므로 git이 자동 병합을 못 하고, rebase를 몇 번을 재시도해도 **매번 동일한 충돌**이 재현됐다(일시적 경합이 아니라 구조적으로 항상 재현되는 충돌).

`movers-why-*.json`은 `generate_html.py`·`call_claude.py` 어디서도 읽지 않는다 — 사이드바 "코스피 주도주" 위젯이 클라이언트에서 직접 fetch하는 독립 데이터이며, §10 기준 원 소유자는 `kospi-news-live.yml`이다. 즉 `kospi-close-briefing` 잡이 이 파일을 커밋할 이유가 애초에 없었다.

**1차 수정 시도(버그)**: `git add web/ data/ ':(exclude,glob)web/data/movers-why-*.json'`로 스테이징에서만 제외했더니, 워킹트리에는 여전히 unstaged 변경이 남아 `git rebase`가 겹치는 파일이 없어도 `cannot rebase: you have unstaged changes`로 즉시 거부됨 — 같은 스텝이 다른 원인으로 다시 5회 실패했다.

**최종 수정**: [daily_report.yml](../.github/workflows/daily_report.yml) `git add` 직전에 `git checkout -- web/data/movers-why-*.json 2>/dev/null || true`를 추가해 이 잡이 로컬에서 만든 movers-why 변경분을 커밋 전에 완전히 폐기 — 워킹트리를 깨끗한 상태로 만들어 rebase도 정상 동작하고 애초에 충돌 소지 자체가 사라진다. 재실행([run 29399172821](https://github.com/pulum0083/daily30/actions/runs/29399172821))으로 정상 발행 확인.

- **방지 룰**: 한 워크플로우가 `git add web/ data/`처럼 넓은 경로를 통째로 커밋할 때, 그 안에 **다른 워크플로우가 독립 스케줄로 소유·커밋하는 파일**이 섞여 있으면 안 된다. 잡 안에서 그 파일을 스크립트가 재생성했더라도(다른 목적의 부수 효과라도) 커밋 직전에 `git checkout --`으로 폐기해 워킹트리를 깨끗하게 유지할 것. **`git add`에서 pathspec으로 제외하는 것만으로는 부족하다** — `git rebase`는 대상 파일이 겹치지 않아도 unstaged 변경이 하나라도 있으면 무조건 거부한다.
- **재발 시 진단 순서**: ① 실패 로그에서 `CONFLICT`(내용 충돌)인지 `cannot rebase: you have unstaged changes`(워킹트리 오염)인지 구분 — 원인이 다르다. ② `CONFLICT`면 `git log origin/main`으로 같은 시각에 같은 파일을 커밋한 다른 워크플로우가 있는지 확인(`.github/workflows/*.yml`에서 같은 파일 경로를 `git add`하는 곳 grep). ③ 그 파일이 이 잡의 HTML/텔레그램 생성에 실제로 쓰이는지(`grep`으로 generate_html.py·call_claude.py 등에서 참조 여부) 확인 — 안 쓰이면 커밋 대상에서 완전히 빼는 게 정답, 쓰이면 소유권을 한쪽 워크플로우로 통합하는 게 정답.

### 19. 미국 브리핑 이슈 — 주요 기업 실적 발표를 핵심 촉매로 잡는다

미국 시장 브리핑의 오늘의 이슈(`issues`)는 지수·거시 지표(CPI 등) 개괄만 다루면 안 되고, **오늘/어제 발표된 주요 기업 실적(어닝)과 경영진 코멘트를 최우선 촉매로 포착**해야 한다. 어닝시즌에는 개별 기업 실적이 지수·섹터를 가장 크게 움직이는 요인이며, 한 기업의 실적·발언이 **다른 종목·섹터로 파급(read-through)**되는 경우가 특히 중요하다(예: 2026-07-14 IBM 실적 콜의 AI 인프라 언급이 메모리 기업 상승으로 이어짐).

- **검색 대상은 빅테크에 한정하지 않는다.** `fetch_news.py`의 `US_PROMPT`가 매그니피센트7·반도체·장비(ASML·LRCX·AMAT·KLAC 등)뿐 아니라 **금융주(모건스탠리·골드만삭스·JP모건·뱅크오브아메리카·블랙록·씨티 등 대형 은행·자산운용), 헬스케어·소비재 등 전 섹터 대형주의 실적·가이던스·컨퍼런스콜 발언**을 검색하도록 지시한다. 어닝시즌 초입엔 대형 은행 실적이 먼저 나오므로 금융주를 빠뜨리지 말 것.
- **프리마켓(개장 전) 반응을 1급 선행 신호로 잡는다.** 미국 브리핑은 21:15 KST(= 미국 프리마켓 한복판)에 나가므로, 개장 전에 실적을 낸 기업(ASML 등 유럽 상장사·대형 은행처럼 미국 개장 전 발표)의 실적으로 **프리마켓에서 이미 움직인 섹터**가 오늘 세션을 예고하는 핵심 촉매다(예: ASML 실적 서프라이즈 → 프리마켓 반도체 장비주 강세). "무슨 실적 → 프리마켓에서 어느 섹터가 왜 강세/약세" 형태로 검색·이슈화한다. 프리마켓 반응은 뉴스 요약에 실제로 등장한 것만 쓰고(운영 규칙 0), 개별 종목 % 수치는 이슈 카드 본문에 넣지 않는다(§ 이슈 카드 숫자 금지).
- **read-through를 인과로 정리한다.** "어느 기업의 무슨 실적/발언 → 어느 종목·섹터를 왜 움직였는지"를 한 문장 촉매(`catalysts`)로 담고, `call_claude.py`의 이슈 카드에서 `down`/`up` 양면으로 표현한다(자금 이동형은 둘 다, 한 방향이면 한쪽만).
- **이슈 선택 우선순위 1순위 = 주요 기업 실적·경영진 코멘트** (`call_claude.py` US 프롬프트). 실적 촉매가 뉴스 요약에 등장하면 매크로·수치 이슈보다 앞세운다.
- **생성·추론 금지(운영 규칙 0 유지).** 실적 수치·주가 반응은 뉴스 요약(`catalysts`·`headlines`·`key_indicators`)에 **실제로 검색된 것만** 쓴다. 검색되지 않은 실적을 지어내지 않으며, 실적이 없는 날은 억지로 실적 이슈를 만들지 않는다.
- 관련 구현: `scripts/fetch_news.py` `US_PROMPT`(검색·`catalysts` 규칙), `scripts/call_claude.py` 미국 브리핑 "이슈 선택 우선순위". 두 곳을 함께 유지·수정한다 — 검색 프롬프트만 고치고 분석 프롬프트를 안 고치면 실적을 수집해도 이슈로 안 올라온다(그 반대도 마찬가지).

### 20. 종목 상세 페이지 목표주가 — 하드코딩 mock 데이터가 3주 넘게 라이브 노출 (2026-07-19 실사고, 수정 완료)

**증상**: 사용자가 삼성전자 상세 페이지(`/stocks/005930/`)의 "증권사 목표주가" 표에서 대신증권 리포트가 "1일 전"으로 뜨는데 실제로는 훨씬 전에 나온 것 같다고 지적. 확인해보니 네이버 원문상 해당 리포트의 실제 발행일은 7/08이었고(당시 기준 11일 전), SK하이닉스·현대차 상세 페이지도 동일한 문제였다.

**근본 원인**: `scripts/generate_html.py`에 `BROKER_TARGETS`라는 정적 딕셔너리가 있었다(주석: "2026-06-25 기준 수집"). 증권사명·목표가·투자의견·"N일 전" 라벨까지 **코드에 리터럴로 박아둔 값**으로, 실제 수집 로직이 전혀 없었다. 그런데 `kospi-close-briefing` job이 **평일 16:25마다 `generate_html.py --stocks`로 상세 페이지 3종목을 계속 재생성**하면서도(§2 참조) 이 딕셔너리는 건드리지 않아, "1일 전"이라는 상대 시간 라벨이 실제로는 3주 넘게 고정된 채 매일 다시 구워져 나갔다. 실제 증권사명(KB증권·삼성증권 등)을 달고 나가는 숫자였고, 그중 일부는 최근 그 증권사가 낸 적도 없는 목표가였다 — 운영 규칙 0("화면에 표시되는 모든 수치는 실측이어야 한다") 정면 위반.

같은 종목의 허브 페이지(`web/stocks/index.html`의 `#why-moved` 위젯)는 처음부터 `fetch_stock_targets.py`가 네이버에서 실측 수집한 `web/data/stock-targets.json`을 쓰고 있어 문제가 없었다 — **같은 데이터를 표시하는 두 화면이 서로 다른 소스(하나는 실측, 하나는 mock)를 쓰고 있다는 걸 아무도 알아채지 못한 채 굳어 있었다.**

**수정**:
- `BROKER_TARGETS` 딕셔너리와 이를 가공하던 `_enrich_broker_targets()`를 완전히 제거.
- `_broker_targets_for_code(code, current_price)`를 신설해 이미 실측이 검증된 `web/data/stock-targets.json`을 읽도록 교체. 종목별 `reports`에서 min/avg/max·상승여력을 계산하고, 데이터가 없으면 섹션 자체를 생략한다(억지로 채우지 않음).
- `_rel_when(yymmdd)`: "N일/주/개월 전" 라벨을 **저장된 문자열이 아니라 페이지 생성 시점마다 새로 계산**해서 뒀다 — 매일 재생성되는 페이지이므로 이 방식이면 값이 자연히 갱신된다.
- `_opinion_ko(op)`: 네이버 리포트가 영·국문을 혼용하는 투자의견(`Buy`/`StrongBuy`/`매수`/`적극매수` 등)을 표시용 한국어로 통일 — 허브 위젯의 `opinionKo()`(JS)와 동일 규칙을 Python으로 맞췄다.
- **재발 방지 가드**: `_targets_data_is_stale()` — `stock-targets.json`의 `updated_at`이 5일(평일 하루 2회 갱신 기준, 3일 연휴+주말 버퍼)보다 오래됐거나 필드 자체가 없으면, 목표주가 섹션을 **표시하지 않고** GHA 로그에 경고를 남긴다. 이번 사고의 근본 원인(수집이 죽었는데도 화면엔 계속 "그럴듯한 값"이 남아 있어 아무도 눈치 못 챔)이 실측 소스로 바꾼 뒤에도 그대로 재발할 수 있다는 판단에서 추가함 — `fetch_stock_targets.py`가 향후 조용히 실패해도 "낡은 값이 계속 진짜처럼 보이는" 상태로 되돌아가지 않도록 막는다.

**즉시 반영**: 정규 스케줄(평일 16:25)을 기다리지 않고 `generate_html.py --stocks`를 수동 실행해 3종목만 반영·배포. 이때 나머지 42종목도 함께 재생성됐지만(전체 종목을 도는 커맨드라 회피 불가) 이번 수정과 무관하고 비거래일(일요일)에 만들어진 값이라 커밋하지 않고 되돌림 — 그 종목들은 다음 평일 정규 job이 정상적으로 반영한다.

- **방지 룰**: **정적 데이터(가격·리포트·날짜 등 "실측처럼 보이는" 값)를 코드에 리터럴로 넣지 않는다.** 프로토타입·임시 표시가 필요하면 반드시 (a) 파일명이나 변수명에 `MOCK`/`PLACEHOLDER`를 명시하고, (b) 생성 스크립트가 그 함수를 호출할 때마다 경고를 찍게 하거나, (c) 애초에 진짜 fetch 스크립트부터 먼저 만든다. "나중에 실데이터로 교체" 계획은 매일 자동 재생성되는 파이프라인 안에서는 특히 위험하다 — 재생성이 "성공"으로 보이기 때문에 아무도 돌아와서 안 고친다.
- **동일 데이터의 이중 소스 경계**: 같은 종목·같은 항목을 두 화면(허브 위젯 vs 상세 페이지처럼)에서 표시할 땐 반드시 같은 데이터 소스를 공유하게 만든다. 소스가 갈라져 있으면 한쪽만 고쳐지고 다른 쪽은 몇 주씩 방치돼도 겉보기엔 둘 다 "정상 작동 중"으로 보인다.
- **상대 시간 라벨("N일 전" 등)은 저장하지 말고 렌더 시점에 계산한다.** 저장된 라벨은 저장 시점에만 맞고, 그 이후엔 페이지가 재생성되든 안 되든 계속 그 시점 기준으로 남는다(§ 외국계 시각 `time_label` 사고와 동일 패턴 — 이번이 벌써 두 번째 재발).
- **실측 데이터 소스에도 신선도 가드를 둔다.** "이제 진짜 데이터를 쓴다"로 끝내지 말고, 그 데이터를 만드는 수집 잡이 죽었을 때 무슨 일이 벌어지는지까지 설계한다 — 조용히 낡은 값을 계속 보여주는 것과, 섹션을 생략하고 로그에 경고를 남기는 것 중 항상 후자를 택한다(운영 규칙 0).
- **재발 시 진단 순서**: ① 화면에 뜬 날짜·상대 라벨을 실제 소스(네이버 원문 등)와 직접 대조 — 표시된 "N일 전"을 신뢰하지 않는다. ② `grep`으로 해당 값이 코드에 리터럴로 박혀 있는지(`scripts/*.py`에서 종목명·가격이 하드코딩된 딕셔너리 형태로 있는지) 확인. ③ 같은 데이터가 다른 화면에도 표시된다면 그 화면의 소스와 대조해 두 소스가 갈라져 있는지 확인.

### 21. 마감 브리핑 텔레그램이 종목 서비스 재빌드에 막혀 지연 — 타임아웃 상한 부재 (2026-07-20 실사고, 수정 완료)

**증상**: 16:25 KST `kospi-close-briefing` 잡이 시작 후 15분 44초가 지나서야 텔레그램이 나갔다(사용자 체감 "13분째 미발행"). 멈춘 게(hang) 아니라 **느렸던** 것 — 잡은 스스로 완료됐다.

**근본 원인**: 마감 브리핑 HTML·텔레그램 메시지 자체는 `🖥️ 웹 페이지·텔레그램 메시지 생성` 스텝에서 **1초 만에 이미 생성 완료**됐는데, 그 뒤로 **종목 서비스(대시보드) 페이지 재빌드** 스텝 4개가 커밋·배포·텔레그램 **앞에** 놓여 있었다. 이들은 미국 GitHub 러너가 네이버/토스를 순차로 대량 호출해서 느리다 — 그날 목표주가 176초·종목 스냅샷 빌드 157초·국내 상세 재생성 237초·밸류에이션 168초로 **합계 ~12분**. 그래서 브리핑이 준비된 뒤에도 구독자 텔레그램이 약 10분 늦게 나갔다.

결정적으로 **워크플로우 전체에 `timeout-minutes`가 0건**이었다(grep 확인). 상한이 없으면 느린 네트워크 스텝이 방치돼도 기본 GHA 6시간 잡 타임아웃까지 버틴다 — 2026-07-10엔 실제로 마감잡이 85분까지 늘어졌다. 게다가 `📈 종목 스냅샷 빌드`만 유일하게 `continue-on-error`가 없어서, 이 스텝이 멈추면 뒤의 텔레그램이 **영영 안 나가는** 구조였다.

**설계 확인(중요)**: 텔레그램은 원래대로 웹 페이지 생성 → 커밋 → 배포 → `🔎 상세 페이지 라이브 확인`을 **전부 통과한 뒤 맨 마지막**에 나가야 한다("웹 페이지가 다 만들어진 후 텔레그램"). 이 순서는 유지한다 — 문제는 순서가 아니라 상한 없는 지연이었다. 텔레그램을 앞으로 당기는 식의 재배치는 하지 않는다.

**수정** ([daily_report.yml](../.github/workflows/daily_report.yml)):
- 3개 브리핑 잡(kospi/us/kospi-close)에 **job-level `timeout-minutes: 35`** 백스톱 — 상한 없는 스텝이 잡 전체를 6시간까지 끄는 것을 차단.
- 네트워크 무거운 5개 스텝(아침 목표주가 + 마감의 목표주가·스냅샷·국내상세·밸류에이션)에 **`timeout-minutes: 5`**.
- `📈 종목 스냅샷 빌드`에 **`continue-on-error: true` 추가**. 타임아웃·실패 시 스냅샷은 직전 값을 유지하고 마감 브리핑 발행은 계속된다. 이 스텝들은 전부 종목 서비스용이라, 그날 갱신을 건너뛰어도(구식이지만 실측) 다음 거래일에 정상화된다(운영 규칙 0 — 구식이지만 실측 > 발행 지연).

- **방지 룰**: 사용자에게 나가는 산출물(텔레그램·이메일)이 파이프라인 **마지막**에 있고 그 앞에 네트워크 수집 스텝들이 있다면, **그 수집 스텝마다 `timeout-minutes`를 반드시 건다.** "느린 성공"과 "영원한 지연"을 상한 없이 구분할 수 없다. 특히 산출물 발행에 필수가 아닌 부수 작업(종목 서비스 재빌드 등)은 `continue-on-error: true` + 짧은 `timeout-minutes`로 감싸, 실패해도 마케 산출물 발행은 절대 막지 않게 한다. 잡 전체에도 넉넉한 `timeout-minutes` 백스톱을 둔다(기본 6시간은 사실상 무한).
- **재발 시 진단 순서**: ① `gh api .../actions/jobs/<id> --jq '.steps[]|...'`로 **스텝별 소요시간**을 뽑아 진짜 병목을 특정한다(체감상 "멈춘" 스텝이 실제 원인이 아닐 수 있다 — 이번에도 밸류에이션인 줄 알았으나 실제론 상세 재생성이 최장). ② 병목 스텝이 산출물 발행에 필수인지 확인 — 아니면 `continue-on-error`+`timeout-minutes`로 감싼다. ③ `grep -c timeout-minutes`로 워크플로우에 상한이 하나라도 있는지 확인 — 0이면 그 자체가 사고 대기 상태다.

### 22. 코스피 예측 브리핑 "이렇게 보는 이유"에 stale·날조 US 서사 노출 (2026-07-22 실사고, 수정 완료)

**증상**: 07:26 KST 코스피 예측 브리핑 `key_drivers`(이렇게 보는 이유) 3줄이 전부 미국 야간장 서사인데 실측과 어긋났다. "SOX +5.21%"·"EWY +6.18%"는 **직전 세션(화 07-21)이 아니라 그 전 세션(월 07-20)의 값**이었고(실측 EWY는 +1.72%), "엔비디아 실적 발표 후 차익 실현"은 **7월 하순에 엔비디아 실적 자체가 없는 날조**(NVDA 실제 -0.48%)였다. 같은 밤 "SOX +5.21% 급등"과 "나스닥은 엔비디아 차익실현으로 하락"이 **내부 모순**이기도 했다. 국내 recap(삼성 +6.15%·하이닉스 +4.08% = 07-20→21 실측)은 정상 — **미국 서사만 오염**.

**근본 원인**: 발행 게이트 `validate_key_drivers()`는 항목 `codes`에 **한국 종목코드가 있을 때만** 실측 대조했다. US 항목은 `codes: []`라 안쪽 루프가 돌지 않고 **무조건 통과**했다. SOX·EWY를 실측 방향까지 잡던 `validate_prose_nonpick_stocks`는 구 `reasons` 필드만 스캔하는데 신규 `qa` 포맷은 `key_drivers`를 써서 그마저 안 걸렸다. 운영 규칙 0이 경고한 "산문 내 수치 구조적 미검증" 구멍이 신규 포맷의 US 지수·이벤트로 확대된 것.

**수정** ([validate_analysis.py](../scripts/validate_analysis.py)):
- `validate_key_drivers`가 `codes` 없이도 본문에서 US 티커(SOX·EWY·NVDA 등)를 추출해 실측 재조회(토스→yfinance) 후, 방향 모순 또는 정량 stale이면 항목 제거.
- `_us_figure_stale(text, real, tol=2.0)` 신설. `is_contradicted`(5%p·5배·부호반전)는 **인접 세션 stale**(EWY +6.18 vs 실측 +1.72, diff 4.46%p)을 못 잡는다 — SOX·EWY change_pct는 fetch_data와 게이트가 같은 일봉 소스라 같은 세션이면 소수점까지 일치하므로, 정밀 데이터 인용에 한해 타이트 임계치(2%p)를 별도 적용.
- 실측 실패 시 fail-open(정상 항목 오제거 방지). 테스트 5개(`test_validate_analysis.py`), 엔드투엔드로 EWY stale 항목 실제 제거 확인.

- **"엔비디아 실적 발표" 날조의 진짜 출처 규명·수정 완료 (같은 사고 후속 조사)**: 이 이벤트 서술은 Claude의 key_drivers 환각이 아니라 **Gemini 뉴스 요약(`fetch_news.py`)에서 왔다** — 당일 `news_summary_kospi.json`의 `catalysts`·`key_indicators`에 이미 "엔비디아 실적 발표 이후 차익 실현"이 들어 있었고 Claude는 충실히 전파했을 뿐이다(NVIDIA는 7월 하순 실적 없음). `fetch_news`엔 이미 어닝 캘린더 게이트(`_drop_stale_earnings` + yfinance `_days_since_last_earnings`)가 있었는데, catalyst의 `ticker` **필드**만 봐서 Gemini 문자열 catalyst(필드 없음)의 한글명 "엔비디아"를 NVDA로 못 풀어 검증을 건너뛰었다. 수정([fetch_news.py](../scripts/fetch_news.py)): `_NAME_TO_TICKER` + `_resolve_company_tickers`로 **텍스트의 미국 대형주 사명(한/영)을 티커로 resolve**하고, `_drop_stale_earnings`가 필드+텍스트 티커 모두로 어닝 캘린더 검증. catalysts뿐 아니라 **headlines·key_indicators에도 적용**(같은 날조가 다른 필드로 새어나가는 것 차단). 국내주는 `.KS` 어닝 조회가 불안정해 맵 미등록=fail-open. 테스트 4개(`test_earnings_gate.py`), 엔드투엔드로 실제 사고 데이터에서 날조 3건 제거 확인.
- **방지 룰(추가)**: 산문/뉴스에 사명이 **텍스트로만**(티커 필드 없이) 등장하는 이벤트 주장을 검증할 땐, 사명→티커 resolve를 반드시 거쳐야 한다. "ticker 필드가 있을 때만 검증"하는 게이트는 필드 없는 LLM 문자열 출력에 그대로 뚫린다. 또 한 소스(catalysts)만 거르면 같은 날조가 다른 필드(headlines·key_indicators)로 우회하므로, LLM이 소비하는 **모든 뉴스 필드**에 동일 게이트를 적용한다.
- **잔여 갭(남음)**: (a) 국내주 실적 날조는 yfinance `.KS` 어닝이 불안정해 아직 미검증(맵 미등록 fail-open). (b) key_indicators처럼 실측 매크로 + 날조 인과가 한 문장에 섞이면 항목을 통째로 드롭한다(실측 지수는 fetch_data가 별도 소스라 §0상 안전하나, 문장 단위 스크러빙은 아님). (c) 임박(예정) 실적 프리뷰는 과거 발표일 기준이라 오검출 여지 — 실제 사고 유형("발표 이후")과 구분 필요.
- **방지 룰**: 산문 검증기를 만들 때, 검증 대상 필드가 **포맷 버전에 따라 바뀌는지**(`reasons` vs `key_drivers`) 반드시 확인한다 — 새 포맷 필드가 옛 검증기를 우회한다. 그리고 "실제로 존재하는 옆 세션 값"(stale)은 hallucination용 느슨한 임계치를 통과하므로, 정밀 데이터 인용에는 타이트 임계치를 따로 둔다.
- **재발 시 진단 순서**: ① 의심 수치를 토스 API 일봉으로 세션별 대조 — "값 자체가 틀렸나" vs "옆 세션 값을 인용했나" 구분. ② `analysis_format`을 확인해 해당 산문 필드가 실제로 게이트를 타는지(`grep`으로 validate_* 함수가 그 필드명을 스캔하는지) 확인. ③ 이벤트 인과("~실적 발표", "~어닝")는 수치 게이트로 안 잡히니 뉴스 요약과 직접 대조.

### 23. 코스피 아침 브리핑이 '이미 발표된' 간밤 빅테크 실적을 '발표 예정'으로 오표기 (2026-07-23 실사고, 수정 완료)

> **[상시 원칙] 간밤 미국 빅테크 실적은 코스피 아침 브리핑에서 항상 최우선으로 다룬다.** 빅테크(구글·MS·아마존·메타·엔비디아 등)의 **AI 설비투자(capex) 성장률**이 메모리·HBM 수요의 선행지표이고, 그 수요가 코스피 대장주 삼성전자·SK하이닉스 주가와 직결되기 때문이다 — **빅테크 AI 투자 성장률이 오르면 메모리 수요 기대↑ → 대장주·코스피 상방, 성장률이 꺾이면 메모리 수요 둔화 우려 → 대장주·코스피 하방.** 그래서 빅테크 실적일엔 실적·클라우드 성장률·**capex 규모와 증감 방향**을 핵심 촉매로 최우선 수집·서술하고 삼성전자·SK하이닉스 read-through를 반드시 함께 담는다. (2026-09-06 — 이 룰의 무대였던 `us_issues` 섹션이 §45 채점 섹션으로 대체되면서, 프롬프트 지시는 `key_drivers[0]`·`todays_view`를 가리키도록 옮겨졌다. 룰 자체는 그대로다.) (사용자 지시 2026-07-23. 구현: `fetch_news.py` KOSPI_PROMPT 최우선 룰, `call_claude.py` us_issues 최우선 지시. 실측·검색된 실적만 사용 — 운영 규칙 0.)

**증상**: 2026-07-23 07:30 KST 코스피 예측 브리핑이 구글(알파벳) 2분기 실적을 **"오늘 밤 발표 예정"·"실적 대기, 관망 우위"**로 전면 서술했다. 그러나 구글은 **직전날(7/22) 미 증시 마감 후 ET**에 이미 실적을 발표한 상태였고(= KST 7/23 새벽, 브리핑 생성 ~2시간 전), 결과는 클라우드 매출 **+82%(248억 달러)**·총매출 +24%·분기 capex 449억 달러·연 1,900억 달러 투자 계획으로 **AI 인프라 투자 성장을 재확인한 강한 호실적**이었다. 브리핑 전체(reason_title·todays_view·key_drivers·us_issues·num_cards·watch_items)가 미래형 프레이밍으로 채워져 HBM 대장주(삼성전자·SK하이닉스) read-through라는 핵심 촉매를 결과로 담지 못했다.

**근본 원인**: 미국 대형주 실적은 미 증시 마감 후(코스피 아침 브리핑 직전 KST 새벽)에 나오므로, 07:25 뉴스 수집 시점엔 **이미 결과가 공개돼 있는 게 정상**이다. 그런데 (1) `fetch_news.py`의 구글 실적 검색 힌트(commit 7c174f75)가 "실적 발표"만 지시하고 "발표 예정 프리뷰 기사에 속지 말고 결과를 담으라"는 구분을 넣지 않았고, (2) Gemini `google_search`가 결과 기사(발표 ~2시간 후라 아직 덜 확산)보다 **프리뷰("~발표 예정")·어닝 콜 일정("call tomorrow") 기사**를 더 많이 물어와, (3) `call_claude.py` us_issues 지시도 "결과 vs 예정" 구분이 없어 Gemini가 준 미래형 프레이밍을 그대로 전파했다. 어닝 게이트(§22)는 stale/날조를 막을 뿐, "실제로 발표됐는데 예정으로 잘못 쓴 것"은 검출 대상이 아니다.

**수정**:
- [fetch_news.py](../scripts/fetch_news.py) `KOSPI_PROMPT`: 간밤 빅테크 실적을 **상시 룰**로 승격 — "이미 발표됐으면 '예정'이 아니라 '결과'를 담는다. 프리뷰 프레이밍 기사에 속지 말고 실제 결과 기사를 찾아 매출 증감률·클라우드 성장률·capex 규모·발표 후 주가 반응까지 수치로 담고 HBM read-through를 정리한다. 진짜 발표 전이면 그때만 '예정' 표기하고 결과를 지어내지 않는다(운영 규칙 0)."
- [call_claude.py](../scripts/call_claude.py) `us_issues` 지시: "이미 발표된 실적이면 결과로 쓴다 — reason_title·todays_view·key_drivers 모두 결과 기준 서술" 문장 추가.

- **방지 룰**: 미국 실적은 통상 **코스피 아침 브리핑 직전(KST 새벽)에 발표**된다 — 즉 아침 브리핑 시점엔 "예정"이 아니라 "결과"가 정상이다. 빅테크 실적일에 브리핑이 "오늘 밤 발표 예정"으로 나오면 **프리뷰 기사에 속은 것**을 의심할 것. 뉴스 요약에 결과 수치(매출·클라우드·capex·주가 반응)가 있으면 반드시 결과로 서술하고, 특히 **클라우드/AI capex 성장률**을 HBM(삼성전자·SK하이닉스) 수요 read-through의 1급 촉매로 최우선 노출한다.
- **재발 시 진단 순서**: ① 실적일 브리핑이 "발표 예정"으로 나왔으면 그 종목의 실제 발표 시각(미 증시 마감 후 ET = KST 새벽)을 확인 — 브리핑 생성 시점보다 앞서면 이미 결과가 나온 것. ② 당일 `news_summary_kospi.json`의 catalysts·key_indicators에 프리뷰 기사만 담겼는지(결과 수치 누락) 확인. ③ 결과가 늦게 확산돼 수집 시점에 프리뷰만 잡혔다면, 프롬프트 지시로 결과 기사를 우선 검색하도록 강화됐는지 확인(이 수정으로 반영). ④ 수동 정정 시엔 스냅샷(source of truth)과 렌더된 index.html을 함께 고치되, 로컬 market_data가 stale이면 `generate_html` 재생성 대신 두 파일의 실적 서사만 surgical 편집한다(측정 데이터 오염 방지).

### 24. 월요일 브리핑의 '간밤' 오표기 + S&P500 부호 반전 + 전일 종가 기준가 오류 (2026-07-27 실사고, 수정 완료)

**증상**: 2026-07-27(월) 07:29 KST 코스피 예측 브리핑에서 세 가지가 동시에 나왔다.
① 지난 금요일(7/24) 미국장을 **"간밤"**으로 서술 — 월요일이라 간밤 미국장은 존재하지 않는다.
② **S&P500 "-0.05%로 조정 마감"·"나스닥·S&P500 나란히 하락"** — 실제로는 **+0.05%**(7408.30→7411.98) 강보합.
③ **EWY -5.78%·DRAM ETF -8.62%** — 실측은 **-6.27%·-8.75%**.

**근본 원인 (셋이 서로 다름)**:

1. **'간밤'**: 코드·프롬프트·템플릿(`_us_issues.html` 섹션 제목 "간밤 미국 시장 이슈")에 이 단어가 **상수로 박혀** 있었다. 코스피 아침 브리핑은 "어제 미국장 = 간밤"을 암묵 전제로 설계됐는데, **월요일과 휴일 다음날에는 그 전제가 깨진다**(직전 미국장이 금요일 이전).
2. **S&P500 부호 반전**: 수집 데이터는 정상이었다(`fast_info` +0.05%). LLM이 서술하며 부호를 뒤집었고, 게이트가 못 잡았다 — `validate_key_drivers`의 US 실측 대조는 `_US_TICKER_RE`(`[A-Z]{2,5}`)로 **ASCII 티커만** 추출해서 "나스닥"·"S&P500" 같은 **한글·기호 지수명은 아예 검증 대상에 오르지 못했다**(§22에서 남겨둔 잔여 갭이 지수명으로 재현).
3. **EWY·DRAM 기준가**: `fetch_data._get_realtime_price()`가 yfinance `fast_info.previous_close`를 전일 종가로 신뢰하는데, **이 값이 직전 세션이 아닌 더 과거 세션의 종가를 반환한다**(사고 당시 EWY `previous_close`=172.964 = 7/21 종가, 실제 직전 종가는 173.86 = 7/23). `last_price`는 정확했으므로 **분자는 맞고 분모만 틀린** 형태라 값이 그럴듯해 보였고, 오차가 0.5%p 수준이라 기존 정량 게이트(±2%p)도 통과했다.

**추가로 드러난 서사 오류(이중 계상)**: EWY -6.27%는 같은 날 **코스피 -5.72% 급락을 반영한 수치**인데 "오늘 새로 들어온 악재"로 서술됐다. 정작 코스피 마감 이후 움직여 실제로 신규 정보인 SOX -4.25%·DRAM ETF -8.75%는 뒤에 밀렸고, 금요일 대장주 급락(삼성전자 -7.59%·SK하이닉스 -8.34%)은 recap에서 누락됐다.

**수정**:
- [session_label.py](../scripts/session_label.py) 신설 — `us_session_label(date)`가 `holiday_check`로 직전 미국장을 실제 계산해 "간밤"/"지난 금요일"/"직전 미국장(7/17)"을 돌려준다. `fix_overnight_wording()`은 본문의 간밤·어젯밤·지난밤·밤사이를 그 라벨로 치환.
- [validate_analysis.py](../scripts/validate_analysis.py) `fix_overnight_labels()` — 발행 직전 analysis JSON 전체 문자열을 재귀 순회해 결정론적으로 치환. **프롬프트 지시만으로는 새기 때문에 게이트가 최종 방어선이다**(§22 교훈).
- [call_claude.py](../scripts/call_claude.py) `_session_label_directive()` — 간밤이 아닌 날에만 프롬프트에 "직전 미국장은 X (지난 금요일)이다, '간밤'이라 쓰지 말 것" 지시를 주입(1차 방어).
- [generate_html.py](../scripts/generate_html.py) `_us_issues_label()` + `_us_issues.html` — 섹션 제목을 `{{ us_issues_label }} 미국 시장 이슈`로 동적화.
- [validate_analysis.py](../scripts/validate_analysis.py) `_index_figures()`/`_index_figure_wrong()` — 한글·기호 지수명(나스닥·S&P500·다우·필라델피아 반도체)을 심볼로 resolve해 실측 대조. **지수명 바로 뒤 12자 이내의 등락률만** 그 지수의 주장으로 본다 — 문자열 전체를 훑으면 "나스닥 -0.64%, S&P500 +0.05%"처럼 여러 지수가 한 문장에 있을 때 서로의 수치와 교차 비교돼 정상 항목을 오제거한다. **부호 반전 또는 2%p 초과**면 해당 key_drivers 항목 제거. "나스닥100 선물"은 일봉 실측과 기준이 달라 마스킹해 제외.
- [fetch_data.py](../scripts/fetch_data.py) `_prev_close_from_daily()` — `fast_info.previous_close`를 일봉으로 교차 검증해 교정. 장 마감 상태(현재가 == 마지막 일봉 종가)면 그 직전 종가, 세션 진행 중이면 거래소 현지 날짜로 마지막 바가 오늘 바인지 판별. 교정 시 stderr에 로그. `get_ticker_full`·`build_sidebar_market_data` 두 호출부 모두 적용.
- 테스트: `test_prev_close_from_daily.py`(5), `test_index_figures.py`(7). 사고 당시 데이터로 리플레이해 두 게이트가 실제로 발화하고 정정본은 통과하는 것까지 확인.

- **방지 룰(시각 표현)**: **'간밤'·'전일'처럼 시점을 가리키는 상대 표현을 코드·프롬프트·템플릿에 상수로 박지 않는다.** 반드시 직전 거래일을 실제 계산해서 라벨을 만든다. 월요일과 휴일 다음날은 이 전제가 항상 깨지는데, 주 5회 중 4회는 맞아떨어져서 오류가 눈에 안 띈다. (§20의 "상대 시간 라벨은 렌더 시점에 계산한다"와 같은 계열 — 이번이 세 번째 재발이다.)
- **방지 룰(지수명 검증)**: 산문 실측 대조 게이트를 만들 때 **ASCII 티커 정규식만으로는 부족하다** — 한국어 브리핑은 지수를 "나스닥"·"S&P500"·"코스피"처럼 쓴다. 사명→티커 resolve가 필요했던 §22와 동일한 구조의 갭이므로, 새 게이트를 추가할 땐 항상 "이 대상이 본문에 한글로 등장하면 어떻게 되나"를 먼저 확인한다.
- **방지 룰(기준가)**: **등락률은 분자(현재가)뿐 아니라 분모(전일 종가)도 실측 검증한다.** 벤더가 주는 `previous_close`류 편의 필드를 그대로 믿지 않는다 — 분모만 틀리면 값이 그럴듯한 범위로 나와 정량 게이트를 통과한다. 일봉 시계열이 있으면 그쪽이 정본이다.
- **방지 룰(이중 계상)**: 한국 마감 **이후** 움직인 지표(SOX·나스닥·DRAM ETF 등)만 오늘의 신규 변수다. **EWY처럼 한국 시장을 추종하는 상품의 등락률은 같은 날 코스피 등락을 그대로 반영한 값**이라, 이를 "간밤 새로 들어온 악재"로 쓰면 이미 실현된 하락을 두 번 세는 것이다. EWY를 근거로 쓸 땐 당일 코스피 등락률과 함께 제시해 중복분을 드러낸다.
- **재발 시 진단 순서**: ① 브리핑에 '간밤'이 있으면 그날 요일과 `prev_us_session()`을 먼저 대조. ② 지수 등락률은 **부호까지** yfinance 일봉으로 직접 확인 — 절댓값이 맞아도 부호가 뒤집혀 있을 수 있다. ③ 값이 실측과 0.1~1%p 어긋나면 분자가 아니라 **분모(전일 종가)를 의심**하고 `fast_info.previous_close`와 일봉 `closes.iloc[-2]`를 비교한다.

### 25. 미국 브리핑 이슈 3건이 익명 플레이스홀더("B사"·"C은행")로 날조 (2026-07-27 실사고, 수정 완료)

**증상**: 2026-07-27 21:17 KST 미국 브리핑의 "오늘 점검할 이슈" 5건 중 3건이 **실존하지 않는 익명 기업**을 주어로 삼았다. "**B사** 서비스 출시 지연 발표 → 시간 외 급락", "**C은행** 대손충당금 서프라이즈 → 금융 섹터 심리 위축", "**D사** AI 파트너십 발표". 종목 픽 시나리오 2건(GS·JPM)까지 "C은행발 금융 섹터 경계감"으로 오염됐다. 사용자에게는 실제 기업을 익명 처리한 것처럼 보이지만, 그런 사건 자체가 없었다.

**근본 원인**: Claude 환각이 아니라 **Gemini 뉴스 수집 단계의 날조**다 — 당일 `data/news_summary_us.json`에 이미 `A사`·`B사`·`C은행`·`D사`가 들어 있었고 `call_claude.py`는 충실히 전파했다. `US_PROMPT`의 catalysts 예시가 `"[기업]의 [제품·전략 발표] → …"` 형태의 **대괄호 슬롯**인데, google_search로 실제 소재를 찾지 못하자 Gemini가 그 슬롯 구조만 남기고 주어를 알파벳 익명으로 채워 형식상 그럴듯한 답을 만들어냈다. 스키마 위반도 동반됐다 — catalysts는 `{date, text, ticker}` 객체여야 하는데 **순수 문자열 배열**로 돌아왔다(수집이 정상 경로를 타지 않았다는 신호).

**기존 게이트 3개가 전부 통과시킨 이유** (구조가 서로 다른 갭이다):
- `_drop_search_failure_notes`(§같은 날 오전 추가) — "확인되지 않았습니다" 류 **자백형** 실패만 잡는다. 이번은 자백 없이 그럴듯하게 지어낸 형태라 무관.
- `_drop_stale_earnings`(§22) — 사명→티커 resolve 기반인데 "B사"는 어떤 티커로도 풀리지 않아 **fail-open**으로 통과.
- `validate_analysis`(§0·§22·§24) — 수치 게이트다. 실제로 종목 픽 4건(AAPL·GS·JPM·NVDA)의 가격·등락률·MA 이격은 전부 실측과 일치했다. **구멍은 "숫자"가 아니라 "사건의 주어"였다** — 주어가 가짜인 것은 어떤 수치 게이트로도 검출되지 않는다.

**수정**:
- [fetch_news.py](../scripts/fetch_news.py) `_drop_placeholder_entities()` 신설 — 익명 플레이스홀더 주어(`A사`·`C은행`·`D증권`·`[기업]` 대괄호 슬롯·`○○사`·`모 기업`·`익명의`)를 담은 항목을 `catalysts`·`headlines`·`key_indicators` 전 필드에서 제거. 실명 없는 사건은 검증 자체가 불가능하므로 항목째 버린다.
- `US_PROMPT`에 "모든 항목의 주어는 실제 실명이어야 하고, 특정 못 하면 익명화하지 말고 항목을 통째로 버린다. 남는 게 없으면 빈 배열" 명시(1차 방어). **프롬프트만으로는 새기 때문에 게이트가 최종 방어선**(§22·§24와 동일 교훈).
- 테스트 `scripts/test_placeholder_entities.py`(7케이스) — 실사고 원본 데이터 리플레이 포함. 실명 항목(마이크론·애플·JP모건·SK하이닉스·S&P500)이 오제거되지 않는 것까지 검증.
- 오늘자 페이지 정정: 로컬 `latest_us.json`이 7/17자 stale이라 `generate_html` 재생성은 사이드바를 오염시킨다(§23 선례) → `analysis_snapshot.json` + `index.html`을 **surgical 편집**. 날조 이슈 2건 삭제, "D사" 이슈는 검증된 애플·엔비디아 부분만 남김, 픽 시나리오 2건 탈오염. 사이드바·픽 수치는 실측이라 건드리지 않음.

- **방지 룰(익명 주어)**: **실명이 없는 사건 서술은 검증이 불가능하므로 발행하지 않는다.** LLM이 소재를 못 찾았을 때의 실패 모드는 두 가지다 — ① 자백("확인되지 않았습니다") ② **익명화한 그럴듯한 날조("B사가…")**. ②가 훨씬 위험하다. 자백은 눈에 띄지만 날조는 형식이 완전해서 그대로 발행된다. 수집 결과에 실명이 없으면 빈 배열로 두는 게 정답이다(운영 규칙 0).
- **방지 룰(프롬프트 예시)**: 프롬프트에 `[기업]`·`○○사` 같은 **슬롯형 예시**를 넣으면 LLM은 소재를 못 찾았을 때 그 슬롯을 익명 주어로 메워 반환한다. 슬롯 예시를 쓸 거면 반드시 "슬롯을 그대로 남기거나 익명으로 채우지 말고 항목을 버려라"를 **같은 자리에** 붙이고, 그 지시가 지켜졌는지 결정론 게이트로 다시 확인한다.
- **방지 룰(게이트 범위)**: 검증 게이트를 "수치가 맞는가"로만 설계하면 **주어·사건이 통째로 가짜인 경우를 놓친다.** 새 게이트를 추가할 때는 "이 항목의 수치가 전부 맞더라도 사건 자체가 없었다면 무엇이 잡아내는가"를 함께 답할 것. 스키마 위반(객체여야 할 catalysts가 문자열로 옴)은 수집이 정상 경로를 안 탔다는 **선행 신호**이므로 함께 감시한다.
- **재발 시 진단 순서**: ① 브리핑 본문에서 `[A-Z]사`·`[A-Z]은행` 정규식을 먼저 grep — 걸리면 즉시 날조 확정. ② 원천 `data/news_summary_{type}.json`을 열어 날조가 수집 단계인지 분석 단계인지 구분(수집 단계면 `fetch_news`, 분석 단계면 `call_claude`가 범인). ③ catalysts가 객체가 아니라 문자열 배열로 와 있으면 google_search 그라운딩 실패를 의심. ④ 정정은 `generate_html` 재생성 전에 로컬 `latest_{type}.json`의 날짜를 먼저 확인 — stale이면 재생성하지 말고 스냅샷·HTML을 surgical 편집한다(§23).

### 26. 미국 브리핑이 프리마켓에 발행되면서 직전 정규장 종가를 실었다 (2026-07-27 실사고, 수정 완료)

**증상**: 2026-07-27 미국 브리핑의 1번 이슈가 "메모리·반도체 장비주가 **프리마켓에서 크게 밀렸어요**"였고 MU·AMAT·KLAC·LRCX 급락을 근거로 들었다. 그러나 그 수치(-6.99·-4.72·-3.75·-4.56%)는 **금요일(7/24) 정규장** 등락이었고, 정작 그 시각 실제 프리마켓은 **반등 중**이었다(MU +1.9%, AMAT +2.9%, KLAC +2.4%, LRCX +2.2%). 브리핑의 핵심 서사가 현실과 **정반대**였다. 종목 픽 가격·등락률도 전부 금요일 종가 기준이었다.

**근본 원인**: `fetch_data._get_realtime_price()`가 1순위로 쓰는 **yfinance `fast_info.last_price`가 연장시간대(프리·애프터) 체결을 반영하지 않는다.** 프리마켓 한복판에도 직전 정규장 종가를 그대로 준다(실측: 프리마켓에서 MU가 938에 거래되는데 fast_info는 920.95 반환). 이게 1순위라 **항상 성공**하므로, `prepost=True`를 쓰도록 제대로 짜여 있던 2순위 폴백은 **한 번도 실행된 적 없는 죽은 코드**였다. 미국 브리핑은 21:15 KST = 프리마켓 한복판에 나가므로, 이 서비스는 **출시 이래 단 한 번도 프리마켓 데이터로 미국 브리핑을 만든 적이 없다.**

**왜 오래 안 들켰나 — 룰 문서가 위반을 제도화하고 있었다**: §0 헤드라인은 "생성 시점에 실제로 수집한 데이터만 사용한다"인데, 같은 §0 안의 픽 주입 항목에 **"기준: 직전 완료 세션 종가 대비 등락률, 실시간 장중가 아님"**이 무조건 규칙으로 적혀 있었다. 코스피 아침(07:25, 양 시장 휴장)에는 맞는 말이지만 미국 브리핑엔 틀린 말이고, 이 한 줄이 §0 원칙을 정면으로 부정해 코드의 구조적 위반을 "명세대로 동작 중"으로 보이게 만들었다. **문서의 하위 조항이 최상위 원칙을 무력화한 사례** — 룰을 추가할 때 상위 원칙과 충돌하는지 반드시 확인할 것.

**수정**:
- `fetch_data._extended_hours_price()` 신설 — `prepost=True` intraday의 마지막 바가 신선하면(기본 12시간 이내) 그 값을 현재가로 채택. **판정은 값이 아니라 타임스탬프로** 한다(fast_info 값을 5분봉에서 되찾는 값 매칭 방식은 공식 종가와 봉 종가가 미세하게 달라 실측 10종목 중 4종목에서 빗나갔다). 주말·휴장으로 마지막 체결이 오래됐으면 fast_info 유지(fail-open).
- `validate_analysis._closes_to_realdata(live_price=)` — 현재가 = 발행 시점 실체결가, **기준가 = 직전 정규장 종가**. 스파크라인 마지막 점도 실체결가로 교체. MA 이격도 그 가격 기준 재계산.
- `_fetch_pick_realdata(ticker, is_us)` — **미국 픽만 `live=True`**. 코스피 아침은 07:25에 양 시장이 닫혀 있어 직전 완료 세션이 곧 최신 실측이므로 기존 동작 유지.
- **롤오버 가드 범위 버그 동시 발견·수정**: `get_ticker_full`의 선물 롤오버 가드(1시간봉과 3% 이상 벌어지면 되돌림)에 **티커 제한이 없었다.** 1시간봉은 prepost를 포함하지 않아, 프리마켓에서 3% 이상 움직인 **개별주**를 "롤오버 갭"으로 오인해 정규장 종가로 되돌린다(XOM 프리마켓 -3.19% → +4.15%로 **부호까지 반전**). `_is_futures_like()`로 선물·지수·환율(`=F`·`^`·`=X`)에만 적용하도록 제한. 이 버그는 원래도 있었지만 `price`가 항상 정규장 종가라 gap이 0이어서 잠복해 있었다 — **한 곳을 실측화하면 그 값을 전제로 짜인 다른 가드가 오작동할 수 있다.**
- 테스트: `test_extended_hours_price.py`(8), `test_live_pick_realdata.py`(6).

- **방지 룰(발행 시각 = 데이터 기준)**: **브리핑이 나가는 시각의 시장 상태가 곧 "지금"이다.** 브리핑 타입마다 발행 시각의 시장 국면(프리마켓/장중/마감후/휴장)을 먼저 적고, 데이터 수집 기준을 거기에 맞춘다. 모든 브리핑에 하나의 기준("직전 완료 세션")을 일괄 적용하지 않는다.
- **방지 룰(벤더 편의 필드)**: `fast_info.last_price`(연장시간대 미반영)·`fast_info.previous_close`(과거 세션 반환, §24)처럼 **벤더가 주는 요약 필드는 시장 국면에 따라 조용히 틀린다.** 실제 시계열(일봉·분봉)로 교차 검증하고, 교정이 일어나면 로그를 남긴다.
- **방지 룰(폴백이 죽었는지 확인)**: "1순위 실패 시 2순위" 구조에서 **1순위가 항상 성공하면 2순위는 영원히 죽은 코드**다. 폴백에 더 정확한 로직을 넣어두고 안심하지 말 것 — 로그나 테스트로 그 경로가 실제로 실행되는지 확인한다.
- **재발 시 진단 순서**: ① 브리핑 본문에 "프리마켓"·"장중"·"현재" 같은 시제 표현이 있으면, 그 수치를 `yf.download(prepost=True, interval='1m')` 마지막 바와 직접 대조. ② 값이 직전 정규장 종가와 정확히 일치하면 연장시간대 미반영을 확정. ③ 실측화한 뒤에는 그 값을 전제로 동작하는 다른 가드(롤오버·이상치 필터)가 오작동하지 않는지 부호까지 재확인.

### 27. 뉴스 수집이 실측과 반대인 서사를 냈다 — 수집 단계 실측 대조 게이트 (2026-07-27, 신설)

**증상**: §26 정정 과정에서 미국 뉴스를 재수집했더니 2회 연속 사용 불가한 결과가 나왔다.
1차는 익명 날조("B사 신규 서비스 출시 지연" — §25 게이트가 즉시 차단),
2차는 실명이 붙었지만 **실측과 방향이 정반대**였다.

| 수집된 주장 | 실측 |
| --- | --- |
| "국제유가 배럴당 80달러 **돌파** → 에너지 관련주 **상승세**" | WTI 83.91, **-6.05%**. CVX -2.9%, XOM -3.3% |
| "중동 긴장 완화 속 국제유가 **상승세 지속**" | 자체 모순 + 실측 반대 |
| "애플 신형 아이폰 생산 차질 루머 → 부품주 약세" | AAPL **+0.4%** 프리마켓 상승 |

**왜 기존 게이트가 다 통과시켰나**: §25(익명)는 실명이 있어 통과, §22(어닝)는 실적 서사가 아니라 통과, `validate_analysis`는 **`call_claude` 이후**라 이미 그 서사로 브리핑이 만들어진 뒤다. 즉 "수치가 틀렸다"도 "주어가 가짜다"도 아닌 **"방향이 반대다"** 라는 제3의 실패 유형이었다.

**수정**:
- `fetch_news._drop_reality_contradictions()` — 뉴스 항목이 주장하는 방향을 실측과 대조해 반대면 항목째 제거. `_fetch_reality_snapshot()`이 유가(CL=F) 실측을 조회하고, 조회 실패 시 판단하지 않는다(fail-open). `call_claude` **이전** 단계라 잘못된 서사가 애초에 분석에 들어가지 않는다.
- 방향어 매칭은 **대상 키워드 앞뒤 25자 창 안에서만** 한다 — 문장 전체를 훑으면 "유가 하락으로 항공주 상승"처럼 서로 다른 대상의 방향어가 교차 매칭된다.
- `validate_analysis.find_session_mislabels()` — **프리장에 거래되지 않는 지수**(SOX·나스닥·S&P500·다우·코스피)를 "프리마켓에서"로 서술하면 경고. 재생성 중 실제로 재발했다(모델이 SOX 금요일 종가 -4.25%를 "프리마켓에서 눌린다"로 서술 — 실제 프리마켓 반도체는 반등 중이라 서사가 정반대). **문장 단위로 판정**하고 제목·본문을 따로 본다 — 이어붙이면 "SOX는 금요일 밀렸어요. 다만 프리마켓에선 AMD가 올랐어요"처럼 세션을 올바로 구분한 서술까지 걸린다. 지수 뒤에 "선물"이 붙으면 제외(지수 선물은 연장시간대에도 거래된다).
- 테스트: `test_news_reality_gate.py`(9), `test_session_mislabel.py`(7).

**그날 처리**: 두 번 다 폐기하고 **뉴스 없이 발행**했다. 이슈는 실측 시장데이터(선물·VIX·금리·유가·경제 캘린더)에서만 구성했고, 폐기한 원본은 `docs/plans/2026-07-27-us-placeholder-news/rejected-news-sample.json`에 증거로 남겼다.

- **방지 룰(제3의 실패 유형)**: LLM 수집 실패는 세 가지 모습으로 온다 — ① 자백("확인되지 않았습니다") ② 익명 날조("B사가…") ③ **실명 + 방향 반대**. ③이 가장 위험하다. 실명이 있어 그럴듯하고, 수치 게이트는 "그 수치가 어디서 왔나"만 보지 "방향이 맞나"는 안 본다. **검증 가능한 실측이 있는 대상(유가·지수·환율·개별주)은 수집 단계에서 방향을 대조한다.**
- **방지 룰(게이트 위치)**: 서사를 만들어내는 단계(`call_claude`) **이전**에 잘라야 한다. 그 뒤에 두면 이미 브리핑 전체가 잘못된 전제 위에 쓰인 뒤라, 항목 하나를 지워도 관점·예측·픽 시나리오에 스며든 서사는 남는다.
- **방지 룰(뉴스 없이 발행해도 된다)**: 수집이 두 번 실패하면 **세 번째를 시도하지 말고 비운 채로 발행한다.** 이슈 섹션이 없는 브리핑은 짧을 뿐이지만, 방향이 반대인 브리핑은 사용자의 판단을 적극적으로 망친다. 실측 시장데이터(선물·VIX·금리·유가·경제 캘린더)만으로도 이슈 섹션은 구성할 수 있다 — 그쪽이 항상 안전한 대안이다.
- **재발 시 진단 순서**: ① 이슈에 방향 서술("상승세"·"급락")이 있으면 그 대상의 실측을 직접 조회해 부호부터 확인. ② 실측과 반대면 `data/news_summary_{type}.json`을 열어 수집 단계에서 온 것인지 확인. ③ "프리마켓에서"라는 표현이 붙은 대상이 실제로 프리장에 거래되는지 확인(지수는 아니다 — §26).

### 28. 코스피 아침 브리핑이 "나스닥 사상 최고치 경신"을 발행 — 뉴스 수집 그라운딩 실패 (2026-07-29 실사고, 수정 완료)

**증상**: 2026-07-29 07:26 KST 코스피 예측 브리핑이 "간밤 미국 증시는 **나스닥이 사상 최고치를 경신**하는 등 기술주 강세"로 시작했다. 실측은 정반대였다 — 나스닥은 **-0.22% 하락 마감**(24,876.91)이었고 최근 고점 대비로도 한참 아래였다. 결정적으로 **같은 페이지 사이드바에 그 -0.22%가 실측으로 찍혀 있었다**(fetch_data 수집분). 본문과 사이드바가 한 화면에서 서로를 부정한 것이다. 같은 뿌리에서 나온 오류가 4개 더 있었다 — "엔비디아 시간외 **+2% 이상** 상승"(실측 +0.25%), "SK하이닉스 ADR 상장", "한은 기준금리 3.50% 동결"(모두 미검증), 그리고 원천 뉴스 요약의 "**S&P500 5,500선 돌파**"(실측 ~7,412).

**근본 원인**: Claude 환각이 아니라 **Gemini 뉴스 수집(`fetch_news.py`)의 그라운딩 실패**다. 당일 `data/news_summary_kospi.json`에 이미 위 내용이 다 들어 있었고 `call_claude`는 충실히 전파했을 뿐이다. 저장된 파일에 **그라운딩 실패의 물증이 셋** 남아 있었는데 어느 것도 감지되지 않았다.

1. **수치가 전부 학습 시점 레벨**: S&P500 5,500(실측 7,412, -26%)·WTI 78달러(실측 ~84)·원/달러 1,350원대(실측 1,457)·한은 기준금리 3.50%. 검색이 아니라 기억에서 쓴 값들이다.
2. **catalysts가 객체가 아니라 문자열 배열**: 프롬프트는 `{date, text}` 객체를 요구하는데 순수 문자열로 왔다. §25가 "수집이 정상 경로를 안 탔다는 선행 신호"라고 적어뒀지만 **감지하는 코드가 없었다**.
3. **프롬프트 출력 예시의 슬롯 라벨을 그대로 echo**: key_indicators 항목이 `"국내 트랙 이슈 1 — 한국 증권거래소는…"`으로 시작했다. 출력 형식 예시에 적어둔 설명 문구를 라벨째 되돌려준 것 — 검색이 아니라 템플릿을 메웠다는 뜻이고, 실제로 그 두 항목이 ADR·금통위 날조의 출처였다.

**기존 게이트 전부가 통과시킨 이유 (서로 다른 구조의 갭이다)**:
- §22 `_us_figure_stale`·§24 `_index_figure_wrong` — **지수명 인접에 등락률 숫자가 있어야** 발화한다. "사상 최고치를 경신"에는 숫자가 하나도 없어 구조적으로 눈이 멀었다.
- §27 `_drop_reality_contradictions` — 실측 대조 기계는 이미 있었지만 `_REALITY_SUBJECTS`에 **유가만** 연결돼 있었다. 지수는 대조 대상이 아니었다.
- 방향 게이트가 지수를 봤더라도 "S&P500 0.3% 상승"은 실측(+0.24%)과 **방향·수치 모두 맞다** — 틀린 건 레벨(5,500)뿐이라 방향 대조로는 못 잡는다.
- §25 익명 게이트 — 주어가 전부 실명(나스닥·엔비디아·한국은행)이라 통과.

**수정**:
- `fetch_news._REALITY_SUBJECTS`에 지수(나스닥·S&P500·다우·필라델피아 반도체) 추가. `_fetch_reality_snapshot()`이 `{change_pct, level, high_52w, low_52w}` 스냅샷을 조회한다(기존 float 형태도 하위호환 수용).
- `fetch_news._superlative_claim_wrong()` — **숫자 없는 정성 최상급 주장**("사상 최고/최저·신고가·신저가")을 실측 등락 방향과 52주 고·저로 판정. 오늘 사고를 직접 막는다.
- `fetch_news._level_claim_wrong()` — 지수명 근처의 레벨 표기("5,500선"·"7,400 돌파")가 실측과 ±15% 넘게 벌어지면 제거. **방향은 맞고 레벨만 틀린** 형태 전용.
- `fetch_news._drop_prompt_slot_echoes()` — 출력 예시 슬롯 라벨을 되뱉은 항목 제거. 함께 **프롬프트의 슬롯 라벨 자체를 제거**(1차 방어) — `"국내 트랙 이슈 1 — …"` → `"(3) …"` + "번호·설명을 출력에 남기지 말 것" 명시.
- catalysts가 전부 문자열이면 **경고 로그**를 남긴다(항목을 버리지는 않는다 — 날짜 미상 거시 촉매를 보호해야 한다).
- `KOSPI_PROMPT`에서 **17일 지난 `[임시 2026-07-12 추가] SK하이닉스 ADR` 줄 제거**. "테마 소멸 시 제거"라고 적어놓고 방치돼, 모델이 프롬프트에 박힌 테마를 **오늘 검색된 뉴스처럼 되돌려주는** 통로가 됐다.
- `validate_analysis.validate_index_superlatives()` — 발행 직전 최종 방어선. 분석 JSON 전체를 재귀 순회해 지수 최상급 주장을 실측 대조하고, **리스트 항목(us_issues·key_drivers·telegram_signals 등)은 제거, 스칼라 산문(why·what·so_what 등)에 남으면 발행 차단**한다. 산문은 자동 교정이 불가능하고, 틀린 전제 위에 쓰인 글은 문장 하나를 지워도 나머지 서사가 그대로 남기 때문이다. 최상급 표현이 없으면 네트워크 조회조차 하지 않고, 실측 조회 실패 시엔 판단하지 않는다(fail-open).
- 테스트: `test_news_index_gate.py`(11), `test_index_superlatives.py`(8). 둘 다 실사고 원문을 리플레이하고, **실제 신고가는 통과**하는 것까지 검증한다.

**그날 처리**: 로컬 `latest_kospi.json`이 2026-04-15자로 stale이라 `generate_html` 재생성은 사이드바 실측을 오염시킨다(§23·§25 선례) → `analysis_snapshot.json` + `index.html`을 **surgical 편집**했다. 날조 서사를 같은 페이지 사이드바의 실측(나스닥 -0.22%·SOX -4.49%·NQ선물 -0.78%)으로 대체하고, 검증 불가 항목(ADR·금통위·엔비디아 +2%)은 대체하지 않고 **제거**했다. 07:30에 이미 발송된 텔레그램은 되돌릴 수 없다(§16 — ad-hoc 정정 발송을 하지 않는다).

**의도적으로 남긴 갭 (다음에 건드릴 때 이 판단을 먼저 읽을 것)**:
- **개별 종목 수치는 수집 단계에서 대조하지 않는다.** 이번 사고의 "엔비디아 시간외 +2% 이상"(실측 종가 +0.25%)은 게이트를 통과한다. 일봉 종가는 **연장시간대를 반영하지 않으므로**(§26), 종가 기준으로 시간외 주장을 반박하면 **정상적인 시간외 보도를 오제거**하게 된다. 종목 수치를 대조하려면 먼저 프리·애프터 실체결가 소스를 붙여야 한다 — 그 전에는 붙이지 않는 것이 맞다.
- **레벨 허용 오차는 ±15%로 느슨하게 뒀다.** 실사고의 "WTI 78달러"(실측 83.91, -7%)는 의도적으로 통과한다. 벤치마크 차이(WTI/브렌트)·인용 시점 차이로 한 자릿수 % 오차는 정상 기사에도 흔해서, 조이면 오제거가 난다. 이 게이트의 목적은 **학습 시점 값을 통째로 가져온 날조**(S&P 5,500 vs 7,412 = -26%)를 잡는 것이다.

- **방지 룰(제4의 실패 유형 — 숫자 없는 주장)**: §27이 정리한 세 유형(자백 / 익명 날조 / 실명+방향 반대)에 하나를 더한다 — ④ **검증 가능한 숫자가 아예 없는 정성 최상급 주장**. "사상 최고치 경신"·"역대급 급등"처럼 숫자가 없으면 모든 수치 게이트가 발화하지 않는다. **정성 표현도 실측으로 판정할 수 있다** — 최고 주장은 "그날 올랐는가 + 52주 고점 근처인가"로 환원된다. 새 게이트를 만들 때는 "이 주장에 숫자가 하나도 없으면 무엇이 잡아내는가"를 반드시 답할 것.
- **방지 룰(레벨도 대조한다)**: 등락률만 맞추면 통과하는 게이트는 **레벨 날조를 놓친다.** LLM이 그라운딩에 실패하면 등락률은 그럴듯하게 지어내면서 지수 레벨은 학습 시점 값을 그대로 쓰는 경향이 있다(S&P 5,500·환율 1,350·기준금리 3.50%처럼 **몇 년 전 값이 세트로 등장**한다). 수치를 검증할 땐 변화량과 절대 수준을 **둘 다** 본다.
- **방지 룰(선행 신호를 코드로 감시한다)**: "스키마 위반은 그라운딩 실패의 신호"라고 **문서에만** 적어두면 아무도 못 본다(§25에 적어뒀지만 이번에 그대로 재현됐다). 신호를 발견했으면 그 자리에서 **감지 코드와 로그**를 만든다 — 문서는 사람이 읽어야 작동하지만 게이트는 매일 자동으로 작동한다.
- **방지 룰(프롬프트의 임시 항목에 만료를 건다)**: `[임시 YYYY-MM-DD 추가, 테마 소멸 시 제거]`로 넣은 검색 힌트는 **아무도 돌아와서 지우지 않는다.** 방치된 힌트는 모델에게 "이건 오늘의 뉴스다"라는 잘못된 사전 정보가 되고, 그라운딩이 실패하면 그대로 되돌아 나온다. 임시 힌트는 날짜 조건으로 게이트하거나(예: `today == "YYYY-MM-DD"`), 넣을 때 제거 기한을 함께 정한다.
- **재발 시 진단 순서**: ① 본문 수치를 **같은 페이지 사이드바**(fetch_data 실측)와 먼저 대조한다 — 한 화면 안에서 모순되면 본문이 틀린 것이다. ② `data/news_summary_{type}.json`을 열어 수집 단계인지 분석 단계인지 가른다. ③ 수집 단계면 **지수 레벨·환율·기준금리를 실측과 비교** — 여러 값이 동시에 몇 년 전 수준이면 그라운딩 실패 확정이다. ④ catalysts가 객체인지, key_indicators가 프롬프트 슬롯 라벨로 시작하는지 확인(둘 다 실패의 물증). ⑤ 정정은 로컬 `latest_{type}.json`의 날짜를 먼저 확인하고, stale이면 재생성하지 말고 스냅샷·HTML을 surgical 편집한다.

### 29. 09:00 장중 이슈가 어제 장 요약 기사를 발행 (2026-07-30 실사고, 수정 완료)

**증상**: `/stocks` 브리핑 스트립의 "장중 이슈" 09:00 항목이 어제(7/29) 내용이었다 — "코스피·코스닥 또 동반 급락…사상 첫 이틀 연속 서킷브레이커 발동", 노무라 급락 배경 코멘트. 둘 다 어제 14:01·15:01에 이미 발행한 이슈를 제목만 바꿔 다시 낸 것이다. `market` 항목 원문 URL은 `viva100.com/article/20260729501199`(기사 ID가 7/29), `stock` 항목(조선일보) 실제 `datePublished`는 오늘 07:48 KST — 날짜만 오늘이고 내용은 어제 장 리캡.

**근본 원인 (두 겹)**:
1. **`_fetch_rss`의 날짜 필터가 "오늘 날짜"만 본다.** 09:00 슬롯이 도는 시점엔 장이 방금 열려 장중 뉴스가 존재하지 않으므로, RSS가 주는 "오늘 날짜" 기사는 전부 **새벽에 발행된 어제 장 리캡**이다. 기존 3시간 컷오프는 09:00 실행 시 06:00이 되어 새벽 리캡을 그대로 통과시켰다.
2. **중복 제거가 오늘 발행분만 대상으로 했다.** `all_today_titles`는 `date == today`일 때만 채워져, 그날 첫 실행(09:00)엔 비교 대상이 하나도 없었다 — 어제 낸 이슈의 재발행을 막을 근거가 코드에 없었다.

**수정** ([fetch_news_live.py](../scripts/fetch_news_live.py)):
- `filter_after_market_open()` — MARKET 슬롯은 `pub_time >= 09:00`(장 개시) 발행분만 채택. `pub_time`을 못 읽은 기사도 제외(발행 시각 검증 불가 → 채택 안 함). 09:00 정각 실행은 이 게이트로 거의 항상 빈손이 되는데 **그게 정상이다** — 개장 직후엔 장중 이슈가 없다. 빈손이면 발행을 생략하고 화면은 오늘 코스피 예측으로 폴백한다(§13).
- `load_prev_day_titles()` — 어제 아카이브의 `seen_titles` + history 타이틀을 dedup **입력**에 합침. 저장되는 `seen_titles`에는 넣지 않는다.
- `_is_dup_title()` — 어절 겹침 **또는 문자 2-gram 겹침**(임계 0.40)으로 판정. 어제 dedup만으로는 이번 사고를 못 막는다는 것을 측정으로 확인했다: 두 쌍의 어절 겹침이 **0.33·0.29**로 임계 0.55에 한참 미달했다("매도" vs "매도와", "배경" vs "배경은", "외인" vs "외국인" — 조사·어미가 다르면 전부 다른 토큰). 같은 쌍의 2-gram 겹침은 0.48·0.68이고 서로 다른 이슈는 0.00~0.27로 사이가 비어 있다. 기존 오늘 dedup에도 함께 적용된다.
- 테스트 `scripts/test_market_session_gate.py`(11) — 실사고 리플레이 + 서로 다른 이슈 오제거 방지 검증.
- 재수집(09:38) 결과: 개장 전 발행 12건 제외 → 09:02~09:25 발행 4건 → dedup 후 2건에서 선별. 채택 기사 원문 URL 200 확인, einfomax `datePublished` = `2026-07-30T09:02:10+09:00`.

- **방지 룰(장중 이슈는 장이 열린 뒤 발행분만)**: "오늘 날짜 기사"는 "오늘 장중 뉴스"가 아니다. 새벽 발행분은 오늘 날짜를 달고 어제 장을 요약한다. 시간대 슬롯이 있는 수집 파이프라인에선 **날짜가 아니라 발행 시각으로** 그 슬롯의 유효 구간을 게이트한다. 슬롯의 첫 실행이 구조적으로 빈손이 되는 것은 결함이 아니다 — 그 시각에 소재가 없다는 사실의 정확한 반영이다.
- **방지 룰(한국어 중복 판정은 어절만으로 부족하다)**: 어절 단위 유사도는 조사·어미 변형에 뚫린다. 같은 사건을 다른 언론사가 다시 쓴 제목은 어절이 절반도 안 겹치는 일이 흔하다. 한국어 제목 중복 판정에는 **문자 n-gram**을 함께 쓰고, 임계는 실제 중복 쌍과 비중복 쌍을 측정해 사이가 비는 값으로 정한다 — 감으로 정하지 않는다.
- **방지 룰(dedup 창을 하루로 끊지 않는다)**: "오늘 발행분과 비교"는 그날 첫 실행에서 항상 무효다. 일자 경계로 리셋되는 상태를 중복 판정 근거로 쓸 때는 **직전 일자까지 포함**해야 첫 실행이 보호된다.
- **재발 시 진단 순서**: ① 의심 항목의 `url`을 직접 열어 실제 발행일시를 확인(경로의 기사 ID·`datePublished`). ② 어제 아카이브(`kospi-news-{어제}.json`) history와 제목을 대조 — 같은 서사면 재발행 확정. ③ 재발행인데 게이트를 통과했다면 `_is_dup_title`의 두 신호를 실제 제목 쌍에 직접 돌려 수치를 확인한다(임계 미달인지, 아예 비교 대상에 없었는지 구분).

### 30. 프리장 등락률이 홈과 상세에서 갈렸다 — 기준가 이중 구현 (2026-07-30 실사고, 수정 완료)

**증상**: 홈 `/stocks` "밤사이 미국 반도체 시황"의 DRAM은 **-1.25%**인데, 클릭해 들어간 `/stocks/us/dram/` 헤더는 **-7.35%**였다. 더 헷갈렸던 건 같은 상세 페이지의 프리장 곡선이 저점 43.30 → 고점 44.26으로 **반등 중**이었다는 점이다 — 한 화면 안에서 헤더와 곡선이 서로 다른 이야기를 했다. 실제로 틀린 것은 **헤더 등락률 하나**였고 곡선·가격은 모두 실측이었다.

가격은 두 화면이 사실상 같았고(44.29 vs 44.26 — 폴링 시차) **분모만** 갈렸다.

| 화면 | API | 기준가 | 등락률 |
| --- | --- | --- | --- |
| 홈 | `/api/stocks-live` | 44.85 = 07-29 정규장 종가 | -1.23% ✅ |
| 상세 | `/api/intraday` | 47.77 = 07-**28** 종가 | -7.35% ❌ |

DRAM 실제 일봉은 07-28 **47.77** → 07-29 **44.85**다. 07-29에 이미 -6.1% 빠진 것을 상세 페이지가 **오늘 프리장 낙폭으로 이중 계상**했다. `(44.26 − 47.77) / 47.77 = −7.35%`로 화면 값과 정확히 일치해 산식까지 확인됐다.

**근본 원인 — Yahoo `previousClose`의 정의**: `api/intraday.mjs`가 `meta.chartPreviousClose ?? meta.previousClose`를 기준가로 썼는데, 이 필드는 **`regularMarketTime`(직전 정규장 마감) 기준 하루 전**이다.

- 정규장 중 → `regularMarketTime`이 오늘이라 `previousClose` = 어제 종가 = **맞다**
- 프리장·애프터장 → `regularMarketTime`이 직전 마감이라 `previousClose` = 그 **하루 전** = **틀리다**

즉 버그는 프리장·애프터장에만 나타난다 — 한국 사용자가 미국 종목을 보는 저녁·밤이 정확히 그 구간이다. DRAM·NVDA·AVGO·MU·SOXX 5종목 전부 동일하게 재현돼 **DRAM 고유 문제가 아니라 미국 상세 페이지 전체**의 구조적 오류였다.

**왜 오래 안 들켰나 — §20 이중 소스가 그대로 재현됐다**: `api/stocks-live.mjs`는 프리·애프터장에서 `regularMarketPrice`를 기준가로 써서 **처음부터 정확했다**. 정답 구현이 같은 저장소에 이미 있었는데 두 API가 각자 판정해 한쪽만 맞았다. 홈이 정상이라 "프리장 등락률은 잘 나온다"는 인상이 생겨 상세 쪽 오류가 가려졌다.

**수정**:
- [_us-session.mjs](../api/_us-session.mjs) 신설 — `usSessionState(meta, nowSec)` / `usBaseClose(meta, state)`. `stocks-live`의 검증된 로직을 그대로 추출해 **두 API가 공유**한다. 파일명이 `_`로 시작하는 건 Vercel이 `api/` 안의 `_` 접두 파일을 라우트로 만들지 않기 때문이다.
- 세션별 기준가 매핑 — `pre` → `regularMarketPrice`(어제 정규장 종가), `post` → `regularMarketPrice`(당일 정규장 종가), `open`·`closed` → `chartPreviousClose`(전일 종가). 네 경우 모두 클라이언트가 그리는 곡선 구간과 일치한다.
- [intraday.mjs](../api/intraday.mjs) — 응답에 `baseClose`·`session` 추가. `prevClose`는 하위호환으로 유지(국내 `?code=` 소비처가 여럿이라 스키마를 좁히지 않는다).
- [stocks.js](../web/assets/stocks.js) — 헤더 기준가를 `baseClose` 우선, 없으면 `prevClose` 폴백.
- [stocks-live.mjs](../api/stocks-live.mjs) — 인라인 판정을 공용 모듈 호출로 교체. 같이 발견한 잠복 버그도 수정 — `isFinite(null)`이 `true`라 `price`가 null일 때 통과해 **-100%**가 만들어질 수 있었다(`typeof price !== 'number'`를 추가).
- 테스트 `api/_us-session.test.mjs`(9) — 네 세션 × 기준가 + 실사고 리플레이(44.26이 -1.3%대여야 하고 -7.35%가 아님) + 공휴일·meta 불완전 방어.

- **방지 룰(기준가는 세션마다 다르다)**: 등락률의 **분모는 발행·조회 시점의 세션에 따라 달라진다.** 하나의 "전일 종가" 개념을 모든 세션에 일괄 적용하면 프리장·애프터장에서 반드시 틀린다. 벤더의 `previousClose`류 필드가 **무엇 기준의 하루 전인지**를 확인하고(여기선 `regularMarketTime` 기준), 세션별 매핑을 명시적으로 코드에 적는다. §24가 "분모도 실측 검증한다"였고 §26이 "발행 시각이 곧 지금이다"였다면, 이번은 그 둘의 교집합이다 — **분모의 기준 시점도 세션에 따라 움직인다.**
- **방지 룰(판정 로직을 두 번 쓰지 않는다)**: 같은 판정(기준가 선택·세션 구분)을 두 API가 각자 구현하면 한쪽만 맞고, **맞는 쪽이 있기 때문에** 틀린 쪽이 더 오래 방치된다. §20이 "같은 데이터의 이중 소스"를 금지한 이유가 이것이고, 이번엔 데이터 소스가 아니라 **계산 로직**이 갈라져 같은 사고가 났다. 공용 모듈로 추출하고 테스트가 두 소비처를 모두 커버하게 한다.
- **방지 룰(한 화면 안의 모순을 신호로 읽는다)**: 이번 사고는 곡선(정상)과 헤더(오류)가 같은 카드 안에서 어긋나 발견됐다. §28의 "본문 수치를 같은 페이지 사이드바와 대조한다"와 같은 원리다 — **한 화면에서 두 요소가 서로를 부정하면 둘 중 하나는 확실히 틀렸다.** 사용자 신고가 "이상하다"로 올 때 먼저 같은 화면 안의 다른 요소와 교차 대조한다.
- **재발 시 진단 순서**: ① 홈과 상세의 **가격**을 먼저 비교 — 같으면 분자는 정상이므로 분모를 의심한다. ② 표시된 등락률로 기준가를 역산하고(`price / (1 + pct/100)`) 그 값이 일봉 어느 날짜의 종가인지 대조 — 한 세션 밀렸는지 바로 드러난다. ③ `range=1d&includePrePost=true` meta에서 `regularMarketPrice`와 `chartPreviousClose`를 직접 찍어 두 값이 다른지 확인(프리·애프터장엔 반드시 다르다). ④ 같은 값을 계산하는 다른 API가 있으면 그 구현과 대조 — 한쪽이 맞으면 로직이 갈라진 것이다.

### 29. 이미 끝난 FOMC를 두 브리핑이 '예정'으로 발행 — 캘린더 시제 + 수집 그라운딩 실패 (2026-07-30 실사고, 수정 완료)

**증상**: FOMC는 2026-07-29 14:00 ET(= **07-30 03:00 KST**)에 끝났는데, 같은 날 07:25 코스피 브리핑과 21:17 미국 브리핑이 **모두** 이를 "아직 발표되지 않은 예정 이벤트"로 서술했다("동결이 **유력하지만**", "결과 발표를 **앞두고**", "**예정돼 있어요**"). 부수적으로 연준 의장을 **파월**로 썼는데 실제 의장은 **케빈 워시**였고, 실제 결과는 매파적(9-3 동결, 점도표 18명 중 9명이 연내 인상 지지, 워시가 포워드 가이던스 미제공 명시)인데 브리핑은 **"인하 시점 힌트"**를 전제로 서술했다. 같은 미국 브리핑에 익명 플레이스홀더 `C 은행`이 **실명 씨티그룹으로 승격**된 날조 이슈도 함께 실렸다(씨티는 당일 +2.49%인데 ▼ 하락 요인 표기).

**결정적 정황**: 같은 코스피 페이지의 국내 이슈 섹션에는 실수집 뉴스로 **"연준, 기준금리 3.50∼3.75% 동결"·"5회 연속 동결…'매파 경고음'"**이 이미 실려 있었다. **한 화면 안에서 AI 서술이 실수집 데이터와 정면으로 모순**했다(§28의 "본문을 같은 페이지 실측과 먼저 대조하라"가 그대로 적용되는 사례).

**근본 원인 (5개, 층위가 서로 다름)**

1. **캘린더가 날짜 단위로만 '오늘'을 판정** — `fetch_data.fetch_economic_calendar()`가 `date_kst_date == today_kst`로만 분류해 **시각을 무시**했다. `date_kst`에 `03:00 KST`가 들어 있는데도, 21:15에 나가는 미국 브리핑에서 그날 새벽 이벤트가 그대로 `today`에 남았다.
2. **유일한 발표여부 판별자가 죽어 있었다** — 프롬프트는 "actual이 빈 문자열이면 아직 미발표"라고 지시했지만, 소스 `ff_calendar_thisweek.json`을 직접 조회해보니 **7/27~7/31 전체 92건 중 `actual`이 채워진 건 0건**이었다(85분 전 발표된 Core PCE·GDP조차 빈 문자열). 이 피드는 결과가 없는 **순수 일정 피드**다. 즉 이 판별자는 항상 "미발표"만 반환하는 §26형 **죽은 폴백**이었고, 1번과 결합해 오류가 **결정적으로** 발생했다.
3. **§25 익명 게이트가 공백 하나로 뚫렸다** — 정규식이 `[A-Z](?:은행|증권|…)`이라 `C은행`은 막지만 `C 은행`(공백)은 통과했다. 그다음 분석 단계가 이 익명 주어를 **실명 씨티그룹(티커 C)** 으로 승격시켜, §25보다 악화된 형태(실명이 붙어 더 그럴듯한 날조)가 됐다.
4. **수집 그라운딩 실패 신호가 데이터에 남았는데 아무도 판정하지 않았다** — 그날 `news_summary_us.json`에 물증이 셋 있었다. ① catalysts가 객체가 아닌 **문자열 배열**(스키마 위반) ② FOMC·GDP·Core PCE가 전부 잡혀 있는 날에 **"오늘 발표될 주요 경제 지표는 예정되어 있지 않으나"** ③ 익명 플레이스홀더. §25·§28이 "스키마 위반은 선행 신호"라고 **문서에만** 적어뒀고 감지 코드가 없었다.
5. **US 프롬프트엔 economic_calendar 설명이 아예 없었다** — 상세 설명은 KOSPI 프롬프트에만 있었고, 미국 브리핑은 캘린더 JSON을 아무 시제 지침 없이 받았다.

**수정**

- `fetch_data._bucket_calendar_events()` 신설 — **시각까지 비교**해 이벤트마다 `status: "released"|"upcoming"`을 붙인다. 순수 함수로 분리해 네트워크 없이 테스트한다.
- `call_claude._calendar_tense_directive()` — 끝난 이벤트가 있을 때만 user_content에 시제 지시를 주입한다(§24 `_session_label_directive` 패턴). **세 브리핑을 한 번에 덮으므로** 프롬프트 상수 3곳에 복붙하지 않는다. 프롬프트의 죽은 `actual` 규칙은 `status` 기반으로 교체하고, 관전 포인트는 `status="upcoming"`만 넣도록 했다.
- `fetch_news._PLACEHOLDER_ENTITY_RE`에 `\s*` 추가 — 공백 변형 차단.
- `fetch_news._grounding_failure_signals()` / `_is_grounding_failure()` **신설(근본 처방)** — 개별 문장을 반박하는 대신 **수집 결과 전체의 신뢰도**를 판정한다. 신호 2개 이상이면 뉴스 요약을 통째로 버리고 **뉴스 없이 발행**한다(§27). 익명 플레이스홀더 신호는 항목이 제거되기 전에 봐야 하므로 **개별 항목 게이트보다 먼저** 돌린다.
- `validate_analysis.validate_event_tense()` — 발행 직전 최종 방어선. 끝난 이벤트를 예고형으로 쓴 **리스트 항목은 제거, 스칼라 산문은 발행 차단**(§28 선례). 끝난 이벤트가 없으면 즉시 반환하고 네트워크 조회도 없다.
- 테스트 33건 추가(전체 450건 통과). 실사고 리플레이로 정정 전 스냅샷에서 **코스피 항목제거 3 + 발행차단 1**, 미국 항목제거 1, 수집 게이트 **폐기 판정**을 확인했고, 정정본은 0건으로 통과하는 것까지 검증했다.

**방지 룰**

- **시제 판정은 날짜가 아니라 시각으로 한다.** 발행 시각이 그날 안에 있는 브리핑(코스피 07:25 / 마감 16:25 / 미국 21:15)은 "오늘 = 아직 안 옴"이 성립하지 않는다. 같은 날 새벽 이벤트는 **세 브리핑 모두에서 이미 과거**다. (§24 "'간밤'을 상수로 박지 말 것"과 같은 계열 — 이번이 네 번째 재발이다.)
- **벤더 필드가 실제로 채워지는지 직접 확인하고 쓴다.** "actual이 있으면 발표됨" 같은 판정을 넣기 전에 소스를 며칠치 조회해 그 필드가 실제로 채워지는지 본다. **항상 같은 값만 반환하는 판별자는 판별자가 아니라 죽은 코드**이고, 있으면 오히려 "판정하고 있다"는 착각을 준다(§26).
- **정규식 게이트를 하나 더 추가하려 할 때 먼저 물을 것 — "이건 입력 단계에서 걸러졌어야 하는 것 아닌가?"** §22→§24, §25→§29, §27→§28 모두 앞선 정규식이 다음 변형(한글·공백·다른 대상)에 뚫린 사례다. 표현 공간은 무한하고 정규식은 유한하므로 이 경주는 계속 진다. **수집 결과의 신뢰도를 통째로 판정하는 쪽**이 비용 대비 효과가 훨씬 크다.
- **"선행 신호"를 발견하면 문서가 아니라 코드에 남긴다.** 문서는 사람이 읽어야 작동하고 게이트는 매일 자동으로 작동한다. §25·§28이 스키마 위반을 신호로 지목해뒀지만 감지 코드가 없어 이번에 그대로 재현됐다.
- **프롬프트 설명이 브리핑 타입별로 갈라져 있는지 확인한다.** 이번엔 캘린더 설명이 KOSPI에만 있었다. 공통 규칙은 프롬프트 상수 복붙 대신 **데이터 기반 지시 주입**으로 한 곳에서 관리한다.

**재발 시 진단 순서**: ① 브리핑 본문의 이벤트 시제를 **같은 페이지의 국내 이슈·사이드바(실수집·실측)** 와 먼저 대조 — 한 화면 안에서 모순되면 AI 서술이 틀린 것이다. ② `data/latest_{type}.json`의 `economic_calendar.today`에서 해당 이벤트의 `date_kst`와 **발행 시각**을 직접 비교. ③ `status`가 없거나 전부 upcoming이면 `_bucket_calendar_events`가 안 타는 경로(캐시된 옛 파일 등)를 의심. ④ `data/news_summary_{type}.json`에서 catalysts가 객체인지, 캘린더에 일정이 있는데 "지표 없음"이라 적혔는지 확인 — 둘 다 그라운딩 실패의 물증이다. ⑤ 정정은 로컬 `latest_{type}.json`의 날짜를 먼저 확인하고, stale이면 재생성하지 말고 스냅샷·HTML을 surgical 편집한다(§23·§28).

### 31. 6월 24일 마이크론 실적이 8월 4일 브리핑의 1번 이슈로 — 방관자 티커가 어닝 게이트를 무력화 (2026-08-04 실사고, 수정 완료)

**증상**: 2026-08-04 21:17 KST 미국 브리핑의 관점·1번 이슈·픽 시나리오가 전부 "마이크론 어닝 서프라이즈"였다. 마이크론의 실제 직전 실적 발표일은 **2026-06-24로 41일 전**이고, 다음 발표는 9/23이다. 같은 브리핑에 "테슬라 신규 배터리 기술 발표"(미검증)와 "7월 비농업 고용 예상치 하회"(**실제 발표 예정일 2026-08-07**, 그날 발표된 적 없음)도 실렸다. `catalyst_history_us.json` 확인 결과 같은 고용지표 날조가 **7/31·8/3·8/4 사흘 연속** 실렸다.

**근본 원인 — 어닝 게이트(§22)의 "방관자 티커" 구멍**:

`_drop_stale_earnings`는 "여러 티커 중 **하나라도** 최근(≤2일) 발표면 신선한 실적으로 보고 유지"한다. 문제의 catalyst는 이 형태였다.

```json
{"text": "마이크론(MU)의 3분기 실적 예상치 상회 → 프리마켓에서 반도체 관련주(AMD, QCOM) 강세",
 "ticker": "MU,AMD,QCOM"}
```

실측 나이는 **MU 41일 / AMD 0일 / QCOM 6일**이었다 — **AMD가 하필 그날(8/4) 실적을 발표**했다. `min(ages)=0 ≤ 2`라 게이트는 이 항목을 "신선한 실적"으로 판정해 통과시켰다. 즉 **주장의 주어는 41일 된 마이크론인데, 영향 절에 이름만 얹힌 방관자(AMD)가 그날 실적을 냈다는 이유로 stale 주장이 무임승차**했다.

결정적 대조 증거: **같은 날조가 headlines에서는 정상 제외됐다**("마이크론, 예상을 뛰어넘는 실적 발표…반도체 섹터 훈풍 예고" → `41일 전 > 2` 로그). headlines는 순수 문자열이라 ticker 필드가 없어 `마이크론→MU` 하나만 잡혔기 때문이다. **ticker 필드에 영향 종목까지 섞여 들어온 것이 게이트를 무력화한 것**이다.

**함께 드러난 세 가지 (전부 이번에 수정)**:

1. **중복 방지 장치가 날조 급식기로 작동**. `_load_prev_catalysts`가 "이미 다룬 주제"로 프롬프트에 주입한 직전 실행 목록을, Gemini가 **오늘의 catalysts로 그대로 복사**해 돌려줬다(재현 확인 — 각 항목 끝에 "(참고: 직전 브리핑에서 언급된 내용으로…)"라고 스스로 주석까지 달았다). 어제 실린 거짓이 오늘 프롬프트에 들어가 오늘 다시 실린다. §28의 '프롬프트에 방치된 임시 힌트'와 같은 계열인데, 이쪽은 **매일 자동으로 주입**되므로 더 나쁘다.
2. **`catalysts_schema_violation` 신호가 정보량 0이었다.** `_grounding_failure_signals`가 `_filter_stale_catalysts`가 항목을 문자열로 환원한 **뒤에** 호출돼, catalysts가 비어있지만 않으면 **항상** 발화했다. §29가 만든 "신호 2개면 폐기" 임계가 사실상 "다른 신호 1개면 폐기"로 미끄러져 있었고, 정작 원본 스키마 위반은 아무도 못 봤다.
3. **모든 내용 게이트가 `c["text"]`만 읽었다.** `_filter_stale_catalysts`만 `c["catalyst"]` 폴백이 있었다. 즉 모델이 본문 키 이름을 바꾸면 게이트는 빈 문자열을 보고 전부 통과시키는데 최종 출력에는 본문이 실린다 — 이번 사고의 원인은 아니었지만 **JSON 키 이름 하나로 전 게이트가 우회되는** 잠복 구멍이었다.

**측정으로 확인한 진짜 뿌리 — 뉴스 수집에 출처가 없다**:

`fetch_news.py`는 `google_search` 툴로 "LLM에게 검색시켜 사실을 JSON으로 받는" 구조인데, 응답에 **출처가 하나도 붙지 않는다**(실측).

| 모델 | 검색 쿼리 | grounding_chunks(출처) |
| --- | --- | --- |
| gemini-2.5-flash-lite (현행) | 2건 발행 | **0건** |
| gemini-3.6-flash | 없음 (grounding_metadata 자체가 None) | — |
| gemini-pro-latest | 없음 (동일) | — |

프로덕션 증거도 같다 — `data/analyst_quotes.json` 4건이 **전부 URL 없음**이다(§11이 "URL은 반드시 grounding_chunks에서 추출한다"고 못 박아둔 그 경로가 죽어 있다). 반면 **RSS로 직접 수집하는** `fetch_ib_korea_views.json`은 2건 전부 실제 원문 URL을 갖는다. 같은 저장소 안에 대조군이 있고, 차이는 모델이 아니라 **아키텍처**다.

즉 §22·§24·§25·§27·§28·§29에서 여덟 번 게이트를 덧댔지만 전부 "생성된 거짓을 사후에 반박"하는 방식이었고, 근거 문서가 애초에 존재하지 않으니 반박할 수 있는 것만 걸러지고 나머지는 통과한다. 이번엔 **실적 발표일이라는 실측 대조가 있었는데도** 방관자 티커 하나로 뚫렸다.

**수정**:
- `_earnings_subject_tickers()` 신설 — catalyst 형식이 "사건 → 영향"이므로 **화살표 왼쪽(사건 주어)의 티커만** 검증한다. 산문에서 티커는 괄호 안에 오므로 괄호 티커 + 사명 resolve만 쓴다(맨 문자열 스캔은 "JP모건"의 "JP"를 티커로 오인한다). 화살표가 없어 주어를 특정할 수 없으면 기존 동작으로 fail-open.
- `_drop_prev_run_echoes()` 신설 — 프롬프트에 주입한 직전 실행 목록을 되뱉은 항목을 제거(문자 3-gram 유사도 + 자기 라벨 "직전 브리핑에서 언급").
- `_item_text()`를 **키 이름에 의존하지 않게** 고치고(알려진 키 → 없으면 값에서 본문 추정), `_normalize_news_items()`로 게이트 **이전에** 항목 모양을 통일. 모든 내용 게이트가 같은 본문을 본다. 출력 shape은 기존대로 문자열로 되돌려 다운스트림 계약을 유지한다.
- `_grounding_failure_signals()`를 **정규화·게이트 이전의 원본**으로 호출하도록 이동. 스키마 신호를 "전부 문자열 **또는** dict인데 text 없음"으로 실질화.
- `_count_grounding_chunks()` 신설 — 응답에 붙은 출처 수를 세어 `no_grounding_sources` 신호로 삼고 매 실행 로그에 남긴다(현재 상시 0건이라는 사실이 로그로 드러나게 한다).
- 테스트 34건 추가(`test_earnings_subject.py` 14, `test_news_item_normalize.py` 20). 실사고 데이터 리플레이 포함 — MU 41일 + AMD 0일 조합에서 실제로 제외되고, 진짜 신선한 실적·다중 주어는 살아남는 것까지 검증. 전체 593건 통과.

**방지 룰**:
- **주장의 주어와 영향 대상을 구분해 검증한다.** "A 때문에 B가 움직였다"에서 검증 대상은 **A**다. 등장 티커를 뭉뚱그려 "하나라도 최신이면 통과"시키면, 오늘 실적을 낸 아무 종목이나 영향 절에 끼워 넣는 것으로 어떤 stale 주장도 통과시킬 수 있다. 관대한 방향(`min`)으로 뭉개는 집계는 **게이트를 조건부로 꺼버리는 스위치**와 같다.
- **중복 방지용으로 모델에 보여준 목록은 모델이 답으로 돌려줄 수 있다.** "이건 하지 마"로 넣은 텍스트는 곧 "이런 걸 쓰면 된다"는 예시이기도 하다. 부정 예시를 프롬프트에 주입하면 **반드시 출력에서 그 에코를 걸러내는 게이트를 함께 둔다**(§25 슬롯 예시, §28 임시 힌트, 이번 중복 방지 목록 — 세 번째 재발이다).
- **신호를 측정하는 지점이 게이트 앞인지 뒤인지 확인한다.** 게이트가 지운 뒤에 재면 그 신호는 영원히 안 뜨거나(플레이스홀더) 영원히 뜬다(스키마). 둘 다 정보량 0이고, 임계 기반 판정 전체를 조용히 왜곡한다.
- **"출처가 몇 건 붙었는가"를 매 수집마다 로그에 남긴다.** 0건이면 그 답은 어떤 문서로도 뒷받침되지 않는다. 이 한 줄이 없어서 "검색해서 가져온다"는 전제가 3개월간 검증되지 않은 채 유지됐다.
- **최종 처방은 게이트가 아니라 수집 구조다.** 검증 가능한 뉴스를 원하면 **문서를 먼저 가져오고 LLM은 그 안에서 고르고 요약만** 하게 한다(`fetch_news_live.py`가 §10에서 이미 전환한 방식, `fetch_ib_korea_views.py`도 동일). 날짜·사건·수치가 실제 기사에서만 나오면 날조는 구조적으로 불가능해진다.

**재발 시 진단 순서**: ① 실적 서사가 보이면 그 종목의 실제 발표일을 `yf.Ticker(t).get_earnings_dates()`로 직접 확인 — "며칠 전"이 아니라 **날짜**를 본다. ② 게이트를 통과했다면 그 catalyst의 `ticker` 필드에 **영향 종목이 섞여 있는지**, 그중 오늘 실적을 낸 종목이 있는지 확인. ③ `data/catalyst_history_{type}.json`에서 같은 서사가 며칠 연속 실렸는지 본다 — 연속이면 직전 실행 에코를 의심한다. ④ 수집 로그의 `그라운딩 출처 N건`을 확인한다 — 0건이면 그날 뉴스는 전부 무출처 생성물이므로 개별 항목을 따지기 전에 수집 자체를 폐기 대상으로 본다.

### 32. 브리핑은 배포됐는데 텔레그램만 미발송 — 재시도 부재 + continue-on-error 무음 실패 (2026-08-05 실사고, 수정 완료)

**증상**: 2026-08-05 07:25 코스피 브리핑 잡([run 30956359948](https://github.com/pulum0083/daily30/actions/runs/30956359948))이 **전 스텝 완료·잡 결론 success**로 끝났는데 구독자 텔레그램이 오지 않았다. 페이지(`/briefings/2026-08-05/kospi/` HTTP 200)·`briefings-list.json`(`kospi: ready, 07:31`)·main 커밋(`00fae990`)·Vercel 배포는 **전부 정상**이었다. 사용자에게는 텔레그램이 유일한 도착 신호라 "발행 자체가 안 됐다"로 보였다.

**근본 원인 (두 겹)**:

1. **재시도 없음** — `send_telegram.send_message()`가 `urlopen(req, timeout=15)` 단발 호출이었다. 로그에 `[send_telegram] ERROR: The read operation timed out` → `exit code 1` 한 줄만 남고 끝났다. 15초는 응답이 느릴 뿐인 요청까지 자른다.
2. **무음 실패** — 그 스텝의 `continue-on-error: true` 때문에 **exit 1이 나도 스텝·잡 결론이 `success`로 찍힌다**. GHA UI·`gh run list` 어디에도 실패 흔적이 없고, 로그를 직접 열어야만 보인다. 알림도 없었다.

`continue-on-error` 자체는 옳다 — 전송 실패가 잡을 죽이면 이미 만들어진 페이지의 후속 스텝(이메일 등)까지 막힌다. 문제는 **실패를 아무도 모르게 만든 것**이다.

**복구**: 정규 잡 재실행은 Claude 재호출·시장데이터 재수집으로 **이미 발행된 페이지를 바꾼다**(§2·§23). 발행물은 그대로 두고 메시지만 다시 만들어야 하므로, 커밋된 `analysis_snapshot.json`에서 메시지를 재생성해 보내는 [telegram-resend.yml](../.github/workflows/telegram-resend.yml)을 신설했다. 스냅샷이 출처라 **발행된 페이지와 내용이 같음이 구조적으로 보장**된다.

```bash
gh workflow run telegram-resend.yml -f briefing_type=kospi -f date=2026-08-05
```

**수정** ([send_telegram.py](../scripts/send_telegram.py)):
- 3회 재시도(3s→9s 백오프), 타임아웃 15s→30s. 4xx(토큰·chat_id 오류)는 재시도해도 결과가 같으므로 즉시 포기, 5xx·네트워크 오류만 재시도.
- `send_admin_alert()` — 최종 실패 시 `TELEGRAM_ADMIN_CHAT_ID`로 알림 + 재발송 명령 안내. 알림 실패가 원래 오류를 가리지 않도록 예외를 삼킨다. 날짜는 반드시 KST(러너는 UTC라 07:30 브리핑이 전날로 안내된다).
- 테스트 `scripts/test_send_telegram_retry.py`(6) — 사고 리플레이(첫 시도 timeout → 재시도 성공) 포함.

- **방지 룰(중복보다 미발송이 해롭다)**: `sendMessage`에는 멱등키가 없어 read timeout으로는 "요청이 도달 못 했다"와 "도달했는데 응답만 못 읽었다"를 **구분할 수 없다**. 그래도 재시도가 맞다 — 중복 발송은 거슬리는 수준이지만 미발송은 그날 브리핑이 구독자에게 아예 도달하지 않는 것이다. 이 트레이드오프를 코드 주석에 남겨 다음 사람이 "중복 위험"만 보고 재시도를 걷어내지 않게 한다.
- **방지 룰(`continue-on-error`에는 반드시 알림을 짝지운다)**: `continue-on-error: true`는 **실패를 성공으로 표시**한다. 이 플래그를 붙이는 순간 그 스텝은 감시 대상에서 사라지므로, 붙일 때마다 "이게 실패하면 누가 어떻게 아는가"를 함께 답해야 한다. 답이 없으면 알림을 같이 넣는다. §21에서 발행 지연을 막으려 `continue-on-error`를 늘렸는데, 그 부작용이 이번에 드러났다.
- **방지 룰(단발 네트워크 호출을 의심한다)**: 사용자에게 나가는 산출물의 마지막 관문이 **재시도 없는 단발 네트워크 호출**이면 그 자체가 사고 대기 상태다. `grep -n "urlopen\|requests\." scripts/send_*.py`로 발송 경로의 호출을 주기적으로 점검한다.

**동반 발견 — 중복 발송 가드가 한 달간 죽어 있었다 (같은 날 수정 완료)**: `data/telegram_sent_log.json`의 "하루 1회 발송 제한"이 작동하지 않고 있었다. 로그는 **2026-07-02에 멈춰** 있었고 `already_sent_today()`는 항상 False를 반환했다.

원인은 이번 사고의 원인과 같은 뿌리다. 2026-07-02 16:46 커밋 [b257bdc9](https://github.com/pulum0083/daily30/commit/b257bdc9)가 §17 대응으로 텔레그램을 커밋 스텝 **뒤**로 옮겼는데(페이지가 라이브인 걸 확인한 뒤 보내야 하므로 이 순서 자체는 옳다), 그 전까지는 텔레그램이 커밋보다 앞이라 `git add data/`가 `mark_sent_today()`의 기록을 함께 커밋하고 있었다. 마지막 자동 커밋이 그날 16:33 마감 브리핑인 것과 정확히 일치한다. **한 스텝의 위치를 옮겼더니 다른 기능이 조용히 죽었고, 그 기능의 실패 모드가 fail-open이라 한 달간 아무 증상이 없었다.**

- 순서를 되돌릴 수 없으므로, 전송 직후 **이 한 파일만** 커밋하는 스텝([commit_sent_log.sh](../.github/scripts/commit_sent_log.sh))을 3개 브리핑 잡에 추가했다. `rebase --autostash`로 다른 스텝이 남긴 미스테이지 변경과 충돌하지 않게 한다(§18). 실패해도 잡을 되돌리지 않는다 — 기록 유실은 발행 실패가 아니다.
- `_warn_if_guard_is_dead()` — 기록이 7일 넘게 멈춰 있으면 경고한다. **발송은 막지 않는다**(경고 때문에 브리핑이 끊기면 본말전도). 위 커밋 스텝이 실패했을 때 그 사실이 다음 실행에서 드러나게 하는 장치이자, 이번 같은 무음 사망의 재발 감지기다. §20 `_targets_data_is_stale()`과 같은 처방이다.
- 테스트 `scripts/test_sent_log_staleness.py`(6).

- **방지 룰(fail-open 가드는 스스로 살아 있음을 증명해야 한다)**: "막는" 것이 일인 코드는 죽어도 아무 증상이 없다 — 오히려 모든 게 잘 통과하므로 정상처럼 보인다. 차단 가드를 만들 때는 **가드 자신이 최근에 작동했는지**를 함께 관측하고, 오래 조용하면 경고한다. §20이 "실측 데이터 소스에 신선도 가드를 둔다"였다면, 이건 **가드에 신선도 가드를 두는 것**이다.
- **방지 룰(스텝 순서를 바꿀 때 그 스텝의 부수 효과를 목록화한다)**: `git add web/ data/`처럼 넓은 경로를 커밋하는 스텝은 **다른 스텝이 만든 파일까지 함께 보존하는 숨은 계약**을 맺고 있다. 스텝 순서를 바꾸면 그 계약이 조용히 깨진다(§18은 같은 넓은 `git add`가 *충돌*을 일으킨 사례였고, 이번은 반대로 *보존이 끊긴* 사례다). 순서를 바꿀 때는 "이 스텝이 쓰는 파일 중 커밋돼야 하는 게 있나"를 확인한다.

**재발 시 진단 순서**: ① 잡이 success여도 **텔레그램 스텝의 로그를 직접 연다** — `continue-on-error` 스텝은 결론이 항상 success다. `gh run view <id> --log | grep send_telegram`. ② 페이지가 실제로 배포됐는지 먼저 확인(`curl -o /dev/null -w '%{http_code}' <url>` + `briefings-list.json`) — 배포는 됐는데 텔레그램만 실패한 경우와 파이프라인 전체가 죽은 경우는 대응이 완전히 다르다. ③ 배포가 정상이면 정규 잡을 재실행하지 말고 `telegram-resend.yml`을 쓴다 — 재실행은 발행된 페이지를 바꾼다.

### 33. 발행된 브리핑은 삭제하지 않는다 (2026-08-11 결정)

`scripts/prune_briefings.py`(`KEEP_DAYS = 15`)가 3개 브리핑 잡에서 매 거래일 실행되며 15일 넘은 `web/briefings/{date}/` 디렉터리를 `shutil.rmtree`로 지우고 있었다. **스크립트와 3개 워크플로우 스텝을 모두 제거했다 — 앞으로 발행된 브리핑은 영구 보존한다.**

**왜 지우면 안 됐나**: `generate_html.write_sitemap_xml()`이 브리핑 URL을 `sitemap.xml`에 등재하는데(제거 시점 35개), 15일 뒤 그 페이지가 사라져 **검색엔진에 등재해놓고 404를 주는 상태**가 상시 유지됐다. `robots.txt`는 `Allow: /`이고 `base.html:11`도 `index, follow`라 막는 장치가 없었다.

**삭제가 아끼던 것은 git 용량이 아니다.** 브리핑 HTML은 한 번 쓰고 수정되지 않는 파일이라, 삭제해도 blob은 히스토리에 영구히 남는다(현재 `.git` 80MB에 이미 지워진 브리핑들이 포함돼 있다). 즉 prune이 줄이던 것은 체크아웃·배포 크기뿐이었고, 그 규모는 날짜당 약 138KB · 연 34MB로 대가에 비해 미미했다.

- **방지 룰(삭제 로직과 사이트맵은 같은 수명을 가져야 한다)**: 정적 페이지를 지우는 로직을 넣을 때는 **그 URL을 광고하는 곳(sitemap·목록 JSON·내부 링크)도 함께 지우는지** 확인한다. 한쪽만 있으면 404를 능동적으로 생산한다. 반대로 사이트맵에 URL을 추가할 때는 "이 파일이 언젠가 지워지나"를 확인한다.
- **방지 룰(용량 절감 주장은 측정으로 확인한다)**: "오래된 파일을 지워 저장소를 관리한다"는 직관은 **git에서 대체로 틀리다** — 삭제는 히스토리를 줄이지 않는다. 절감 대상이 워킹트리인지 히스토리인지 배포 산출물인지 먼저 구분하고, `du`로 실제 규모를 재고 나서 판단한다.
- **알려진 남은 갭**: 브리핑 목록 UI는 `build_list_context`의 `past_dates[:10]`으로 여전히 최근 10일만 보여준다(§4). 보존된 과거 브리핑은 사이트맵과 직접 URL로만 접근된다 — 목록에서 더 보여줄지는 별도 판단.
- **30일 지난 브리핑은 noindex(2026-11-13 결정)** — 애드센스가 "가치가 별로 없는 콘텐츠"로 거절했을 때(§80) 사이트맵 249개 중 227개가 매일 같은 틀의 짧은 자동 생성 브리핑(본문 750~1,400자)이었다. 지우지 않고 검색 색인에서만 뺀다.
  · `apply_briefing_robots()`가 `<head>`의 robots 메타 한 줄만 바꾼다(발행일에서 `BRIEFING_INDEX_DAYS`=30일 넘으면 `noindex, follow`, 안이면 원래 값). 본문은 그대로다. robots 메타가 없는 7월 초 발행본엔 넣는다.
  · `write_sitemap_xml()` 안에서 돌고, 사이트맵도 같은 판정(`briefing_indexed`)으로 30일 안의 브리핑만 담는다 — 위 방지 룰대로 두 곳의 수명이 같다. 브리핑 잡이 돌 때마다 그날 30일을 넘긴 페이지가 바뀌어 함께 커밋된다(하루 최대 3편).
  · 첫 적용으로 159편이 noindex가 됐고 사이트맵은 249 → 91개. 아카이브(`/briefings/`)·RSS·링크로는 계속 열린다(`follow`).
  · 테스트 `scripts/test_briefing_robots.py`.
- **미복구분**: 2026-06-01 ~ 07-21의 78개 페이지(37개 날짜)가 이 결정 이전에 삭제됐고 git 히스토리에 남아 있다. 복구하려면 그 시기 콘텐츠가 §0 기준을 만족하는지 개별 검증이 필요해 이번 변경에는 포함하지 않았다.

### 34. 형식은 강제로 찍는데 그 형식의 본문이 있는지는 아무도 확인하지 않았다 — 빈 껍데기 섹션 발행 (2026-08-13 실사고, 수정 완료)

**증상**: 2026-08-13 07:27 KST 코스피 예측 브리핑의 근거 섹션이 **통째로 비어서** 나갔다. 발행된 HTML에 `<div class="keynum-grid">` 안이 빈 채로 그대로 들어 있었다(전일 08-12는 같은 자리에 수치 카드 4장 + 종합 결론). 사용자가 "상세 데이터 정보가 없다"고 발견했다.

**근본 원인**: `call_claude`는 그날의 근거 섹션 형식을 랜덤 추첨(`FORMAT_POOL_KOSPI`)해 프롬프트로 지시한 뒤, **응답 내용과 무관하게** 형식을 덮어쓴다.

```python
if chosen_format:
    analysis["analysis_format"] = chosen_format   # 모델이 그 형식으로 답했는지는 확인하지 않는다
```

그날 추첨된 형식은 `keynum`(수치 카드가 본문인 형식)이었는데, 모델은 `num_cards`를 만들지 않고 `split` 형식 모양(`todays_view` + `key_drivers`)으로 응답했다. 그런데도 `keynum`이 찍혔고, `generate_html`이 `keynum` 템플릿을 골라 빈 그리드를 렌더했다.

**피해가 두 배가 된 이유**: `todays_view.html`은 recap/outlook 2단을 **`analysis_format == 'split'`일 때만** 렌더하고, `kospi.html`은 **split이 아닐 때만** 형식별 템플릿을 렌더한다. 즉 형식이 어긋나면 **양쪽 다 빠진다** — 모델이 실제로 만들어둔 recap 3건·outlook 3건이 함께 버려졌다(리플레이 확인: split 렌더 1054자·`<li>` 6개 vs keynum 렌더 298자·0개).

**같은 날 함께 일어난 일 (이쪽은 정상 동작)**: `fetch_news`가 `그라운딩 출처 0건, 신호 ['no_grounding_sources']`로 뉴스 요약을 통째로 폐기했고(§31), 외국계 IB 코멘트도 지수 레벨 이상 후보 1건을 걸러 0건 저장했다. 둘 다 §0·§27 원칙대로 빈 섹션으로 발행됐다. **하지만 수치 카드 소멸은 이 안전장치와 무관하다** — 로그에 `num_cards`는 한 번도 등장하지 않고, 어떤 게이트도 그것을 지우지 않았다. 안전장치가 작동한 날과 결함이 겹쳐 원인이 가려지기 쉬웠다.

**감사 결과**: 최근 14영업일 스냅샷을 전수 검사해 "찍힌 형식의 본문 필드가 실제로 있는지" 확인한 결과 실제 사고는 08-13 하루뿐이었다(07-27·07-30 scenario는 `sc_left_items`/`sc_right_items`가 정상적으로 있었고, 08-06 `split`은 형식별 필드가 없는 형식이라 정상).

**수정** ([validate_analysis.py](../scripts/validate_analysis.py)):
- `FORMAT_BODY_FIELDS` — 형식별 '본문이 담기는 필드' 표. `generate_html.build_*_context()`가 실제로 읽는 키와 1:1로 맞춘다.
- `fix_format_payload_mismatch()` — 찍힌 형식의 본문이 전부 비었으면 `split`으로 내려앉히고 교정 로그를 남긴다. **내용은 온전한데 포장만 어긋난 것이므로 발행을 막지 않는다** — §0은 "짧거나 섹션이 비는 것은 감수하되 틀린 것은 감수하지 않는다"이고, 여기서 틀린 것은 없다. 오히려 내려앉히면 버려질 뻔한 recap/outlook 본문이 살아난다.
- 다만 **내려앉힐 내용조차 없으면**(`todays_view.recap`·`outlook`·`key_drivers` 전부 없음) 빈 브리핑이 나가므로 그때는 `blocks`에 넣어 발행을 차단한다.
- 미등록 형식은 판단 근거가 없으므로 조용히 통과시키지 않고 경고를 남긴다.
- 검증 본체에서 **다른 교정보다 먼저** 호출한다 — 이후 단계가 실제로 렌더될 필드를 대상으로 검사해야 한다.
- 테스트 `scripts/test_format_payload_mismatch.py`(10) — 실사고 리플레이 + 형식별 검출 + 차단 조건 + **로테이션 풀 전 형식이 표에 등록됐는지 확인하는 회귀 가드** 포함.

- **방지 룰(강제로 찍는 값은 그 전제가 성립하는지 함께 확인한다)**: LLM 응답에 코드가 필드를 덮어쓸 때는 "모델이 실제로 그렇게 답했는가"를 반드시 함께 검사한다. 덮어쓰기는 **불일치를 고치는 게 아니라 감춘다** — 형식 이름과 본문이 어긋난 채로 굳어져, 잡은 success·페이지는 200·아무도 모르는 상태가 된다(§20·§32와 같은 무음 실패 계열).
- **방지 룰(빈 컨테이너를 렌더하지 않는다)**: "데이터가 없으면 비운다"는 **섹션을 생략한다**는 뜻이지 **빈 껍데기를 그린다**는 뜻이 아니다. 반복 렌더 블록(`{% for %}`)을 템플릿에 넣을 때는 컬렉션이 비었을 때 무엇이 그려지는지 확인하고, 바깥 컨테이너까지 `{% if %}`로 감싼다.
- **방지 룰(한 값이 두 곳의 렌더를 동시에 가른다면 그 값은 검증 대상이다)**: `analysis_format`은 형식별 템플릿 선택과 `todays_view`의 2단 렌더 여부를 **동시에** 결정한다. 이런 값이 틀리면 피해가 한 섹션에 그치지 않는다. 분기 키로 쓰이는 필드는 값의 유효성뿐 아니라 **그 값이 요구하는 데이터가 있는지**까지 게이트한다.
- **재발 시 진단 순서**: ① 발행된 HTML에서 빈 컨테이너(`grid`·`wrap` 클래스 안이 공백)를 grep — 있으면 형식↔본문 불일치를 의심한다. ② `web/briefings/{date}/kospi/analysis_snapshot.json`의 `analysis_format`과 그 형식이 요구하는 필드가 실제로 있는지 대조한다. ③ 잡 로그에서 그 필드명을 grep — **한 번도 안 나오면 게이트가 지운 게 아니라 모델이 애초에 안 만든 것**이다(게이트가 지웠다면 반드시 교정 로그가 남는다). ④ 같은 날 다른 안전장치(뉴스 폐기 등)가 작동했더라도 그것과 혼동하지 말 것 — 로그에서 각각의 원인을 따로 확인한다.

### 35. 지난 장 복기 문장이 단어 단위로 쪼개져 보임 — flex li의 직접 자식이 여러 개일 때 (2026-08-18 실사고, 수정 완료)

**증상**: 2026-08-18 07:27 KST 코스피 예측 브리핑의 "지난 장 복기"(recap) 목록이 단어 단위로 쪼개져 세로로 나열됐다. "메모리 반도체 ETF(DRAM)가"가 "메모리" / "반도체" / "ETF(DRAM)" / "가"로 각각 한 줄씩 차지하며 좁은 칸에서 줄바꿈됐고, 그 사이사이 굵은 수치(`+6.49%`)도 별도의 좁은 칸으로 떨어져 나왔다. 사용자가 "페이지가 깨져 보인다"고 보고했다. 같은 카드의 "오늘 볼 것"(outlook) 목록은 정상이었다.

**근본 원인**: `.tv-col li{display:flex;gap:8px}`(불릿 `::before` + 텍스트 한 덩어리를 나란히 놓기 위한 규칙)가 recap `<li>`에는 텍스트와 `<b>{{...}}</b>` 태그가 **직접 자식**으로 들어 있는 상태에서 적용됐다.

```html
<!-- recap (버그) -->
<li>메모리 반도체 ETF(DRAM)가 <b>+6.49%</b>, 한국 증시 추종 ETF(EWY)가 <b>+3.94%</b> 폭등하며...</li>

<!-- outlook (정상) -->
<li><span><span class="tv-tag ...">관전</span>휴장 전날 외국인이 <b>3,038억원</b> 순매수했던...</span></li>
```

CSS flex 컨테이너의 자식은 (생성된 `::before` 포함) 각각 별도 flex item으로 취급되고, **인라인 요소(`<b>`)가 flex 컨테이너의 직접 자식이면 강제로 블록 레벨 flex item으로 승격**되며, 그 사이의 텍스트 조각(text node run)도 각각 **익명 flex item**이 된다. 즉 위 recap `<li>`는 `::before`(불릿) + 텍스트1 + `<b>`(+6.49%) + 텍스트2 + `<b>`(+3.94%) + 텍스트3, 총 6개의 flex item으로 쪼개졌다. `flex-shrink` 기본값이 1이라 컨테이너 폭(약 400px)에 맞춰 6개 item이 균등하게 짜부라지고, 각 item의 텍스트가 그 좁은 폭 안에서 다시 줄바꿈되면서 "단어가 세로로 나열된 것처럼" 보였다.

outlook `<li>`는 처음부터 전체 내용을 `<span>` 하나로 감싸고 있어(`<li><span>...</span></li>`) flex item이 **`::before` + `<span>` 단 2개**뿐이었다. `<span>` 내부의 `<b>`는 flex 컨테이너의 직접 자식이 아니므로 정상적인 인라인 흐름을 따라 문장이 그대로 렌더됐다 — 같은 클래스(`.tv-col li`)를 쓰면서도 마크업 구조 차이 하나로 한쪽만 깨진 것이다.

**수정** ([todays_view.html](../scripts/templates/sections/todays_view.html)): recap `<li>`도 outlook과 동일하게 내용 전체를 `<span>`으로 감쌌다.

```html
<li><span>{{ r.text | safe }}</span></li>
```

CSS는 건드리지 않았다 — `.tv-col li{display:flex}` 규칙 자체는 불릿·텍스트 2분할 레이아웃 의도대로 정상이고, 문제는 그 레이아웃이 기대하는 "직접 자식은 1개"라는 전제를 recap 템플릿만 어긴 것이었다.

**동일 패턴 감사**: `grep`으로 `<li>{{ ... }}</li>`(직접 자식, span 미포함) 형태의 템플릿을 전수 확인했다. `sector_focus.html`·`us_linked_story.html`도 같은 형태였지만, 그 목록이 속한 `.reason-block ul`은 **`<ul>` 자체가 `display:flex;flex-direction:column`**이라 `<li>` 하나하나가 이미 온전한 flex item이고(내부의 `<b>`는 flex 컨테이너의 직접 자식이 아니므로 무관), 문제가 재현되지 않는다. `li{display:flex}`(스타일리스트 자신이 flex 컨테이너인 경우)는 스타일시트 전체에서 `.tv-col li` 하나뿐이었다.

- **방지 룰(flex 컨테이너에 인라인 마크업을 직접 넣지 않는다)**: `display:flex`를 리스트 아이템(`li`) 자체에 걸어 "불릿 + 텍스트"를 배치하는 패턴을 쓸 때는, 그 li의 자식이 **항상 정확히 텍스트 파트 1개**여야 한다. 텍스트 안에 `<b>`·`<a>` 등 인라인 강조 태그가 들어갈 여지가 있다면(이 프로젝트는 수치 강조에 `<b>`를 광범위하게 쓴다) 반드시 `<span>`으로 감싸 li의 직접 자식을 1개로 고정한다. 이 프로젝트에서 `<b>` 태그가 없는 문장으로 먼저 만들어지고 나중에 수치 강조가 추가되는 템플릿이 있다면(recap이 그랬을 가능성이 높다), CSS가 처음엔 우연히 동작하다가 내용에 `<b>`가 섞이는 순간 조용히 깨진다.
- **방지 룰(같은 CSS 클래스를 쓰는 형제 요소를 서로 대조한다)**: `.tv-col li`처럼 여러 곳에서 재사용되는 클래스가 있고 그중 일부만 깨졌다면, 정상 동작하는 다른 인스턴스(이번엔 outlook)의 마크업과 **구조를 직접 대조**하는 것이 가장 빠른 진단이다. 클래스가 같으므로 CSS는 범인이 아니고, HTML 구조 차이를 찾으면 된다.
- **재발 시 진단 순서**: ① 문제 요소의 `getComputedStyle().display`를 확인해 `flex`/`grid` 등 자식을 개별 아이템으로 다루는 레이아웃인지 본다. ② 그렇다면 그 요소의 **직접 자식 개수**를 세어본다 — 인라인 태그(`<b>`·`<a>`)나 텍스트 노드가 여러 개 섞여 있으면 그 수만큼 flex item으로 쪼개진다. ③ 같은 클래스를 쓰는 다른 인스턴스가 정상이라면 그 마크업과 자식 구조를 대조한다. ④ 고칠 때는 CSS를 바꾸기 전에 "내용 전체를 감싸는 래퍼 하나만 자식으로 두면 되는가"를 먼저 검토한다 — 레이아웃 의도(불릿+텍스트 2분할)를 지키면서 구조만 맞추는 것이 가장 안전한 수정이다.

### 36. 종목 상세 페이지를 3+10종목으로 축소 — 랭킹·섹터 유니버스는 46종목 유지 (2026-08-19 결정)

> **2026-10-26: 종목 상세 페이지를 전부 없앴다(§69).** 아래는 축소 당시 기록이다 — `STOCK_PAGES`·`DETAIL_PAGE_CODES`·`detail_page` 존재 게이트는 더 이상 없다.

**요청**: 종목 상세 페이지(`/stocks/{code}/`)를 삼성전자(005930)·현대차(005380)·SK하이닉스(000660) + "밤사이 미국 반도체 시황" 박스 종목(미국 10개 페이지 전부, `web/stocks/us/*`)만 남기고 나머지 한국 종목 43개는 제거. 단 종목 시그널 허브(`/stocks/`)의 랭킹·섹터 브라우저·특이신호는 계속 46종목 전체를 스캔·표시하되, 그중 상세 페이지가 없는 종목은 **클릭 불가(존재-게이트)**로만 처리 — 데이터 유니버스 자체는 줄이지 않는다.

**핵심 발견 — `stocks.json`이 다목적 파일**: 처음엔 `scripts/config/stocks.json`(46개)을 3개로 트리밍하려 했으나, 이 파일이 `scripts/fetch_movers_why.py`("코스피 주도주" 뉴스 근거 수집)의 종목 유니버스로도 쓰이고 있어 그대로 줄이면 그 기능까지 조용히 축소되는 부작용이 있었다. `stock_universe.json`(섹터·랭킹용, 46개)과 `stocks.json`(상세 페이지 생성 대상, 이번에 3개로)은 겉보기엔 같은 46개 코드 집합이지만 **서로 다른 파일이고 서로 다른 소비자**를 갖는다.

**해법 — 항목을 지우지 않고 `detail_page` 플래그로 분리**: `stocks.json`의 46개 항목은 그대로 두고, 각 항목에 `"detail_page": true/false`만 추가했다. `fetch_movers_why.py`는 이 필드를 무시하고 계속 46개 전체를 스캔한다. `generate_html.py`의 `build_all_stocks()`·`build_sector_pages()`, `verify_publish_gate.py`의 `expected_pages()`는 `detail_page: true`인 항목만 대상으로 삼도록 필터를 추가했다.

**기존 존재-게이트 패턴을 확장**: `detail.html`의 KR 피어 섹션(`p.linked`)과 `_pick_detail_url()`(브리핑 종목 픽)은 이미 "파일이 실제로 있을 때만 링크"하는 패턴이 구현돼 있었다. 이번에 같은 패턴을 두 곳에 새로 적용했다.
- `stock_sector.html`/`build_sector_pages()` — 섹터 카드에 `linked` 플래그 추가, `{% if s.linked %}<a>{% else %}<div>{% endif %}`
- `web/assets/main.js`의 브리핑 사이드바 "오늘의 특이 신호" 위젯 — `/api/signals`가 46종목 전체를 스캔해 무조건 `<a href>`로 링크하던 것을, `sidebarSignalRowHtml()`을 최상위로 끌어올려 `DETAIL_PAGE_CODES`(keep-list) 존재-게이트를 적용. 테스트 가능하도록 `window.__dsTestables`에 노출.
- `web/assets/stocks-home.js`의 `STOCK_PAGES` — 기존엔 스냅샷 로드 후 `_ks.forEach(c => STOCK_PAGES[c]=1)`로 46종목 전부를 "페이지 있음"으로 잘못 넓히고 있었다(예전엔 stocks.json=stock_universe.json이라 안전했지만 이번에 갈라지며 위험해짐). 이 broadening을 제거해 초기값(keep-list 3개)이 그대로 유지되게 했다. 토스트 문구도 "준비 중"(일시적 뉘앙스) → "상세 페이지를 제공하지 않아요"(영구적 사실)로 수정.

**프론트 keep-list가 두 곳에 하드코딩됨**: `stocks-home.js`의 `STOCK_PAGES`와 `main.js`의 `DETAIL_PAGE_CODES`는 둘 다 `{'005930','000660','005380'}`을 직접 하드코딩한다. 서버가 `stocks.json`을 클라이언트에 노출하지 않으므로 불가피한 선택이었다 — **`stocks.json`의 `detail_page` 필드를 바꿀 때는 이 두 JS 상수도 반드시 함께 맞춰야 한다.** 어긋나면 존재하지 않는 페이지로 링크하거나(과다 링크), 실제로 있는 페이지를 링크 안 하는(과소 링크) 조용한 불일치가 생긴다.

**로컬 stale 데이터로 재생성하지 않고 surgical edit**: 작업 시점 로컬 `web/data/stocks-snapshot.json`이 5일 전(08-14) 데이터였다(§23·§28 계열 위험 — 로컬에서 `generate_html.py --stocks/--sectors`를 그대로 돌리면 라이브 페이지의 가격·등락률을 5일 지난 값으로 덮어쓸 뻔했다). 대신 `origin/main`에서 최신 3개 상세 페이지·8개 섹터 페이지 HTML을 가져와, 제거 대상 종목을 가리키는 `<a>` 태그만 정규식으로 `<div>`로 치환하는 방식(peer 3건, 섹터 카드 43건)으로 정정했다. 가격·스파크라인 등 실측 수치는 한 글자도 건드리지 않았다(diff로 확인). sitemap.xml만 `generate_html.py --write-list-only`(가격 데이터를 읽지 않는 유일한 플래그)로 안전하게 재생성해 3(KR)+10(US)+8(섹터)로 정리했다.

**Fast-forward 충돌**: 작업 중 로컬 브랜치가 origin보다 29커밋 뒤처져 있어(자동 발행 커밋들), stash 후 pull하면서 8개 섹터 페이지에 병합 충돌이 났다. 자동 3-way 병합을 신뢰하지 않고, `origin/main`에서 다시 최신 파일을 받아 unlink 스크립트를 처음부터 재실행하는 방식으로 정리했다(이 프로젝트에서 반복적으로 강조되는 "실측 데이터가 걸린 병합은 자동 병합 결과를 신뢰하지 말고 소스에서 재현할 것" 원칙과 동일).

**의도적으로 받아들인 남은 갭**:
- **이미 발행된 과거 브리핑의 종목 픽 링크는 소급 수정하지 않는다.** `_pick_detail_url()`은 생성 시점에 파일 존재를 확인하므로, 이번에 제거한 43종목이 과거 어느 브리핑에서 픽으로 뽑혔을 때는 그 시점엔 상세 페이지가 있어 링크가 걸렸다. 지금 그 페이지를 지웠으니 그 과거 브리핑들의 링크는 죽은 링크가 된다. §23·§28 선례대로 발행된 브리핑은 재생성하지 않는다 — 새로 발행되는 브리핑부터는 `_pick_detail_url()`이 자동으로 안전하게 링크를 생략한다.
- **`#etf-detail`류의 완전 고립된 죽은 화면과는 다른 층위**: 이번 43종목은 "링크는 없지만 랭킹·섹터·특이신호에는 계속 나타나는" 상태다 — 완전히 안 보이는 게 아니라 "보이지만 못 들어가는" 상태로 남는다. 이게 사용자가 명시적으로 선택한 방향(Q1 답변)이다.

- **방지 룰(설정 파일의 다목적성을 먼저 확인한다)**: 설정 파일 하나를 줄이거나 지우기 전에 그 파일을 읽는 **모든** 소비자를 grep으로 확인한다. 이번에 `stocks.json`이 상세 페이지 생성과 뉴스 근거 수집 두 기능에 동시에 쓰이는 걸 뒤늦게 발견했다 — 처음 계획대로 그냥 항목을 지웠다면 `fetch_movers_why.py`의 스캔 범위가 조용히 줄어드는 부작용이 났을 것이다.
- **방지 룰(존재-게이트가 있는 곳과 없는 곳을 전수 확인한다)**: "생성 대상을 줄인다"는 변경은 반드시 "그 대상으로 링크하는 모든 지점"의 존재-게이트 여부를 먼저 감사해야 한다. 이미 게이트가 있는 곳(피어 섹션, 종목 픽)은 안전하지만, 없는 곳(섹터 카드, 사이드바 위젯, 프론트 `STOCK_PAGES`의 과다 확장)은 페이지 삭제와 동시에 즉시 죽은 링크를 만든다.
- **재발 시 진단 순서**: ① 어느 종목의 상세 페이지가 있어야 하는지는 `scripts/config/stocks.json`의 `detail_page` 필드가 정본이다. ② 프론트에서 링크가 안 걸리는데 있어야 할 종목이면 `stocks-home.js`의 `STOCK_PAGES`·`main.js`의 `DETAIL_PAGE_CODES`가 `stocks.json`과 동기화됐는지 확인. ③ 섹터 페이지·상세 페이지 카드가 죽은 링크를 걸고 있으면 `build_sector_pages()`/`build_all_stocks()`의 `linked` 계산이 최신 `detail_page` 값을 반영해 재생성됐는지 확인(다음 마감 배치 전이면 아직 반영 전일 수 있다).

### 37. 코스피 아침 브리핑 2회 미발행 — 최상급 주장 차단 + 차단 알림 자체가 400으로 실패 (2026-08-26 실사고, 수정 완료)

**증상**: 2026-08-26 07:25 KST 코스피 예측 브리핑이 발행되지 않았다. 잡은 "실패"로 끝났지만
아무도 몰랐고, 사용자가 오전에 직접 발견했다. 2026-08-24에도 같은 이유로 차단됐는데 그때는
재실행으로 넘어가 사고가 드러나지 않았다.

**차단 사유(게이트는 정상 동작)**: 분석 본문이 "S&P500이 사상 최고 수준을 다시 확인했고"라고
썼는데 실측은 7,677로 52주 고점 7,799 대비 **-1.6%**였다. §28 `validate_index_superlatives()`가
잡아 스칼라 산문이므로 발행을 차단했다 — 설계대로다. 문제는 왜 모델이 그 주장을 했는지,
그리고 왜 차단 사실이 아무에게도 전달되지 않았는지다.

**근본 원인 세 겹**:

1. **모델에게 판단 근거가 없었다.** 프롬프트에 들어가는 지수 데이터는 가격과 등락률뿐이라,
   "+0.32% 상승"에서 "사상 최고"로 넘어가는 비약을 막을 실측이 하나도 없었다. `get_ticker_full()`이
   이미 1년치 일봉을 읽고 있어 52주 고·저는 **추가 비용 0**으로 낼 수 있었는데 쓰지 않고 있었다.
2. **차단 알림이 자기 서식 때문에 죽었다.** `send_admin_alert()`가 `parse_mode=HTML`로 보내는데,
   차단 사유 문자열에는 **모델이 쓴 산문이 그대로** 들어간다. 그 산문에 `<b>` 태그가 섞이고
   길이 제한으로 잘리면 텔레그램이 `HTTP 400 Bad Request`로 거절한다. 로그에
   `[validate] 관리자 알림 실패: HTTP Error 400` 한 줄만 남고 끝났다 — **가장 중요한 알림이
   가장 확실하게 실패하는 구조**였다(차단 사유에 산문이 들어갈수록 400 확률이 올라간다).
3. **뉴스가 매일 0건이라 모델이 시장 데이터만으로 서사를 지어낸다.** `fetch_news`가
   `그라운딩 출처 0건 → 뉴스 요약 전체 폐기`를 **최근 조사한 8영업일 전부**에서 기록했다
   (§31이 지목한 무출처 수집 구조가 지금 100% 실패 중이다). 뉴스가 없으면 모델은 지수 등락률
   같은 얇은 근거 위에 관점을 세우게 되고, 그만큼 최상급 같은 과장으로 새기 쉽다.

**수정**:
- `fetch_data.get_ticker_full()` — `high_52w`·`low_52w`·`pct_from_52w_high/low` 추가(1년치를
  이미 읽으므로 추가 조회 없음). 코스피 페이로드에 `index_52w`(S&P500·나스닥·다우·SOX) 노출.
- `call_claude._index_position_directive()` — 각 지수가 52주 고·저 대비 어디인지와
  "최상급은 52주 고점의 99% 이상일 때만"을 프롬프트에 명시(§24·§29의 데이터 기반 지시 주입 패턴).
  **임계 1%는 게이트의 `high_52w * 0.99`와 같은 값으로 고정**했다 — 어긋나면 프롬프트가 허용한
  표현을 게이트가 막는 모순이 생긴다. 테스트가 두 값을 함께 잡는다.
- `send_admin_alert()` — HTML 실패 시 **평문으로 한 번 더** 보내고, 실패 시 텔레그램이 준
  사유 본문을 로그에 남긴다. 호출부는 차단 사유를 `html.escape`한다.
- 테스트: `test_index_position_directive.py`(7), `test_admin_alert_fallback.py`(5).

**장 시작 후 재생성 — `DS_PIN_SESSION_DATE`**: 이번 정정은 09:35 KST(개장 후)에 돌렸는데,
그대로 재실행하면 `fetch_data`·`validate_analysis`가 **당일 진행 중인 미완성 일봉**을 최신값으로
잡는다(실측 확인: 오늘 캔들 거래량이 전일의 1/6). 07:25 발행 시점엔 한국·아시아 시장이 닫혀
있으므로 그 전제를 재현하는 pin을 넣었다. `daily_report.yml`의 `pin_session_date` 입력 →
`DS_PIN_SESSION_DATE` → 그 날짜 이후 한국·아시아 데이터를 아직 없는 것으로 취급한다.
**미국·선물·환율은 07:25에도 이미 열려 있었으므로 제외한다** — 전부 일괄로 되돌리면 오히려
07:25 상태와 멀어진다. 정정 결과 픽 4종목 가격이 전부 08-25 종가와 정확히 일치함을 확인했다.

- **방지 룰(게이트가 막는 표현은 프롬프트에서 먼저 막는다)**: 검증 게이트를 추가할 때는 그
  게이트가 판정에 쓰는 **실측을 모델에게도 준다**. 근거 없이 "쓰지 마라"만 지시하면 모델은
  자기가 아는 얕은 신호로 판단해 같은 실수를 반복한다. 게이트 임계와 프롬프트 임계는 반드시
  같은 값이어야 하고, 두 값을 함께 고정하는 테스트를 둔다.
- **방지 룰(알림은 자기 서식 때문에 죽으면 안 된다)**: 실패를 알리는 경로에 **모델·사용자가
  만든 문자열을 서식 있는 채로 실어 보내지 않는다.** 이스케이프하고, 그래도 실패하면 서식을
  포기하고 평문으로 보낸다. 알림 실패는 조용하고, 조용한 실패는 사고를 하루 늦춘다(§32).
- **방지 룰(발행 차단은 "성공적으로 막았다"가 아니라 "오늘 브리핑이 없다"이다)**: 게이트가
  정상 작동해 차단한 날은 **구독자에게 아무것도 나가지 않은 날**이다. 차단 자체는 옳지만
  거기서 끝내면 안 된다 — 왜 모델이 그 주장을 했는지를 그날 안에 고치지 않으면 다음 날 똑같이
  막힌다(08-24 → 08-26 이틀 만에 재발했다).
- **알려진 미해결**: (a) `fetch_news` 그라운딩 출처가 매일 0건이라 코스피 아침 브리핑이 사실상
  뉴스 없이 나가고 있다 — §31이 처방한 "문서를 먼저 가져오고 LLM은 고르고 요약만" 구조 전환이
  필요하다. (b) ~~같은 종목·같은 날짜의 일봉 종가가 **토스와 네이버에서 최대 4% 어긋난다**~~ → **§48에서 원인 확정·해결(토스 일봉이 공식 종가가 아님)**
  (삼성전자 08-21 토스 270,000 vs 네이버 281,500). 실측 1순위와 폴백이 서로 다른 값을 주는
  것은 §0 정면 위반이므로 별도 조사가 필요하다. (c) `_closes_from_toss_candles()`가 거래량을
  `tradingVolume` 키로 찾는데 토스 실제 응답은 `volume`이라, `vol_mult`가 항상 비어 있다.

### 38. 뉴스 수집이 매일 0건이던 진짜 이유 — JSON 스키마 압박이 검색 자체를 막았다 (2026-08-26, 수정 완료)

**증상**: `fetch_news`가 조사한 8영업일 **전부** `그라운딩 출처 0건 → 뉴스 요약 전체 폐기`였다.
§31이 "출처가 몇 건 붙었는지 로그에 남기라"고 해서 그 사실은 보이고 있었지만, 원인이
API 장애인지 키 문제인지 모델 문제인지는 확인된 적이 없었다. 그 사이 코스피 아침 브리핑은
**매일 뉴스 없이** 나갔고, 얇은 근거 위에 관점을 세우다 §37(최상급 주장으로 발행 차단)이 났다.

**원인 — API도 키도 정상이었다.** 실측으로 좁혔다.

| 조건 | 검색 쿼리 | 출처 |
| --- | --- | --- |
| 짧은 프롬프트 · 산문 출력 | 2건 | **5건** |
| 짧은 프롬프트 · "JSON만 출력" | 2건 | **0건** |
| 프로덕션 프롬프트(4,038자) · flash-lite | **0건** | 0건 |
| 프로덕션 프롬프트 · flash | 13건 | 0건 |
| "검색 의무" 프리픽스만 추가 | **0건** (2회 모두) | 0건 |
| **출력 형식 지시를 무시하라고 명시** | **4~18건** | **4~17건** (3타입×2회 전부) |

두 가지가 겹쳐 있었다. ① `gemini-2.5-flash-lite`는 4,000자짜리 엄격한 JSON 스키마를 받으면
이걸 검색 과제가 아니라 **서식 채우기 과제**로 처리해 도구를 아예 호출하지 않는다
(`web_search_queries` 0건, 2회 반복 동일). 그러면서 587~625토큰을 기억만으로 생성한다 —
실제 응답에 `"(구체적인 수치는 검색 결과에 따라 추가)"` 라는 **슬롯 문구가 그대로** 남아
있었다. ② 검색을 하더라도 JSON 덩어리로 출력하면 인용이 붙을 텍스트 구간이 없어
`grounding_chunks`가 0으로 나온다.

**결정적으로, "반드시 검색하라"는 지시만 앞에 붙이는 건 효과가 없었다**(2회 모두 0건).
작동 요인은 지시가 아니라 **형식 압박을 걷어내는 것**이었다.

**수정 — 수집을 2단계로 분리**:
- **1단계(검색)**: `_search_stage()`. 기존 프롬프트를 그대로 쓰되 앞에 "이 지침의 출력 형식
  지시는 이번 단계에서 전부 무시한다"를 붙여 스키마를 겨냥하지 않게 만든다. **출처는 여기서만
  붙는다.** 프롬프트 본문은 타입별로 하나뿐인 `PROMPT_MAP`을 그대로 재사용한다 — 검색용
  프롬프트를 따로 두면 두 벌이 갈라져 한쪽만 고쳐지는 §29 패턴이 재발한다.
- **2단계(정형화)**: `_structure_stage()`. 1단계 산문만 근거로 JSON을 만든다. **검색 도구를
  주지 않는다** — 남겨두면 정형화 중 새로 검색해 1단계에서 잰 출처 수와 본문이 서로 다른
  것을 가리키게 된다.
- **그라운딩 판정은 1단계 측정치로 한다.** 2단계 응답에는 도구가 없어 항상 0건이므로 측정
  지점이 밀리면 매일 100% 폐기로 되돌아간다(§31 "게이트 앞뒤" 교훈의 재적용).
- 출처 매체명을 `grounding_sources`로 **파일에 남긴다**. 로그는 지나가지만 파일은 남는다 —
  무출처 생성이 석 달간 검증되지 않은 게 이 한 줄이 없어서였다. URI는 만료되는 임시
  리다이렉트라 담지 않는다(§11).
- 기존 게이트(§22·§25·§27·§28·§31)는 하나도 완화하지 않았다. 출처 0건 단독 폐기도 그대로다.

**실측 검증**: 실제 API로 `fetch_and_summarize("kospi")` 전 구간 실행 → 출처 13건
(chosun.com·yna.co.kr·dealsite.co.kr 등), 폐기 신호 없음, 뉴스 정상 통과. 그런데도 본문에
"나스닥 0.77% 하락"이 섞였고(실측 +0.66%), §27 실측 대조 게이트가 **그 두 항목만 정확히
제거**하고 나머지는 통과시키는 것까지 확인했다. 테스트 12건(`test_two_stage_news.py`).

- **방지 룰(도구를 쓰게 하려면 형식을 비워둔다)**: LLM에게 "검색해서 정해진 스키마로 내라"를
  한 번에 시키면 작은 모델은 스키마를 먼저 만족시키고 도구를 건너뛴다. **도구 사용과 형식
  준수는 다른 호출로 나눈다.** "반드시 도구를 써라"는 지시로는 못 고친다 — 실측으로 확인됐다.
- **방지 룰(신호가 0이면 원인을 좁히기 전엔 아무것도 모른다)**: `no_grounding_sources`는
  "검색을 안 했다"와 "검색했지만 출처가 안 붙었다"를 **구분하지 못한다.** 두 원인은 처방이
  정반대다(전자는 프롬프트, 후자는 출력 형식). 게이트 신호를 만들 때는 그 신호가 **어떤
  원인들을 뭉뚱그리는지**를 함께 적고, 뭉뚱그린 채로 오래 두지 않는다.
- **방지 룰(API가 도는 것과 그라운딩이 되는 것은 다르다)**: 응답이 200으로 오고 JSON이 파싱돼도
  그 내용이 검색에서 왔다는 보장은 없다. `web_search_queries`와 `grounding_chunks`를 **둘 다**
  본다 — 전자가 0이면 검색 자체를 안 한 것이고, 전자만 있고 후자가 0이면 근거가 안 붙은 것이다.
- **남은 목표**: 이건 §31이 처방한 **RSS 우선 수집**(문서를 먼저 가져오고 LLM은 고르고 요약만)
  으로 가는 징검다리다. 같은 저장소의 `fetch_news_live.py`·`fetch_ib_korea_views.py`가 이미
  그 방식이고 둘 다 실제 원문 URL을 갖는다. 2단계 분리는 출처를 되살렸을 뿐, 날짜·수치가
  기사에서 그대로 오는 구조는 아니다 — 여전히 §27 게이트가 틀린 수치를 걸러내야 한다.

### 39. 브리핑 사이드바 '시장 지표' — VIX + 공포·탐욕 지수 2개 (2026-08-31 결정)

코스피·미국 브리핑 사이드바의 `시장 지표` 패널을 **VIX**와 **공포·탐욕 지수(CNN Fear &
Greed Index)** 두 항목만 남기도록 축소했다. 나스닥·필라델피아 반도체·나스닥100 선물 행은
화면에서 제거 — 이 패널의 역할을 '지수 시세'가 아니라 '투자 심리'로 고정한 것이다.

**수집은 줄이지 않았다.** `market_data_js`의 `nasdaq`·`sox`·`nq`는 그대로 수집한다 —
`call_claude` 프롬프트와 '지금 코스피' 밴드 등이 계속 소비하기 때문이다. **화면에서 뺀다고
수집까지 같이 줄이지 말 것**(§36에서 `stocks.json`을 줄이려다 `fetch_movers_why`의 스캔
범위가 조용히 축소될 뻔한 것과 같은 함정 — 설정·데이터의 소비자를 먼저 전수 확인한다).

**공포·탐욕 지수 데이터 소스 — `production.dataviz.cnn.io`가 정본이다.** 2026-06-03에
제거된 옛 구현은 `api.alternative.me/fng/`를 호출하면서 docstring엔 "CNN Fear & Greed
Index"라고 적어놨다. **그건 암호화폐 심리 지수**라 라벨과 실데이터가 다른 §0 위반 상태였고,
그래서 지표 자체가 통째로 제거됐다. 지금 표시하는 정의("투자자 심리를 0~100으로 계량화한
시장 심리 지표")는 CNN 지수의 정의다 — **alternative.me로 되돌아가지 말 것.**

**러너 수집 가능 여부는 실측으로 확인했다** (일회성 워크플로우, 확인 후 삭제):

| 조건 | 결과 |
| --- | --- |
| 러너 위치 | Chicago · AS8075 Microsoft(Azure) — 미국 데이터센터 IP |
| 브라우저 헤더 있음 | **HTTP 200**, 로컬(한국 IP)과 동일한 값 |
| 헤더 없음 (대조군) | **HTTP 418** |

→ `get_fear_greed()`의 `User-Agent`·`Accept`·`Referer` **헤더 3줄은 필수다.** 지우면 418로
조용히 실패하고 행만 사라진다. 로컬에서 되는 것과 러너에서 되는 것은 다른 문제이므로,
외부 API를 새로 붙일 때는 **러너에서 한 번 직접 호출해보고** 붙인다.

**표시 규칙 — 공포·탐욕은 반원 다이얼, VIX는 그 아래 한 줄.**
프로토타입 4안(행+뱃지 / 구간 게이지 / 2열 카드 / 다이얼)을 실측값으로 그려 비교한 뒤
다이얼안으로 결정했다([2026-08-31-sidebar-sentiment-variants.html](prototypes/2026-08-31-sidebar-sentiment-variants.html)).
두 지표의 위계가 갈리고 세로 공간을 더 쓰는 것은 알고 받아들인 트레이드오프다 — 심리 지표는
"지금 어느 구간인가"가 핵심인데 숫자만으로는 그게 전달되지 않는다.

- 다이얼 아치는 반지름 82 · 중심 (100,100) **고정 좌표**라 템플릿에 상수로 둔다. 구간 경계는
  25/45/55/75점. `build_fng_dial()`은 **바늘 각도만** 계산한다 — `(점수−50)×1.8`
  (0점=−90°, 50점=0°, 100점=+90°). 좌표를 손대려면 이 각도 공식과 함께 고쳐야 한다.
- **양 끝이 모두 빨강인 것은 의도**다 — 공포뿐 아니라 탐욕(과열)도 위험 구간이다.
  안쪽=노랑, 중립=초록. 바늘·점수는 `var(--ink)`라 다크 모드에서 자동으로 뒤집힌다.
- 전일 대비는 %가 아니라 **포인트 차이**(`전일 58.2 · -3.7p`). 0~100 점수라 등락률은 의미가
  없다. `prev_close`가 없으면 `0.0p`로 채우지 않고 줄 자체를 비운다(보합이라는 틀린 주장 방지).
  이 줄은 빨강·파랑으로 칠하지 않는다 — 점수 상승을 "시장이 올랐다"로 오독하게 된다.
- **표시상 0.0p가 되는 구간(`|차이| < 0.05`)도 같은 이유로 비운다** — 2026-08-31 첫 발행에서
  확인된 구조적 결함이다. CNN은 미국 정규장이 열리기 **전에** 직전 종가를 `previous_close`로
  넘기는데 새 세션 값은 아직 없어 `score`와 `previous_close`가 **완전히 같아진다**. 미국
  브리핑은 21:15 KST(= 프리마켓)에 나가므로 이 구간에 항상 걸려, 비우지 않으면 **매일**
  `+0.0p`가 찍힌다. 소수 13자리가 우연히 일치할 일은 없으므로 이 조건은 사실상 "아직 갱신
  안 됨"만 잡는다. 코스피 아침(07:25 = 18:25 ET, 미국 마감 후)은 이 구간에 걸리지 않는다.
- **CNN `timestamp`는 데이터 시점이 아니라 조회 시점일 수 있다.** 롤오버 구간에서 값은 직전
  세션 것인데 `timestamp`는 현재 시각으로 찍힌다 — 그래서 `_fng_is_fresh()`의 신선도 게이트는
  "수집이 죽었나"는 잡아도 "값이 새 세션으로 갱신됐나"는 판별하지 못한다. 두 질문을 혼동하지 말 것.
- 라벨은 CNN이 준 `rating`을 우선 쓰고, 없거나 모르는 값일 때만 점수 구간으로 되돌린다 —
  경계값(45·55·75)에서 CNN 표기와 어긋나지 않게.
- VIX 행은 기존 `vix-badge` 팔레트를 그대로 쓴다(안정/보통/경계/불안/극단). 건드리지 않았다.
- `_fng_is_fresh()` 신선도 게이트 — `asof`가 5일보다 오래되면 표시하지 않고 경고를 남긴다
  (3일 연휴+주말 버퍼). 수집이 죽었을 때 낡은 점수가 계속 진짜처럼 보이는 것을 막는다(§20).
  게이트는 `build_fng_dial()` 안에 있다 — 다이얼 경로가 이 게이트를 우회하지 않는지 테스트가 지킨다.
- 두 지표가 **모두** 없으면 패널 자체가 사라진다(`kospi.html`·`us.html`의
  `{% if market_items or fng_dial %}`). 다이얼만·VIX만 있어도 정상 렌더된다.

**모델에는 여전히 주지 않는다.** `call_claude`의 [필수 규칙 5-1](공포탐욕지수 언급 금지)은
유지한다 — 이 지수는 사이드바 표시용으로만 수집되고 프롬프트에 들어가지 않으므로, 모델이
쓰는 어떤 수치도 실측이 아니다. 나중에 모델에 주기로 하면 그때 이 규칙을 함께 고쳐야 한다.

테스트: `scripts/test_market_items.py`(9) — VIX 행만 남는지, 다이얼 바늘 각도(0·50·100점 포함)·
라벨 폴백·신선도 게이트(다이얼 경로 포함)·전일값 결측 처리.


**지금 모양(2026-11-23 사용자 결정, 시안 `docs/prototypes/2026-11-23-market-indicators-hy.html` 다이얼 3).**
- **공포·탐욕 다이얼**은 바늘 대신 얇은 아치 위에 **어제 점(빈 원)과 오늘 점**을 찍고 그 사이를 진한 호로 잇는다(점선 화살표는 막대 줄에만 — 다이얼은 2026-11-23 사용자 결정으로 실선 유지). 숫자·상태·변화(p)는 아치 안 가운데, 아래에 뜻 한 줄("낮을수록 겁먹은 시장이에요."). 어제 값이 없거나 사실상 같으면(위 롤오버 규칙) 어제 점·호·변화를 빼고 오늘 점만 남긴다. 좌표는 `build_fng_dial()`이 계산한다(중심 110,104 · 반지름 82). 새 다이얼 CSS는 `.fgd-*` — **옛 `.fng-*` 규칙은 이미 발행된 브리핑이 쓰므로 지우지 않는다(§33).**
- **VIX 줄** — 이름·상태 뱃지 / 큰 숫자 + 전일 값 / 구간 막대(오늘 검은 눈금, 어제 빈 점, 어제 → 오늘 옅은 점선 화살표 — 진한 실선은 헷갈려 2026-11-23 바꿨다) / 뜻 한 줄.
  · VIX 막대 0~50(15·20·30·40 경계). 전일 값은 가격 ÷ (1 + 등락률)이다(`get_ticker_full`이 일봉으로 교정한 전일 종가 기준, §24).
  · **하이일드 스프레드 줄은 2026-12-13 사용자 결정으로 뺐다** — 화면·설명 창·FRED 수집·테스트까지 모두. 이미 발행된 브리핑엔 그대로 남는다(§33). 그래서 `style.css`의 `.mk-when`은 지우지 않는다.
- 두 지표 모두 프롬프트엔 넣지 않는다(위 '모델에는 여전히 주지 않는다'와 같다).
- 테스트 `scripts/test_market_items.py`.

### 40. 크레딧 소진으로 마감 브리핑 미발행 — 실패가 아무에게도 도달하지 않았다 (2026-08-31 실사고)

**증상**: 16:25 KST `kospi-close-briefing` 잡이 실패해 그날 마감 브리핑이 발행되지 않았다.
사용자가 몇 시간 뒤 직접 발견했다.

**원인**: Anthropic API 크레딧 소진. 데이터 수집·뉴스·증권가 시황·목표주가까지 10개 스텝이
전부 성공하고 11번째 `✨ Claude 마감 시황 분석`에서 죽었다.

```
[call_claude] ERROR: Error code: 400 - invalid_request_error
'Your credit balance is too low to access the Anthropic API.'
```

같은 날 07:25 코스피 브리핑은 정상 발행됐으므로, 크레딧은 그 사이에 바닥났다.

**진짜 문제는 크레딧이 아니라 침묵이었다.** 잡이 `failure`로 끝났지만 GHA는 아무도 보고
있지 않고, 알림도 없었다. §32에서 `continue-on-error`가 실패를 성공으로 표시하는 문제를
고쳤는데, 이번은 **정직하게 failure로 끝났는데도 그 사실이 사람에게 도달하지 않은** 경우다.
결론은 같다 — 실패 표시와 실패 전달은 다른 문제다.

**수정** ([call_claude.py](../scripts/call_claude.py)): `alert_api_failure()` 신설.
Claude API 호출이 실패하면 `send_admin_alert()`로 관리자 텔레그램에 브리핑 종류·날짜·오류와
원인 힌트를 보낸다. 크레딧 소진/인증 실패/권한/레이트 리밋을 문자열로 구분해 대응 방법까지
적는다. **평문으로 보낸다** — 오류 문자열에 `<>`가 섞여도 서식 때문에 알림이 죽지 않게(§37).
알림 실패는 삼켜서 원래 오류를 가리지 않는다. 테스트 `test_call_claude_api_alert.py`(6).

`TELEGRAM_ADMIN_CHAT_ID`는 워크플로우 레벨 `env:`에 있어 3개 브리핑 잡 모두에 상속된다
(잡 레벨 `env:`는 동명 키만 덮어쓰고 나머지는 그대로 물려받는다).

- **방지 룰(발행을 멈추는 실패는 사람에게 도달해야 한다)**: 잡이 실패로 끝나는 것과 그 사실이
  누군가에게 전달되는 것은 다르다. **아무도 GHA 대시보드를 상시로 보지 않는다.** 파이프라인이
  통째로 멈추는 지점(외부 API 호출, 발송, 배포)에는 실패 알림을 붙인다.
- **방지 룰(외부 서비스 잔액·쿼터는 조용히 바닥난다)**: 크레딧·쿼터·구독 만료는 코드 결함이
  아니라서 테스트로 잡히지 않고, 바닥나는 순간까지 아무 신호가 없다. 오류 메시지 문자열로
  분기해 "무엇을 해야 하는지"까지 알림에 적어야 대응이 빨라진다.
- **재발 시 진단 순서**: ① `gh run list`로 실패한 잡을 찾고 `gh run view <id> --log-failed`로
  **실제 오류 줄**을 읽는다(추측 금지). ② 크레딧/인증 오류면 최소 요청 1건으로 현재 상태를
  직접 확인한다 — 지금도 막혀 있으면 이후 예약 실행이 전부 같은 이유로 실패한다.
  ③ 충전 후에는 별도 조치 없이 다음 예약 실행부터 정상화된다. 당일 유실분은
  `gh workflow run daily_report.yml -f briefing_type=<종류>`로 수동 재실행한다.


### 41. 종목 픽에 산출 근거를 노출한다 — 손절선은 실측 20일선으로 검증 (2026-09-02)

**배경**: 픽 카드가 진입가·목표가·손절가를 **구체적 원화 금액으로만** 보여주고 있었다.
근거 없는 구체적 가격은 금융 라이선스 없는 **매매 신호**로 읽힌다(애드센스 YMYL 심사에서
가장 걸리는 지점이고, 그건 콘텐츠 양으로 상쇄되지 않는다).

**조사에서 확인한 것**: `entry`·`target`·`stop`은 **LLM이 생성한 값**이다(`call_claude`
프롬프트가 "명확한 목표가와 손절가"를 요구한다). `validate_analysis`는 스케일 교정만 할 뿐
산식으로 계산하지 않는다. 그런데 `action_guide`는 이미 **"손절: 20일선(약 1,605,000원)
이탈 시"처럼 근거를 주장**하고 있었다. 2026-09-02 실측 대조 결과 그 주장은 정확했다
(SK하이닉스 오차 -0.17%, 삼성전자 -0.26%). **문제는 그게 우연히 맞은 것인지 아무도 확인하지
않았다는 점**이다 — §22·§24·§28에서 반복된 "산문 속 주장에 게이트가 없다" 패턴 그대로다.

**수정**:
- `_closes_to_realdata()`가 이격률뿐 아니라 **MA 절대 수준**(`ma20_level`·`ma200_level`)도
  낸다. 이미 계산하던 시리즈의 마지막 값이라 추가 조회 비용은 0이다.
- `_verify_stop_against_ma20()` 신설 — `action_guide`가 20일선을 근거로 **주장할 때만**
  실측 20일선과 대조하고, ±3%를 벗어나면 손절가를 실측값으로 교정한다. `stop_pct`도 현재가
  기준으로 다시 만들고, 현재가를 못 읽으면 **지운다**(틀린 비율을 남기지 않는다).
  20일선을 근거로 내세우지 않은 픽은 판단하지 않는다 — 다른 근거(전 저점 등)일 수 있다.
- 카드에 근거 한 줄 추가 — "손절선은 실측 20일 이동평균(1,607,750원)을 기준으로 잡았어요.
  **진입·목표는 AI가 제시한 참고 범위이고 매매 신호가 아니에요.**" + 면책 고지 링크.
  **어느 숫자가 실측이고 어느 것이 AI 판단인지 구분해 밝히는 것이 핵심이다.**
- `ma20_level`이 없으면 그 문장이 통째로 빠진다(§0 — 없으면 비운다). 기존 발행본은
  스냅샷에 이 필드가 없으므로 손절선 문장 없이 나머지 고지만 나온다 — 정상이다.
- 테스트: `scripts/test_pick_basis.py`(8) — 실사고 값 리플레이(오차 -0.17%는 손대지 않음)·
  오교정 방지·표기 변형(20일선/20 일 선/20MA/MA20)·fail-open·미국 달러 표기.

- **방지 룰(근거를 내걸면 그 근거를 검증한다)**: 화면에 "20일선 기준"이라고 쓰는 순간 그
  값은 **검증 대상**이 된다. 근거를 노출하는 것과 그 근거가 맞는지 확인하는 것은 한 쌍이다 —
  근거만 쓰고 게이트를 안 두면, 화면이 스스로 모순되는 상태(실측 20일선 옆에 다른 손절가)를
  만들 수 있다.
- **방지 룰(LLM 생성 수치와 실측을 화면에서 구분한다)**: §0은 "화면에 표시되는 모든 수치는
  실측"을 요구하지만, 예측·픽처럼 **판단**을 파는 영역에는 LLM 생성 수치가 남는다. 그것을
  없앨 수 없다면 **어느 것이 실측이고 어느 것이 판단인지 화면에서 밝힌다.** 섞어놓고 전부
  실측처럼 보이게 두는 것이 가장 나쁘다.
- **`pick.ma20`(미니차트용 시리즈)과 `pick.ma20_level`(손절 기준선 절대값)은 다른 값이다.**
  이름이 비슷하니 섞지 말 것 — 시리즈를 스칼라 자리에 넣으면 카드가 조용히 깨진다.


### 42. 섹터 페이지 본문 보강 + 홈 섹터 화면 제거 (2026-09-02)

**홈의 섹터 화면(`#sector`)을 제거했다.** 섹터 상세 페이지로 가는 링크가 **0개**였고(JS도
주입하지 않았다), '패시브 쏠림' 블록은 "실측 소스가 없어요" 자리표시자였다. 섹터 브라우징은
`/stocks/sector/{key}/` 정적 페이지 8종이 계속 담당한다.

- `stocks-home.js`에서 섹터 화면 모듈 150줄과 초기화 호출을 뺐다. **`SECTOR_LABELS`·`secLbl`은
  남긴다** — 섹터 박스(sbx) 위젯이 계속 쓴다(§36 소비자 전수 확인).
- `go('sector')` 폴백 2곳을 `go('home')`으로 바꿨다 — 없는 화면으로 보내면 안 된다.
- 서브탭 4개 → 3개. `sector-screen.test.mjs`(24) 삭제, `ds-subnav.test.mjs`를 3탭 기준으로 갱신.
  내부 화면 예시는 살아 있는 flow-map으로 교체했는데, **`id='flow'`인데 `screen='flow-map'`이라
  `go()`에 넘어가는 값은 `'flow-map'`이다**(섹터는 둘이 같았다).
- 고아 참조는 **eslint `no-undef`가 2건 잡아냈다**(`secShowSector`·`secActiveKey`). 그 검사를
  넣어둔 이유 그대로다 — 문법 검사·단위 테스트는 통과했다.

**섹터 페이지 본문을 980자 → 1,905~2,124자로 늘렸다.** 기존엔 본문의 거의 전부가 숫자 나열이고
산문은 두 문장(46자)뿐이었다.

- **카피를 `scripts/config/sector_copy.json`으로 분리했다.** 그전엔 `generate_html.py`에
  `_SECTOR_DESC` 딕셔너리로 박혀 있었는데, 섹터당 3~4문단으로 늘리면 파이썬 소스 안에 긴 한국어
  산문이 8덩어리 들어간다(§20 "정적 데이터를 코드에 리터럴로 넣지 않는다"와 같은 계열).
  `lead`(한 줄 요약) / `intro`(섹터 정의) / `composition`(종목 구성의 의미) 세 필드.
- **"이 페이지 읽는 법" 섹션 신설.** 화면이 "52주 중 N% 지점"·"외국인 보유율"을 계산해
  보여주면서 그게 왜 중요한지는 한 마디도 없었다. 이 문단은 8개 섹터가 공유하므로 카피 파일이
  아니라 템플릿에 둔다.
- **중복 콘텐츠 회피**: 공유 문단 끝에 그날 그 섹터의 실측 한 문장을 붙인다
  ("오늘 반도체 섹터는 7종목 중 2종목이 오르고 5종목이 내렸고, 섹터 평균은 -2.03%예요").
  8페이지가 완전히 같은 문단이 되지 않게 하는 장치다.
- **설명은 전부 `<details>`로 기본 접힘**(2026-09-02~03 사용자 요청). 상단은 한 줄 요약만
  남기고 "이 섹터를 어떻게 보나요"를, 하단은 "이 페이지 읽는 법"을 눌러야 펼쳐진다 —
  그 전엔 설명이 섹터 평균·종목 카드를 첫 화면 밖으로 밀어냈다. **접혀 있어도 크롤러는
  `<details>` 안 내용을 읽으므로 본문 분량에는 손해가 없다**(측정: 2,124자 → 2,138자).
- 템플릿은 `sector_copy | default({}, true)`를 쓴다 — 카피가 안 넘어와도 **문단만 빠지고 페이지
  생성은 계속된다.** 호출부 누락으로 페이지 생성 자체가 죽는 것보다 낫다.
- 재생성 후 **기존 실측 수치가 하나도 바뀌지 않은 것을 대조로 확인**했다(사라진 수치 0개,
  새로 생긴 숫자는 전부 설명문의 것). 스냅샷만 읽는 결정론적 생성이라 가능한 검증이다.
- 테스트: `scripts/test_sector_copy.py`(6) — 8섹터 카피 존재·최소 300자·intro 중복 없음·
  없는 키는 빈 dict·파일 없어도 안전·**`stock_universe.json` 섹터 키와 일치**(어긋나면 카피가
  조용히 누락된다).

**종목 순서는 시가총액 큰 순(2026-12-04 사용자 결정 — 예전엔 등락률 순)** — 마감 잡의 `build_stocks_snapshot.py`가 네이버 종목 정보(`m.stock.naver.com/api/stock/{code}/integration`)의 시총을 스냅샷 `mcap`(억원)에 넣고, `sector_pages.py`가 그 값으로 정렬한다. 시총은 순서에만 쓰고 화면에 숫자로 싣지 않는다(장중·애프터장 가격을 따라 움직이는 값이다). 못 읽은 종목은 뒤로 가고 유니버스 순서를 지킨다. 테스트 `scripts/test_sector_mcap_order.py`.

**장 마감 직후 오늘 종가(2026-11-02 사용자 지적)** — 섹터 페이지는 장중엔 실시간으로 갱신되지만 15:30 뒤엔 폴링을 멈춰, 마감 잡이 다시 만드는 16:32까지 직전 거래일 값이 '장마감 · 10-30 종가 기준'으로 남았다(§68 홈 막대와 같은 구간). 이제 장이 닫혀 있으면 `/api/stocks-live`의 정규장 공식 종가와 새 필드 `prevSessionClose`(1분봉의 직전 세션 15:30 종가)로 등락을 다시 낸다. **모든 종목이 스냅샷보다 새로운 같은 세션일 때만** 쓴다(`web/assets/sector-closed.js`) — 한 화면에 두 날짜를 섞지 않고, 조회에 실패하면 스냅샷을 그대로 둔다. 52주 범위·위치는 16:32까지 스냅샷 값이다(장중과 같다). 기존 `changePct`는 그대로 null이다 — 홈 타일이 그 값으로 밤 화면을 가른다.

**내부 링크 보강 (2026-09-03)** — 위 제거 직후 섹터 8페이지는 sitemap과 종목 상세 3곳,
서로 간의 "다른 섹터 보기" 칩으로만 도달했다(홈에서 오는 링크는 제거 **이전에도 0개**였다).

- **들어오는 링크**: `/stocks/` 푸터 안내문이 이미 8개 섹터 이름을 산문으로 나열하고 있어서
  그 이름들을 각 섹터 페이지로 링크했다. 섹터 화면(위젯)을 되살리지 않으면서 상시 진입점을
  만드는 방법이고, 문맥 안의 링크라 크롤러에게도 자연스럽다.
- **나가는 링크**: 섹터 페이지 하단에 문맥 링크 두 줄을 뒀다.
  · **밤사이 선행 지표** — `stock_universe.json`의 `bellwethers` 목록을 링크 대상으로
    재사용한다. **상세 페이지가 실제로 있는 것만** 나온다(§36 존재-게이트).
    현재는 semicon만 해당(NVDA·MU·SOXX). 나머지 섹터는 그 줄이 통째로 빠진다.
  · **브리핑 아카이브** — 8페이지 전부에 노출.
- 테스트: `test_sector_copy.py`에 존재-게이트 검증 2건 추가(semicon 3개 / 나머지 빈 리스트).
- **섹터 로테이션 칸은 2026-12-31에 뺐다**(사용자 결정) — ETF 등락 수집을 2026-08-18에 멈춘 뒤로 늘 '불러오지 못했어요'만 떠 있었다. 페이지는 한 단이고 `/api/signals`를 더 부르지 않는다. **수집을 멈출 땐 그 값을 그리는 화면도 같은 날 찾아 뺀다.**


### 43. 브리핑 잡 실행 중에 생성물을 푸시해 마감 브리핑이 유실됐다 (2026-09-03 실사고)

**증상**: 16:25 `kospi-close-briefing` 잡이 `💾 HTML & 데이터 커밋 → main 푸시` 스텝에서
rebase 충돌로 5회 재시도 모두 실패 → §17 가드가 `exit 1`로 중단 → **그날 마감 브리핑이
발행되지 않았고**(`/briefings/2026-09-03/close/` 404) 텔레그램도 나가지 않았다.

```
CONFLICT (content): Merge conflict in web/briefings/index.html
error: could not apply 850d7fb... 🇰🇷 코스피 마감: 2026-09-03 16:32 KST
```

**원인**: 사람(작업자)이 **잡 실행 중에 같은 생성물을 푸시**했다.

| 시각 | 사건 |
| --- | --- |
| 16:25 | 잡 시작 — 그 시점 main을 체크아웃(옛 아카이브 템플릿) |
| 16:32:2x | 잡이 `write_briefings_index()`로 아카이브를 재생성해 커밋 |
| 16:32:51 | push 시도 — 그런데 main엔 16:32에 사람이 올린 **타임라인 개편**이 들어와 있었다 |

양쪽이 같은 파일을 **통째로 재생성**한 결과라 자동 병합이 불가능했다(§18과 같은 구조 —
다만 그때는 두 워크플로우, 이번은 워크플로우 vs 사람).

**구조적 문제는 아니다**: `web/briefings/index.html`을 재생성하는 워크플로우는
`daily_report.yml` 하나뿐이고(`kospi-news-live.yml`은 건드리지 않는다), 세 브리핑 잡은
시각이 겹치지 않는다. **사람이 잡 실행 중에 푸시할 때만 발생한다.**

**수정**: push 5회 실패 지점 5곳 전부에 **관리자 텔레그램 알림**을 붙였다. §32에서 배운 것이
그대로 반복됐다 — 잡은 정직하게 실패했지만 아무도 GHA를 보고 있지 않아 사용자가 35분 뒤에
직접 발견했다. 알림에 충돌 원인과 재실행 명령을 함께 적는다. 평문 발송(§37).

- **방지 룰(브리핑 잡 실행 중에는 생성물을 푸시하지 않는다)**: `web/briefings/**`,
  `web/stocks/**`, `web/sitemap.xml` 등 **워크플로우가 재생성하는 파일**을 사람이 고쳐 푸시할
  때는 브리핑 잡 시간대(**07:25~07:45 · 16:25~16:50 · 21:15~21:40 KST**)를 피한다. 생성물은
  통째로 다시 쓰이므로 3-way 병합이 성립하지 않는다 — 한 줄만 고쳐도 충돌한다.
- **방지 룰(생성물을 커밋하는 파이프라인의 대가)**: 생성물을 git에 커밋하면 리뷰·롤백은
  쉬워지지만 **동시 수정이 항상 충돌**한다. 커밋 대상에 생성물을 추가할 때는 "이 파일을
  사람이 고칠 일이 있는가"를 함께 물어야 한다. 있다면 그 순간 이 사고의 조건이 갖춰진다.
- **재발 시 진단 순서**: ① `gh run view <id> --log | grep -E "CONFLICT|could not apply"`로
  **어느 파일이 충돌했는지** 먼저 본다. ② 그 파일을 그 시각 전후에 누가 푸시했는지
  `git log --since` 로 대조 — 사람이면 이 사고, 다른 워크플로우면 §18이다. ③ 충돌 파일이
  생성물이면 코드를 고칠 게 아니라 **재실행**하면 된다(그 시점 main으로 다시 생성하므로
  충돌이 사라진다): `gh workflow run daily_report.yml -f briefing_type=kospi-close`.


### 44. 코스피 아침 브리핑 미발행 — 응답이 max_tokens에서 잘려 JSON 파싱 실패 (2026-09-04 실사고)

**증상**: 07:25 `kospi-briefing` 잡이 `✨ Claude 분석 생성` 스텝에서 실패해 그날 아침
브리핑이 발행되지 않았다(`/briefings/2026-09-04/kospi/` 404).

```
[call_claude] Input: 22117, Output: 4096 tokens          ← 정확히 상한
[call_claude] ERROR: Unterminated string starting at: line 127 column 12
[call_claude] ERROR calling Claude API: Claude API JSON 파싱 3회 모두 실패
```

**원인**: `max_tokens=4096`에서 응답이 잘려 JSON이 미완성으로 끝났다. 3회 재시도가 모두
같은 지점에서 실패한 이유도 이것이다 — 재시도해도 상한은 그대로다.

**핵심은 이게 그날 갑자기 생긴 문제가 아니라는 점이다.** 그 전에 **성공한** 실행들도
`Output: 4096`으로 정확히 상한에 붙어 있었다(run 33690260104 등). 즉 코스피 분석은 한동안
천장에 닿은 채 돌고 있었고, JSON이 우연히 닫히면 통과하고 아니면 터지는 상태였다. 마감
브리핑은 출력이 784토큰으로 여유가 커서 영향이 없었다.

**수정** ([call_claude.py](../scripts/call_claude.py)):
- `max_tokens` 4096 → **16000**. 상한을 올려도 실제 출력이 늘지는 않는다 — 모델은 필요한
  만큼만 쓰고, 상한은 "잘리지 않을 여유"일 뿐이다.
- `stop_reason == "max_tokens"`면 **잘림으로 명시 보고**한다. 그 전엔 잘림이 JSON 파싱
  오류로 위장돼 원인 파악을 늦췄다("Unterminated string"은 증상이지 원인이 아니다).
- 테스트 `scripts/test_call_claude_truncation.py`(2) — max_tokens 여유·잘림 감지 존재.

- **방지 룰(상한에 붙어 있으면 이미 고장 난 것이다)**: 출력 토큰이 `max_tokens`와 **정확히
  같으면** 그 응답은 잘린 것이다. 성공했더라도 우연이다. 로그에 `Output: <상한>`이 보이면
  그 자리에서 상한을 올린다 — 터질 때까지 기다리지 않는다.
- **방지 룰(같은 오류로 3회 재시도하면 재시도가 답이 아니다)**: 재시도는 일시적 실패에만
  듣는다. 3회가 **같은 지점에서** 실패하면 결정론적 원인이므로 재시도 횟수를 늘릴 게 아니라
  원인을 봐야 한다. 파싱 오류 메시지보다 `stop_reason`·`usage`를 먼저 읽는다.

**페이지만 다시 만들 때(텔레그램 없이)**: `daily_report.yml`에 이미 `dry_run` 입력이 있다.
`dry_run=true`면 데이터 수집·분석·검증·HTML 생성·커밋·배포는 전부 실행하고
**상세 페이지 라이브 확인·텔레그램·발송 기록·이메일 4개 스텝만 건너뛴다.**

```bash
gh workflow run daily_report.yml -f briefing_type=kospi -f dry_run=true
```

### 45. 직전 미국장 이슈 채점 섹션 — `score_us_issues.py` (2026-09-06 신설)

미국 브리핑(21:15 KST)이 짚은 "오늘 점검할 이슈"를 다음날 코스피 아침 브리핑(07:25)에서
다시 보여주되, **그 이슈가 지목한 종목이 실제로 어떻게 움직였는지만** 붙인다. 기존 "간밤 미국 시장 이슈"(`us_issues`)
섹션을 **대체**한다 — 그 섹션은 같은 페이지 `근거`와 내용이 겹쳤다(9/4 발행본에서 2장 모두
근거·리스크 문장과 중복 확인).

- 이슈 카드는 `up`/`down` × `{label, tickers}` 구조라 **방향 주장이 검증 가능한 형태로**
  스냅샷에 남아 있다. 그 세션은 05~06시 KST에 마감하므로 07:25는 마감 1.5시간 뒤다.
- **⚠️ 적중·빗나감을 판정하지 않는다(2026-09-08 사용자 지적으로 확정).** 미국 브리핑의 이슈는
  예측이 아니라 **관전 포인트**라, 채점 대상이 아닌 것을 채점하면 무슨 말인지 알 수 없는 화면이
  된다 — "어제 랠리의 **배경**"이라는 서술형 이슈에 "3중 1 적중"이 붙어 있었다. 카드 한 줄은
  **실제 움직임만** 말한다("성장주·빅테크는 엇갈렸어요"·"나란히 올랐어요"). 어제 예상과 맞았는지는
  말하지 않고 읽는 사람이 수치를 보고 판단한다. 티커 칩 색도 판정이 아니라 **실제 등락 방향**이다.
  **적중률·배지·취소선을 다시 넣지 말 것.**
- **숫자·문구가 전부 결정론이다. LLM이 개입하지 않는다** — §0 위반 여지가 구조적으로 없다.
- 대상 세션은 `session_label.prev_us_session()`. 미국 브리핑은 아침 ET에 나가므로
  **디렉터리 날짜(KST) = 그 브리핑이 가리키는 ET 세션 날짜**로 일치한다. 월요일이면 금요일이
  잡히고 섹션 제목도 "지난 금요일 이슈, 이렇게 끝났어요"가 된다.

**⚠️ 날짜 고정 조회 — 이 스크립트에서 가장 중요한 규칙이다.**

대상 ET 세션의 봉을 골라 직전 봉과 비교한다. **그 날짜 봉이 없으면 티커를 버리고, 최신 봉으로
폴백하지 않는다.** 07:25는 미국 마감 1.5시간 뒤라 일봉이 아직 안 왔을 수 있는데, 그때 "최신 봉"을
쓰면 조용히 **전전 세션 등락률**이 실린다 — §24가 `fast_info.previous_close`를 믿어서 터진 것과
같은 계열이다. 나중에 재생성해도 같은 값이 나오는 것은 이 규칙의 부수 효과다.

**채점하지 못하는 이슈는 채우지 않는다(§0).**

| 유형 | 처리 |
| --- | --- |
| 티커 있음 (조사 시점 63%) | 해당 티커 실측 |
| "지수 전반"·"위험자산 전반" 등 지수 계열 (24%) | S&P500 프록시 + **화면에 대입 사실 명시**(§41) |
| 롱테일 라벨("원가 민감 소비재·운송" 등, 13%) | 실측 대상이 없어 카드째 생략 |

프록시 화이트리스트에 **섹터가 섞인 라벨("지수 전반, 특히 성장주")을 넣지 말 것.** S&P500 하나로
대표할 수 없다 — 매핑을 늘릴수록 실측이 아니라 추론이 늘어난다.

**⚠️ 제목의 시점 표현은 읽는 사람 기준으로 교정한다(`retitle`).** 미국 브리핑은 21:15 KST
(=그날 아침 ET)에 나가므로 제목 시제가 그 시점 기준이다 — 다음날 코스피 브리핑에서 그대로 읽으면
어긋난다("오늘 밤 고용지표"가 월요일 아침에 오늘 밤 일처럼 읽힌다). 실측 138건 기준 오늘 12·
이번 주 6·내일 5로 **미래·현재 시점어가 대부분**이고 과거형은 2건뿐이다.
- `오늘 밤`은 그 브리핑이 가리킨 **세션 자체**라 세션 라벨로 정확히 치환한다("지난 금요일 고용지표").
- 나머지(오늘·내일·이번 주·어제·간밤…)는 지금 프레임에서 뭘 가리키는지 단정할 수 없으므로
  **지어내지 않고 지운다** — 어느 세션인지는 섹션 제목이 이미 말한다(§0). 조사(은/는/이/가/의/도)도
  함께 지운다.
- 지우고 나서 6자 미만이면 원문을 유지한다. 시점을 고치려다 제목을 망가뜨리는 게 더 나쁘다.

**중복 합치기**: 같은 프록시·같은 방향이 다시 나오면 뒤엣것은 제목만 남긴다. 2026-09-03
실측에서 "고용지표 대기"와 "중동 리스크" 두 카드가 **글자 하나까지 같은 결과**를 냈다(둘 다 티커
없는 "지수 전반"). 실측은 맞지만 화면이 고장 난 것처럼 보인다. "지수 전반"이 32건으로 압도적
1위라 드문 일이 아니다.

**⚠️ [상시 룰] 미국이 쉬는 날의 다음 코스피 브리핑에는 이 섹션을 내보내지 않는다.**

직전 미국장이 **직전 코스피 브리핑보다 오래됐다면** 그 세션은 이미 어제 채점해서 내보낸 것이다.
그대로 두면 같은 결과가 이틀 연속 나간다. 미국 휴장일(노동절·추수감사절 등)에 정확히 이
상황이 만들어진다.

```
금 9/4  코스피 브리핑 → 9/3 세션 채점
월 9/7  미국 휴장(노동절). 미국 브리핑 미발행. 코스피 브리핑 → 9/4 세션 채점
화 9/8  직전 미국장이 여전히 9/4 → 이미 어제 보여준 결과 → 섹션 생략
수 9/9  직전 미국장 9/8 → 정상 채점
```

판정은 `session_label.us_session_to_score(브리핑날짜)` 하나가 소유한다 — 새로 채점할 세션이
없으면 `None`을 돌려준다. **채점 스크립트와 렌더 게이트가 같은 함수를 쓴다.** 채점 스텝이
`continue-on-error`로 실패해 어제 결과 파일이 남아 있어도 렌더에서 다시 막힌다(실측 확인함).

한국만 쉬고 미국이 열린 날은 반대 방향이라 문제가 없다 — 직전 미국장이 직전 코스피 브리핑보다
최신이므로 그대로 채점된다.

**미국 브리핑 자체는 이미 막혀 있다** — `us-briefing` 잡의 휴장 게이트가 전체 18개 스텝 중
내용 스텝 14개(수집·분석·텔레그램·이메일·HTML·커밋)를 전부 `if: steps.holiday.outputs.open ==
'true'`로 감싼다(2026-09-07 노동절로 확인). 이 섹션 규칙은 그와 별개로 **코스피 쪽**에 필요하다.

**재생성 안정성**: 결과를 `analysis["us_issue_results"]`에 주입하면 `generate_html`이 analysis를
통째로 `analysis_snapshot.json`에 저장하므로 자동으로 스냅샷에 박힌다. 재생성 시 §2 규칙대로
스냅샷이 1순위라 그 시점 시세를 다시 조회하지 않는다 — 별도 저장 장치가 필요 없다.
데이터 파일을 쓸 때는 `us_session_date`를 `prev_us_session(대상일)`과 대조하고 불일치면 버린다(§14).

**실패 모드는 전부 "섹션 생략"으로 수렴한다** — 어제 미국 브리핑 없음(휴장·발행 실패), 스냅샷에
이슈 없음, 해당 세션 봉 없음, 날짜 불일치, 스크립트 실패(`continue-on-error` + `timeout-minutes: 5`).
**어느 경우에도 틀린 숫자를 보여주지 않는다.**

- 실행: `kospi-briefing` 잡의 `fetch_data.py` 직후. 렌더 단계에 네트워크를 넣지 않기 위한 배치다(§21).
- 출력: `data/us_issue_results.json`(gitignore — 스냅샷에 흡수되는 중간물).
- 테스트: `scripts/test_us_issue_scoring.py`(21) — 판정·조사(받침 유무로 이/가)·결과줄·프록시
  매칭·카드 생략·중복 제거와 9/3·9/4 실측 리플레이. `build_cards`가 `measure`를 주입받아
  네트워크 없이 돈다.

**미해결**: 07:25에 일봉이 확정돼 있는지는 배포 전 확답 불가다. 안 왔으면 섹션이 빠지는 안전한
실패지만 매일 빠지면 기능이 없는 것과 같다 — 배포 후 며칠 로그로 확인할 것.

### 46. 코스피 주도주 타일 — 원화 등락이 %에서 역산돼 틀린 값이 나갔다 + 1분봉 곡선 제거 (2026-09-11)

**증상**: `/stocks/` "코스피 주도주" 타일의 원화 등락폭이 **세 종목 모두** 실제와 달랐다. 사용자가
보낸 스크린샷의 "▼ 9,012"는 역산 전일 종가가 269,012원이라는 뜻인데, 삼성전자는 500원 호가
단위라 **존재할 수 없는 가격**이다.

| 종목 (9/11 15:18) | 화면 | 실제 |
| --- | --- | --- |
| 삼성전자 | ▼ 9,254 | ▼ 9,250 |
| SK하이닉스 | ▼ 40,025 | ▼ 40,000 |
| 현대차 | ▼ 6,496 | ▼ 6,500 |
| 삼성전자 스냅샷 기준선(9/10) | ▼ 512 | ▼ 500 |

**원인**: `paintTile()`이 `prev = close/(1+pct/100)`로 전일 종가를 **되짚어 계산**했다. `pct`는 소수
둘째 자리에서 반올림된 값이라 오차가 가격에 비례해 커진다(SK하이닉스 +25원). 그렇게 한 이유는
`/api/stocks-live`가 네이버 원천에서 **가격과 %만 골라 넘겼기** 때문이다. 원천
(`polling.finance.naver.com`)은 실제 원화 등락(`compareToPreviousClosePriceRaw`)·시가·고가·저가·
거래대금·시총을 이미 주고 있었다. 장중만이 아니라 초기 스냅샷 기준선에서도 같은 계산을 타서
**어느 시간대든 틀린 값**이 나가고 있었다.

**수정**:
- `api/stocks-live.mjs fetchOne()` — `changeAbs`·`prevClose`(= 가격 − 실제 등락)·`open`·`high`·`low`·
  `tradingValue`(원) 추가. 기존 `price`·`changePct`는 그대로(하위호환). `fetchOne`을 named export해
  네트워크 없이 테스트한다.
- 타일은 **`changeAbs`만** 쓴다. 없으면 원화 금액을 만들지 않고 %만 보인다.
- 스냅샷 기준선의 전일 종가는 `spark20`의 **마지막 두 실제 종가**로 잡는다. 마지막 점이 종가와
  다르면 판단하지 않는다(`prevFromSpark`).
- **마감 후 추정가(HL 24h) 모드에선 원화 등락을 아예 표시하지 않는다.** 원화 금액을 만들려면 기준
  (종가)을 되짚어야 하고, 추정치에 원 단위 정밀도를 입히는 것 자체가 과장이다. "종가 대비 · 추정"
  라벨과 %만 둔다.

**1분봉 곡선 제거(같은 날, 사용자 요청)** — 선택 종목의 "오늘 장중 · 실측 1분봉" 곡선과 그 아래
"장중 지표" 블록(`#wm-curve-block`)을 뺐다. 대신 **장중 지표를 타일 안으로 올렸다**(A안 — 프로토타입
[2026-09-11-leaders-tiles.html](prototypes/2026-09-11-leaders-tiles.html)에서 두 안을 실측으로 비교).

- 타일: 현재가·실제 원화 등락·전일 종가 / 당일 레인지(저·고 + 시가 눈금) / 거래대금 / 52주 고점 대비 /
  외국인 5일 순매수(**기간 표기 필수** — 네이버 집계가 하루 늦다). 단위는 주(수량)지 원이 아니다.
- 당일 레인지는 이제 **원천의 확정 고가·저가**다. 예전엔 1분봉을 누적해 min/max를 냈다.
- 야간에는 `loadRegularSession()`이 정규장 확정 레인지·거래대금을 **한 번만** 받아 "정규장 레인지"로
  표시한다. 가격은 추정가가 담당하므로 덮어쓰지 않는다.
- **거래량 20일 평균 배수는 넣지 않았다** — 장중 누적량은 하루 치가 아니라 평균과 비교하면 항상 작게
  나온다. 잘못된 비교 대신 절대값인 거래대금만 쓴다.
- 곡선 IIFE 319줄·CSS 23규칙(+ 화살표 전용 모바일 여백)·테스트 6건(`__wmIsTodaySession`) 삭제.
  그 테스트가 지키던 교훈(2026-07-31, `/api/intraday`는 개장 전엔 전일 세션을 준다)은 **남은 두
  소비처가 각자 지닌다** — 상세 페이지 `stocks.js`(`d.date===todayKST()`)와 섹터 박스
  `sbxLoadIntraday()`.
- 국면 재배치 코드의 `if(!curve||!newsRow) return;`은 곡선이 없어지면 **야간 섹션 재배치까지 조기
  종료**시키는 구조였다. 곡선 의존만 걷어내고 섹션 순서 변경은 살렸다.
- 테스트: `api/_stocks-live.test.mjs`(4 — 실사고 리플레이·원화 등락 없을 때 null·가격 없음·빈 응답),
  `stocks-home.test.mjs` 타일 5건(원화 등락 그대로·**소스에 역산 식이 돌아오지 않는지**·스냅샷 기준선·
  레인지 위치·거래대금/수량 표기).

- **방지 룰(원천이 주는 값을 파생값에서 되짚지 않는다)**: 화면에 필요한 값을 원천이 주는데 중간
  API가 버렸다면, 클라이언트에서 다른 값으로 되짚지 말고 **API가 그 값을 넘기게 고친다.** 되짚은
  값은 원본보다 정밀도가 낮은데 원 단위로 표시되면 정밀해 보인다 — 틀린 줄 알아채기가 가장 어렵다.
  §24(분모 검증)·§30(기준가 이중 구현)과 같은 계열이다.
- **방지 룰(표시 정밀도가 데이터 정밀도를 넘지 않는다)**: 소수 둘째 자리 %에서 만든 원화 금액을
  1원 단위로 보여주는 것은 없는 정밀도를 만들어내는 것이다. 호가 단위가 있는 가격이라면, **표시된
  값이 호가 단위에 맞는지**가 가장 빠른 진단이다.
- **배포 사고(같은 날)**: 처음엔 테스트를 `api/stocks-live.test.mjs`로(접두 `_` 없이) 만들었다가
  Vercel이 그걸 **13번째 서버리스 함수**로 배포하려다 Hobby 한도(12개)에 걸려 프로덕션 배포가
  실패했다. CI는 통과해 푸시 전엔 신호가 없었다. `api/_stocks-live.test.mjs`로 옮기고
  `api/_route-budget.test.mjs`를 추가했다 — 테스트 파일이 라우트가 되거나 라우트가 12개를 넘으면
  CI가 실패한다. **`api/`에 파일을 추가할 때는 `_` 접두 여부가 곧 배포 여부다.**
- **재발 시 진단 순서**: ① 화면의 가격 + 등락으로 전일 종가를 역산해 **호가 단위에 맞는지** 본다.
  ② 맞지 않으면 그 값을 만드는 코드가 %에서 되짚는지 확인한다. ③ 원천 응답에 실제 원화 등락 필드가
  있는지 확인하고, 있으면 중간 API가 넘기게 고친다.

### 47. 네이버 리서치 게시판 이전 — 목표주가 3종목 0건 + 증권가 시황 0건 (2026-09-11 실사고, 수정 완료)

**증상**: `/stocks/` 허브의 "🎯 증권사 목표주가"가 3종목 모두 "리포트 0건"으로 비었다(사용자 발견).
같은 원인으로 마감 브리핑의 "오늘 증권가 시황"(`fetch_research_reports.py`)도 16:25에 0건이 될
상황이었다.

**원인**: 네이버가 `finance.naver.com/research/*.naver` 게시판을 `stock.naver.com/research/*`
(Next.js, 클라이언트 렌더)로 옮겼다. 옛 URL은 302로 새 페이지에 넘어가고, 종목 목록은
`itemCode` 필터까지 떨어진다. 새 페이지의 HTML에는 표가 없어(`<tr>` 0개) 옛 정규식이 **0행을
읽고도 예외 없이 정상 종료**했다. 07:27 수집이 멀쩡하던 `stock-targets.json`을 리포트 0건으로
덮어썼다.

**왜 기존 가드가 못 잡았나**: §20의 신선도 가드(`_targets_data_is_stale`)는 `updated_at`만 본다.
수집기는 정상 종료하며 **오늘 날짜로** 빈 파일을 썼으므로 "신선한 0건"으로 통과했다. "수집이
죽었나"와 "수집이 빈손을 오늘 날짜로 썼나"는 다른 질문이다(§39의 CNN `timestamp`와 같은 함정).

**수정**:
- `fetch_stock_targets.py` — 새 페이지가 쓰는 JSON API로 전환.
  목록 `m.stock.naver.com/api/research/stock/{code}`, 상세 `/api/research/company/{researchId}`.
  목표가·투자의견이 `goalPrice`·`opinion` **구조화 필드**로 온다(옛 방식은 상세 HTML 산문을 정규식으로
  긁었다). 옛 nid와 researchId는 같은 번호 공간이다(93991 = 하나증권 삼성전자 7/8로 확인).
- **목록에서 다른 종목 리포트를 버린다.** 같은 계열 `/api/research/company?itemCode=`는 필터를
  **조용히 무시하고** 전 종목을 돌려줬다. 필터가 풀리면 남의 목표가가 컨센서스에 섞인다.
- **3종목 모두 목록 0건이면 파일을 덮어쓰지 않는다** — 관리자 알림 + `exit 1`(스텝은
  `continue-on-error`라 브리핑은 계속된다). 대형주 3종목이 동시에 리포트 0건일 수는 없으므로
  이건 "리포트가 없다"가 아니라 "원천을 못 읽었다"다. 덮어쓰지 않으면 `updated_at`이 멈춰 §20
  가드가 5일 뒤 섹션을 내린다 — 가드가 설계대로 작동할 수 있게 해주는 것이다.
- `fetch_research_reports.py` — `m.stock.naver.com/api/research/market`(목록)·`/market/{id}`(상세)로
  전환. 필터 규칙(당일·국내 키워드·재게시 제외·증권사당 1건·숫자 잔존 폐기)은 그대로다.
- 실측: 목표주가 로컬 실행 결과가 9/10 파일과 **완전히 일치**(삼성 485,833·12개사, SK하이닉스
  3,350,000·13개사, 현대차 733,333·12개사). 시황은 당일 후보 2건·요약 정상.
- 테스트 `test_fetch_stock_targets.py`(17) — JSON 픽스처로 교체, 다른 종목 혼입 차단·깨진 행·
  **전 종목 0건 시 기존 파일 유지(실사고 리플레이)** 추가.

- **방지 룰(스크래퍼의 "0건 정상 종료"를 의심한다)**: HTML 스크래퍼는 원천 구조가 바뀌면 예외 없이
  0건을 돌려준다. 파서가 행을 하나도 못 찾았을 때 그게 "진짜 0건"인지 "못 읽음"인지 구분할 근거를
  미리 정해둔다 — 여기선 "대형주가 전부 0건일 리 없다". 그 조건이면 **쓰지 않는다.**
- **방지 룰(빈 결과로 좋은 데이터를 덮어쓰지 않는다)**: 원자적 쓰기(`_write_atomic`)는 반쯤 쓴 파일을
  막지만 **틀린 파일을 완전하게 쓰는 것**은 막지 못한다. 수집 결과가 구조적으로 불가능한 모양이면
  직전 파일을 유지한다.
- **방지 룰(같은 원천을 쓰는 수집기를 함께 점검한다)**: 원천 이전은 한 수집기만 깨지 않는다. 이번에도
  목표주가를 조사하다 같은 게시판 계열의 시황 수집기를 발견했다. 원천이 바뀌면 `grep`으로 그 도메인을
  쓰는 스크립트를 전수 확인한다.
- **남은 갭**: 다른 `finance.naver.com` 소비처는 이번 이전 대상이 아니었지만
  (리서치 게시판만 이전) 같은 방식으로 깨질 수 있다. 0건 가드가 없는 수집기는 같은 사고를 조용히 낸다.
- **재발 시 진단 순서**: ① 수집 로그에 예외가 없는데 결과가 0건이면 원천 URL을 `curl -I`로 열어
  302 여부를 본다. ② 리다이렉트 목적지가 클라이언트 렌더 페이지면, 그 페이지가 부르는 JSON API를
  찾는다(`m.stock.naver.com/api/research/{stock|company|market|invest}`). ③ 필터 파라미터가 실제로
  먹는지 **결과의 itemCode로** 확인한다 — 200 응답이 필터 적용을 뜻하지 않는다.

### 48. 마감 잡이 애프터장 가격을 종가로 저장 + 토스 일봉이 공식 종가가 아니었다 (2026-09-14 실사고, 수정 완료)

**증상**: KRX 애프터마켓(16:00~20:00)이 처음 열린 날, 16:25 마감 잡이 저장한 `stocks-snapshot.json`의
SK하이닉스 종가가 **1,693,000(−6.57%)**, 현대차 **370,000(−3.27%)**였다. 공식 종가는 **1,697,000(−6.35%)**·
**371,500(−2.88%)**이다. `stock-targets.json`의 상승여력 기준가도 1,694,000·370,000으로 틀렸다.
'어제랑 비교해서' 프로토타입 데이터를 서로 다른 출처와 대조하다 발견했다.

**원인 1 — 오늘 봉이 장 마감 뒤에도 움직인다(9/14부터)**: 15:30 뒤 네이버 일봉의 오늘 종가, 네이버 실시간
`closePrice`, 토스 일봉이 **애프터장 체결가를 따라 계속 바뀐다**(SK하이닉스 16:54 1,693,000 → 17:10 1,688,000).
마감 잡은 애프터장 한복판(16:25~16:35)에 돌아 그 순간의 애프터장 가격을 종가로 박았다.
정규장 공식 종가를 주는 곳은 **네이버 15:30 1분봉**(야후 `.KS` 종가와 일치)뿐이었다.

**원인 2 — 토스 일봉은 원래부터 공식 종가가 아니었다**: 5종목(삼성전자·SK하이닉스·현대차·NAVER·LG에너지솔루션)
30거래일을 대조하니 토스 일봉 종가가 **26~29일** 공식 종가와 달랐다(최대 **8.27%**, SK하이닉스). 같은 기간
네이버 일봉은 야후와 **0일** 달랐다. 토스 캔들 API에는 거래소·세션을 고르는 옵션이 없다. 넥스트레이드·시간외
체결이 섞인 값으로 보인다. §37이 "토스·네이버 최대 4% 차이 — 별도 조사 필요"로 남겨둔 미해결 항목의 원인이다.
이 서비스는 한국 종목 실측 1순위를 토스로 두고 있었으므로, 브리핑 픽 가격·20일선·손절 검증(§41)·목표주가
상승여력이 **그동안 계속** 공식 종가와 어긋나 있었을 수 있다.

**수정**:
- `scripts/kr_official_closes.py` 신설 — 정규장 공식 종가 일봉의 **단일 소스**(§30). 과거는 네이버 일봉,
  15:30이 지난 오늘 봉만 15:30 1분봉 `currentPrice`로 교체한다. 1분봉을 못 구하면 **오늘 봉을 뺀다**(틀린 값을
  쓰지 않는다). 15:30 전(장중) 봉은 건드리지 않는다 — 진행 중인 봉은 기존 pin(§37)이 맡는다.
- `validate_analysis._fetch_kospi_realdata` — 토스를 빼고 이 헬퍼만 쓴다(브리핑 픽·목표주가·상세 페이지 공통).
- `build_stocks_snapshot._naver_day_rows` — 헬퍼로 위임(행 모양이 같아 소비처 변경 없음).
- `generate_html._fetch_stock_closes`(52주 범위) — 토스 대신 헬퍼. 안 쓰이게 된 토스 import·`_naver_daily_closes` 제거.
- `api/stocks-live.mjs` — 장이 닫힌 뒤엔 실시간 값 대신 **1분봉으로 정규장 시·고·저·종**을 만든다
  (`regularSessionFromBars`·`fetchClosedSession`). 실시간 `lowPrice`도 애프터장이 섞였다(9/14 저녁 삼성전자
  248,000 vs 정규장 저가 248,500). 정규장만의 거래대금은 원천에 없어 비운다. 등락도 비운다 — 새벽 프리마켓이
  열리면 실시간 '전일 종가'가 다음 날로 넘어간다. 주도주 타일의 야간 "정규장 레인지"가 이제 실제 정규장이다.
- `api/hl-night.mjs`(야간·주말 추정가) — 앵커 `KRX 종가 × (HL 현재가 ÷ 종가 시점 HL가)`의 종가가 실시간
  `closePriceRaw`였다. 장이 닫힌 뒤엔 애프터장 가격이라 **원화 추정가가 흔들린 종가 위에 곱해졌다**(9/14 17:22
  SK하이닉스 1,669,357 → 공식 종가 기준 1,683,183). 등락률(비율)은 종가와 무관해 맞았다. 1분봉 정규장 로직을
  `api/_kr-regular-session.mjs`로 옮겨 stocks-live와 **공유**하고(§30), `pickKrxClose()`가 장이 닫혔으면 정규장
  종가를, 그 정규장 날짜가 앵커 봉과 다르면 null을 준다(애프터장 가격으로 폴백하지 않는다).
- 테스트: `api/_hl-night-core.test.mjs` 4건 추가(9/14 SK하이닉스 리플레이·날짜 불일치·조회 실패·장중),
  `scripts/test_kr_official_closes.py`(7 — 실사고 리플레이·1분봉 없음/실패 시 오늘 봉 제외·장중 불변·
  **`_fetch_kospi_realdata`가 토스를 부르지 않는지**), `api/_stocks-live.test.mjs` 4건 추가(9/14 삼성전자 실측).
- 실측 확인(17:18): 헬퍼·`_fetch_kospi_realdata`·API가 세 종목 모두 공식 종가(249,000·1,697,000·371,500)를 낸다.

**확인하다 바로잡은 내 판단**: 처음엔 실시간 SK하이닉스 `lowPrice` 1,686,000을 애프터장 저가로 봤는데, 야후와
1분봉으로 대조하니 **15:14 정규장 저가**였다. 애프터장이 섞이는지는 종목·시점마다 다르다 — 가격이 "그럴듯하게
틀렸는지"는 짐작하지 말고 공식 출처와 대조해 확정한다.

- **방지 룰(공식 종가의 정의를 코드에 박는다)**: "일봉 종가 = 종가"라는 전제는 거래 세션이 늘어나는 순간 깨진다.
  넥스트레이드(2025)와 KRX 애프터마켓(2026-09-14)으로 **한 날짜에 가격이 여러 개**가 됐다. 한국 종목의 종가는
  "KRX 정규장 15:30 종가"로 정의하고, 그 정의를 `kr_official_closes` 한 곳에서만 구현한다.
- **방지 룰(1순위 소스도 공식 출처와 주기적으로 대조한다)**: 토스는 "공식 API라서 정확하다"는 전제로 1순위였지만
  한 번도 공식 종가와 대조된 적이 없었다. §37이 차이를 발견하고도 "별도 조사"로 미뤘다. 소스를 1순위로 올릴 땐
  며칠치를 독립 출처(야후 `.KS` 등)와 대조한 결과를 함께 남긴다.
- **방지 룰(마감 뒤 잡은 '지금 값'이 아니라 '확정 값'을 읽는다)**: 16:25 마감 잡처럼 세션이 끝난 뒤 도는 잡은
  실시간·당일 봉 필드를 읽지 않는다. 그 필드는 이제 다음 세션(애프터장)의 값이다.
- **9/14 20:12 실측으로 확정 — 네이버 일봉은 지난 날짜도 공식 종가가 아니다.** 9/14 봉이 20:00 애프터장 가격으로 굳었다
  (삼성전자 248,500 / 공식 249,000, SK하이닉스 1,683,000 / 1,697,000, 현대차 367,500 / 371,500). 실시간 `closePriceRaw`도 같은 값이다.
  같은 날 밤 `kr_official_closes`를 고쳤다 — **2026-09-14 이후 봉은 전부** 15:30 1분봉 공식 종가로 바꾸고,
  확인한 값은 `data/kr_official_closes.json`에 쌓는다(1분봉은 약 7거래일만 조회된다). 저장은 마감 잡의
  `build_stocks_snapshot.py`만 한다(§18). 저장소에도 1분봉에도 없는 봉은 **뺀다**(틀린 종가를 쓰지 않는다).
  테스트 `scripts/test_kr_official_closes.py`에 지난 날짜 교정·저장소 우선·없으면 제외·저장 4건 추가.
- **남은 갭**: (a) ~~오늘 봉이 20:00 뒤 공식 종가로 확정되는지~~ → 확정되지 않는다(위). 저장 잡이 7거래일 넘게 멈추면
  그 사이 날짜는 복구할 수 없다. (b) 오늘 봉의 거래량
  (`accumulatedTradingVolume`)에도 애프터장이 섞였을 수 있다(스냅샷 vol·vol_avg20). (c) 미국 종목·지수의 토스
  경로는 이번에 대조하지 않았다.
- **재발 시 진단 순서**: ① 화면·파일의 종가를 야후 `{code}.KS` 종가와 대조. ② 다르면 네이버 15:30 1분봉과 대조 —
  1분봉과 야후가 같으면 소스가 애프터장·통합 가격을 준 것이다. ③ 어느 코드가 `kr_official_closes`를 우회해
  일봉·실시간·토스 종가를 직접 읽는지 grep한다.


- **9/15 후속 감사 — 15:30 뒤 애프터장 값을 정규장 값처럼 쓰던 나머지 경로** (9/14 1분봉·일봉 대조 + 9/15 16:04·16:15·16:40·17:37 실측)

  | 경로 | 판정 | 조치 |
  | --- | --- | --- |
  | 일봉 거래량 → 스냅샷 `vol`·`vol_avg20`, dpick 20일 평균 | **오염.** 9/14 애프터장 거래량 비중 삼성전자 6.7%·SK하이닉스 6.4%·현대차 5.8%·**한미반도체 20.1%**·KB금융 1.9%. 네이버 fchart·siseJson·pykrx·야후 거래량도 같은 값이라 정규장 거래량을 주는 일봉 소스가 없다 | `kr_official_closes`가 9/14 이후 봉 거래량을 **09:00~15:30 1분봉 합**으로 바꾸고 `volumes`로 저장한다. 못 구하면 None(원본을 남기지 않는다). 스냅샷은 오늘 거래량이 없으면 전날 거래량을 오늘 값으로 쓰지 않는다. dpick이 따로 하던 합산은 `official_session()`으로 합쳤다(§30) |
  | `/api/signals` 장 마감 뒤(특이 신호 `phase: 'closed'`) | **오염.** 9/15 17:37 현대차 실시간 -0.94% vs 공식 -1.21%, SK하이닉스 -0.47% vs -0.41% | `_kr-regular-session.fetchLastRegularSession()` — 직전 거래일 15:30~그날 15:30 1분봉 한 번으로 종가·전일 공식 종가·정규장 거래량. 세션 날짜가 같으면 인스턴스 메모리에서 다시 쓴다. 15:30 봉이나 전일 15:30 봉이 없으면 그 종목을 뺀다. `asOf`는 스냅샷 날짜가 아니라 그 세션 날짜 |
  | `fetch_movers_why.py`(16:25 마감 잡, 16:35~23:30 매시) | **오염.** 실시간 등락률·거래량 | 15:30 뒤엔 `kr_official_closes.official_today()` — 공식 종가끼리의 등락률과 정규장 거래량. 오늘 봉이 없으면 건너뛴다 |
  | `fetch_valuation.py`(16:25) PER | **오염.** integration PER은 실시간 가격 ÷ EPS다(EPS가 그대로인데 75초 사이에 값이 바뀌었고, 16:04→16:40에 애프터장을 따라 7.52→7.53) | 정규장 밖에선 `regular_close() ÷ EPS`로 다시 계산한다(반올림된 EPS로도 원천 PER이 재현된다 — 248,500 / 22,292 = 11.15). 종가를 못 구한 종목은 PER을 비우고, 한 건도 못 구하면 기존 파일을 덮지 않는다. `asOf`는 그 세션 날짜 |
  | 마감 잡 `kospi200_top10`(marketValue 목록)·`ai_semicon_stocks` 국내 2종목(pykrx) | **오염.** 16:04 목록 SK하이닉스 1,687,000·-0.59%. 렌더되진 않지만 마감 프롬프트에 파일 전체가 들어간다(`call_claude` 마감 경로) | 09:00~15:30 밖에선 `official_today()`. 못 구한 종목은 뺀다 |
  | 픽 채점·스파크라인 날짜(`generate_html._naver_dated_rows`) | 원본 일봉 종가 사용 | `official_day_rows()`로. 스냅샷 스파크라인 종가와 날짜가 같은 봉 집합이 된다 |
  | `api/vol-top.mjs`, `build_etf_exposure.py` | 오염이었지만 §52에서 삭제됐다 | — |
  | 업종·급등주·dpick 수급·마감 수급 | §51이 처리했다 | — |
  | 코스피 지수(일봉·실시간·`/api/market`) | **영향 없음.** 9/14 지수 1분봉이 15:32에 멈추고 일봉 종가 6,684.37과 같다 | 그대로 |
  | 시장 폭(`upDownStockInfo`) | 영향 없음(§51 실측) | 그대로 |

  - 1분봉 `accumulatedTradingVolume`은 이름과 달리 **봉 하나의 거래량**이다(9/14 SK하이닉스 09:00~15:30 합 3,742,905 + 15:31~15:59 957 + 애프터장 256,370 ≈ 일봉 4,001,549). 9/11(애프터장 이전) 일봉과 정규장 합의 차이는 0.04~0.2%(시간외 거래)라 과거 봉과 정의가 사실상 같다.
  - 일봉 시가·고가·저가도 오염돼 있다(9/14 저가 1,678,000 / 정규장 1,686,000). 지금 그 필드를 읽는 파이썬 소비처가 없어 고치지 않았다 — 새로 읽게 되면 1분봉에서 만든다.
  - **섹터 박스 마감 직후(2026-09-23 발견)**: 15:30 뒤 마감 잡이 스냅샷을 갱신하기(~16:31) 전엔 카드·머리 라벨이 어제 스냅샷인데 탭 통계·한 줄 요약은 `/api/signals`의 오늘 값이라 한 박스에 두 날짜가 섞였다(카드 3상승 4하락 vs 통계 "상승 6 하락 1"). 이 구간엔 `/api/stocks-live` 마감 세션의 오늘 공식 종가 ÷ 스냅샷(어제 공식 종가)으로 카드를 맞춘다(`sbxClosedOverlay`). 스냅샷이 직전 거래일이 아니거나 조회에 실패하면 오늘 신호 값을 쓰지 않고 한 줄 요약을 숨긴다.
  - 테스트: `test_kr_official_closes.py`(거래량 교정·저장소·`official_today` 경로), `test_snapshot_regular_volume.py`, `test_valuation_regular_close.py`(`last_closed_session` 포함), `test_close_quotes_regular.py`, `test_movers_why.py`, `api/_kr-regular-session.test.mjs`.
  - **남은 갭**: (a) 모든 종가·거래량 교정은 1분봉 조회 기한(약 7거래일)에 묶여 있다. 저장소는 스냅샷 유니버스 46종목만 쌓이므로 dpick처럼 그날그날 바뀌는 종목은 오래된 날의 거래량을 복구할 수 없어 평균 일수가 짧아진다(§51의 5일 하한). (b) 장중 대결판 `_vs-prices.prevClose()`는 15:30 봉 조회를 따로 구현한다 — 같은 값이지만 코드가 둘이다. (c) `fetch_news_live.py`의 시장 실측 대조는 토스 일봉 전일 종가를 쓴다(장중 게이트라 애프터장과는 무관하지만 §48의 토스 문제는 남아 있다). 수집은 §53으로 멈춰 있다.
- **종가 봉은 15:30 봉 하나가 아니다(2026-11-13 발견).** 종가 단일가 매매가 연장되면 종가 봉이 15:30이 아니라 15:31~15:39에 찍힌다 — 11/12 엘앤에프·한미약품·HD현대중공업은 15:30 봉 없이 15:32 봉 하나였고 그 값이 야후 공식 종가와 같았다. 정확히 15:30 봉만 찾던 코드가 종가를 못 찾아 그날 봉을 빼, 스냅샷 기준일(session_date)이 비었다. 이제 **그날 15:30~15:39 사이 첫 봉**을 종가 봉으로 본다(15:40부터는 장후 시간외 종가매매). 정규장 거래량은 09:00부터 그 종가 봉까지의 합이다. 파이썬 `kr_official_closes.closing_bar`와 JS `_kr-regular-session.isCloseWindow`(정규장 세션·`_vs-prices.prevClose`·`_vs-close.itemFinal`)가 같은 규칙이다(§30). 1분봉 조회 기한(약 7거래일)을 넘긴 예전 누락분(로그의 "공식 종가 없음 — 그 봉을 뺀다")은 되살릴 수 없다.

### 49. 종목 시그널 '어제랑 비교해서' — 장중 대결판 (2026-09-14 신설)

`/stocks/` 맨 위 `#vs-root`가 평일 09:01~15:30에 **직전 거래일 같은 시각**과 지금을 맞대 보여준다.
설계는 `docs/superpowers/specs/2026-09-14-stocks-vs-yesterday-design.md`, 구현 계획은 `docs/superpowers/plans/2026-09-14-vs-yesterday-plan1-intraday.md`.

- **라우트를 늘리지 않는다.** `/api/intraday?vs=intraday` 분기다(12/12 한도, §46). 계산은 `_vs-core`·`_vs-flow`·`_vs-prices`·`_vs-issues`·`_vs-intraday`.
- **판정·문장은 결정론이다.** ±0.3%p · ±1,000억 원 = "비슷해요". LLM이 끼지 않는다.
- **날짜 고정 조회.** 어제 값은 어제 날짜의 그 시각 이하 행만 쓴다. 없으면 그 칸을 비운다(§45).
- **수급은 합계 0 검사를 통과한 행만.** 개인+외국인+기관계+기타법인이 ±5억 밖이면 버린다 — 네이버 표의 열이 밀리면 여기서 걸린다.
- **1분봉 가격은 호가 단위 검사를 통과해야 숫자로 적는다.** 곡선에는 그대로 쓴다.
- **이슈 키워드 사전은 `web/data/issue-keywords.json`이다.** 사전에 없는 소재는 잡히지 않는다.
- **짧은 키워드의 오탐은 사전의 `exclude`로 막는다.** '유가'가 '유가증권', '기관'이 '위기관리'에 걸리던 것처럼 무관한 합성어는 `exclude: { 키워드: [합성어] }`에 넣는다. 값은 반드시 배열이다 — 문자열을 넣으면 글자 단위로 지워 매칭이 망가진다.
- **이슈 비교는 지금 꺼져 있다(C2, 2026-09-14).** 이슈 아카이브가 6개 상한으로 잘리고 최신 항목의 시각이 갱신 때마다 덮어써져(§10) "어제 이 시각까지"를 보장하지 못한다. 응답의 `issues`는 항상 null — 계산 코드(`_vs-issues.mjs`)와 사전은 남겨두고, 불변 장중 기록이 생기면 다시 켠다.
- **주도주 평균은 3종목이 모두 있을 때만.** 한 종목이라도 비면 칸을 그리지 않는다.
- **비교 시각은 확정된 같은 분 하나다(2026-09-15).** 지금 분의 진행 중인 1분봉과 **직전 분의 봉도 버린다** — 9/15 13:30 봉을 5초 간격으로 다시 읽으니 끝난 뒤 약 1분 동안 응답마다 값이 오갔다(코스피 6,627.19↔6,632.57). 그렇게 굳은 봉들 중 코스피·주도주 3종목·수급 표가 모두 가진 가장 이른 분으로 맞춘다. 화면은 2분쯤 늦게 따라온다. 한 원천만 2분(`LAG_MIN`) 넘게 늦으면 전체를 끌어내리지 않고 그 칸만 비운다. 9/15 10:11 실측에서 진행 중인 봉과 종목마다 다른 분이 섞여, 오늘 코스피 −0.02%(확정 −0.16%)·주도주 어제 평균 −4.40%(같은 분 −4.31%)가 나갔다.
- **주도주 비교는 대결판 카드의 표가 아니라 각 주도주 타일(`#us-linked-widget`) 안 '어제 같은 시각' 블록(`.vs-tb`)에 그린다.** 블록 머리에 비교한 확정 분을 적는다 — 타일 위 큰 가격은 실시간이라 블록의 '오늘'과 다를 수 있다. 1분봉 가격은 넥스트레이드 체결이 섞인 통합 가격(250,250원 같은 중간가)이고 기준 종가는 KRX 공식 종가다.
- **코스피 곡선은 차이를 색 띠로 보여준다(A안, 2026-09-15).** 같은 분에 두 곡선 값이 모두 있는 구간만 채우고(오늘이 위면 빨강·아래면 파랑), 선 끝에 값·차이 괄호, 왼쪽에 세로 눈금, 지금 선과 남은 장 음영을 둔다. SVG는 가로로 늘려 그리므로 글자는 넣지 않고 같은 비율(%)의 HTML로 겹친다. 두 끝 값이 가까우면 괄호를 빼고 라벨끼리 밀어낸다. 시안 `docs/prototypes/2026-09-15-vs-chart-variants.html`.
- **곡선을 H안으로 바꿨다(2026-09-17).** 두 곡선을 매끄럽게 그리고 그 사이를 칠한다 — 오늘이 어제보다 위면 빨강, 아래면 파랑(같은 날 잠깐 올렸던 D안은 면을 0% 기준으로 칠해 색이 '어제 대비'를 뜻하지 않았다). 같은 분에 어제 값이 없으면 칠하는 구간을 끊고(§0), 부호가 바뀌는 두 점 사이는 직선 교차점을 그림 경계로만 쓴다. 두 선 차이는 곡선 아래 칸에 **샘플 분마다 0축 세로 막대**(오늘−어제)로 그리고 끝에 지금 차이 %p를 적는다. 곡선 안 −%p 글자는 남은 장 칸에만 두고(왼쪽으로 넘기면 곡선을 덮는다) 장 끝 무렵·모바일에선 빼며, 아래 칸 끝 값이 대신한다. 매끄러운 곡선은 샘플 점을 지나지만 점 사이에서 살짝 넘칠 수 있다 — 값은 마우스 오버가 실제 샘플 점만 보여준다. 시안 `docs/prototypes/2026-09-17-vs-chart-styles.html`·`2026-09-17-vs-diff-color.html`.
- **곡선을 시안 B로 바꿨다(2026-10-28 사용자 결정).** H안은 두 곡선 사이를 칠해, 내내 오른 날(+1.97%에서 출발해 +6.53%)도 처음 30분 어제보다 덜 오른 구간이 파랗게 칠해져 '빠졌다가 올랐다'로 읽혔다. 이제 **면은 오늘 곡선과 0%선 사이**만 칠한다 — 0% 위면 빨강, 아래면 파랑. 색은 오늘의 오르내림만 뜻하고, 오늘 선도 지금 값의 부호로 칠한다(빨강·파랑). 어제와의 차이는 ① 카드 맨 위 세 칸(오늘 · 어제 같은 시각 · 차이, 확정 분 기준) ② 곡선 아래 **회색** 차이 막대(선 위 진하게 = 오늘이 높음, 아래 옅게 = 낮음, 끝 값도 색 없이)로 본다. 어제 끝 값·말풍선 차이 줄도 색을 뺐고, 곡선 안 차이 괄호는 없앴다. **어제 대비 판정에 빨강·파랑을 다시 쓰지 말 것** — 오르내림과 헷갈린다. 시안 `docs/prototypes/2026-10-28-vs-intraday-final.html`(고른 안만 모은 구성)·`2026-10-28-vs-intraday-readability.html`(후보 전부).
- **뒤에서 열린 탭은 보이는 순간 바로 불러온다(2026-09-15).** 숨은 탭에서는 요청을 건너뛰는데(2026-08-16 차단 사고), 예전엔 다음 60초 폴링까지 대결판이 비어 있었다. `visibilitychange`에서 보이게 되면 즉시 `load()`를 부른다.
- **수급은 코스피 시장 전체 합계다.** 주도주 표 아래에 붙어 3종목 수급으로 읽혀서 라벨을 '코스피 전체 · 투자자별 누적 순매수'로 바꾸고 안내 한 줄을 붙였다.
- **어제 데이터는 인스턴스 메모리에서 재사용한다(2026-09-15).** 어제 1분봉·전일 종가·어제 수급 표는 장중에 바뀌지 않으므로, 조립 1회당 네이버 요청이 26건에서 8건으로 준다(실측). 빈 응답·실패는 기억하지 않고 다음 조립에서 다시 부른다. 날짜가 바뀌면 통째로 비운다.
- **사용량 감시가 매일 돈다(2026-09-15).** `.github/workflows/usage-snapshot.yml`이 KST 12:10에 `scripts/usage_snapshot.py`를 돌려 `data/vercel-usage-log.json`에 쌓고, 폴링 API가 no-store로 돌아갔거나 팀이 차단되면 관리자에게 알린다. 2026-08-17 수동 실행 뒤로 멈춰 있었다. 대결판 API도 감시 목록에 있다.
- **재발 시 진단 순서**: ① `/api/intraday?vs=intraday` 응답의 `status`와 null인 필드를 본다. ② 코스피 `kospi.t`를 네이버 증권 화면과 대조. ③ `flow`가 null이면 `investorDealTrendTime` 표 모양이 바뀌었는지(열 수 11, 합계 0) 확인.

### 50. 자금 지도(ETF 자금흐름) 제거 (2026-09-15 결정)

사용자 요청으로 `/stocks/`의 **자금 지도를 데이터 수집까지 통째로 뺐다.** 서브탭은 `전체`·`특이신호` 2개가 됐다.

- 지운 것: 서브탭 `flow`, 홈 블록 `#flow-block`, 화면 `#flow-map`, `flow-map.js/css/test`, `stocks-home.js`·`.css`의 자금 지도 블록,
  수집 워크플로 `etf-flows.yml`, `build_etf_flows.py`·`build_flow_map.py`와 테스트, 데이터 `web/data/etf-flows.json`·`flow-map.json`·`data/etf_flow_history.json`,
  용어 설명의 자금 지도 항목·FAQ, 서비스 소개 문구, 공지 1건.
- **남긴 것**: `data/etf_exposure.json`(`build_etf_exposure`, 패시브 민감주)은 자금 지도와 다른 기능이라 그대로다. 옛 설계 문서·프로토타입은 기록으로 둔다.
- 되살리려면 이 커밋 이전 git 이력에서 꺼낸다. 롤링 히스토리(최근 7거래일)는 끊겼으므로 다시 켜면 첫 주는 윈도우가 짧다.


### 51. 네이버 시세 페이지 이전 — 마감 브리핑 시장 폭·업종·dpick·수급이 조용히 비었다 (2026-09-15 발견, 수정 완료)

**증상**: 9/11·9/14 마감 브리핑에 시장 폭 섹션이 없었다(9/10까지는 있었다). §1이 필수 확인 항목으로 둔
`market_breadth`·`investor_trading`이 둘 다 비어 나갔고 아무 알림도 없었다. 9/14 16:25 마감 잡 로그에는
`market breadth: parsing failed`, `sectors: 0개`, `dpick: []`, `investor trading: pattern not found`가 남아 있었다.
9/15 아침 잡도 `Investor trading: pattern not found`였고, `/api/market`의 `investor`는 `null`이었다.

**원인**: §47과 같은 유형이다. 네이버가 `finance.naver.com/sise/`·`sise_group.naver`·`sise_quant.naver`·
`sise_rise.naver`·`sise_index.naver`·`item/frgn.naver`를 `stock.naver.com`(클라이언트 렌더)으로 옮겼다.
옛 URL은 **302 + 빈 본문**을 주고, HTML 정규식은 예외 없이 0행을 읽었다.

**수정 — 새 페이지가 부르는 JSON으로 전환**:

| 항목 | 원천 |
| --- | --- |
| 시장 폭 | `/api/index/KOSPI/integration`의 `upDownStockInfo` |
| 업종 등락률·상위 종목 | `/api/stocks/industry`, `/api/stocks/industry/{no}` (번호는 옛 업종 번호와 같다. 코넥스 제외) |
| 급등주 | `/api/stocks/up/KOSPI` (보통주만) |
| dpick 유니버스·종목 수급 | `/api/stocks/quantTop/KOSPI`, `/api/stock/{code}/trend` |
| 장중 사이드바 수급(`/api/market`) | `/api/index/KOSPI/trend` |
| 마감·아침 브리핑 수급 | `finance.naver.com/sise/investorDealTrendTime.naver`의 15:31~15:40 행 |

ETF·ETN은 이름 키워드 대신 `stockEndType`으로 거른다.

**애프터장(§48)과 겹친 부분 — 새 JSON도 16:25엔 정규장 값이 아니다**:
- **수급**: 네이버 하루 합계는 애프터장 체결까지 누적한다. 9/14 시간대별 표 실측 — 15:30 행 개인 +29,190억
  (동시호가 전), 15:31~15:40 +29,722억, 16:06 +29,681억, 20:00 +30,351억. 그래서 `fetch_data.regular_session_investor()`가
  **15:31~15:40 사이 마지막 행**을 쓴다. 15:31 이전 행밖에 없으면(장이 안 끝났으면) 비운다. 마감 잡은 이 함수에
  위임한다(§30 단일 소스). 아침 잡도 같은 함수로 전 거래일 값을 쓰므로 전날 마감 브리핑과 숫자가 같다.
- **dpick**: `trend`의 종가·거래량도 20:00까지 누적이다(9/14 삼성전자 종가 248,500 / 공식 249,000, 거래량
  17,776,098 / 09:00~15:30 1분봉 합 16,559,147). 9/14 이후 행의 종가는 `kr_official_closes`, 거래량은 그날
  1분봉 합으로 바꾸고, 구하지 못하면 그 날을 평균에서 뺀다. 1분봉은 약 7거래일만 조회되므로 평균 일수가 20일보다
  짧아질 수 있다(5일 미만이면 그 종목을 건너뛴다).
- **업종·급등주**: 원천에 정규장 전용 값이 없다. 9/15 실측(15:58 → 16:12)에서 업종 79개 중 71개의 등락률이 바뀌고
  목록 현재가도 움직였다(010580 2,790 → 2,770). 그래서 **16:00 이후(또는 09:00 전) 실행에선 조회하지 않고 비운다.**
  16:25 마감 잡에선 두 섹션이 매일 빈다 — 틀린 값보다 낫다(§0). 정규장 값을 다시 채우려면 15:31~15:59에 수집하거나
  종목별 15:30 1분봉으로 다시 계산해야 한다(미구현).
- **시장 폭**: `upDownStockInfo`는 15:36·15:58·16:12 모두 254/623/40으로 같아 애프터장 가격을 따르지 않았다. 그대로 쓴다.
- **체결 시각으로는 판정할 수 없다**: 목록의 `localTradedAt`은 체결이 없어도 조회 시각으로 갱신된다(15:58 조회에서
  가격 변화 없이 15:58). 처음엔 이 값으로 가드를 만들었다가 실측으로 버렸다.

**가드(§47 패턴)**:
- 거래일에 비어 있을 수 없는 네 항목(`market_breadth`·`sectors`·`top_gainers`·`investor_trading`)이 비거나
  dpick 유니버스가 0건이면 **관리자 텔레그램 알림**. 시간대 때문에 일부러 비운 업종·급등주는 알림에서 뺀다. 발행은 멈추지 않는다 — 섹션이 빈 브리핑이 틀린 브리핑보다 낫다(§0).
- 같은 날 15:40 이후 저장된 `latest_kospi_close.json`의 값은 빈 재수집으로 덮지 않는다(§1의 16:30 재실행 대비).
- 테스트: `scripts/test_naver_market_collectors.py`(실응답 픽스처 `scripts/fixtures/naver_market/`),
  `api/_market-investor.test.mjs`.

- **방지 룰(원천의 '하루 합계'가 무엇을 합친 것인지 확인한다)**: 세션이 늘어나면 합계·종가·거래량의 정의가 조용히
  바뀐다. 새 원천으로 옮길 때는 값이 맞는지뿐 아니라 **어느 세션까지 누적한 값인지**를 시간대별 자료로 확인한다.
- **방지 룰(같은 원천 계열의 이전은 한꺼번에 온다)**: §47(리서치 게시판) 나흘 뒤 시세 페이지가 옮겨졌다. 한 곳이
  302로 바뀌면 같은 도메인을 쓰는 스크립트를 전부 `curl -I`로 점검한다. 9/15 기준 `entryJongmok.naver`
  (`fetch_valuation.py`)·`api/sise/etfItemList.nhn`(`build_etf_exposure.py`·`build_income_etfs.py`)·`investorDealTrendTime.naver`는 아직 200이다.
- **남은 갭**: (a) dpick의 종목별 외국인·기관 순매매 수량은 애프터장을 뺄 원천이 없다(시장 전체 수급과 달리
  시간대별 자료가 없다). 16:25엔 16:00~16:25 체결분이 섞일 수 있다. (b) 시장 폭의 `new_high`·`new_low`는 원천이 없어 0으로 채워져 "신고가 0"으로 표시됐다 —
  2026-10-28 수집·표시 모두 뺐다(§74). (c) `/api/market` 수급은 16:00 이후 애프터장이 섞인 장중 누적값이다.
- **재발 시 진단 순서**: ① 마감 잡 로그에서 `[fetch_closing]` 줄의 빈 항목과 `16:00 이후엔 목록 가격이 애프터장 값이라 비운다`
  문구를 구분한다(전자는 원천 고장, 후자는 시간대 가드). ② 원천 URL을 `curl -s -o /dev/null -w '%{http_code}'`로 연다.
  ③ 수급 값이 이상하면 `investorDealTrendTime.naver?bizdate=YYYYMMDD&sosok=01`의 15:30~15:40 행과 대조한다.

### 52. 패시브 민감주·거래량 순위 제거 + 홈 1단 (2026-09-15 결정)

사용자 요청으로 홈 '더 보기'의 **패시브 민감주·거래량 순위 화면을 API까지 뺐다.**

- 지운 것: 화면 `#passive`·`#ranking`, 홈 '더 보기' 블록, 라우트 `api/vol-top.mjs`(라우트 11/12), `scripts/build_etf_exposure.py`와 테스트,
  `data/etf_exposure.json`, 패시브 배지 툴팁·스타일(`stocks-home.css`·`stocks.css`), 용어 설명의 '패시브 노출' 문단, 사용량 감시 목록의 `/api/vol-top`.
- 확인한 소비자: `/api/vol-top`은 거래량 순위 화면만 채우고 있었다(홈 거래량·상승·하락 톱 위젯 자리 `#vol-top-rows` 등은 이미 페이지에 없었다).
  `etf_exposure.json`은 빌드 스크립트 말고 읽는 곳이 없었다(§50에서 남긴 판단은 이번에 뒤집혔다).
- **남긴 것**: `/stocks/income-designer/` 인라인 CSS의 패시브 스타일(그 페이지 전용, 이번 요청 범위 밖), 거래량 급증 배지(`.vol-surge-badge`, 섹터·종목 페이지가 쓴다).
- **홈이 PC에서도 1단이다.** '더 보기'를 빼면 왼쪽 칸(`.home-main`)이 비어 특이 신호가 오른쪽 1/3 칸에 갇히므로 홈 화면에만(`#home .home-cols`) 한 칸 그리드를 걸었다. 같은 클래스를 쓰는 특이 신호 전체 화면(`#signals-all`)은 2단 그대로다. 모바일 순서 규칙(`.sig-block{order:-1}`)은 그대로다.

### 53. 홈 장중 이슈 피드 제거 + 장중 이슈 수집 중지 (2026-09-15 결정)

사용자 요청으로 `/stocks/` 맨 위의 **장중 이슈 피드(`#bc-feed`)와 그 아래 '오늘 예측' 부줄(`#bc-sub`)을 뺐고, 장중 이슈 수집을 멈췄다.**

- **§13 타임테이블이 바뀐다.** 09:00~16:30의 `issue` 슬롯이 없어지고 07:30~16:30 내내 코스피 예측 카드를 보여준다. 마감(16:30~)·미국 예측(21:20~) 슬롯과 "오늘 ready일 때만" 규칙은 그대로다.
- **수집 중지(§10)**: `kospi-news-live.yml`에서 `fetch_news_live.py` 스텝과 `kospi-news-*.json` 커밋 경로를 뺐다. 같은 워크플로의 '왜 움직였나'(`movers-why-*`)·'종목별 관련 뉴스'(`stock-news.json`)는 주도주 위젯이 쓰므로 그대로 돈다. `daily_report.yml`의 옛 `kospi-news-live` 잡은 `if: false &&`로 막았다.
- **API**: `/api/data`의 `news-live` 허용 키를 지웠다(다른 키 `briefings-list`·`movers-why`는 그대로). 라우트 자체는 남는다.
- **확인한 소비자**: 브리핑 페이지(`main.js`)는 이 데이터를 더 이상 읽지 않았고(주석만 남아 있었다), 장중 대결판 이슈 비교는 §49 C2로 이미 꺼져 있다. 그래서 수집 중지의 영향은 홈 피드뿐이다.
- **남긴 것**: `scripts/fetch_news_live.py`와 테스트, 이미 쌓인 `web/data/kospi-news-*.json` 아카이브. 되살릴 때 워크플로 스텝만 되돌리면 된다.
- 계기가 된 화면에서 09:30 항목의 원문이 **전날 15:34 기사**였다(링크의 기사 번호 `2026091415342847890`) — §29의 "장이 열린 뒤 발행분만" 게이트를 통과한 경로는 따로 확인하지 않았다.

### 54. 대결판 축 확장 — 강도·주도권·수급 (2026-09-16~17)

§49 대결판이 "가격" 한 축(코스피 등락률·외국인 누적 순매수·주도주 3종목 평균)뿐이던 것에 세 축을 더했다.
**강도**(누적 거래량·일중 진폭), **주도권**(코스피200·코스닥 + 섹터 대표 3종목 평균·순위 이동),
**누가**(개인·외국인·기관 + 기관 세부 6칸: 금융투자·연기금·투신·은행·기타금융·보험). 새 파일
`api/_vs-axes.mjs`·`api/_vs-sectors.mjs`·`api/_vs-close.mjs`, 기존 파일 수정 `api/_vs-intraday.mjs`·
`api/_vs-flow.mjs`·`api/_vs-prices.mjs`·`api/intraday.mjs`(`?vs=close` 분기, **새 라우트 아님** —
11개 유지), `web/assets/vs-yesterday.js`·`.css`. 설계는
`docs/superpowers/specs/2026-09-16-vs-axes-design.md`.

**시간대별 카드(사용자 확정)**: 장 전(07:30~09:00) 카드 없음 — 어제 확정값은 전날 밤 이미 보여줬다.
장중(09:00~15:30)은 결론(곡선)·강도·주도권·수급 4장(`vs=intraday`). **마감 후(15:31~오늘 미국 브리핑 발행 전)는 메인 곡선(결론·곡선·근거 줄)만**(`vs=close`) — 2026-09-17 결정, 2026-09-22에 미국 브리핑 발행까지 늘렸다. 발행 여부는 21:00부터 `briefings-list.json`의 오늘 `us.state === 'ready'`로 판정하고(60초 폴링마다), 발행이 없는 날(미국 휴장)은 자정까지 남는다. 17:00에 '밤사이 미국 반도체 시황'이 위로 올라오면 곡선은 **섹터별 대표 종목 바로 위**로 내려간다(`stocks-home.js` 국면 재배치).
**미국 브리핑 발행 뒤~07:29는 카드 없음**(2026-09-17 사용자 결정 — 처음엔 강도 1장을 남겼지만 뺐다). 대결판 API도 부르지 않는다. 주말은 카드 없음. `slotOf`는 로컬
getter/offset 대신 `shouldPoll`과 같은 UTC+9 방식으로 짰다 — KST 밖 시청자에서도 슬롯이 안 틀어진다.

**대결판 결론 카드의 근거 줄(`.vsx-why`)은 오늘 코스피 등락률을 다시 적지 않는다.** LIVE 지수바가
같은 지표를 이미 보여주는데 근거 줄까지 적으면 한 화면에서 숫자가 갈린다 — 장중엔 LIVE가 실시간,
대결판이 확정 1분봉이라 약 2분 시차(13:24~13:30 사이 +1.04~+1.24%), 마감 후엔 LIVE 수급에 애프터장이
섞인다(§51 남은 갭, 9/15 확정 −11,863/+12,116/−16,825 vs LIVE −11,820/+12,173/−16,861). 값이 틀린 게
아니라 시점이 다른 것이다(13:28 LIVE `+1.10%`는 확정 13:28 봉과 정확히 일치). 그래서 근거 줄의 "가격"
항목은 "어제 이 시각엔 −0.78%였어요. 지금은 +1.81%p 더 높아요" 형태만 쓴다 — 오늘 절대값은 LIVE
바가 단독으로 담당한다. **이 규칙은 근거 줄 중 "가격"에만 해당한다** — "강도"·"주도권"·"누가"는
코스피 등락률이 아니라 거래량·진폭·기관 순매수라 승인 시안대로 오늘 절대값도 함께 적는다(예:
"거래량이 +24.05%(어제 63,729천주), 진폭은 1.26%(어제 1.32%)"). 마감 후·밤에는 수급 심층 카드
자체의 라벨을 "새 축 · 수급 심층"에서 "**정규장 확정 15:40**"으로 바꿔, 그 카드 숫자가 애프터장이
섞인 LIVE 바 수급과 다른 기준(정규장 확정)임을 밝힌다(`flowCard(axes, slot)`).

**결론 제목은 오늘의 방향을 먼저 말한다(2026-09-22 사용자 지적).** "오늘이 어제보다 약해요"만 쓰면, 어제와 오늘 모두 오른 날
(오늘이 덜 오른 날)에 지수가 떨어진 것으로 읽혔다. 그래서 `_vs-core.verdict()`가 오늘·어제 등락률로 문장을 고른다 —
"어제보다 더 오르고 있어요" · "오르고 있지만 어제보다 오름폭이 작아요" · "어제와 달리 내리고 있어요" · "어제처럼 오르고 있어요" 등.
마감 후엔 과거형("올랐지만 … 오름폭이 작았어요"). (2026-12-22부터 이 줄은 화면에서 빼고 같은 값을 세 칸이 맡는다, §68) 근거 줄(`vs-sub`)엔 **오늘·어제 값을 함께** 적는다(`코스피 오늘 +2.05% · 어제 같은 시각 +1.18% — 0.87%p 높아요`).
제목 색도 판정(세다/약하다)이 아니라 **오늘의 방향**을 따른다(`verdict.tone`) — 덜 오른 날을 파랑으로 칠하면 다시 하락으로 읽힌다.
이 줄에 오늘 절대값이 들어가 LIVE 바와 약 2분 시차로 숫자가 다를 수 있지만, 머리의 "어제 09:28 vs 오늘 09:28"이 기준 시각을 밝힌다 —
아래 근거 줄 "가격"은 여전히 오늘 절대값을 다시 적지 않는다.

**마감 후 데이터 규칙(§48·§51 재확인)**: 종목(주도주 타일·섹터 대표)의 기준가는 직전 거래일
**15:30 1분봉**이다 — 애프터장이 섞이는 종목에서만 이 규칙이 필요하다. **지수(코스피)의 기준가는
일봉 `day` 엔드포인트 종가다** — 지수는 애프터장 세션 자체가 없어 일봉 종가가 그대로 공식값이고,
`api/_vs-prices.mjs`의 `prevClose(kind='index', ...)`는 처음부터 그렇게 짜여 있었다. 2026-09-16
마감 브리핑 발행값(6,717.97 ▲90.71)으로 역산한 9/15 기준가 6,627.26이 일봉 종가와 정확히 일치했고,
같은 시각 1분봉(6,627.24)과는 소수점에서 갈렸다 — 이 문서에 처음 적었던 "기준가는 1분봉으로
통일한다"는 이 검증 전의 잘못된 판단이었다. 마감 후 수급은 **15:31~15:40 행** — 이 행으로 뽑은
9/15 수급(외국인 −15,711억 · 기관 −9,040억 · 개인 +8,320억)이 그날 마감 브리핑 발행값과 정확히
일치해 교차 검증됐다. 16:00 이후 실시간·일봉은 애프터장이 섞여 쓰지 않는다(§48). `status:'early'`는
15:30~15:39(수급 집계 공백)에 뜬다.

**2026-09-16 실측으로 확정한 한계**: 1분봉 조회는 약 7거래일까지(9/16 기준 9/8까지 조회되고 9/4는
0건). 지수 1분봉엔 거래대금이 없고 거래량(천주)만 있어 라벨을 **"거래량"**으로 쓴다("거래대금"이라
쓰면 §0 위반). 원/달러 환율은 분봉 자체가 없어 이번 범위에서 제외. 시간대별 수급 표는 과거 날짜도
페이지네이션으로 조회된다(1페이지만 보면 빈손으로 보인다 — 조사 중 실제로 한 번 잘못 판단했다).

**옛 "어제와 달라진 것" 카드는 뺐다(2026-09-17).** 개인·외국인·기관 누적 순매수를 가로 막대로 그리던 §49 카드가 새 "누가 사는가" 카드와 같은 숫자를 한 번 더 보여줬다. 그 카드 안에 있던 이슈 비교 렌더(C2로 꺼져 있던 것)도 함께 빠졌다 — 서버 계산 코드(`_vs-issues.mjs`)와 사전은 그대로라, 이슈 비교를 다시 켤 땐 화면을 새로 그려야 한다.

**섹터는 "대표 3종목 평균"이지 섹터 평균이 아니다.** 46종목 평균과 순위가 갈린다 — 9/16 13:30
실측에서 반도체가 46종목 기준 1위인데 3종목 기준으론 전력기기가 1위, 2차전지는 7위 vs 4위로
갈렸다. 조회량을 92건→48건으로 줄이려 3종목을 택한 트레이드오프이므로 카드 설명에 "섹터 대표 3종목 평균"을
박는다. 종목 이름은 2026-10-28부터 행에 마우스를 올리면(`title`) 보인다 — 화면에 늘어놓던 이름 줄은 시안대로 뺐다.
일부 결측이면 이름 옆에 실제 종목 수(n종목)를 적는다 — "3종목 대표"로 뭉개지 않는다.

**장중 아래 카드 세 장을 바꿨다(2026-10-28 사용자 결정, 시안 `docs/prototypes/2026-10-28-vs-intraday-final.html`).**
옛 카드는 어제·오늘 짝 막대 칸을 늘어놓아 강도 427px·주도권 1,226px·수급 840px(모바일)로 길었고 무엇을 봐야 하는지 흐렸다.
- **얼마나 뜨거운가 — 숫자 두 개.** 거래량은 어제 같은 시각 대비 %(서버 `vol.diff` 반올림), 진폭은 어제의 몇 배(`amp.t ÷ amp.y`)를 크게,
  그 아래 오늘·어제 값. 오른쪽 위 뱃지는 서버 판정 두 개(거래량 ±10%, 진폭 ±0.3%p)를 묶은 한마디(`heatWord`) — 판정이 없으면 뱃지를 뺀다.
  방향이 없는 양이라 빨강·파랑을 쓰지 않는다.
- **어디가 이끄나 — 시장 기준선.** 섹터를 오늘 등락순 막대로 그리고 코스피·코스닥 오늘 등락을 세로 점선으로 긋는다. 이름 앞 칸은 오늘 순위,
  뒤 ▲▼는 어제 대비 순위 이동(같으면 '–', 어제 순위를 모르면 표시 없음). 코스피 선을 넘은 섹터만 진한 빨강(못 넘은 상승은 옅은 빨강, 하락은 파랑). 아래 한 줄은 센 섹터를 적되,
  절반을 넘으면 약한 쪽을 적는다. 코스피 값이 없으면 그 점선·설명 꼬리·아래 한 줄을 뺀다. 코스피200 칸은 없어졌다.
- **누가 사는가 — 판 쪽 vs 산 쪽.** 가운데 선 왼쪽에 판 주체, 오른쪽에 산 주체를 쌓은 한 줄 막대를 오늘·어제 이 시각 두 줄(같은 눈금)로 놓는다.
  색은 매수 빨강·매도 파랑, 같은 쪽 안에서 가운데에 가까울수록 진하다. 기타법인은 최상위 `flow`에서만 오고(없으면 막대에서 빠진다),
  그쪽 합의 10% 미만이면 이름은 적지 않는다. 아래는 구도·길이 비교 한 줄, '기관 안에서는'(기관 합계·산 곳/판 곳 수 + 세부 주체 6곳을 같은 눈금의 좌우 막대로, 어제와 반대로 움직인 곳 한 줄). 2026-10-29 전엔 산 곳만 100% 비율 막대로 그려, 기관이 7,000억 넘게 판 날 +96억 산 기타금융이 '기타금융 100%'로 보였다 — **산 쪽만 따로 비율로 그리지 말 것.**
- **근거 4줄(`.vsx-why`)은 마감 후(close)에만 붙인다.** 장중엔 위 세 카드가 같은 내용을 보여준다. 첫 응답 전 자리(스켈레톤)도
  장중 카드 모양(세 칸·범례·곡선·차이 막대·시각축, PC 97/417px · 모바일 115/433px 실측)으로 바꿨다.

**실제로 겪은 결함과 방지 룰**:
- `amp.diff`가 반올림된 두 값끼리를 뺐다(계획 문서의 예시 코드 자체에 그렇게 쓰여 있었다) →
  미반올림 값으로 계산하도록 고쳤다. **설계 문서가 계획 문서의 예시 코드보다 우선한다** — 계획은
  기록이라 수정하지 않고, 구현만 설계를 따른다.
- `minuteBars()`가 `{t,v}`만 남기고 고가·저가·거래량을 버려, 실API로 조회하니 강도 축이 통째로
  비었고(`heatAxis` → vol `{t:0,y:0}`, amp `{t:null,y:null}`) 거래량 결측이 `null`이 아니라 `0`이라
  "0천주"라는 지어낸 숫자가 나갈 뻔했다(§0). 앞선 세 태스크의 단위 테스트는 가짜 봉에 h/l/vol을
  직접 채워 넣어 이 결함을 못 잡았다. → **순수 계산 모듈 테스트만으로는 부족하다. 실API 응답
  형태 그대로의 픽스처로 수집→계산을 잇는 테스트를 반드시 둔다.** 없으면 결측은 `0`이 아니라
  `null`로 낸다(§0 — 값이 없으면 지어내지 않는다).
- 기관 세부 6칸 중 값이 `null`인 항목에 2px 상승색 막대가 그려졌다(다른 미니바와 달리 null 가드가
  없었다) → 값이 없으면 막대 자체를 그리지 않는다.
- `vs=close`가 밤새 60초 폴링을 그대로 받게 됐는데 CDN `s-maxage=60`이라, 이미 확정된 같은 값을
  만들려고 원천 조립(약 110건 네이버 조회)이 **분당 1회**씩 밤새 돌 뻔했다 → `status:'ok'`(확정값)
  응답만 `s-maxage=1800`, 그 밖(`early`·`closed`·`waiting`)은 60 유지(`closeCacheControl`). §49의
  "대결판은 하루 몇 번만 조립된다"는 전제가 카드가 늘면서 깨질 수 있다는 것을 여기서 처음 확인했다.

**조회량(2026-09-17 09:48 장중 실측)**: 같은 fetch 참조로 조립 3회 시 129 → 32 → 32건(첫 회는 어제
값·기준가를 적재, 이후는 오늘 봉만). 기존 대결판(§49)은 조립당 8건이었으니 축 추가로 4배가 됐다.
**메모(`memoFor`)는 fetch 함수 참조별이다** — 조회량을 측정할 때 매번 새 fetch 래퍼를 만들면 메모
적중이 전혀 안 된 것처럼 보인다(측정 코드 자체의 함정이니 재현할 땐 같은 참조를 재사용할 것).

**남은 갭**: 밤 00:00~07:30엔 `vs=close`가 그 시각 기준 새 날짜로 closed를 반환해 강도 카드가
사라진다(고치려면 서버가 "직전 세션"을 고르게 바꿔야 한다). 토요일 00:10은 `slotOf`가 weekend로
분류해 금요일 밤 카드가 자정에 사라진다. 주도주 3종목(005930·000660·005380)과 섹터 대표가 겹쳐
오늘 봉 3건이 조립마다 중복 조회된다(§18과 같은 "조회량 중복"이지만 6%대라 이번엔 정리하지 않기로
판단했다). 주말 주간 비교는 미구현.

- **방지 룰(설계 문서가 계획 예시 코드보다 우선한다)**: 계획 단계에서 짜둔 예시 코드는 설계가
  명시한 규칙과 어긋날 수 있다(반올림 순서 같은 세부는 특히). 구현이 계획과 다르게 나왔다면
  계획이 틀렸을 가능성부터 의심하고, 계획 문서 자체는 기록이므로 고치지 않는다.
- **방지 룰(가짜 봉으로 만든 단위 테스트는 원천 응답 모양의 변화를 못 잡는다)**: 파서·집계 함수를
  테스트할 때 입력을 손으로 만들면 "그 함수가 옳게 계산하는가"만 검증되고 "원천이 실제로 그 필드를
  주는가"는 검증되지 않는다. 새 필드를 소비하는 계산을 추가할 때는 실API 응답을 캡처한 픽스처로
  최소 1개의 수집→계산 통합 테스트를 둔다.
- **방지 룰(카드 수를 늘리면 캐시 정책을 다시 계산한다)**: 응답에 "확정값이라 다시 안 변하는 값"과
  "아직 집계 중이라 곧 바뀔 값"이 섞여 있으면 캐시 헤더를 한 값으로 통일할 수 없다. 폴링 주기 ×
  조립 비용을 새로 곱해 "밤새 분당 조립"처럼 감춰진 배수 증가가 없는지 확인한다.
- **재발 시 진단 순서**: ① 강도 축이 비면 응답의 `axes.heat`를 보고, `minuteBars` 원본 반환에
  `h`·`l`·`vol`이 있는지 확인한다(§6 결함의 재발 형태). ② 마감 후 수급이 이상하면
  `investorDealTrendTime.naver`의 15:31~15:40 행을 그날 마감 브리핑 발행값과 직접 대조한다(§51의
  교차 검증 방법 그대로). ③ 조회량이 튀면 `vs=close` 응답 헤더의 `s-maxage`와 그 시각이
  `slotOf`의 어느 폴링 슬롯에 해당하는지 먼저 본다.

### 55. 상승 모멘텀 종목 블록 제거 (2026-09-17 결정)

사용자 요청으로 `/stocks/` 홈의 **⚡ 상승 모멘텀 종목(`#mom-track`)을 통째로 뺐다.** 아침 코스피 브리핑 픽의 진입·목표·손절을 장중 가격으로 추적하던 블록이다.

- 지운 것: `web/stocks/index.html`의 `#mom-track` 블록, `stocks-home.js` 블록 3(픽 로드·90초 가격 폴링·상태 배지), `#mom-track` 해시 스크롤 처리, `ueGate`의 모멘텀 표시 분기, `stocks-home.css`의 `#mom-track`·`.mt-*`, 용어집 `#momentum` 항목, 코스피 브리핑 템플릿(`sections/stock_picks.html`)의 "종목 시그널에서 트래킹 →" 링크와 `.picks-track-link` 스타일.
- **전용 API는 없었다.** 픽은 커밋된 `analysis_snapshot.json`을 읽었고, 가격은 공용 `/api/stocks-live`를 불렀다. 그 라우트는 주도주 타일·섹터 박스·섹터/미국 상세 페이지·브리핑 사이드바가 계속 쓰므로 남긴다. 이번 제거로 줄어드는 건 **장중 90초마다 한 번씩 나가던 픽 3종목 가격 조회**다.
- 밤 시간 섹션 재배치 코드가 `#mom-track`을 삽입 기준점으로 쓰고 있었다 — 기준점을 `#home .home-cols`(섹터·특이 신호 묶음)로 바꿨다. 기준점이 없으면 재배치 전체가 조기 return하므로, 블록만 지우고 이 코드를 두면 **밤사이 미국 반도체가 위로 안 올라온다.**
- **발행된 과거 코스피 브리핑 39편**에는 `/stocks/#mom-track` 링크가 남아 있다. §33대로 발행본은 고치지 않는다 — 링크는 `/stocks/` 맨 위로 떨어질 뿐 깨지지 않는다. 새 브리핑부터 링크가 빠진다.
- 되살리려면 이 커밋 이전 git 이력에서 꺼낸다.

### 56. 투자자별 시간대 수급 원천 이전 — 3일 수급 흐름·대결판 수급이 9/18부터 비었다 (2026-09-21 발견, 수정 완료)

**증상**: 마감 브리핑의 "3일 수급 흐름"이 9/15~9/17에서 멈췄다(사용자 발견). 9/18·9/21 마감 잡 로그에
`Investor trading error: HTTP Error 410` → `정규장 마감 수급 행 없음`이 남았고, 잡은 수급 없이 발행하도록 짜여 있어 성공으로 끝났다.
같은 원천을 쓰던 아침 브리핑 전일 수급, 대결판 "누가 사는가" 카드·근거 "누가" 줄도 함께 비었다.

**원인**: §47·§51과 같은 유형. `finance.naver.com/sise/investorDealTrendTime.naver`(시간대별 투자자 매매동향)가 2026-09-18부터 **HTTP 410**이다.
같은 계열의 `investorDealTrendDay.naver`도 410이고, `sise_trans_style.naver`는 `stock.naver.com/market/stock/kr/trend/trader`로 302된다.

**새 원천 — `stock.naver.com/api/domestic/market/trend/time?tradeType=KRX&marketType=KOSPI&startIdx={page}&pageSize=100`**

- 1분 단위, 최신순. `startIdx`는 오프셋이 아니라 **페이지 번호**다. **bizdate 인자를 무시하고 오늘치만 준다** — 과거 날짜를 받을 방법이 없다.
- 값은 `investorGubun`별 `diffValue`(원). 매핑은 네이버 화면 스크립트와 같다: 1000 금융투자 · 2000 보험 · 3000+3100(사모) 투신 · 4000 은행 · 5000 기타금융 ·
  6000+7000(국가·지자체) 연기금 · 7100 기타법인 · 8000 개인 · 9000+9001(기타외국인) 외국인. 기관계 = 1000~7000의 합.
- **`marketType`은 대문자 `KOSPI`여야 한다.** 소문자 `kospi`는 다른 값을 준다(같은 시각 개인 −29,947 vs −31,382).
- 검산(9/21 17:49 행): 개인 −31,382 · 외국인 −174 · 기관 +14,977이 `m.stock.naver.com/api/index/KOSPI/trend` 하루 합계와 일치했고, 개인+외국인+기관+기타법인 = 0이었다.
  파서는 이 합계 0 검사(±5억)를 행마다 하고, 벗어나면 그 행을 버린다(코드가 바뀌면 여기서 걸린다).

**과거 날짜 — 마감 잡이 저장한다**: 원천이 오늘치만 주므로 `fetch_data.regular_session_investor()`가 원천 날짜가 요청 날짜와 같을 때
그날 1분 시계열 전체를 `web/data/investor-time/{YYYYMMDD}.json`(억원, 오래된→최신)에 저장한다. 16:25 마감 잡이 쓰고 `git add web/ data/`로 커밋한다(§18 — 이 파일의 주인은 마감 잡).
지난 날짜(아침 브리핑의 전 거래일, 대결판의 '어제')는 이 파일을 읽는다. 대결판은 `https://doubleshot.space/data/investor-time/{날짜}.json`을 fetch한다.
**파일이 없는 날은 비운다** — 원천에서 되살릴 수 없으므로 다른 값으로 채우지 않는다(§0).

- 코드: `scripts/fetch_data.py`(`parse_investor_time_json`·`fetch_investor_time_rows`·`save_investor_time`·`load_investor_time`),
  `api/_vs-flow.mjs`(`parseInvestorTimeJson`·`liveFlowAt`·`storedFlowAt`). 두 파서의 규칙은 같아야 한다(§30).
- 복구: 9/21 치(353분)는 원천이 오늘치를 주던 17:50에 받아 저장했고, `supply_history.json`에 9/21(외국인 −1,719 · 기관 +14,924 · 개인 −29,790, 15:40 행)을 넣었다.
  **9/18은 되살릴 수 없어 비어 있다** — 다음 3일 수급 흐름은 9/17 다음이 9/21이다. 이미 발행된 9/18·9/21 마감 브리핑은 고치지 않는다(§33).
- 대결판 "누가 사는가"는 어제 저장본이 있는 날부터 돌아온다(9/22 장중부터 9/21 파일을 쓴다).
- 테스트: `scripts/test_naver_market_collectors.py`(새 원천 실응답 픽스처 `investor_time_20260921.json`·저장·날짜 불일치·깨진 페이지),
  `api/_vs-flow.test.mjs`. 대결판 조립 테스트는 옛 HTML 픽스처를 새 응답으로 바꿔 주는 `api/_vs-flow-testkit.mjs`로 기존 기대값을 그대로 검증한다.

- **같은 날 함께 발견 — 밸류에이션 구성종목도 410이었다.** `fetch_valuation.py`가 쓰던 `finance.naver.com/sise/entryJongmok.naver?type=KPI200`도 9/18부터 410이라
  `web/data/valuation.json`이 9/17에서 멈춰 있었다(5일 신선도 가드가 곧 섹션을 내릴 참이었다). `m.stock.naver.com/api/index/KPI200/enrollStocks?page=N&pageSize=50`(JSON)으로 바꿨다.
  9/21 재수집 결과 구성종목 199개로 9/17과 같고, 평가 132종목(9/17 133)이다. 같은 날 점검에서 `finance.naver.com` 중 남은 200은 `api/sise/etfItemList.nhn` 하나다.
- **방지 룰(원천 이전은 계열 단위로 온다 — 세 번째다)**: §47(리서치 게시판, 9/11) → §51(시세 페이지, 9/15) → 이번(투자자 동향, 9/18). `finance.naver.com` 경로가 하나 막히면
  남은 `finance.naver.com` 소비처를 전부 `curl -s -o /dev/null -w '%{http_code}'`로 점검한다. §51이 9/15에 "아직 200"이라 적어둔 `investorDealTrendTime.naver`가 사흘 뒤 410이 됐다.
- **방지 룰(원천이 '오늘만' 주면 저장이 곧 기능이다)**: 과거를 다시 받을 수 없는 원천은 그날 안에 저장하지 않으면 영영 잃는다. 저장을 부수 작업으로 두지 말고,
  비교·추세 기능이 그 저장본을 읽는 구조로 만든다. 저장 잡이 하루 실패하면 그날은 복구할 수 없다는 점을 알림 가드(§51)가 잡아야 한다.
- **재발 시 진단 순서**: ① 마감 잡 로그에서 `Investor trading` 줄의 HTTP 코드를 본다. ② `web/data/investor-time/`에 그날 파일이 생겼는지 본다(없으면 다음 날 아침 브리핑·대결판 '어제'가 빈다).
  ③ 값이 이상하면 그날 파일의 15:40 행 네 값의 합이 0인지, `m.stock.naver.com/api/index/KOSPI/trend`와 방향이 맞는지 대조한다.


### 60. gh-pages 푸시가 GitHub 500으로 실패해 미국 브리핑 텔레그램이 미발송 (2026-09-30 실사고, 수정 완료)

**증상**: 21:15 미국 잡([run 36713689939](https://github.com/pulum0083/daily30/actions/runs/36713689939))이 분석·검증·HTML·main 커밋·Vercel 배포까지 전부 성공했는데, `🌐 GitHub Pages 배포` 스텝이 `remote: Internal Server Error`로 실패해 잡이 멈췄다. 페이지는 `doubleshot.space`에 정상 발행됐지만 라이브 확인·텔레그램·이메일이 모두 건너뛰어졌다.

**원인**: GitHub 서버 측 일시 오류. 다만 이 스텝이 발송을 막을 이유가 애초에 없었다 — GitHub Pages는 저장소에서 비활성화 상태(`has_pages=false`, §17)라 gh-pages는 서비스 경로가 아니고, 라이브 확인(`check_page_live.py`)도 Vercel을 본다.

**복구**: `gh workflow run telegram-resend.yml -f briefing_type=us -f date=2026-09-30`(§32) — 발행된 스냅샷으로 텔레그램만 재발송. 이메일은 이 워크플로우 범위 밖이다.

**수정**: 3개 브리핑 잡의 gh-pages 스텝에 `continue-on-error: true` + `timeout-minutes: 5`.

- **방지 룰**: 발송(텔레그램·이메일) **앞에** 놓인 스텝은 전부 "이게 실패하면 발송을 막아야 하는가"를 답해야 한다. 서비스 경로가 아닌 부수 배포(gh-pages 등)는 발송을 막지 않게 한다(§21과 같은 계열).

### 58. 이미 나온 마이크론 실적을 미국 브리핑이 '발표 임박'으로 발행 (2026-10-01 실사고, 수정 완료)

**증상**: 마이크론 실적은 9/30 16:00 ET(= **10/1 05:00 KST**)에 나왔다(EPS 33.42 vs 예상 31.82). 그런데 10/1 21:17 미국 브리핑의 요약("오늘은 마이크론 실적이 … 분수령"), 1번 이슈("마이크론 실적 발표 임박 — HBM·D램이 승부처"), 픽 시나리오 2건이 모두 아직 안 나온 실적을 기다리는 서사였다(사용자 발견).

**원인**: RSS 수집(§31 처방으로 전환된 경로)이 모은 오늘 날짜 기사 15건 중 마이크론 기사가 4건이었다 — 00:00 CBC뉴스 "마이크론 실적 발표 **임박**…"(예고), 05:51 Bloomberg(전날 장 기사), 10:56 Reuters "Micron earnings help tech stocks"·18:17 Yahoo "Micron earnings offer support"(결과). 선별 LLM이 **예고 기사**를 골랐다.
- 선별 프롬프트에 "이미 발표된 사건은 결과 기사를 고르라"는 지시가 없었고, 목록이 오래된 순이라 예고 기사가 1번이었다.
- 그 기사의 원문 발행 시각은 정확히 `00:00:00` — 사이트가 날짜만 준다. 발행일 검증(§Google News 재크롤링 원칙)은 "오늘 날짜인가"만 보므로 통과했다.
- §22·§31의 실적 게이트(`_drop_stale_earnings`)는 **오래된** 실적을 오늘 일로 쓰는 것만 막는다. **이미 나온 실적을 예정으로 쓰는 것**은 §23이 남은 갭으로 적어둔 그대로였고, 그때는 코스피 프롬프트에 지시만 넣었다. RSS 경로엔 그 지시도 없었다.
- 발행 직전 `validate_event_tense`(§29)는 경제 캘린더 이벤트만 본다. 기업 실적은 대상이 아니다.

**수정** ([fetch_news.py](../scripts/fetch_news.py)):
- `_drop_preview_after_release()` — 실적형 + 예고형 표현(임박·앞두고·예정·Ahead of 등) + **주어 종목의 최근 실적 발표 시각이 지금 이전이고 7일 안**이면 항목을 뺀다. 시각은 yfinance `get_earnings_dates()`의 tz-aware 인덱스(16:00 ET)로 비교한다 — 날짜로 비교하면 KST '오늘 새벽' 발표가 하루 어긋난다(§29). 7일 창은 다음 분기 예고(직전 발표가 석 달 전)를 건드리지 않기 위해서다. 주어 판정은 §31 `_earnings_subject_tickers`를 그대로 쓰고, RSS 경로는 LLM이 '임박'을 빼고 다시 써도 잡히게 **원문 기사 제목**도 함께 본다. 발표 시각을 못 읽으면 판단하지 않는다(fail-open).
- RSS·google 두 수집 경로 모두에 연결(google 경로는 catalysts·headlines·key_indicators 전부).
- RSS 기사 목록을 **최신 발행순**으로 바꾸고, 선별 프롬프트에 "같은 사건이면 최신 기사, 이미 발표된 사건은 결과 기사"를 넣었다.
- 테스트 `scripts/test_preview_after_release.py`(10) — 실사고 리플레이·결과 기사 통과·발표 전 예고 유지·다음 분기 예고 유지·LLM 재작성·영문·비실적 예고·조회 실패·방관자 티커. 실데이터 리플레이로 그날 4건 중 예고 1건만 빠지는 것을 확인했다.

**그날 처리**: 발행 페이지(`/briefings/2026-10-01/us/`)의 스냅샷·HTML에서 마이크론 '임박' 서사만 걷어냈다(surgical, §23). 결과 기사로 내용을 새로 써 넣지 않았다 — 분석 단계를 거치지 않은 문장을 발행본에 넣지 않는다. 텔레그램은 다시 보내지 않았다(§16).

- **방지 룰(예고 기사는 쓰인 시점엔 참이고 읽히는 시점엔 거짓일 수 있다)**: 수집 창(오늘 날짜)과 사건 시각(05:00 KST)이 겹치면, 같은 날 안에 "발표 임박"과 "발표 결과"가 공존한다. 날짜 필터는 둘을 구분하지 못한다. 예정·임박을 말하는 문장은 **그 사건의 실제 시각을 브리핑 시각과 대조**해야 한다.
- **방지 룰(남은 갭을 프롬프트에만 적어두지 않는다)**: §23은 같은 실패 유형을 7/23에 겪고 KOSPI 프롬프트 지시로만 막았다. 수집 경로가 RSS로 바뀌자 그 지시는 따라오지 않았다. 실패 유형을 막는 장치는 **경로와 무관한 결정론 게이트**로 둔다(§28·§29와 같은 교훈).
- **재발 시 진단 순서**: ① 브리핑에 "임박·앞두고·예정"이 있으면 그 종목의 실제 발표 시각을 `yf.Ticker(t).get_earnings_dates()`로 본다(16:00 ET = 다음 날 05:00 KST). ② `data/news_summary_us.json`의 `catalyst_sources`에서 그 항목의 `published_at`이 발표 시각보다 앞인지 확인한다. ③ 게이트를 통과했다면 로그에 `이미 발표된 실적의 예고 기사 제외`가 없는 이유를 본다 — 예고형 표현이 정규식에 없거나(새 표기), 주어 티커가 `_NAME_TO_TICKER`에 없어 resolve되지 않은 경우다.

### 59. 국채금리의 '최고치'를 다우의 주장으로 오판해 코스피 아침 브리핑 발행 차단 (2026-10-01 실사고, 수정 완료)

**증상**: 07:25 코스피 잡([run 36785532497](https://github.com/pulum0083/daily30/actions/runs/36785532497))이 `🚫 발행 차단 — 지수 최상급 주장이 실측과 모순 (["다우 '최고' 주장이나 실측 -0.86% 하락"])`으로 멈춰 그날 아침 브리핑이 나가지 않았다. 문제의 문장은 "미국 10년물 국채금리는 5.29%까지 치솟으며 2002년 5월 이후 최고치를 기록했어요. 이 금리 부담이 다우를 -0.86% 끌…"이다. 최고치의 주어는 **국채금리**고 문장은 사실이었다.

**원인**: §28의 최상급 게이트(`validate_index_superlatives`, 수집 단계 `_superlative_claim_wrong`)가 지수명 **앞뒤 25자 창**에 최상급 표현이 있으면 그 지수의 주장으로 봤다. 창이 문장 경계를 넘어 다음 문장의 '다우'를 잡았고, 다우가 그날 하락했으니 모순으로 판정했다. 스칼라 산문이라 항목 제거가 아니라 **발행 차단**으로 갔다.

**수정**: [superlative_subject.py](../scripts/superlative_subject.py) 신설 — 두 게이트가 같이 쓰는 주어 판정기(§30).
- 최상급 표현마다 주어를 **하나만** 정한다. ① 같은 문장 안에서만 본다. ② 최상급 **앞**에서 가장 가까운 대상이 주어다 — 지수명뿐 아니라 국채금리·금리·유가·달러·환율·금값·코스피·주가 같은 **경쟁 주어**도 후보다. 그 사이에 '지만·반면·달리'가 있거나 30자를 넘으면 주어가 없다. ③ 앞에서 못 정하면 '최고치를 경신한 나스닥'처럼 **관형형으로 바로 뒤에 붙은** 지수만 주어로 본다('치솟으며 다우를'은 아니다).
- 주어를 못 정하면 어느 지수의 주장도 아니다(fail-open).
- 리스트 항목은 JSON으로 이어붙이지 않고 **필드별로** 본다 — 제목의 지수명이 본문의 최상급에 붙지 않게.
- §28 실사고 문장("나스닥이 사상 최고치를 경신", "나스닥 지수도 0.5% 오르며 사상 최고치를 경신")은 그대로 잡힌다. 테스트: `test_index_superlatives.py`·`test_news_index_gate.py`에 10/1 리플레이(차단하지 않음)·같은 문장 안 국채금리·대조절·가장 가까운 지수·관형형·필드 분리 11건 추가. 수정 전 코드에선 6건이 실패한다.

**그날 처리**: 발행되지 않은 브리핑은 다시 만들지 않았다(이 수정은 코드만).

- **방지 룰(주장의 주어를 거리로 정하지 않는다)**: "근처에 있으면 그 대상의 주장"은 문장 경계·다른 주어를 무시한다. §27·§28이 교차 매칭을 막으려 창을 25자로 좁혔지만, 창은 짧아도 **문장 경계를 넘는다**. 주어는 같은 문장 안에서, 경쟁 주어까지 후보에 넣고 가장 가까운 것 하나로 정한다. §31(방관자 티커)과 같은 계열 — 주장의 주어와 근처에 이름만 나온 대상을 구분한다.
- **방지 룰(차단 게이트는 오탐 비용이 가장 크다)**: 리스트 항목 제거 게이트의 오탐은 항목 하나를 잃지만, 스칼라 산문 **차단** 게이트의 오탐은 그날 브리핑 전체를 잃는다. 차단으로 가는 판정은 주어를 확정할 수 없으면 통과시킨다.
- **재발 시 진단 순서**: ① 차단 로그의 문장에서 최상급 표현('최고치' 등)의 실제 주어를 직접 읽는다. ② 주어가 지수가 아니면 `superlative_subject.attributed_superlatives(문장, _INDEX_NAME_SYMBOL)`로 어느 이름이 붙는지 본다. ③ 경쟁 주어 목록(`COMPETING_SUBJECTS`)에 그 주어가 없으면 추가한다 — 지수명의 부분 문자열이 되는 짧은 말('금' 등)은 넣지 않는다.

### 57. 코스피 예측을 시초가 기준으로 전환 (2026-10-12 결정, 10-13 발행분부터)

> **2026-12-23부터 확률은 밤사이 한국 주식 선물 평균으로 정한다(§103).** 아래 미국장 식은 선물 값을 못 받은 날의 대신이자 비교 기록이다. 방향·±10%p 구속 규칙은 그대로다.

**배경**: "코스피 예측이 계속 틀린다"는 지적으로 채점된 121거래일(2026-04-07~10-08)을 시가·종가로 나눠 봤다.

| 맞힌 대상 | 적중률(방향을 말한 115일) |
| --- | --- |
| 시초가 방향(전일 종가 대비 시가) | 74.8% |
| 종가 방향(그때까지의 채점 기준) | 66.1% |
| 장중 방향(시가→종가) | 46.1% |

예측 근거(직전 미국장 종가·지수선물·환율)는 **개장 갭**을 설명하는 정보다. 장중 변동(평균 2.04%)이 갭(1.77%)보다 커서 종가로 채점하면 자주 뒤집혔다 — 갭 1% 이상이던 78일 중 37일은 장중에 반대로 움직였다. 종가 기준 누적 63.6%는 "매일 상승" 기준선 59.5%와 4%p 차이였다.

**결정(사용자)**: ① 예측 대상을 시초가로 바꾼다. ② 과거 종가 기준 기록은 **다시 채점하지 않고 통계에서만 뺀다** — 당시 예측은 "종가 기준"이라고 하고 낸 것이다.

- **기준은 기록에 붙인다**: `prediction.basis = "open"`. `call_claude`가 코스피 분석에 찍고, 스냅샷·`briefings.json` 항목·화면 라벨·채점이 전부 이 값을 따른다. 값이 없는 기록은 종가 기준이다. **날짜로 가르지 않는다** — 옛 날짜를 재생성해도 라벨·채점이 바뀌지 않아야 한다. 이미 채점된 기록을 재실행해도 그때의 기준을 지킨다.
- **판정·집계는 `scripts/prediction_basis.py` 한 곳**(§30): `stats_rows()`(코스피는 시초가 기준 기록만), `outcome_pct()`(기준에 맞는 결과값), `legacy_kospi_rows()`.
- **채점**(`check_accuracy`): 시초가 기준 기록은 네이버 지수 일봉의 `openPrice` ÷ 직전 봉 `closePrice`로 갭을 내 `actual_open_pct`에 적고, `actual_direction`·`is_correct`를 갭으로 정한다. `actual_change_pct`(종가 대비)는 그대로 남긴다. **시가를 못 구하면 종가로 대신 채점하지 않고 보류한다**(§0).
- **프롬프트**: 예측 대상·`up_pct` 정의를 시초가로 바꾸고, "상승 마감"처럼 종가를 단정하는 문장을 쓰지 않게 했다. 장중은 예측이 아니라 관전 포인트로 쓴다.
- **화면**: 예측 스트립·설명 모달·og 설명이 "시초가 방향 예측"이 된다. 성적표·적중률 상자·신뢰 스트립의 적중률은 시초가 기준 기록이 **5건 이상**일 때만 나온다(전환 직후 "1건 100%" 방지). 성적표 모달에 전환 사실과 이전 기록 건수·적중률을 적는다.
- **텔레그램·이메일**: 아침 "시초가 예측: 상승 우위 (60%)". 마감 브리핑의 "오늘 아침 예측" 배지는 그 예측의 기준으로 채점한다 — 시초가 기준이면 오늘 시가 갭으로, 갭을 못 구하면 배지를 뺀다.
- `accuracy-summary.json`의 `kospi`는 시초가 기준만 센다. 종가 기준 옛 수치는 `kospi_close_legacy`에 동결해 둔다.
- 테스트: `scripts/test_open_basis_prediction.py`(9) + 캘리브레이션·성적표·배지 테스트 갱신.

**prior 재점검(같은 날, `scripts/fit_open_gap_prior.py` — 713거래일 2023-11~2026-10, 시초가 갭 기준)**:

| 항목 | 결과 | 조치 |
| --- | --- | --- |
| 기존 가중치 | 갭 방향 적중 전체 72.5% · 2026년 76.1%(항상 상승 60.2% · 56.9%). 2025년까지로 맞춘 회귀 가중치가 2026년 검증에서 이기지 못했다 | **그대로 둔다** |
| 원/달러(−0.8) | 갭 방향 적중 46.7%, 상관 +0.10(가중 부호와 반대). 빼도 같거나 조금 낫다(72.5 → 72.7%) | **가중 합산에서 뺐다.** 값은 계속 수집·기록한다 |
| EWY 원본 vs 잔차 | 잔차가 더 맞는다(상관 0.53 vs 0.49, 부호 69.8% vs 64.7%). 48일 표본에서 원본이 나아 보였던 건 표본 잡음이었다 | 잔차 유지 |
| score → 확률 | 로지스틱 `P = 1/(1+exp(−(0.422 + 0.244·score)))`. 2025년까지로 맞춰 2026년 검증 — 예측 80%↑ 구간 실제 90%, 20%↓ 구간 14%, Brier 0.167(기저율 0.247) | **`prior.up_pct`로 프롬프트에 주고 `prior_up_pct`로 기록한다.** up_pct는 이 값에서 출발하고 ±10%p를 넘기려면 근거를 쓴다 |
| strong 규칙 | 옛 규칙(EWY·SOX 크기 임계) 152일 83.6% → 확률 80%↑/25%↓ 244일 88.1%. 그 안에서 SOX·EWY 잔차 부호가 같으면 94.1%(202일), 엇갈리면 59.5%(42일) | **strong = 확률 극단 + SOX·EWY 잔차 같은 방향.** 엇갈리면 mid |

라이브 기록 49일(2026-07-28~10-12, 07:25 선물 포함)에서도 prior 부호 73.5% · AI 최종 방향 68.2%(시초가 기준), 확률 Brier는 새 환산 0.194 · AI up_pct 0.207이다.

- **방지 룰(작은 표본의 인상으로 가중치를 고치지 않는다)**: 48일 표본에선 "EWY 원본이 잔차보다 낫다"·"가중치를 다시 맞추면 좋아진다"로 보였지만 713일에선 둘 다 아니었다. 가중치를 바꾸기 전에 더 긴 표본과 **시기를 나눈 검증**으로 확인하고, 이기지 못하면 그대로 둔다.
- **재점검할 때**: `python3 scripts/fit_open_gap_prior.py`.
- **AI 반도체 시간외 신호 추가(2026-11-18, `ai_ah`, 가중 1.0)** — 미국 장 마감 뒤 07:25 KST까지 엔비디아·마이크론·브로드컴·TSMC·AMD의 시간외 평균 등락(`price_quotes`의 `since_close_pct`, `leading_signal.ai_after_hours`). 계기는 11/18 엔비디아 실적 밤 — 나스닥 선물은 마감 뒤 −0.1%로 그대로였는데 AI 반도체가 시간외 +2~4%였고, 예측 하락 57% → 시초가 +2.62%.
  · `scripts/fit_after_hours_signal.py`(야후 1시간봉 2년치 704거래일): 전체 72.6→74.0%, Brier 0.1776→0.1739, 빅테크·AI 장 마감 뒤 실적 밤 96일 75.0→80.2%, 시간외 평균 |1%| 이상 60일 68.3→81.7%. 시기를 앞뒤로 나눠도 두 쪽 모두 w=1.0을 골랐고 검증 구간이 나아졌다(75.0→75.3%, 70.2→72.7%). 10/26 점검의 'EWY·NQ 마감 뒤 드리프트'는 개선이 없었는데, AI 반도체 개별 종목의 시간외는 실적 반응을 직접 담아 달랐다.
  · 결과는 `scripts/config/after_hours_signal_backtest.json`(`--write`)에 남고 방법론 페이지가 읽는다. 확률식(PROB_A·B)은 그대로 — 더해도 Brier가 나아져 다시 맞추지 않았다.
  · 1시간봉이라 07:25 직전 1시간 안의 움직임은 시험에서 빠졌다(보수적). 라이브는 5분봉 체결가라 더 신선하다. `fit_open_gap_prior.py`의 727거래일 시험엔 이 신호가 없다(자료가 2년치뿐). 선물(NQ·ES)의 07:25 값은 과거를 되살릴 수 없어 백테스트에 없다 — 라이브 성적은 `briefings.json`의 `signals`·`prior_up_pct`로 본다.

**prior 구속 게이트(같은 날, `validate_analysis` 4-b·4-c)** — AI가 계산값을 뒤집으면 더 틀렸다(시초가 기준 prior 73.5% vs AI 68.2%).

- **방향**: prior 확률이 55% 이상이면 상승, 45% 이하면 하락으로 정해진 것으로 본다. AI 방향이 다르면(중립·혼조 포함) `call_claude --force-direction`으로 다시 쓰게 한다. 예전엔 strong prior와 정반대일 때만 강제했다. **45~55%는 동전 던지기 구간이라 AI 판단에 맡긴다.**
- **확률**: `up_pct`를 prior 확률 ±10%p 안으로 당기고 교정 로그를 남긴다(`clamp_prediction_to_prior`).
- **재생성이 실패하거나 재생성본이 여전히 다른 방향이면** 숫자만 고치지 않고 AI 원본을 그대로 발행하며 관리자에게 알린다 — "하락 우위"에 상승 확률 66%를 붙이면 한 화면에서 방향과 숫자가 어긋난다.
- prior 확률을 못 낸 날(신호 전부 결측)은 구속하지 않는다.
- 판정 함수는 `leading_signal.prior_side`·`direction_breaks_prior`·`clamp_up_pct`. 테스트: `test_leading_signal.py`(3) + `test_open_basis_prediction.py`(6 — 게이트 통합 3 포함).
- **알아둘 것**: 이제 방향은 사실상 계산값이 정하고 AI는 45~55% 구간과 ±10%p 안에서만 판단한다. AI의 역할은 방향 예측이 아니라 근거 서술과 관전 포인트다. 채점 시각(다음 거래일 09:10) — 시초가는 당일 09:10에도 채점할 수 있지만 종가 아카이브 저장과 엮여 있어 그대로 뒀다.

**2026-10-26 재점검 — 미국장 마감 뒤 움직임은 더해도 나아지지 않았다** (야후 1시간봉, 07:25 KST 이전에 끝난 봉만 사용 — 누설 없음, 2024-06~2026-10 581일)

| 후보 | 시초가 갭과 상관 | 기존 score와 상관 |
| --- | --- | --- |
| NQ선물 마감 뒤 드리프트(16:00 ET → 07:25 KST) | +0.15 | −0.01 |
| ES선물 마감 뒤 드리프트 | +0.12 | +0.03 |
| EWY 시간외 드리프트 | +0.22 | +0.09 |
| 직전 코스피 등락(평균 회귀) | −0.10 | +0.11 |

- 로지스틱으로 기존 score에 더해 검증 구간 셋(2025-07~ / 2026 / 역방향 ~2025-06)에서 비교했다. **적중률은 어디서도 오르지 않았고**(같거나 1~2일 낮음), Brier는 두 구간에서 0.003~0.006 좋아졌지만 역방향에선 나빠졌다. 직전 코스피 평균 회귀는 2026년 검증에서 75.8 → 71.7%로 오히려 깎였다. **넣지 않는다.**
- 드리프트가 큰 날(|NQ 드리프트| ≥ 0.5%, 24일)엔 드리프트 부호가 79% 맞고 score는 58%였지만, 표본이 너무 작아 규칙으로 만들지 않았다. 표본이 쌓이면 다시 본다.
- **라이브 계산이 백테스트 정의와 다르다는 것도 확인했다** — 라이브 `nq`는 07:25 값 ÷ 전일 종가라 나스닥 정규장 움직임을 한 번 더 세고, 라이브 `ewy`는 시간외 체결을 포함한다(10/23 기록 −5.16% vs 정규장 −4.98%). 그래도 지금 라이브와 같은 계산의 성적이 검증 모델과 같아서(세 구간 모두 적중률 차이 0~0.7%p) 고치지 않는다.
- **남은 가장 큰 후보는 코스피200 야간선물**(KRX 자체 야간시장, 18:00~다음 날 06:00)이다. 시초가 갭을 직접 가격으로 매기지만 공개 API가 없다 — KRX 정보데이터시스템은 T+1 조회, 실시간은 로그인·증권사 계좌가 필요하다. 붙이려면 증권사 Open API 키가 필요하고, 과거 일별 야간 종가로 먼저 백테스트한다.
- 같은 날(10/26) 실제 사례: 신호는 약한 상승(prior 64%, 발행 58%)이었는데 시초가 −0.92%로 빗나갔다. 미국 금요일 장 데이터에는 이 하락을 설명할 신호가 없었다.

- **미국만 쉰 다음 날(2026-11-25 결정)** — 추수감사절·노동절 다음 날 아침엔 직전 미국장이 직전 코스피 세션보다 오래됐다. 그 미국장의 SOX·나스닥·EWY·VIX·AI 반도체 시간외는 그 사이 코스피가 이미 반영했으므로 점수에서 빼고 나스닥 선물(`nq`, 휴장일에도 거래)만 남긴다(`leading_signal.STALE_ON_US_HOLIDAY`). 판정은 `session_label.us_signals_stale()` — `us_session_to_score()`가 None을 내는 조건과 같다. `fetch_data`가 `us_signals_stale`로 기록하고, 강도는 mid를 넘지 않으며, 요약 카드 '예측 근거 신호'에서도 뺀 신호는 보이지 않는다. 계기: 9/8(노동절 다음 날) 묵은 신호로 상승 74% → 빗나감.
- **방지 룰(맞힐 수 있는 것만 예측한다)**: 입력이 설명하는 구간과 채점 구간이 같아야 한다. 밤사이 정보로 종가를 채점하면 장중 변동이라는 설명 못 하는 구간이 결과를 지배한다. 예측을 만들 때는 "이 입력이 어느 시점까지의 가격을 설명하는가"를 먼저 적는다.
- **방지 룰(기준선과 나란히 본다)**: 적중률 하나만 보면 63.6%는 괜찮아 보인다. "매일 상승" 기준선(59.5%)과 구간별(시가·장중) 분해를 함께 봐야 실제 실력이 드러난다.


### 61. 코스피 아침 '월봉 5개월선 안착 종목' 코너 — 상승 모멘텀 종목 대체 (2026-10-25 결정)

코스피 아침 브리핑의 **상승 모멘텀 종목**(잭 켈로그 20일선, LLM이 고르는 픽)을 빼고 그 자리에 **월봉 5개월선 안착 종목**을 넣었다.
계획·검토·결정 기록은 `docs/plans/2026-10-25-monthly-ma5-corner/`, 프로토타입은 `docs/prototypes/2026-10-25-*.html`.

**조건(사용자 결정)** — `scripts/monthly_ma5.py`, LLM 없음
- 완성된 월봉 기준 **월말 종가가 5개월 이동평균선 위에서 3개월 이상 연속** 마감
- **진행 중인 이번 달 종가도 5개월선 위**. 완성 월봉만 보면 10월에 이미 5개월선을 깬 금융주 5종목이 '안착'으로 나왔다 — 아침 브리핑이 한 달 지난 신호를 보여주게 된다.
- 대상은 **종목 시그널 허브 46종목**. 9/14 이후 네이버 일봉 종가는 애프터장을 포함하는데(§48) 공식 종가 저장소가 이 46종목만 쌓기 때문이다. 코스피200 확대는 저장소를 넓힌 뒤 별도 판단.
- **외국인 보유율 3개월 변화는 카드 정보로만**. 거르기 조건이 아니다. 월봉 API 값은 정수라 일봉의 월말 값(소수 둘째 자리)을 쓴다.
- 맞는 종목이 없으면 **섹션째 숨긴다**(빈 카드·"해당 없음" 문구 없음).

**사실 확인 — "예외 없이 랠리"는 사실이 아니다.** `scripts/backtest_monthly_ma5.py`(코스피200 현재 구성종목, 신호 2011-01~2025-08)에서 조건 충족 뒤 12개월 상승 비율이 기준선과 차이가 없었고(49.6% vs 50.4%), 외국인 보유율 유지·증가 여부로 나눠도 개선되지 않았다. 그래서
- 코너 이름에 '추천'을 쓰지 않는다. 문구는 "조건을 충족한 종목"까지만.
- 섹션 하단에 **12개월 상승 비율과 기준선을 함께** 밝힌다. 이 수치는 `scripts/config/monthly_ma5_backtest.json`에서 읽는다 — 코드·템플릿에 박지 않는다(§20). **이 파일이 없으면 섹션을 숨긴다** — 문장 없이 종목만 보이면 '오른다'로 읽힌다.

**데이터 규칙**
- 일봉은 `kr_official_closes.official_day_rows()` — 9/14 이후 봉은 공식 종가로 교정되고, 공식 종가가 없는 봉은 빠진다.
- 2026-09 이후 달은 **월말 봉의 날짜가 실제 마지막 거래일인지 대조**하고, 다르면 그 종목을 판단하지 않는다. 처음엔 남은 행의 날짜(9/14 이후)로만 대조했다가, 9/30 봉이 빠지면 9월의 마지막 행이 9/10이 되어 검사를 빠져나가는 것을 테스트가 잡았다.
- 완성 월 = 실행일(pin이 있으면 pin 날짜)이 속한 달보다 앞선 달. 월초 첫 거래일 07:25에는 이번 달 행이 없으므로 이번 달 조건은 판단하지 않고 '지금 이격' 칩도 빠진다.
- `DS_PIN_SESSION_DATE`가 있으면 그 날짜 이후 행을 버린다(§37).
- 결과 `data/monthly_ma5.json`(gitignore) → `generate_html.build_monthly_ma5()`가 analysis에 주입해 스냅샷에 흡수(§45와 같은 구조). 데이터 파일은 `date`가 브리핑 날짜와 같을 때만 쓴다(§14).

**함께 지운 것(코스피만, 미국 픽은 유지)** — `fetch_data`의 `KOSPI_CANDIDATES`·`kospi_candidates`, `call_claude` 코스피 프롬프트의 종목 선택·실행 가이드·시나리오 규칙과 `stock_picks` 필수 필드(응답에 와도 버린다), 코스피 템플릿의 `stock_picks` include, 텔레그램 링크의 '종목 픽'. `picks-modal`·`stock_picks.html`은 미국 브리핑이 쓰므로 남겼다. 별도 배치잡은 없었다. 종목 상세 페이지의 '브리핑 픽 이력'은 과거 기록만 남고 새 코스피 픽은 더 쌓이지 않는다.

- **워크플로**: `kospi-briefing` 잡의 미국 이슈 채점 직후 `📈 월봉 5개월선 안착 종목 스크리닝`(`continue-on-error` + `timeout-minutes: 5`, §21). 실패하면 섹션만 빠진다.
- **테스트**: `test_monthly_ma5.py`(판정·이번 달 조건·월초·월말 봉 누락·pin·수급 정보·정렬), `test_monthly_ma5_render.py`(스냅샷 1순위·날짜 대조·빈 목록·백테스트 파일 없음·문구), `test_kospi_picks_removed.py`(코스피 픽 제거·미국 픽 유지).
- **방지 룰(검증되지 않은 주장을 기능 명세로 받지 않는다)**: 요청이 "예외 없이 오른다"처럼 사실 주장을 담으면, 만들기 전에 데이터로 확인하고 그 결과를 화면 문구에 반영한다. 기능은 만들 수 있어도 주장은 실을 수 없을 때가 있다.
- **같은 종목은 한 달에 한 번만**(사용자 결정 2026-10-27) — 월봉 조건이라 한 번 걸린 종목이 그달 내내 매일 나왔다(10/26·10/27 메리츠금융지주). `generate_html._drop_ma5_repeats()`가 같은 달 앞선 발행본 스냅샷(코스피는 kospi, 미국은 us)에 실린 종목을 뺀다. 데이터 파일을 읽을 때만 거르고 걸러낸 목록을 스냅샷에 저장하므로, 재생성해도 발행본 그대로다. 텔레그램도 같은 함수를 거친다. 다음 달에 다시 조건을 채우면 다시 나온다. 뺀 이름은 기록으로 `repeat_hidden`에 남긴다. 실을 종목이 없으면 브리핑·텔레그램·첫 화면 모두 섹션째 빠진다 — '조건을 채운 종목이 없어요' 같은 빈 문구는 어디에도 쓰지 않는다(사용자 결정 2026-10-27).
- **재발 시 진단 순서**: ① 섹션이 안 보이면 잡 로그의 `[monthly_ma5]` 줄에서 조건 충족 종목 수와 판정 실패 종목을 본다. ② 종목이 있는데 안 보이면 `data/monthly_ma5.json`의 `date`와 브리핑 날짜, `scripts/config/monthly_ma5_backtest.json` 존재를 확인한다. ③ 월말 종가가 이상하면 그 달 마지막 거래일 봉이 `kr_official_closes.json`에 있는지 본다.

### 62. 코스피 텔레그램 새 형식 + 재미있는 헤드라인 (2026-10-25 결정, 10-26 발행분부터)

**텔레그램(코스피 아침)** — `call_claude.save_telegram_message()`

```
🇰🇷 코스피 시초가 예측 | 2026.10.23
────────────────────
📉 하락 우위 93% (신뢰도 82%)

🎯 {todays_view.view_title}

👀 개장 후 볼 것
{todays_view.outlook[0].text}
────────────────────
🔗 전체 근거·이슈 점검 → https://doubleshot.space/briefings/{date}/kospi/
```

- 뺀 것: "지난 예측" 배지, 💬 reason_title 줄, 핵심 시그널 목록. 코스피 프롬프트의 `telegram_signals` 규칙도 지웠다(마감 브리핑은 그대로 쓴다).
- 두 문장 모두 웹 페이지 맨 위 헤드라인·'오늘 볼 것' 첫 줄과 **같은 필드**다. 텔레그램 전용 문장을 따로 만들지 않는다 — 페이지와 어긋나지 않고, 검증을 거치지 않은 문장이 생기지 않는다.
- view_title이 없으면 reason_title, outlook이 없으면 그 블록을 뺀다.
- **월봉 5개월선 안착 종목**(§61)이 페이지에 보이는 날만 '👀 개장 후 볼 것' 아래에 `📊 월봉 5개월선 안착 종목` 블록을 싣는다(최대 3종목, 종목명·연속 개월·지금 이격). 페이지와 같은 `generate_html.build_monthly_ma5()`로 읽는다 — 텔레그램은 HTML보다 먼저 만들어져 analysis에 아직 그 데이터가 없을 수 있다. 백테스트 설명 줄은 텔레그램에 싣지 않는다(2026-10-26 사용자 결정, 아래 참고).
- 맨 아래 투자 구루 한마디는 `send_telegram.pick_quote()`가 발송 직전에 붙인다 — 이 형식과 별개로 그대로 유지한다.
- **말풍선 폭**(사용자 요청 2026-10-27): 텔레그램 말풍선은 가장 긴 줄만큼 넓어지고 화면 끝에서야 접혀, 긴 문장 하나로 오른쪽 끝까지 찼다. `send_telegram.narrow_lines()`가 보내기 직전 본문 줄(명언 포함)을 구분선(─ 20칸) 폭에서 띄어쓰기 단위로 접는다(한글·이모지 1칸, 영문·숫자 0.55칸). 링크 줄은 설명과 주소를 두 줄로 나눈다 — 주소는 접을 수 없다. 코스피·마감·미국·재발송 공통. 2026-10-28 오전 24칸으로 넓혔다가 같은 날 오후 **21칸**으로 되돌렸다(24는 다시 넓어 보였다). 폭은 `send_telegram.NARROW_WIDTH` 한 곳에서 정한다. **구분선(─·━)은 2026-10-28에 모두 뺐다** — 머리·본문·바로가기·명언 사이는 빈 줄로 나눈다. 마지막 줄에 짧은 단어 하나만 떨어지면 앞줄 끝 단어를 함께 내린다.

**헤드라인(view_title)은 재미있어야 한다** — 웹 페이지 맨 위·아카이브 목록·텔레그램 첫 줄에 똑같이 나간다. 헤드라인이 밋밋하면 본문을 열지 않는다.
- 프롬프트 규칙(코스피): 그날만의 구체적 사실(기업·지표 이름이나 숫자)로 쓴다 · 긴장·반전·궁금증 · 30자 안팎 · 금지어("엇갈린 신호"·"관전 포인트"·"변수"·"주목"·"혼조"·"관망"·"~속 출발"·"~이냐 ~이냐").
- 2026-10 실례: "엇갈린 신호 속 출발"·"되돌림이냐 연장이냐"처럼 어느 날에나 붙는 제목이 많았고, 잘 된 날은 "반도체 수출 222% 폭증…"처럼 숫자·고유명사가 있는 날이었다.
- **숫자 게이트** `validate_analysis.fix_view_title_figures()`: 헤드라인의 등락률(%)은 게이트를 통과한 key_drivers·recap에 **같은 숫자**로 있어야 한다(부호는 보지 않는다). 없으면 key_drivers[0]의 굵은 첫 문장으로 바꾼다. 헤드라인에 숫자를 쓰라고 하면서 숫자 게이트를 두지 않으면 맨 위에 검증 안 된 숫자가 나간다(§0·§22).
- 재미를 위해 사실을 비틀지 않는다 — 방향 단정 금지·데이터에 없는 사건 금지는 그대로다.
- 테스트: `test_telegram_cta.py`(코스피 2건), `test_view_title_figures.py`(7).
- **마감 텔레그램도 같은 방식**(2026-10-25): 지수 두 줄 → 📝 아침 예측 채점(그대로 유지, 이모지만 🎯→📝) → 🎯 타이틀(`market_title` 또는 `reason_title`) → 서브 한 문장(`dek`) → 링크. 마감 프롬프트에 타이틀 재미 규칙과 **모든 형식 공통 `dek`(정확히 1문장)**을 넣었고, 페이지도 타이틀 바로 아래 같은 문장을 보여준다(`close_dek`). `dek`는 `SCALAR_PROSE` 금지 패턴 검사를 받는다.
  - 고친 결함: 옛 마감 텔레그램은 `market_title`·`telegram_signals`를 읽었는데 최근 매일 쓰이는 scenario·qa·signal 형식에는 둘 다 없어 "💬" 줄과 "핵심 시그널:" 아래가 비어 나갔다. 마감 프롬프트의 `telegram_signals` 규칙과 `_issue_first_sort()`는 지웠다(쓰는 곳이 없어졌다).
- **마감·월봉 줄 정리(사용자 결정 2026-10-27)**: 마감 텔레그램에서 KOSPI·KOSDAQ 지수 수치 줄을 뺐다 — 타이틀이 주인공이라 구분선 바로 아래 🎯 타이틀 → 서브 한 문장 → 📝 채점 순이다. 채점 줄은 `📝 아침 예측 상승 → 시초가 -0.92% ✗ (누적 78%)`, 월봉 줄은 `• 메리츠금융지주 3개월째 · 이격 +3.8%`로 짧게 써 "→"·괄호에서 줄이 끊기지 않게 했다(누적이 붙으면 괄호째 다음 줄로 넘어간다).
- **바로가기 링크**(2026-10-28): 주소를 그대로 보인다 — `🔗 전체 근거·이슈 점검 → https://…`를 `narrow_lines()`가 설명 한 줄·주소 한 줄로 나눈다. 같은 날 글자 링크(`<a href>`, https 없는 주소 표기)를 두 번 시도했다가 되돌렸다 — **보이는 글자와 실제 주소가 다른 링크는 텔레그램이 누를 때마다 'Open link?' 확인 창을 띄운다**(2026-10-28 미국 브리핑에서 사용자 발견). 주소 줄이 본문보다 길어 말풍선이 넓어지는 건 감수한다. 줄은 `send_telegram.link_line()` 하나가 만든다(코스피·마감·미국·대체 메시지 공통). 링크 미리보기는 꺼 둔다(§71).
- **금액 쉼표**(2026-10-27): `validate_analysis.fix_amount_commas()`가 제목·보조 문장(reason_title·market_title·dek·view_title)의 억·조·만·원 앞 네 자리 이상 숫자에 쉼표를 넣는다("6047억" → "6,047억"). "5500선"·"2026년"은 건드리지 않는다.
- **미국 텔레그램도 같은 형식**(2026-10-25): `📉 하락 우위 68%`(up_pct·down_pct 중 큰 쪽, 같으면 중립 — 미국엔 신뢰도가 없다) → 🎯 view_title → 👀 오늘 밤 볼 것(첫 이슈 제목) → 링크. 주의·경고에 처음 닿은 날과 전달 고점을 넘은 날엔 나스닥 체크 블록이 붙는다(§65).
- **미국 브리핑도 같은 규칙**(2026-10-25): 헤드라인 재미 규칙 + 보조 문장(dek) 1문장·최대 3문장. 단 미국 헤드라인에는 **숫자를 쓰지 않는다** — 미국에는 key_drivers 같은 숫자 게이트가 없어 대조할 근거가 없다. 금지어에 "이중 시험대"·"분수령"·"갈림길"을 더했다(2026-10 미국 헤드라인에서 반복된 말).

- **헤드라인 보강(2026-10-26 사용자 지적)**: 10/26 헤드라인 "메타는 울었는데 솔리다임은 웃었다, 오늘의 숙제"가 와닿지 않았다. dek·recap 어디에도 솔리다임 얘기가 없었고, 프롬프트 예시의 "A는 웃고 B는 울었다" 틀을 채우려 설명 없는 자회사 이름을 끌어온 것이다. 프롬프트 규칙 7~9를 더했다 — ⑦ 독자가 아는 주어만(지수·대형주·미국 대표 기업·금리/환율/FOMC), ⑧ 헤드라인의 이름은 dek가 다시 꺼내 설명, ⑨ 대비 틀은 두 쪽 모두 오늘 근거에 있을 때만. 결정론 게이트는 아직 없다(한국어 고유명 추출이 어렵다) — 같은 일이 되풀이되면 "view_title의 고유명이 dek·recap에 나오는지" 게이트를 검토한다.
- **텔레그램 월봉 5개월선 안내 줄(2026-10-26 사용자 지적)**: "※ 같은 조건 뒤 12개월 상승 비율 49.6%(아무 종목 50.4%) — 매매 신호가 아니에요."가 무슨 말인지 모르겠다는 지적으로 "※ 지난 15년 이 조건이 나온 종목이 1년 뒤 오른 비율은 49.6%로, 아무 종목(50.4%)과 비슷했어요."로 바꿨다가, 그래도 한 줄로는 뜻이 전달되지 않는다는 판단으로 **텔레그램에서는 줄째 뺐다**(사용자 결정 B안). 설명은 페이지의 "근거와 면책 고지"(접힘)에만 있고, 그 문장도 같은 쉬운 말이다 — 차이가 2%p 이상 벌어지면 "아무 종목·아무 달은 N%였어요"로 쓴다.

### 63. 코스피 아침 브리핑 3단 구조 — 30초 요약 카드 · 오늘의 이슈 점검 · 월봉 5개월선 (2026-10-26 결정, 10-27 발행분부터)

첫 화면에서 예측을 바로 보게 하고 본문 중심을 "오늘의 이슈 점검"으로 옮겼다. 계획·결정 노트는 `docs/plans/2026-10-25-kospi-briefing-3tier/`, 프로토타입은 `docs/prototypes/2026-10-25-kospi-briefing-3tier.html`.
모바일에서 요약 카드 108px · 이슈 점검 471px(옛 구조 예측 1,763px · 국내 이슈 1,169px)로 프로토타입과 같다.

- **① 30초 요약 카드**(`sections/briefing_hero.html`): 시초가 방향·확률(같은 크기) + 신뢰도, 헤드라인 `todays_view.view_title`, 보조 문장 `todays_view.dek`, 어제 예측 칩, 정의 한 줄. **적중률 칩·위로 한 줄(comfort_line)은 넣지 않는다.** 머리의 생성 시각은 `generated_time`이다(프로토타입의 '06:35'는 하드코딩이었다).
- **어제 예측 칩**(`build_prev_prediction`): 07:25엔 전날 예측이 아직 채점 전이다(정확도 체크가 다음 거래일 09:10). 그래서 채점 기록이 없으면 전날 시초가 갭을 지수 일봉으로 구해 같은 규칙(`classify_direction_correct`)으로 채점하고, 그것도 못 구하면 칩을 뺀다 — 더 오래된 결과로 대신하지 않는다(§16). 결과는 `analysis["prev_prediction_result"]`로 스냅샷에 저장된다. 종가 기준 옛 예측은 칩을 만들지 않는다. 라벨은 실제 날짜로 정한다 — 어제가 아니면 '지난 금요일'·'9/30(화)'(§24).
- **② 오늘의 이슈 점검**(`sections/issue_check.html`): 미국 · 실측(`us_issue_results` 카드, 숫자는 여기서 한 번만) → 국내 · 뉴스(`domestic_issues`) → 외국계 · 뉴스(`ib_korea_views`) → 오늘 볼 것 · AI 해석(`todays_view.outlook`). 카드마다 데이터가 없으면 그 카드만, 전부 없으면 섹션째 빠진다(§0).
  - 미국 카드에 **코스피 영향 칩(▲/▼)을 붙이지 않는다** — 근거 데이터가 없다(프로토타입은 세 장 모두 ▼로 하드코딩). 판정을 붙이지 않는 §45와 같은 원칙이다.
  - 국내 **관련 종목** 링크는 제목 키워드 규칙(`ISSUE_RELATED_KR` — 반도체·메모리·HBM → 삼성전자·SK하이닉스)이다. AI 판단이 아니므로 'AI 해석'이라고 쓰지 않는다. 상세 페이지가 있을 때만 링크한다(§36).
  - 미국 태그·국내 카드 제목은 실제 세션·날짜로 쓴다('지난 금요일 미국 · 실측', '10월 22일 장 마감 이후 국내 소식').
  - 미국 카드는 '실측' 태그를 묶음 위에 **한 번만** 달고(ET 세션 날짜 함께), 칩은 **쪽(side)별로 라벨을 붙여 묶는다** — 문장(check_line)은 한쪽만 말해서 다른 쪽 종목 칩이 설명 없이 붙어 있었다. 쪽이 하나면 라벨이 문장과 겹쳐 뺀다.
  - 국내 뉴스엔 **절대 시각**('시사캐스트 · 10/22 21:44')을 붙인다. 발행 뒤 굳는 정적 페이지라 '3시간 전' 같은 상대 시각은 읽는 시각에 따라 틀린다(§20). 상대 시각 계산 함수(`_rel_time_label`)는 쓰는 곳이 없어져 지웠다.
- **모바일 가독성(2026-11-11 사용자 결정 B안, 시안 `docs/prototypes/2026-11-11-issue-check-readability.html`)** — 카드 타이틀만 16.5px·800으로 크게, 기사 제목은 14.5px·보통 굵기로 위계를 나눈다. 타이틀→본문 12px(예전 4px), 기사 사이 12px. 국내 뉴스의 출처·시각은 제목 아래로 내린다(예전엔 오른쪽에 붙어 제목이 좁게 꺾였다). 외국계 투자 의견은 작은 배지, '오늘 볼 것'은 1·2·3 번호 목록. 스타일만 바꿔(`style.css` `.ic-*`) 이미 발행된 페이지에도 함께 적용된다.
- **③ 월봉 5개월선 안착 종목**(§61) 그대로, 섹션 아래 여백 28px. 백테스트·면책 문단은 `<details>`로 기본 접힘이고 요약줄은 "근거와 면책 고지"다(상투적인 "매매 신호가 아니에요"는 뺐다).
- **근거 전체 보기(key_drivers·WHY·WHAT·SO WHAT)는 넣지 않는다.** 코스피 화면에서 뺀 템플릿: `todays_view`·`prediction`·`prediction_strip`·`us_issue_results`·`domestic_issues`·`ib_korea_views`·`why_what_so`·`flow_chain`·`key_numbers`(코스피만 쓰던 것이라 파일째 지웠다). **`scenario_split`·`qa`·`signal_board`·`_comfort_line`은 마감 브리핑이 계속 쓴다 — 지우지 말 것.** 마감은 `format_in_view`를 넘기지 않아 이 섹션들이 제목과 `close_dek`를 그린다.
- **성적표 '최근 15건'**: 시초가 채점이 15건 미만이면 숨긴다(`sc_show_recent15`). 2026-10-26 점검에서 계산은 맞았지만 9건을 '최근 15건'으로 표시해 누적 9건과 같은 숫자가 두 번 나왔다.
- 테스트: `scripts/test_kospi_3tier.py`(어제 예측 칩 채점·생략·라벨, 카드별 생략, 코스피 칩 부재, 관련 종목 존재 게이트, 성적표 라벨, 마감 공유 섹션 회귀).
- **남은 갭**: (a) `call_claude`는 여전히 근거 형식(`analysis_format` 로테이션, why/what/so_what·num_cards 등)과 `key_drivers`·`comfort_line`을 만든다 — 화면에 안 나오는 출력이라 프롬프트를 줄일 여지가 있다. §34 형식↔본문 게이트도 코스피 화면엔 더 이상 영향이 없다. (b) `build_ib_korea_views()`엔 날짜 검사가 없다(국내 이슈엔 있다). (c) 렌더 확인은 코스피만 했다 — 로컬 `latest_kospi_close.json`이 낡아 마감 렌더는 수급 기록(`supply_history.json`)을 덮어쓰므로, 마감은 발행본에 새 CSS를 입혀 확인했다. **로컬에서 마감을 `render_briefing`으로 렌더하면 수급 기록이 바뀐다 — 렌더 뒤 `git status`를 확인할 것.**

### 64. 현직 인물·사건 날짜 가드 — '파월 발언'과 '금요일 메타 충격' (2026-10-26 발견, 수정 완료)

**증상**: 10/26 코스피 아침 브리핑(텔레그램 포함)의 '개장 후 볼 것'이 "금리는 동결 전망이지만 **파월 발언 톤**이 다음 방향을 좌우해요"라고 썼다. 연준 의장은 2026-05-22부터 **케빈 워시**다(§29에서도 같은 오류가 있었다). 같은 브리핑의 dek·복기는 목요일(10/22, 메타 −6.98%·SOX −6.72%) 충격을 "지난 금요일 미 증시는 메타 우려로 흔들렸어요"로 썼다 — 금요일은 SOX +0.44%·DRAM +3.02%로 반등했다.

**원인**: 모델은 학습 시점의 인물을 쓴다. 날짜는 모델이 직전 미국장 일봉 하나만 받아 사건이 어느 날 일인지 가를 근거가 없었다. 사람 이름과 정성적 날짜 서술은 어떤 수치 게이트도 보지 않는다.

**수정**:
- `scripts/config/officeholders.json` — 현직 인물 표. 바뀌면 여기만 고친다.
- `call_claude._officeholder_directive()` — 전 브리핑 프롬프트에 현직 인물을 못박는다.
- `validate_analysis.fix_officeholder_names()` — 발행 직전, **역할 표현이 바로 붙은** 전임자 이름(파월 의장·발언·기자회견·회견·입·톤·메시지·연설·코멘트)만 현직으로 바꾼다. 파월은 2028년 1월까지 이사로 남아 이름을 통째로 지우면 안 된다 — 역할 없이 남은 언급은 경고만 남긴다.
- `fetch_data._recent_sessions()` → `us_recent_sessions`(나스닥·S&P500·SOX 최근 3세션 날짜별 등락) + `call_claude._us_session_log_directive()` — 코스피 프롬프트에 날짜별 일지를 주고, 사건은 실제로 움직인 날짜로 쓰게 한다. 1년 일봉에서 만들어 추가 조회가 없다.
- 테스트 `scripts/test_fact_guards.py`(6) — 실사고 문장 교정, 역할 없는 전임자 언급 유지, 월요일 일지 표기.
- 10/26 근거로 다시 써본 결과(발송 없음): 모델이 스스로 "케빈 워시 의장"으로 썼고 헤드라인은 "D램 ETF 하루 만에 +3.02%, 패닉은 끝났나"로 날짜가 맞았다.

- **방지 룰(사람 이름은 검증 대상이다)**: 수치 게이트는 숫자만 본다. 인물·직함처럼 시간이 지나면 바뀌는 사실은 설정 파일로 정본을 두고, 프롬프트와 발행 전 교정 양쪽에서 같은 표를 쓴다.
- **방지 룰(날짜를 가를 근거를 준다)**: 모델이 직전 세션 하나만 보면 며칠 사이 사건을 한 날로 뭉친다. 사건의 날짜가 중요한 브리핑에는 날짜별 실측 일지를 함께 준다.
- **남은 갭**: "세션 라벨 + 급락" 같은 정성 날짜 서술을 실측과 대조하는 게이트는 없다(오탐이 발행 차단으로 이어질 위험). 되풀이되면 경고 수준 게이트를 검토한다.

### 65. 미국 브리핑 '나스닥 체크' 섹션 + 텔레그램 나스닥 경고 블록 (2026-10-26 결정, 10-26 발행분부터)

계획·결정 노트 `docs/plans/2026-10-25-us-nasdaq-overheat/`, 프로토타입 `docs/prototypes/2026-10-25-us-briefing-nasdaq-overheat.html`. §61(월봉 5개월선)·§62(텔레그램)와 같은 구조다.

- **지표**: 나스닥 종합지수(^IXIC) 이번 달 월봉 고점 ÷ 월말 종가 60개월 평균(진행 중인 이번 달 종가 포함) − 1. 60% 미만 ✓ 정상(초록) · 60% 이상 ⚠️ 주의(황색) · 70% 이상 🚨 경고(빨강). 판정은 `nasdaq_overheat.level_of()` 하나다. **주의 기준은 처음 60%였고, 2026-10-26 65%로 올렸다가 2026-11-03 다시 60%로 되돌렸다**(둘 다 사용자 결정). 65%로 올린 이유는 60%대가 몇 달씩 이어지면 매일 같은 표시가 나오기 때문이었다 — 그 구간이 오면 이 문제가 다시 생긴다. 기준을 바꾸면 `level_of`·`home-hero.js`의 60·70과 백테스트 파일을 함께 바꾼다. 2026-10-23 기준 +59.8%(고점 27,722.8 · 60개월선 17,349.5).
- **수집** `scripts/nasdaq_overheat.py` → `data/nasdaq_overheat.json`(gitignore). us-briefing 잡의 fetch_data 다음 스텝(continue-on-error · timeout-minutes 5). **야후 일봉(1971~)을 월별로 묶는다** — 야후 월봉 API는 진행 중인 달의 고가를 틀리게 준다(2026-10 월봉 고가 26,111.6, 일봉 최대 27,722.8). `range=max` 월봉은 1984년부터 듬성듬성(169개월)이라 쓰지 않는다.
- **렌더** `generate_html.build_nasdaq_check()` — 스냅샷 1순위, 데이터 파일은 날짜가 브리핑 날짜와 같을 때만(§45). 데이터·백테스트 파일 중 하나라도 없으면 섹션째 생략. 템플릿 `sections/nasdaq_check.html`, 위치는 **'오늘 점검할 이슈' 아래**(사용자 결정 2026-10-26 — 프로토타입은 관점 바로 아래였다). 이번 달 고점·60개월선·60% 위 연속 개월, 게이지(0·60·70·100+), 2014년 이후 월별 그래프.
  - **정상(60% 미만)일 땐 섹션째 숨긴다**(2026-10-26 사용자 결정 — 처음엔 항상 표시였다). `build_nasdaq_check()`가 빈 dict를 돌려주지만 데이터는 analysis에 먼저 넣으므로 스냅샷과 종목 홈 '구조 신호' 줄에는 남는다. 종목 홈 미국 카드의 나스닥 칩(`home-hero.js nasdaqChip`)도 같은 기준으로 60% 미만이면 빠진다 — 그 파일의 60·70은 이 기준과 함께 바꾼다.
  - **그래프 글자·점은 SVG 밖 HTML로 겹친다** — `preserveAspectRatio="none"` SVG 안에 글자를 두면 모바일에서 가로로 눌린다. 좌표는 `_nasdaq_chart()`가 퍼센트·`calc()`로 계산한다.
  - 하단 과거 통계·면책은 `<details>` "근거와 면책 고지"로 기본 접힘(사용자 결정 2026-10-26). 비교 문구("보다 오히려 높았지만"·"보다 낮았고")도 수치에 따라 고른다.
- **과거 통계** `scripts/backtest_nasdaq_overheat.py` → `scripts/config/nasdaq_overheat_backtest.json`(커밋). 코드·템플릿에 숫자를 박지 않는다(§20). 정의: 1990-01 이후 60개월선이 있는 달, 12개월 뒤 수익률은 월말 종가, "12개월 안 −20%"는 다음 12개월 **월 저가** 최솟값(종가로 하면 40.4%라 프로토타입 51%가 나오지 않는다). 2026-10-23 결과(60% 기준): 60% 넘은 달 64개월, 60~70% 뒤 12개월 평균 +27.9%(15개월)·전체 +15.0%, 70% 이상 뒤 −20% 51%(전체 19%), 70% 이상 시기 1997~2000·2020~2021.
  - 프로토타입과 다른 두 값(전체 14.9% → 15.0%, 1998~2000 → 1997~2000 — 1997년에 70% 넘은 달 4개월)은 데이터 값을 그대로 쓴다.
  - `test_committed_backtest_file_matches_script`가 커밋된 파일과 스크립트 결과를 픽스처(`scripts/fixtures/nasdaq_monthly_20261023.json`)로 대조한다. **백테스트를 다시 돌리면 픽스처도 같은 날짜로 함께 갱신한다.**
- **텔레그램** `call_claude._nasdaq_change_lines()` — 수집 잡이 매일 일봉으로 판정하고(`nasdaq_overheat.high_event`), **두 경우에만** 그날 미국 브리핑에 싣는다(2026-11-03 사용자 결정 — 그 전엔 70% 이상이면 매일 경고가 나갔다).
  1. 월봉 고점이 주의(60)·경고(70)에 **처음 닿은 날** — ⚠️·🚨 아이콘과 함께. 그 구간에 머무는 날은 다시 보내지 않는다.
  2. 월봉 고점이 **전달 고점을 처음 넘은 날** — 그달에 한 번.
  ```
  ⚠️ 나스닥 체크 5월 +60.1% · 주의
  주의 기준 60%를 넘었어요.

  📊 나스닥 체크 10월 +57.5% · ✓ 정상
  9월 고점(27,289)을 넘었어요.
  ```
  경고면 `※ 과거 70% 넘은 달 뒤 12개월 안에 -20% 넘게 빠진 경우가 51%였어요(전체 19%).`를 덧붙인다. 판정은 월봉 고점으로 한다 — 60개월선은 종가를 따라 매일 소수점이 움직인다. 새 달 첫 거래일은 고점이 초기화돼 이미 60% 위면 한 번 나간다. `last_date`가 직전 미국장이 아니면 싣지 않는다 — 수집이 밀린 날 어제 일을 또 보내게 된다. 2025-01~2026-10 거래일 459일 중 14일 나간다(고점 경신 전부였다면 152일, 60% 위 매일이었다면 36일).
- 데이터 월이 브리핑 날짜의 월과 다르면(새 달 첫 거래일 전 등) '이번 달' 대신 'N월'로 쓴다.
- 테스트 `scripts/test_nasdaq_check.py`(25) — 프로토타입 숫자 재현, 59.9/60/69.9/70 경계(페이지·텔레그램), 정상 구간 섹션 숨김, 데이터 없음·날짜 불일치·백테스트 파일 없음, 스냅샷 우선, 이슈 아래 위치, 미리보기 버튼·SVG 안 글자 없음.
- **상세 페이지 `/stocks/nasdaq-check/`**(2026-10-28 사용자 요청) — 종목 홈 '구조 신호'의 나스닥 체크 줄("상세 그래프 ›")과 브리핑 섹션의 "1990년부터 그래프 자세히 보기 →"가 여기로 온다. 브리핑 섹션은 60% 미만이면 숨겨져 정상 구간엔 그래프를 볼 곳이 없었다.
  - 그래프 둘: ① 월별 이격률(1990~, 주의·경고 구간 칠함) ② 나스닥 월봉 고점과 60개월선(로그 눈금). 짚으면 두 그래프에 같은 달 점·세로선과 말풍선이 뜬다. 아래에 과거 통계(백테스트 파일)·계산 방법.
  - **기간 버튼 — 전체·최근 10년·최근 5년·최근 1년**(2026-11-12 사용자 결정, 최근 1년은 2026-11-27 추가 — 1년 전 같은 달부터 13개월, 아래 눈금은 분기마다 월). 그래프 안 구간을 눌러 아래에 확대 그래프를 띄우는 안 대신 택했다 — 짚기(말풍선)와 겹치지 않고 그래프가 둘로 늘지 않는다. 서버가 세 기간을 다 그려 두고 버튼은 보이는 것만 바꾼다(`_nqp_ranges`, 첫 화면은 전체). 두 그래프가 같은 기간으로 함께 바뀐다. 10년·5년은 세로 눈금을 그 기간에 맞춰 다시 잡는다(2000년 +182%에 눌리지 않게, 20%p 간격). 사건 표시는 그 기간 안의 것만, 최고점 이름표는 기간 첫·끝 달 근처면 뺀다. 짚기 값(`nqp-data`)은 한 벌이고 상자마다 `data-off`·`data-n`으로 위치를 낸다.
  - 데이터: 수집기가 `series`(2014~, 브리핑 그래프용)와 함께 `history`(1990~, 월·이격률·고점·종가·60개월선)를 저장한다. **`history`는 스냅샷에 넣지 않는다** — 브리핑마다 수십 KB가 쌓인다(`build_nasdaq_check`가 뺀다).
  - 갱신: 미국 브리핑 렌더 때 `write_nasdaq_page()`가 그날 수집 파일로 다시 쓴다(평일 21:15, 미국 휴장일엔 미국 잡이 돌지 않아 직전 페이지가 남는다). 날짜가 다르거나 history·백테스트가 없으면 쓰지 않는다. 실패해도 브리핑 발행은 계속된다. 수동: `generate_html.py --nasdaq-page --date YYYY-MM-DD`.
  - sitemap·발행 게이트(`expected_pages`) 대상이다. 종목 홈 줄의 '○○ 미국 브리핑' 날짜 라벨은 뺐다(브리핑과 무관해 보였다).

### 66. 미국 브리핑 '프리마켓에서 SOX' 재발 — 경고에서 교정으로 (2026-10-26 발견, 수정 완료)

10/23 미국 브리핑이 이슈 제목 "프리마켓에서 반도체(SOX)가 크게 밀려요", 본문 "반도체 관련 지수가 프리마켓에서…", dek "프리마켓에서도 SOX가 큰 폭으로 눌려 있어요"로 나갔다. SOX −6.72%는 **10/22 정규장** 값이다(SOX는 지수라 프리마켓 시세가 없다). §27이 7/27에 같은 오류로 `find_session_mislabels()`를 만들었지만 **경고만 남기고 발행**해서 그대로 재발했다. 본문 표현("반도체 관련 지수")은 패턴에도 없었다.

- `validate_analysis.fix_session_mislabels()` — 지수와 '프리마켓/프리장'이 **같은 절**(쉼표 사이)에 있으면 '직전 정규장'으로 고친다. 대상은 이슈 제목·본문과 관점 view_title·dek. "SOX는 정규장에서 밀렸고, 프리마켓에서 AMD는 올랐어요"처럼 세션을 나눈 문장은 두고, '시간 외'·'장 전'은 뜻이 넓어 고치지 않는다(남으면 기존 경고).
- 지수 패턴에 "반도체 관련 지수"를 더했다.
- 미국 프롬프트 데이터 정합성 규칙에 "지수는 프리마켓 시세가 없다 — 시장 데이터의 지수 등락은 직전 정규장 값"을 넣었다(1차 방어).
- 테스트 `test_session_mislabel.py`에 10/23 실사고 리플레이·세션 분리 문장 보존 2건.
- **방지 룰(같은 오류가 두 번 나면 경고를 교정으로 올린다)**: 경고는 사람이 로그를 읽어야 작동한다. 결정론으로 고칠 수 있는 오류가 경고만으로 두 번째 발행되면 교정으로 바꾼다.
- **같은 날 이슈 카드 정리(사용자 결정 2026-10-26)**:
  - 영향 줄(▼·▲ 라벨·티커) 끝의 **'AI 판단'** 표기는 2026-10-29 사용자 결정으로 뺐다(이미 발행된 페이지의 표기도 CSS로 숨긴다). 티커는 다음 날 코스피 '간밤 미국 · 실측' 채점(§45)에 쓰이므로 데이터는 그대로다.
  - 이슈마다 `kind`(`"news"` | `"data"`)를 받는다. 금리·VIX·이동평균선처럼 시장 데이터만으로 만든 이슈는 **하루 1개까지** — `validate_analysis.limit_data_issues()`가 두 번째부터 뺀다. `kind`가 없으면 판단하지 않는다(옛 스냅샷·누락은 그대로 통과). 10/23은 5개 중 2개(금리·VIX, S&P500 20일선 이탈)가 데이터형이었다.
  - 남은 갭: 10/23 이슈 2 본문의 "오늘 프리마켓 약세가 추가 조정으로"처럼 지수를 주어로 쓰지 않은 프리마켓 주장은 교정 대상이 아니다(무엇이 프리마켓에서 약했는지 문장에 없다).
  - 테스트 `scripts/test_us_issue_display.py`(3).
- **이슈 본문 줄이기·반복 제거(사용자 지적 2026-10-26)**:
  - 이슈 본문은 **1문장, 70자 안팎**이고 제목을 되풀이하지 않는다(프롬프트). 발행 전 `trim_issue_bodies()`가 첫 문장만 남긴다 — 고쳐 쓰지 않고 모델이 쓴 앞 문장을 그대로 둔다.
  - 세션 교정이 반복을 만들지 않게 했다. 같은 문장 앞에서, 또는 짝이 되는 제목(이슈 title·관점 view_title)에서 이미 '직전 정규장'이라 했으면 뒤의 '프리마켓에서(도)'는 '직전 정규장에서도'로 바꾸지 않고 조사째 지운다. 10/23 dek "직전 정규장에서 …쏟아졌고, 직전 정규장에서도 SOX가…" → "…쏟아졌고, SOX가…".

### 67. 콘텐츠 보강 — 예측 근거 신호·전일 수급·프리마켓 실측 띠·미국 월봉 5개월선 코너 (2026-10-26 결정)

콘텐츠 점검 뒤 사용자가 고른 항목. 계획·결정 노트 `docs/plans/2026-10-26-content-boost/`.

- **코스피 '예측 근거 신호' 한 줄**(요약 카드, `build_prior_signals`) — SOX·나스닥·나스닥 선물·EWY(코스피 반영분 제외)·VIX 실측. 예측에 실제로 쓰는 `leading_signal.compute_prior()`로 계산해 `analysis["prior_signals"]`로 스냅샷에 남긴다. 방향은 사실상 이 신호가 정하므로(§57) 확률이 어디서 나왔는지 보여준다.
- **코스피 '국내 · 실측' 전일 수급 카드**(이슈 점검, `build_prev_supply`) — 직전 거래일 정규장 마감(15:31~15:40) 확정 순매수(§51·§56), 억원, 개인→기관→외국인(§10). 수급 날짜가 브리핑 날짜 이후면 쓰지 않는다(장중 값 방지). `analysis["prev_supply"]`.
- **미국 '지금 프리마켓 · 실측' 띠**(맨 위, `build_premarket_strip`) — S&P500·나스닥·다우 선물 + 빅테크 6종(NVDA·AAPL·MSFT·AMZN·META·GOOGL)의 발행 시점 실체결가 등락(§0 ①·§26). 지수 자체는 프리마켓 시세가 없다(§66). `analysis["premarket"]`.
- 세 블록 모두 **시장 데이터의 `generated_at` 날짜가 브리핑 날짜와 같을 때만** 만든다 — 재생성 때 다른 날 파일로 스냅샷을 채우지 않는다(§14). 값이 없으면 그 블록만 빠진다.
- **미국 '상승 모멘텀 종목'(AI 픽) → 월봉 5개월선 안착 코너** — 코스피(§61)와 같은 `monthly_ma5.screen_one` 판정·같은 템플릿. 유니버스는 미국 후보 20종목(`fetch_data.US_CANDIDATES`), 일봉은 야후 정규장 종가, 월말 봉 검사는 미국 거래일 달력. 수집 `scripts/monthly_ma5_us.py` → `data/monthly_ma5_us.json`(gitignore, us-briefing 잡 continue-on-error·timeout 5). 백테스트 `scripts/backtest_monthly_ma5_us.py` → `scripts/config/monthly_ma5_us_backtest.json`(신호 2011-01~2025-08, 12개월 상승 75.4% vs 기준선 73.5% — 생존 편향으로 기준선 자체가 높다). 렌더는 `build_monthly_ma5(..., market="us")`, 시장별 설정은 `MA5_MARKETS`(가격 표기·범위 문구·출처·설명 모달 `ma5m-us-modal`).
  - AI 픽은 미국 프롬프트(규칙·필수 필드·예시)에서 지웠고, 모델이 내보내도 `call_claude`가 버린다(코스피와 같은 줄). 텔레그램 링크는 "🔗 전체 이슈 점검 →".
  - **남은 정리**: 픽 검증 코드(`validate_analysis` 계층 1·`validate_prose_against_picks`·`enrich_picks_with_realdata`), `build_stock_picks`, `sections/stock_picks.html`·`picks-modal`은 이제 실행되지 않는다. 범위가 커서 이번엔 지우지 않았다 — 지울 때는 관련 테스트(`test_pick_basis.py` 등)와 함께 정리한다.
- **미국 '간밤 미국 · 실측' 카드 제목 지수**(`score_us_issues.title_indices`) — '지수 전반' 이슈는 제목에 나온 지수(S&P·다우·나스닥·러셀·VIX)를 함께 잰다. VIX는 오르면 약세라 '올랐어요/내렸어요' 판정에서 뺀다. 10/23 "S&P·다우 선물 동반 약세, VIX는 급등"을 S&P500 하나로만 재 제목과 어긋났다.
- **점검 결과(고치지 않음)**: 10/23 국내 뉴스 "한은 기준금리 연 3.0% 동결"은 한국은행 공식 기준금리 표(2026-07-16 2.75%, 08-27 3.00%)와 일치했다.
- **메모리 현물가(보류)**: DRAMeXchange 홈페이지에 DRAM 현물가 표가 매일 공개되지만, DRAMeXchange·TrendForce 이용약관이 사전 서면 동의 없는 재게시·배포를 금지한다(DRAMeXchange 6.2항). 동의 없이 붙이지 않는다. 대안은 이미 수집 중인 DRAM ETF·MU 실측이나 관세청 반도체 수출 통계(공공데이터).
- 테스트 `scripts/test_content_boost.py`(12), `test_us_issue_scoring.py`(제목 지수 2건), `test_kospi_picks_removed.py`(미국 픽 제거).
- **같은 날 마무리(2026-10-26)**: 외국계 시각(`build_ib_korea_views`)에 국내 이슈와 같은 날짜 검사를 붙였다(§63 남은 갭 b 해소). 미국 이슈 제목에도 헤드라인 금지어("시험대"·"분수령" 등)를 적용했다 — 첫 이슈 제목이 텔레그램 '👀 오늘 밤 볼 것'에 그대로 실린다(10/23 "AI 랠리의 '진짜 시험대'").
- **다음에 할 것(미룸)**: ① AI 픽 검증 코드·템플릿 삭제(위 '남은 정리'), ② 코스피 프롬프트에서 화면에 안 나오는 출력(근거 형식 로테이션·key_drivers·comfort_line) 줄이기(§63 남은 갭 a), ③ 코스피200 야간선물(증권사 API 키 필요, §57), ④ 메모리 현물가(TrendForce 서면 동의 필요).
- **미룬 일 1·2 처리(2026-10-26 같은 날)**:
  - AI 픽 코드 삭제 — `validate_analysis`의 실측 주입·가격 교정·금지어·산문 교차검증(`enrich_picks_with_realdata` 등 11개 함수·상수 3개), `generate_html.build_stock_picks`·`_fmt_level`, `sections/stock_picks.html`, `picks-modal`, 관련 테스트(`test_pick_basis.py` 등). **픽 CSS는 남긴다** — 영구 보존하는 예전 발행본(§33)이 같은 `style.css`로 픽 카드를 그린다.
  - 코스피 프롬프트 정리(§63 남은 갭 a 해소) — 근거 형식 로테이션을 없애고 `split`으로 고정(`analysis_format`은 §34 게이트가 계속 읽는다), 형식 B~G 설명·관전 포인트(watch_items)·하단 심층(us_linked_story·sector_focus)·위로 한 줄(comfort_line) 규칙과 예시를 지웠다. 필수 필드는 prediction·reason_title·key_drivers·todays_view. `reason_title`·`key_drivers`는 이메일·latest.json·헤드라인 숫자 검증이 쓰므로 남긴다. 시스템 프롬프트 약 24,000자 → 17,000자. 예전 필드 이름을 예로 들던 공통 규칙 문장은 `todays_view`·`key_drivers` 기준으로 바꿨다(규칙 내용은 같다).

### 68. 종목 시그널 첫 페이지(/stocks/) 개편 — 시간대 카드 + 압축 홈 (2026-10-26 결정, 단계별 적용)

doubleshot.space/ 가 넘어오는 사이트 현관. 모바일 5,091px로 길고, 맨 위 제목("어제랑 비교해서")이 하루 대부분 맞지 않았고, 현관인데 브리핑으로 가는 길이 약했다.
계획·체크리스트·결정 노트 `docs/plans/2026-10-25-stocks-home-redesign/`, 프로토타입 `docs/prototypes/2026-10-25-stocks-home-redesign.html`.

- **① 시간대 카드**(§13) — `web/assets/home-hero.js`. 카드 글씨는 방향·확률 26px, 헤드라인 17px, 보조 13.5px, 버튼 13px.
  - 마감 카드의 '📝 아침 시초가 예측 → 시초가 x% ✓'와 주말 카드의 주간 등락·이번 주 성적은 공개 JSON에 없어, **마감 잡이 `web/data/home-summary.json`을 만든다**(`scripts/build_home_summary.py`, continue-on-error·timeout 3). **이 파일의 주인은 kospi-close 잡 하나다(§18).** 채점은 check_accuracy와 같은 규칙(지수 일봉 시가 ÷ 직전 종가, `classify_direction_correct`). 일봉을 못 받으면 파일을 쓰지 않는다.
  - 아침 카드의 신뢰 한 줄은 `accuracy-summary.json`의 시초가 기준 기록이 5건 이상일 때만(§57).
- **② 특이신호 상위 3** — 홈은 `/api/signals` 신호 중 **많이 오른 순** 위 3개만(`SIG_HOME_N`·`sigByRise`). 특이 신호 전체 화면도 상승률순 하나다 — 신호 강도순 탭과 오른쪽 '하락률 순' 목록은 뺐다(사용자 결정 2026-10-27). "특이 신호 전체 보기 →"는 머리줄 오른쪽, 기존 특이신호 화면으로 간다(46종목을 다 나열하는 화면이 아니라 신호가 잡힌 종목 목록이라 "전체 46종목" 문구는 쓰지 않는다).
  - **상세 페이지가 없는 종목은 막지 않고 그 종목의 섹터 페이지로 보낸다**(`/stocks/sector/{key}/`, "방산 보기 →"). 홈·특이신호 화면 공용(`sigItemHtml`). 섹터를 모르면 예전처럼 막는다. §36 존재 게이트(STOCK_PAGES = stocks.json detail_page)는 그대로다.
- **③ 주도주·섹터 압축** — 주도주는 2026-11-04부터 어제와 비교한 한 줄 목록 + 세 종목 뉴스 7개다(§79). 펼치기는 없다. 뉴스는 종목마다 최신 1건씩 3개만 먼저 보이고 나머지 4개는 '뉴스 N개 더 보기'로 펼친다(2026-12-08 사용자 결정 — 모바일 약 250px 줄었다, GA 이름 '뉴스 더 보기'·'뉴스 접기').
  - 섹터는 "섹터 한눈에" 8개 등락 막대(섹터 대표 종목 평균, 큰 순, 누르면 `/stocks/sector/{key}/`)만 있다. **"섹터별 대표 종목 펼치기"(섹터 탭·종목 카드·한 줄 요약)는 2026-10-27에 뺐고, 그 영역 전용 조회(섹터 카드 `/api/stocks-live` 60초 폴링·종목별 `/api/intraday` 2분 폴링)도 멈췄다**(사용자 결정). 막대는 `tlSectorStats()` — `/api/signals` 섹터 평균, 없으면 스냅샷. 장 마감 뒤에도 `/api/signals`는 오늘 정규장 공식 종가(§48)로 섹터 평균을 내므로, 신호 날짜(`asOf.date`)가 스냅샷 날짜보다 새롭거나 같으면 신호 값을 쓰고 배지에 그 날짜를 적는다. 신호가 없거나 스냅샷보다 오래됐을 때만 스냅샷 하나로 그린다 — 막대 하나는 한 날짜만 쓴다. 2026-10-29 전엔 15:30~16:31 동안 무조건 어제 스냅샷을 그려 장이 끝났는데 어제 막대가 보였다(사용자 지적). 없어진 섹터 화면으로 가던 "섹터 전체 보기 →"(`go('sector')`)는 뺐다.
- **④ 지금 미국 두 묶음** — 제목 "🇺🇸 지금 미국"(2026-11-16 '🌙 밤사이 미국'에서 바꿨다 — 15:30부터 보이고 한국 낮 주간거래도 실시간이라 '밤사이'가 맞지 않았다. 사용자 결정 A안. 이 문서의 다른 '밤사이 미국'도 같은 박스다). 머리 줄은 제목·? 바로 옆 LIVE 배지, 같은 줄 오른쪽 끝에 원화/달러 토글(2026-10-28 — 폰에선 배지 꼬리 '· 60초 갱신'·'종가 기준'을 숨겨 한 줄에 넣는다). 그 아래 나스닥 QQQ·VIX 한 줄, 그 아래 **코스피 선행 ETF**(EWY 한국 ETF · DRAM 메모리·HBM · SOXX 반도체 ETF — 칸마다 티커·이름·등락·가격·한 줄 설명)와 **AI 인프라 주식**(메모리 SKHY·MU·SNDK / AI 칩 NVDA·AMD·AVGO / 파운드리·장비 TSM·ASML, 행마다 최대 절대 등락 대비 막대). **SOXX는 선행 ETF 칸에만 한 번** 나온다. 원천·폴링·원화/달러 전환은 그대로(`/api/stocks-live`·`/api/market`). 노출 시간은 아래 '주간거래'를 본다.
  - **미국 주간거래(한국 낮) 실시간 — 2026-11-16 사용자 요청.** 미국 주식은 뉴욕 20:00~04:00(한국 10:00~18:00, 서머타임엔 09:00~17:00)에도 블루오션 등에서 거래된다. 야후·네이버·웹불·나스닥닷컴은 이 세션 시세를 주지 않아 박스가 직전 종가로 멈춰 있었다.
    · 원천은 **로빈후드 공개 시세**(`api.robinhood.com/marketdata/quotes/?symbols=…&bounds=24_5`의 `last_non_reg_trade_price`) — 실제 체결가다(사용자 결정, 하이퍼리퀴드 선물가 대신). 공식 공개 API가 아니라 막힐 수 있고, 막히거나 값이 없으면 지금처럼 직전 종가를 그대로 둔다(§0).
    · `api/_us-overnight.mjs` — 세션 판정(`overnightSessionStart`: 뉴욕 20:00~04:00이고 **세션이 속한 다음 정규장 날**이 거래일일 때만. 금요일 밤·토요일·추수감사절 전날 밤엔 없다), 이번 세션 시작 이후 체결만 쓰기(`overnightTrades` — 금요일 애프터장 체결을 '주간거래'로 보이지 않는다), 야후·네이버가 '장 마감'이라 한 시세에만 얹기(`withOvernight`, 기준가 = 그 시세의 가격 = 직전 정규장 종가, ±25% 넘으면 버린다 §79). `/api/stocks-live`가 장 마감 종목을 로빈후드 한 번에 묶어 조회한다. `state: 'overnight'`, `source: 'robinhood'`.
    · 화면은 **하루 종일** 보이고(같은 날 사용자 결정 — 처음엔 15:30부터였다), 배지가 'LIVE · 주간거래'다. 평일 한국 낮엔 미국 애프터장(겨울 ~10:00)과 주간거래(10:00~18:00)가 이어져 늘 실시간 가격이 있다. 장중(09:00~15:30)엔 CSS 순서로 섹터 아래·장기 신호 위(`#home.slot-intraday #us-evening{order:8}`), 15:30~17:00엔 마감 카드 아래, 맨 위로 올라가는 순서(`ue-on`)는 17:00부터다. 평일 공휴일·주말은 종일 위.
    · VIX는 지수라 주간거래가 없어 직전 종가다. 미국 브리핑(21:15, 프리마켓)·수집 파이썬 경로는 바뀌지 않았다.
    · 테스트 `api/_us-overnight.test.mjs`, `web/assets/stocks-home.test.mjs`(15:29/15:30/17:00/09:00 경계).
  - 링크는 상세 페이지가 실제로 있는 종목만(§36 — SKHY는 `/stocks/000660/`, EWY는 상세가 없어 링크 없음). 테스트 `us-evening.test.mjs`가 href마다 파일 존재를 확인한다.
  - 가격 갱신은 행 순서가 아니라 `data-sym`으로 맞춘다(카운트업 효과 유지).
  - **60초 갱신이 실제로 60초이려면 엣지 캐시 합이 그보다 짧아야 한다**(2026-11-13 실측). `/api/stocks-live`·`/api/market`이 `s-maxage=60, stale-while-revalidate=120`이라, 엣지가 만료된 값을 먼저 주는 동안 60초 폴링 두 번에 한 번은 같은 값이 왔다(실제 갱신 2분, 값은 최대 2분 낡음). 두 API를 `s-maxage=20, stale-while-revalidate=20`으로 바꿨다 — 한 사람이 보면 폴링마다 새 값이고, 함수 실행은 한 사람 기준 분당 1회(예전 약 0.5회), 여럿이 봐도 키마다 20초에 1회를 넘지 않는다. `api/_cache-headers.test.mjs`가 두 API의 s-maxage+swr이 폴링 주기보다 작은지 지킨다. 같은 날 같은 60+120 설정이던 `kospi-live`(LIVE 지수 카드)·`hl-night`(주도주 야간 추정가)·`signals`(특이 신호)도 20+20으로 맞추고 같은 검사에 넣었다.
  - **지금 미국 박스는 장이 열려 있어도 2분마다(2026-12-07 사용자 결정 — Active CPU 절반).** 배지는 '● 주간거래 · 2분'. 미국 종목만 묻는 `stocks-live?us=` 요청(이 박스뿐)은 열린 장이면 `s-maxage=60, swr=50`(합이 2분보다 짧아 폴링마다 새 값), 한국 종목을 묻는 주도주·섹터 페이지(60초)는 20+20 그대로다. `/api/market`은 LIVE 코스피 카드가 60초로 부르므로 20+20 그대로.
  - **한도 93% — 세 곳을 더 줄였다(2026-12-12 사용자 결정).** Vercel Usage 막대를 더하니 최근 30일 약 3시간 43분(무료 4시간, 97.9%가 double-shot)이었다. 무료 플랜엔 매달 초기화되는 날이 없고 넘으면 대개 30일을 기다려야 한다.
    · '어제랑 비교'(`intraday?vs=intraday`) 폴링 1분 → 2분, 캐시 110초 + swr 600. 도움말은 '2~5분쯤 늦게'.
    · 밤 추정가(`hl-night`) 홈 주도주·브리핑 사이드바 1분 → 2분, 캐시 60+50초. 휴장일에도 움직이는 값이라 더 늘리지 않았다.
    · `kospi-live`·`signals`는 장이 조용한 시간(휴장일, 08:50 전·15:45 뒤 — `_market-calendar.krIndexCacheControl`)에 300+60초. `market`은 밤에도 환율·VIX가 움직여 그대로 둔다.
    · 장중 LIVE 지수와 주도주 실시간 가격은 60초 그대로다.
  - **장이 닫혀 있으면 덜 부른다(2026-12-07, Vercel Active CPU 무료 한도 75% 알림 뒤 사용자 결정 A안).** 20초 캐시라 화면을 연 사람이 한 명만 있어도 함수가 20~40초마다 다시 돌았다 — 사용량은 방문자 수보다 '누군가 열어 둔 시간'에 비례한다(로컬 실측 1회 CPU: `signals` 286ms·`intraday?vs=intraday` 337ms·`stocks-live` 120~140ms, 연결을 새로 맺는 첫 실행 기준).
    · `stocks-live` — 응답에 열린 장(한국 정규장·애프터장, 미국 정규·프리·애프터·주간거래)이 하나도 없으면 `s-maxage=300, swr=60`(`liveCacheControl`). 장이 열리는 순간엔 최대 5분 늦게 바뀐다.
    · '지금 미국' 박스는 미국 세션이 하나도 열려 있지 않으면 5분마다(`POLL_IDLE`), 백그라운드 탭에선 건너뛰고 돌아오면 바로 받는다. 브리핑 사이드바 주도주 칸(`main.js pollTiles`)도 백그라운드 탭에선 건너뛴다.
    · `_cache-headers.test.mjs`는 stocks-live의 주기 검사를 '장이 열린 응답' 헤더로 하고, 닫힌 응답 5분은 따로 검사한다. PC(≥720px)는 AI 인프라 세 갈래를 가로로 놓고 막대를 숨긴다.
- **⑤ 장기 신호**(2026-11-09 개정 — 예전 이름 '구조 신호') — `#struct-sig`, home-hero.js `structHtml`. **2026-12-10 지금 줄은 나스닥 100 베어 마켓 → 나스닥 체크 → 중간선거 해 비교 → 월봉 5개월선이다(트럼프 1기 vs 2기 줄은 뺐다, §92).** **코스피 체크 줄은 2026-11-15에 뺐다(사용자 결정 — 아래 코스피 체크 설명은 기록이다).** 지금 줄은 나스닥 체크 → S&P 500 200일선 위 비율 + 월봉 5개월선(종목이 있는 날만)이고, 머리 오른쪽은 `07:30 갱신`이다(16:30에 갱신되던 줄이 코스피 체크뿐이었다). 같은 날 그 자리에 '중간선거 해 비교(2018 vs 2026)' 줄을 넣었다(§86). 지금 순서는 나스닥 체크 → S&P 500 200일선 → 중간선거 해 비교 → 트럼프 1기 vs 2기 S&P500 비교(§92, 2026-11-21) → 월봉 5개월선이다. **하루 종일 보인다**: 아침·밤·주말엔 지금 자리, 장중·마감엔 맨 아래(order 9). 줄은 시간대와 상관없이 **나스닥 체크 → S&P 500 200일선 위 비율 → 코스피 체크**(사용자 결정) + 월봉 5개월선(종목이 있는 날만). 줄마다 이름·큰 숫자·한 줄 설명·작은 그래프만 두고, 누르면 상세 페이지(`/stocks/nasdaq-check/`·`/stocks/sp500-200/`·`/stocks/kospi-check/`, §82)로 간다. 블록 아래 '주간 장기 리포트 ›'(/weekly/).
  - S&P 줄은 미국 잡이 상세 페이지와 함께 쓰는 `web/data/sp500-home.json`(최근 120거래일 비율·한 주 전·중앙값·과열/20%↓ 수)을 읽는다. 기준일이 10일보다 오래되면 뺀다(§20).
  - **갱신 시각(2026-11-10)** — 머리 오른쪽에 `미국 07:30 · 코스피 16:30 갱신`. 나스닥·S&P 줄은 미국 브리핑 작업(21:15)만으로는 그날 미국장이 열리기 전이라 전 거래일 종가까지만 반영해, 미국장이 끝난(06:00 KST) 뒤 15시간 동안 하루 전 값이 남았다(사용자 지적 — 화요일에 금요일 값). 이제 `daily_report.yml`의 `us-longterm-morning` 잡이 평일 07:25 코스피 실행과 함께(따로, 나란히) 직전 미국장 종가로 두 상세 페이지·홈 줄 파일·S&P 누적 기록을 갱신한다. 금요일 종가는 토요일 07:25 주간 리포트가 맡는다. 21:15 미국 잡은 같은 세션을 다시 쓸 뿐이다. 따로 돌리려면 `briefing_type=us-longterm`.
  - **세 줄 모두 기준일을 적는다**(2026-11-09). 나스닥 줄은 `web/data/nasdaq-home.json`(상세 페이지를 쓸 때 함께 씀 — 미국 잡·주간 리포트)과 최근 미국 브리핑 스냅샷 중 기준일이 더 최근인 쪽을 쓴다(`pickNasdaq`). 예전엔 스냅샷만 읽고 날짜가 없어, 주말에 홈은 목요일(+49.0%)·주간 리포트는 금요일(48.9%)로 같은 지표 숫자가 둘이었다.
  - 홈에서 뺀 것: 코스피 25년 그래프·나스닥 큰 게이지·미국 지수 4개 200일선 막대(`usIndexRow`). 같은 내용이 상세 페이지·주간 리포트에 있다. 미국 브리핑 스냅샷의 `us_index_position`은 아직 기록되지만 홈은 더 읽지 않는다.
  - 아래는 개정 전 기록이다(구조 신호 시절).
  - **나스닥 체크**: 60개월선 대비 월봉 고점 이격. 0·60(주의)·70(경고) 눈금 게이지에 지금 값 점, 단계 알약(§65).
  - **월봉 5개월선 안착**: 첫 종목, 몇 개월째인지, 최근 6개월 이격 미니 막대(안착 구간 파랑, 이번 달은 옅게). 실을 종목이 없으면 줄째 뺀다(빈 문구를 쓰지 않는다). 아침·주말에만 나온다.
  - **코스피 체크**(2026-11-02 사용자 결정, 시안 `docs/prototypes/2026-11-02-kospi-check.html` A안): 코스피 종가 ÷ 60개월선 − 1(`scripts/kospi_check.py`). 나스닥 체크와 일부러 두 가지가 다르다.
    · **월봉 고점이 아니라 종가를 쓴다** — 고점으로 재면 새 달 첫 거래일에 값이 튄다(2026-11-02 +110% → +74%, 종가로는 +71% → +72%).
    · **정상·주의·경고를 판정하지 않는다** — 2026년 1월부터 70%를 넘은 채로 지수는 6월 고점 9,386까지 더 오른 뒤 37.6% 내렸다. 12개월 결과가 나온 70% 이상 달은 전부 2005~2007년이라 기준을 받칠 사례가 하나뿐이고, 구간별 −20% 비율도 뒤죽박죽이다(40~50% 60%·50~65% 17%·70%↑ 46%, 전체 20%). 값과 과거 위치(지금보다 높았던 달 수, 이전 해까지 최고·올해 최고 눈금)만 보여주고 게이지도 회색이다. **나스닥의 60·70 기준을 옮겨 오지 말 것.**
    · **화면은 25년 선 그래프다**(2026-11-08 사용자 결정, 시안 `docs/prototypes/2026-11-08-kospi-check-explain.html` B안). 예전 막대(0·2007년·올해 눈금)는 숫자가 비싼 건지, 얼마나 내려온 건지가 읽히지 않았다. '60개월선' 대신 '5년 평균'이라고 쓰고, 큰 글씨 `5년 평균보다 +49.2%` 아래에 흐름 한 문장(올해 꼭대기 → 지금, 이전 해 꼭대기)을 붙인다. 그래프는 2001년부터 월별 값(`kospi_check.series`)이고 이전 해 꼭대기·올해 꼭대기·지금을 찍는다. 두 꼭대기가 가까우면 올해 것만, 기록이 24개월보다 짧으면 그래프를 빼고 문장만 둔다.
    · 마감 잡의 `build_home_summary.py`가 `home-summary.json`의 `kospi_check`로 쓴다 — 아침엔 전날 종가, 주말엔 금요일 종가가 된다. 야후 ^KS11 일봉에 네이버 마지막 종가를 맞춰 화면의 다른 코스피 숫자와 갈리지 않게 한다. 야후 조회가 실패하면 그날 키가 빠지고 줄도 빠진다. 기준일이 10일보다 오래됐으면 그리지 않는다(§20).
  - **미국 지수 · 200일선 대비**(2026-11-02 사용자 결정, 시안 `docs/prototypes/2026-11-02-us-index-position.html` G안): 밤(`evening` 슬롯, 미국 브리핑 발행 뒤~07:30)엔 월봉 5개월선 대신 이 줄이 나온다 — 밤사이 미국을 보는 시간에 국내 종목 줄이 어색했다. S&P500·나스닥·다우·반도체(SOX)의 **정규장 종가 ÷ 200일 평균**, 가운데 눈금이 200일선, 끝 눈금은 그날 가장 벌어진 지수에 맞춰 5% 단위. 값은 미국 잡의 `fetch_data._ma200_position`(진행 중인 오늘 봉 제외) → `index_ma200` → `generate_html.save_us_index_position` → 스냅샷 `us_index_position`이다. 값이 없으면 줄이 빠지고 나스닥 체크만 남는다 — 국내 줄로 대신하지 않는다. 이 줄이 있으면 머리글에서 '월봉 기준'을 뺀다.
  - **원천은 그 타입의 가장 최근 ready 스냅샷 하나다**(`nasdaq_overheat`는 미국, `monthly_ma5`는 코스피). 그 스냅샷에 값이 없으면 줄을 빼고 **더 옛 날짜로 거슬러 가지 않는다.** 가장 최근 발행이 10일보다 오래됐으면 수집이 멈춘 것으로 보고 뺀다(§20). 줄마다 기준 브리핑 날짜를 적는다 — 시간대 카드와 달리 "오늘 ready"를 요구하지 않는 건 월 단위 신호라서다.
  - "매매 신호 아님" 같은 안내 문구는 넣지 않는다(10/26 사용자 결정 — 브리핑에서도 뺐다).
  - **미국 브리핑엔 나스닥 체크 한 줄만 싣는다**(2026-11-05 사용자 결정 — 미국 지수 200일선 줄은 처음 넣었다가 뺐다. 종목 홈 밤 슬롯에는 그대로 있다). `generate_html.build_struct_signal()` → `sections/struct_signal.html`, 숫자는 그날 스냅샷 그대로다. 같은 블록을 두 곳에 찍고 CSS로 하나만 보인다 — 901px 이상은 본문 맨 아래(광고 위), 900px 이하는 시장 지표 바로 위. 60% 이상인 날은 페이지의 '나스닥 체크' 섹션(§65)이 같은 값을 보여주므로 이 블록을 뺀다. 눈금은 `home-hero.js`와 같은 계산이라 **기준을 바꾸면 함께 바꾼다**. 발행 뒤 굳는 페이지라 '매일 업데이트'는 쓰지 않는다.
- **⑥ 주말 카드** — 주말·한국 휴장일(미국 브리핑이 없을 때) 첫 카드. `home-summary.json`의 가장 최근 거래 주(월~일)를 정리한다.
  - 세 칸: 코스피 주간 등락(직전 주 마지막 종가 → 이번 주 마지막 종가), 이번 주 시초가 예측 적중(채점 기록이 있을 때만), 가장 강했던 섹터(대표 종목 주간 등락 평균).
  - **헤드라인 아래 계단 그림**(2026-11-01 사용자 결정 B안, 시안 `docs/prototypes/2026-11-01-weekend-week-infographic.html`) — HTML 칸으로 그린다(SVG로 그리면 PC 폭에서 글자·높이까지 2~3배로 커졌다). 지난주 종가에서 요일마다 그날 등락만큼 막대를 쌓아 이번 주 종가까지 잇는다(`weekSteps`). 예전엔 일별 등락을 화살표로 이은 문장이었는데 폰에서 숫자가 중간에 끊겼다("−3. / 48%"). 휴장으로 거래일이 적은 주는 그 수만큼만 그린다.
  - **헤드라인은 결정론 문장**이다 — `5,550 → 5,731, 수요일 하루에 +374p`(시작·끝 종가와 가장 크게 움직인 날의 포인트 변화, `weekStepHead`). 보조 문장은 오른 날·내린 날 수만 센다. LLM 문장을 쓰지 않는다.
  - 섹터 주간 등락은 마감 잡이 `home-summary.json`의 `sectors_week`로 만든다 — spark20엔 날짜가 없어서 **스냅샷 세션 날짜가 그 주 마지막 거래일과 같을 때만** 계산하고, 아니면 비운다(그 칸이 빠진다).
  - 요약의 마지막 거래일이 7일보다 오래됐거나 직전 주 종가가 없으면 카드를 뺀다.
  - **미국 지수 요일 계단**(2026-11-09 사용자 결정 — 코스피 계단은 그대로 두고 그 아래에): 반도체(SOX)·나스닥·S&P 500·다우를 한 줄씩, 월~금 다섯 칸에 그날 오르내린 만큼 이어 쌓는다(`usWeekSteps`, 시안 `docs/prototypes/2026-11-09-weekly-market.html` A안). 거래가 없던 요일은 '휴장'. **눈금은 줄마다 따로다**(2026-11-15 사용자 결정) — 처음엔 네 지수를 한 눈금에 뒀는데, 반도체(+8%) 옆에서 나스닥·다우의 하루 ±0.5%가 선처럼 납작해져 오르내림이 안 보였다. 이제 줄마다 그 지수의 최저·최고(지난주 종가 0% 포함)에 여유 12%를 두고(코스피 계단과 같은 방식), 칸 높이는 112px이고 막대는 코스피 계단처럼 칸 가운데에 얇게 그린다(폭 14~26px, 연결선은 막대 가운데끼리). 지수끼리의 크기 비교는 주간 등락률이 맡는다. **주간 등락률은 이름 아래에 둔다**(2026-11-22 사용자 결정 A안, 시안 `docs/prototypes/2026-11-22-us-week-steps-left.html`) — 예전엔 오른쪽 칸(폰 62px)에 있어 숫자가 두 줄로 꺾였고 그만큼 그래프가 좁았다. 이제 칸은 이름(넓은 화면 96px·폰 74px)과 그래프 둘뿐이라 그래프가 카드 끝까지 간다. 주간 장기 리포트(`weekly_report.html` `.wf`)도 같은 배치다. 원천은 주간 장기 리포트가 토요일 아침 저장한 `/weekly/{금요일}/data.json`(§82) — 그 주 월요일과 맞을 때만 쓰고, 리포트가 아직 없는 금요일 밤~토요일 아침엔 빠진다(코스피만). 있으면 '주간 장기 리포트 →' 버튼도 붙는다.
- **클릭·스크롤 계측(2026-11-19 사용자 요청)** — 메인 이탈률(첫 계측 41.9%)이 어디서 생기는지 보려고 `stocks-home.js`가 GA4로 두 이벤트를 보낸다. `home_click`: 홈 블록 안의 링크·버튼을 누르면 `section`(hero·live_index·vs_yesterday·us_now·kospi_leaders·longterm·earnings·sector_bars·signals·recent_briefings·subnav)·`link_url`(같은 사이트면 경로만, 밖이면 도메인만)·`link_text`(40자). `home_scroll`: 홈 화면에서 25·50·75·90%에 한 번씩. 텔레그램 카드 클릭은 main.js의 `telegram_click`이 따로 보낸다. 개인 정보는 넣지 않는다. 블록을 새로 만들면 `SECTIONS` 표에 한 줄 더한다.
  · **link_text는 GA에서 읽히는 짧은 이름이다(2026-12-08 점검)** — 예전엔 화면 글자를 그대로 보내 '나스닥 체크 · 60개월선 대비 월봉 고점12/7(월) 종가+41.1%'처럼 바뀌는 숫자가 섞여 같은 링크가 매일 다른 값으로 쪼개졌고, 도움말은 전부 '?'였다. `labelOf`가 정한다 — 장기 신호·실적 줄은 이름(`.lt-k`, 날짜 em 제외), 최근 브리핑은 '날짜 · 종류'(`.rb-meta`), 뉴스는 '뉴스 · 종목', 특이 신호는 종목명, 섹터 막대는 섹터명, 도움말은 '도움말 · 제목', 접기 칸(summary)은 '펼침/접음 · 이름'. 요소에 `data-ga`를 달면 그 이름이 우선이다. 새 블록을 만들 때 이름이 숫자로 시작하거나 길면 `data-ga`를 단다.
  · **영역 지도는 section `us_sector_map`으로 따로 센다**(예전엔 칸·종목 줄이 div라 하나도 잡히지 않았다) — '칸 · 반도체', '종목 · NVDA 엔비디아', '쏠림 단추 · 보안', '거래 적은 영역 · 에너지', '닫기'.
  · GA 보고서에서 section·link_text·link_url을 보려면 GA 관리 → 맞춤 정의에 이벤트 범위 측정기준으로 등록돼 있어야 한다(코드로는 못 한다).
- **⑦ 블록 순서·넓은 화면** — 넓은 화면(≥720px)도 한 단, 880px 가운데(`.wrap`). PC에서만 섹터 막대 2열(1~4 왼쪽·5~8 오른쪽), AI 인프라 세 갈래 가로.
  - 시간대별 순서는 home-hero.js가 붙이는 `#home.slot-*`에 CSS `order`로 정한다(`.home-cols` 등 묶음은 `display:contents`). 첫 카드(시간대 카드·대결판) 다음은 —
    아침·밤: 밤사이 미국 → 주도주 → 구조 신호 → 섹터 → 특이신호 / 장중: 특이신호 → 주도주 → 섹터 / 마감: 섹터 → 특이신호 → 주도주 — 단 밤사이 미국이 보이는 17:00부터는 밤사이 미국 → 지금 이시각 추정가(주도주) → 마감 브리핑 카드 순(2026-10-27 사용자 결정, ueGate가 `#home`에 `ue-on`을 붙인다) / 주말: 구조 신호 → 섹터 → 주도주 → 밤사이 미국 → 특이신호.
  - 슬롯 클래스가 붙기 전엔 id 선택자로 고정한 기본 순서다(옛 `.sig-block{order:-1}`이 이기지 않게). 국면별 DOM 재배치 코드는 그 경우의 대비로 남아 있다.
  - 밤사이 미국은 평일 **17:00~다음 날 09:00**(코스피 개장 전까지)으로 늘렸다 — 아침 카드 아래에 간밤 미국을 둔다(사용자 확인 2026-10-26). 2026-11-16부터는 **하루 종일** 보인다(위 ④ 주간거래 — 장중엔 섹터 아래). 07:30~09:00에 그 아래 붙던 밤사이 브리지(섹터별 미·한 갭)는 2026-11-16 사용자 결정으로 화면·수집·코드를 모두 뺐다(`fetch_overnight_bridge`·`build_overnight_bridge`·`web/data/overnight-bridge.json`·`#overnight-bridge`). 직전 정규장 등락을 일봉으로 재는 `_regular_session_change`는 미국 브리핑 `us_sector_session`(§79)이 계속 쓴다(`fetch_regular_session_changes`). 되살리려면 이 커밋 이전 git 이력에서 꺼낸다.
  - 지수 줄 배지는 장이 닫혀 있으면 "M/D(요일) 마감 · 종가 기준"(날짜는 `/api/market` kospiSpark 마지막 영업일).
  - **디자인 통일(2026-10-29)** — 시안 `docs/prototypes/2026-10-29-home-unify.html`.
    · 오르내림 색은 글자 #E03131/#2775ED, **막대는 전부 한 단계 연한 #E86464/#5D97F1**(섹터 한눈에·밤사이 미국·어디가 이끄나·누가 사는가). 예전엔 흐린 #F87171/#60A5FA와 꽉 찬 원색이 섞였다. 기관 세부 막대도 같은 빨강·파랑 막대 색을 쓴다.
    · 카드 머리는 한 모양 — 파란 세로줄 + 아이콘 + 15px 굵게(`.block__t`·`.vs-card-h p`·`#usw-title`·`.ue-title`). 대결판 세 카드에 🔥·🏁·👥 아이콘을 붙였다. 카드 모서리는 12px.
    · 갱신 배지(`.upd-badge.is-live`·`.sbx-live.on`)는 회색 + 빨간 점만, 판정 배지(`.vsx-badge`)는 테두리만 — 연빨강·검정 바탕이 오름·경고로 읽혔다.
    · 장중엔 '섹터 한눈에'를 숨긴다(`#home.slot-intraday .sbx-block`) — '어디가 이끄나'와 계산 기준이 달라 한 화면에 섹터 숫자가 둘이었다(10/29 10:00 반도체 +0.06% vs −1.18%).
    · 특이신호 등락이 0.0%로 보이면 회색·부호 없이 쓴다.
  - **카드·제목 줄 통일(2026-12-07 사용자 결정 가·나·다·라, 시안 `docs/prototypes/2026-12-07-stocks-home-unify.html`)** — 전체 점검에서 카드 두 종류·배지 말투 여섯 가지·회색 7가지가 섞여 있었다.
    · 모든 블록이 흰 카드 한 종류(테두리 `--hair`·모서리 12·그림자 `--s1`·아래 간격 12). `.block`(특이 신호·장기 신호·실적 발표·최근 브리핑)은 회색 바탕과 머리 띠 구분선을 뺐다(`#home .block`).
    · 제목 줄 = 파란 막대 + 아이콘 + 이름 + ?, **배지는 제목 줄 오른쪽 끝 한 자리**. 말은 장이 열려 있으면 '● 실시간 · N초'(지금 미국은 '● 주간거래 · 2분' 같은 세션 이름), 닫혀 있으면 회색 점 + 기준('● 07:30 갱신', '● 12.4 종가', '● 장 마감 기준'). 'LIVE'·'갱신 간격' 같은 꼬리는 쓰지 않는다.
    · 보조 설명('전체 보기 →', '12/4(금) 종가 대비')은 제목 아래 한 줄. 지금 미국의 원화/달러 토글은 그 아래 나스닥 QQQ · VIX 줄 오른쪽.
    · 장기 신호·실적 발표에도 ?를 붙였다(용어 설명 `#longterm`·`#earnings`). 나중에 그려지는 블록의 ?는 `window.__bindHelpQ(el)`로 붙인다.
    · 남아 있던 어긋남 세 곳을 맞췄다(2026-12-08 사용자 결정). 섹터 한눈에 배지는 '실시간 · 5분' / '12/8(화) 종가' / '장 마감 기준'(예전 '장마감 · 2026-12-08 종가 기준')이고 ?(용어 설명 `#sectors`)를 붙였다. 실적 발표의 '한국 시간'과 최근 브리핑의 '브리핑 전체 보기 →'는 제목 줄에서 빼 제목 아래 설명 줄로 옮겼다 — 제목 줄 오른쪽 끝은 배지 자리다.
    · 글자 회색은 세 단계 — #334155 · `--muted`(#5B6472) · #94A3B8. 글자는 11px 이상, 그래프 눈금 글자만 10px까지.
    · '누가 사는가'의 기관 세부 6줄은 기본으로 접고 요약 한 줄(합계 + 가장 많이 산·판 곳)만 보인다. 펼친 상태는 60초 다시 그려도 유지한다.
    · 휴대폰 장기 신호 줄은 날짜를 이름 아래로 내리고 그래프 칸을 84px로 줄였다(이름이 세 줄로 꺾였다).
  - **첫 화면 시안성 다듬기(2026-12-22 사용자 결정)** — 잘못 읽히던 세 곳을 고쳤다.
    · 코스피 작은 그래프는 앞선 날들을 회색, 마지막 하루만 그날 등락 색으로 그리고 '최근 8일'을 적어 줄 오른쪽 끝에 둔다. 예전엔 8일 전과 비교해 선 전체를 칠해, −1.53%인 날 빨간 오름세 그래프가 붙었다.
    · '지금 미국'의 종목 수는 한쪽뿐이면 '3개 모두 하락', 0인 쪽은 적지 않는다(`countText`).
    · 장중 비교 카드의 첫 칸 이름은 '오늘 10:19'처럼 시각을 박고 '지금 값은 맨 위에'를 붙인다. 결론 문장에도 시각이 들어간다(`verdict`의 `time`). 확정 1분봉과 캐시 때문에 실시간 지수보다 길면 10분쯤 늦다(12/22 실측 9분).
    · 특이 신호 수급 배지의 '(전일 기준)'은 API에는 그대로 두고 화면에서 빼 카드 설명에 한 번만 적는다. 지도 눈금 10.5px·진한 회색, 도움말 ? 18px(누르는 범위 44px은 예전부터), 맨 아래 섹터 링크는 옅은 밑줄.
  - **읽기 편하게 A안(같은 날 사용자 결정, 시안 `docs/prototypes/2026-12-22-home-readability.html`)** — 접기(B안)는 하지 않고, 시안에 있던 '오늘 아침 예측' 한 줄도 넣지 않는다(사용자가 뺐다).
    · 설명 글은 13px, 나머지 글자는 12px 이상. 그래프 눈금·업종 지도 칸 안 글자만 그보다 작아도 된다. 새 글자를 넣을 때도 이 기준을 지킨다.
    · 장중·마감 비교 카드는 제목이 곡선 카드 안 맨 위(`.vs-head`)에 있고, 결론 문장(`verdict.sub`)과 선 끝 숫자는 뺐다 — 바로 아래 세 칸과 같은 숫자였다. 선 끝엔 '오늘'·'어제' 이름만 둔다.
    · 휴대폰(600px 이하) 특이 신호 줄은 이름·등락 한 줄, 태그는 그 아래 폭 전체. '○○ 보기 →'는 빼고 줄을 누르면 섹터로 간다.
  - **LIVE 지수·수급 카드(A안, 2026-10-28)** — 카드 머리에 LIVE 배지·장 시간을 한 번만 두고(예전엔 카드 밖 'LIVE · 60초 갱신'과 카드 안 '● 60초 갱신'이 두 번), 1줄 코스피(곡선·마우스 오버 표 그대로, PC에선 ▲원 단위 등락), 2줄 코스닥·환율(칩 토글 없이 항상), 수급은 조·억 단위를 달고 개인·기관·외국인 세 칸. PC(>900px)는 수급이 오른쪽, 그 아래 폭은 위아래로 쌓는다. 코스피도 60초마다 다시 받는다(예전엔 처음 한 번만 받아 배지의 '60초 갱신'과 어긋났다). 응답 전 자리 값은 '—'(예전 마크업엔 8,411 같은 옛 숫자가 박혀 있었다). 시안 `docs/prototypes/2026-10-28-live-index-card.html`.

### 69. 종목 상세 페이지 제거 — 수집·페이지·링크 (2026-10-26 결정)

사용자 결정("괜한 리소스 낭비"). 국내 상세 3종목(`/stocks/{code}/`)과 미국 상세 10종목(`/stocks/us/{ticker}/`)을 없앴다.
계획·기록 `docs/plans/2026-10-26-remove-stock-detail/`.

- **멈춘 수집**: 마감 잡의 `generate_html.py --stocks`·`--us-stocks`, `fetch_valuation.py`(상세 페이지만 쓰던 업종 상대 PER),
  `build_stocks_snapshot.py`의 분기·연간 실적 조회(종목마다 네이버 2건 — 상세 페이지의 실적 표만 썼다).
- **남긴 수집**(다른 화면이 쓴다 — §36 소비자 전수 확인): `fetch_stock_targets.py`(종목 홈 주도주 위젯 목표주가 — 2026-11-04 §79에서 함께 멈췄다),
  `build_stocks_snapshot.py`(종목 홈·섹터 페이지. 외국인 5일 순매수 `supply5`는 §79에서 뺐다), `scripts/config/stocks.json`(`fetch_movers_why.py` 유니버스).
- **지운 것**: 발행 페이지 13개, 템플릿 `stocks/detail.html`·`us_detail.html`·`_head_seo.html`, `web/assets/stocks.js`·`stocks.css`,
  `scripts/us_detail_data.py`·`fetch_valuation.py`·`config/us_stocks.json`·`web/data/valuation.json`, `generate_html.py`의 상세 전용 함수 22개와 테스트.
- **링크**: 종목 홈의 종목 클릭(`goStock`)은 그 종목의 **섹터 페이지**로 보낸다(검색·특이신호·섹터 카드). 밤사이 미국 행·주도주 바로가기·
  '종목 상세 →' 버튼·브리핑 사이드바 특이신호·섹터 페이지 종목 카드·'밤사이 선행 지표' 줄은 링크를 없앴다.
  코스피 브리핑 이슈 카드의 '관련 종목'은 이름만 남는다. sitemap·발행 게이트에서도 뺐다.
- **옛 주소**: 발행된 브리핑(§33)과 검색엔진에 남은 `/stocks/{6자리}/`·`/stocks/us/…`는 `vercel.json`에서 `/stocks/`로 **301**.
  섹터(`/stocks/sector/…`)·월배당(`/stocks/income-designer/`)은 걸리지 않는다. 예전 `010620 → 329180` 리다이렉트도 이 규칙에 합쳤다.
- **되살릴 때**: 이 커밋 이전 git 이력에서 꺼낸다. 수집 스텝·리다이렉트·sitemap·발행 게이트를 함께 되돌려야 한다.

### 70. 구글 애드센스 (2026-10-27 도입)

- **2026-12-13 — 광고 코드는 15개 페이지에만 둔다(사용자 결정, 재신청 준비).** 홈(`/stocks/`)·해설 글(`/guides/`)·성적표·방법론만이다. 매일 같은 틀의 자동 브리핑에 광고 자리가 있으면 '가치가 별로 없는 콘텐츠'로 읽힐 수 있다(§80). 아래 '로더'·'광고 단위'는 그 전 기록이다.
  · `base.html`은 기본으로 싣지 않고 `{% block ads %}`로 성적표·방법론만 켠다(`sections/_ads_loader.html`). 해설 글은 `build_guides.py`, 홈은 정적 HTML에 직접 있다.
  · 발행본 포함 318개 페이지는 광고 줄만 지웠다(본문 그대로). **새 페이지에 로더를 넣지 않는다.** 테스트 `scripts/test_ads_scope.py`.
  · 승인 뒤 되살릴 때는 브리핑 템플릿 3곳의 `_ad_multiplex.html` include와 `ads` 블록을 함께 켠다. 월배당·장기 지표 페이지도 후보다.
- **로더**: `adsbygoogle.js?client=ca-pub-7262578476089316`를 모든 페이지 `<head>`에 한 번 둔다. 템플릿은 `base.html`(브리핑·아카이브·섹터 페이지)이고, 손으로 만든 정적 페이지(`/stocks/`·`/glossary/`·`/about/`·`/legal/*`·`/stocks/income-designer/`)와 이미 발행된 브리핑 HTML에도 같은 줄을 넣었다. 개발용 `web/preview-*.html`은 뺐다. **새 정적 페이지를 만들면 `<head>`에 같은 줄을 넣는다.**
- **광고 단위**: 코스피·마감·미국 브리핑 본문 끝(`</main>` 안, 사이드바 밖)에 멀티플렉스(`data-ad-format="autorelaxed"`, slot `1548082974`) 하나 — `sections/_ad_multiplex.html`. 채워지지 않으면(`data-ad-status="unfilled"`) 숨긴다. 이미 발행된 브리핑 187편에도 같은 단위를 `</main>` 바로 앞에 넣었다(재생성하지 않고 그 자리만 고쳤다).
- **개인정보처리방침**: §6 쿠키에 Google AdSense 광고 쿠키·맞춤 광고 해제(Google 광고 설정·aboutads.info) 안내를 넣었다(2026-10-27). 애드센스 정책상 필요하다 — 광고 공급자를 바꾸면 이 문단도 같이 고친다.
- **ads.txt**: `web/ads.txt` — `google.com, pub-7262578476089316, DIRECT, f08c47fec0942fa0`.
- 광고 위치는 본문(예측·이슈 점검) 사이에 끼워 넣지 않는다 — 본문 끝에만 둔다.
- **/stocks/ 정적 콘텐츠(2026-10-27)**: 첫 화면 대부분을 스크립트가 채워 크롤러에게는 하단 안내문만 보였다. 홈 맨 아래에 **📰 최근 브리핑**(최신 6편, 맨 위 1편만 요약)을 HTML로 박아 둔다 — `generate_html.write_stocks_recent_briefings()`가 `web/stocks/index.html`의 `RECENT_BRIEFINGS:START`·`END` 표시 사이만 다시 쓴다. `write_briefings_index()` 끝에서 함께 돌아서 아카이브와 원본·시점이 같다. 이제 세 브리핑 잡이 모두 `web/stocks/index.html`을 고친다 — **잡 시간대에 이 파일을 손으로 고쳐 푸시하지 않는다(§43).** 하단 안내문과 meta description도 지금 기능 기준으로 정리했다(밸류에이션·실적·장중 이슈·베타 표기 제거). 크롤러가 읽는 글은 약 3,200자 → 3,700자(제목 6편과 링크 6개가 늘고, 낡은 안내 문장은 빠졌다).


### 71. 검색·공유 유입 정비 — 제목·RSS·공유 카드 (2026-10-27)

목표는 하루 방문자 1천 명이다(시작 시점 약 20명, 텔레그램 구독 30명). 계획·결정 노트 `docs/plans/2026-10-27-traffic-growth/`.

- **브리핑 제목**: `검색어 날짜 | 헤드라인` — `코스피 시초가 예측 10월 27일 | …`·`코스피 마감 시황 …`·`미국 증시 전망 …`. 시초가 기준(§57)이 아닌 옛 예측은 `코스피 방향 예측`. description은 보조 문장(dek), 코스피는 앞에 예측 한 줄. `generate_html.briefing_head()` 하나가 `<title>`·og·twitter·RSS를 모두 만든다. 발행본 188편은 `<head>`의 이 줄만 같은 함수로 바꿨다(본문은 그대로, §33).
- **RSS**: `/briefings/rss.xml`(최신 30편) — `write_briefings_index()` 끝에서 함께 갱신된다. 네이버 서치어드바이저에 제출해야 효과가 있다(로그인이 필요해 사람이 한다). `<link rel="alternate">`는 base.html과 `/stocks/`에 있다. `/stocks/`에는 네이버 인증 태그도 넣었다(다른 페이지는 base.html에 이미 있었다).
- **공유 카드**: 브리핑마다 `og.png`(1200×630, `scripts/og_card.py`, Pillow + `scripts/fonts/` Pretendard). 글자는 analysis에 있는 헤드라인·예측 방향·큰 쪽 확률뿐이고 마감 카드엔 수치가 없다(§0). 못 만들면 `write_output`이 og:image 태그를 지운다. 텔레그램 메시지는 링크 미리보기를 끈다(`send_telegram` `is_disabled`, 2026-10-27 사용자 결정 — 텔레그램엔 이미지만 빼는 옵션이 없다). 카드는 카카오톡·X 공유용이다. 발행본에는 카드를 만들지 않았다.
- **한글 이름·`<h1>`·구조화 데이터(2026-11-13)** — 제목·사이트 이름이 영문 "Double-Shot"뿐이라 "더블샷"으로 찾으면 걸릴 글자가 없었고, 브리핑 페이지엔 `<h1>`과 구조화 데이터가 없었다.
  · 브리핑 제목 끝에 `| 더블샷`(`BRAND_KO`). RSS 항목 제목엔 붙이지 않는다(채널 제목이 이미 더블샷). og:site_name·기본 제목·공통 푸터·손으로 만든 정적 페이지(소개·용어집·약관 3종·월배당·종목 홈)의 이름은 "더블샷(Double-Shot)".
  · 홈(`/stocks/`) 제목 "코스피 시초가 예측·미국 증시 전망 | 더블샷(Double-Shot)" + WebSite·Organization JSON-LD(이름 더블샷, 다른 이름 Double-Shot).
  · 브리핑 헤드라인을 `<h1>`로 — 코스피 `.bx-head`, 미국 `.tv-title`, 마감 `.reason-title-bar`(마감 brief 형식만). 클래스 스타일이 글자 크기·여백을 정해 모양은 같다(`.reason-title-bar`에 `margin:0` 추가, `ASSET_VER` 20261113).
  · `briefing_jsonld()` — NewsArticle(헤드라인·발행 시각·작성자/발행자 더블샷·공유 카드)과 BreadcrumbList. 발행 시각은 그 날짜의 값만 쓴다 — 스냅샷 `generated_at`이 1순위, 없으면 그 날짜 자정 KST(재생성 때 낡은 시장 데이터 시각이 들어가지 않게). 숫자는 넣지 않는다. 공유 카드를 못 만들면 `strip_og_image`가 JSON-LD의 image도 지운다.
  · **새 발행분부터 적용한다.** 이미 발행된 브리핑은 다시 만들지 않는다(§33).
- **구독 입구는 이미 있다** — 세 브리핑 사이드바의 텔레그램 구독 카드(`sections/_sidebar_kospi.html`, 모바일에선 본문 아래)와 GA4 `telegram_click` 이벤트(main.js). 새로 만들지 않았다. 2026-10-29에 종목 시그널 홈(`/stocks/`) 맨 아래(최근 브리핑 다음, `#tg-sub`)에도 같은 문구·링크의 카드를 넣었다 — 스타일은 `stocks-home.css`의 `.tg-sub`(그 페이지는 `style.css`를 싣지 않는다), 클릭 집계는 같은 리스너가 잡는다.


### 72. 미국 이벤트 시각은 한국 시간 '오늘/내일'로 쓴다 (2026-10-28 실사고, 수정 완료)

**증상**: 10/28 07:25 코스피 아침 브리핑의 '개장 후 볼 것'이 "오늘 새벽 FOMC 결과 발표가 예정돼 있어요"라고 썼다(텔레그램 포함). FOMC 결과는 10/28 14:00 ET = **10/29 03:00 KST**라 '내일 새벽'이 맞다. 07:25에 '오늘 새벽 … 예정'은 그 자체로도 모순이다.

**원인**: 캘린더(`economic_calendar.upcoming`)에는 `date_kst: 2026-10-29 03:00 KST`가 정확히 있었다. 모델이 미국 날짜(ET) 기준으로 '오늘'을 썼다. §29는 *이미 끝난* 이벤트의 예고형만 막고, *아직 안 온* 이벤트의 날짜 표기는 아무것도 보지 않았다.

**수정** — 계산은 `scripts/event_when.py` 한 곳(§30):
- `call_claude._event_when_directive()` — 사흘 안 미국 이벤트마다 KST 표기를 프롬프트에 못박는다(`FOMC Statement (2026-10-29 03:00 KST) → '내일 새벽 3시'`). 세 브리핑 공통.
- `validate_analysis.fix_event_day_words()` — 발행 직전, 같은 문장 안의 미국 이벤트(FOMC·연준·고용·CPI·PCE·GDP 등)를 가리키는 '오늘/내일/모레 + 새벽·아침·오전·오후·저녁·밤'을 실제 KST 날짜로 고친다. 한 문장에 이벤트가 여럿이면 가장 가까운 이벤트 기준. 시간대가 오전/오후로 엇갈리면 판단하지 않고, '오늘 밤'이 다음 날 새벽 이벤트를 가리키는 말투는 그대로 둔다. 이미 오늘 새벽 끝난 이벤트(오늘 새벽이 맞음)는 건드리지 않는다.
- 테스트 `scripts/test_event_when.py` — 실사고 문장 리플레이·정상 표현 유지·밤 이벤트·이미 끝난 이벤트·비미국 이벤트 제외·게이트·프롬프트 지시.
- 10/28 발행본은 고치지 않는다(§33). 다음 발행부터 적용된다.
- **FOMC 의사록은 회의 달로 부른다(2026-11-18 실사고)** — 11/18 07:28 코스피 아침 브리핑이 "내일 새벽 4시 FOMC 11월 의사록이 공개돼요"라고 썼다. 시각(11/18 14:00 ET = 11/19 04:00 KST)은 맞았지만, 이건 10/27~28 회의의 의사록이다(의사록은 회의 3주 뒤 공개). 모델이 공개 달로 이름을 붙였다.
  · `event_when.minutes_meeting_month()` — 공개 시각(KST)에서 21일을 빼 회의 달을 낸다. 지시문(`_event_when_directive`)이 의사록 줄에 "10월 회의 의사록이다 — '11월 의사록'이라 쓰지 않는다"를 붙이고, 발행 직전 `gate_events.fix_fomc_minutes_month()`가 'N월 (FOMC) 의사록'의 N이 회의 달과 다르면 'M월 (FOMC) 회의 의사록'으로 고친다. 캘린더에 의사록 이벤트가 있는 주에만 본다.
  · 11/18 발행본은 그 문구만 고쳤다(스냅샷·HTML). 이미 나간 텔레그램은 두었다(§16).
- **'이번 주/다음 주'도 한국 시간 주로 판정한다(2026-12-08 실사고)** — 12/7(월) 21:15 미국 브리핑 보조 문장이 "20일선 아래로 밀린 S&P500은 다음 주 FOMC·CPI를 앞두고"라고 썼다. 실제는 12/10(목) 04:00 FOMC·22:30 CPI(KST)로 이번 주다. 지시문이 이틀 안 이벤트만 주고 있어 사흘 뒤 FOMC엔 시각 근거가 없었고, 발행 직전 교정은 '오늘·내일'만 봤다.
  · 지시문(`_event_when_directive`)이 엿새 안 이벤트를 주고, 모레보다 먼 것엔 '이번 주'·'다음 주'(한국 시간 월~일 주, `event_when.week_word`)를 붙인다.
  · 발행 직전 `event_when.fix_week_words()` — 미국 이벤트 이름 앞 20자·뒤 12자 안의 '이번 주/다음 주'가 실제 주와 다르면 고친다. 그 안 이벤트들의 주가 서로 다르거나 캘린더(이번 주치)에 없는 이벤트면 판단하지 않는다. `fix_event_day_words`가 함께 부른다.
  · 12/7 발행본은 그 문구만 고쳤다(스냅샷·HTML·RSS). 이미 나간 텔레그램은 두었다(§16).
- **기업 실적 날짜도 같은 계산(2026-12-09 점검)** — 12/9 코스피 아침이 "브로드컴이 오늘 실적 발표를 앞두고"라고 썼다(미국 12/9 장 마감 뒤 = 한국 12/10 새벽). `event_when.earnings_events()`가 실적 이벤트 설정(`scripts/config/earnings_events.json`, 모두 장 마감 뒤 발표)을 한국 시각(다음 날 새벽)으로 바꾸고, 지시문은 '내일 새벽(미국 장 마감 뒤 발표)'까지만 적는다(발표 분은 정확하지 않다). 발행 직전 `fix_earnings_day_words()`는 회사 이름 12자 안·'실적'이 바로 뒤(10자 안)일 때만 오늘/내일/모레를 고친다('오늘 코스피는 브로드컴 실적을 기다리며'는 두고, '오늘 밤 = 내일 새벽'도 둔다). 설정에 없는 회사는 보지 않는다.


### 73. 월배당 ETF 계산기 전체 점검 (2026-10-28)

`/stocks/income-designer/` — 데이터 `web/data/income_etfs.json`(주 1회, `.github/workflows/income_etfs.yml` → `scripts/build_income_etfs.py`), 화면 `web/stocks/income-designer/index.html`.

- **화면은 건전성 보드 하나**(2026-11-12 사용자 결정 — 계산은 보조다). 계산기는 보드 위 **모달**(`#calc`로 바로 열 수 있고, ×·바깥 클릭·Esc·뒤로가기로 닫힌다)이고 계산 로직은 예전 그대로다. 옛 계산기 화면과 그 옆 랭킹 목록은 지웠다(보드가 대신한다). 옛 주소 `#all`도 보드로 온다. '건전성이 뭔가요?' 도움말은 보드 제목 옆 `?` 버튼. 폭은 종목 홈과 같은 880px. **모양은 종목 홈에 맞춘다**(2026-11-12 점검) — 제목 20px·800(뒷단어 파랑), 목록 카드 머리 = 홈 `.block__h`(파란 세로줄 + 15px·800), 카드 모서리 12px, 주요 버튼 = 홈 `.hh-cta`(검정·모서리 10), 강조색은 사이트 파랑(`--primary`, 예전 계산기의 보라 #4F46E5는 쓰지 않는다), 상태 뱃지 11px·700. 시안·결정 `docs/plans/2026-11-12-income-health-board/`, `docs/prototypes/2026-11-12-income-health-variants.html`(첫 탭).
  · 판정 개수 칩(누르면 그 판정만) → 분류(전체·커버드콜·배당주·채권·금리) 왼쪽, 정렬(건전성·분배율·총수익) 오른쪽 → 목록. 국내·미국 거르기는 두지 않는다(사용자 결정).
  · 한 줄 = 분배율 · 판정 · **받은 돈 vs 깎인 돈 막대**(회색 = 받은 분배금 몫 = 총수익 − 가격 변화, 빨강 = 그 위에 오른 가격, 파란 빗금 = 깎인 가격) · 1년 총수익. 오른쪽 › 를 누르면 펼쳐진다.
  · 펼친 화면 배치(2026-11-12 가독성 점검): 가격 곡선을 맨 위 전체 폭(높이 130px, 시작·끝 날짜, 제목 줄에 3개월·1년), 그 아래 기초 지수 비교 · 월별 분배 두 칸. 세 칸을 한 줄에 놓으면 880px에서 칸이 약 255px라 곡선이 납작해진다.
  · 펼치면 결론 한두 문장(숫자를 되풀이하지 않는다 — 판정, 최근 3개월 −5% 이하면 '깎이는 중'·+3% 이상이면 '회복 중', 분배금 −10% 이하면 '줄었어요'), 기초 지수 비교, 1년 가격 곡선, 월별 분배(지난달까지 12개월, 진한 막대 = 최근 3개월). 곡선·막대는 마우스를 올리면 날짜·가격·분배금 툴팁.
  · 숫자는 전부 수집기(`build_income_etfs.py`)가 만든다 — `category`·`price_3m`(국내 네이버 M3)·`spark`(국내 네이버 일봉, 미국 야후 실제 종가)·`dist_months`·`dist_trend`·`bench`. 화면은 그리기만 한다.
  · **국내 분배 이력은 야후 `.KS`, 가격은 네이버**다. 야후의 국내 ETF 가격은 네이버와 크게 달라 쓰지 않는다(TIGER 배당커버드콜 1년 야후 +10% vs 네이버 +42%). 분배 합계는 네이버 TTM과 맞았다.
  · **기초 지수 비교는 같은 시장 상장 ETF끼리만**(국내 `KR_BENCH` 원화 ETF, 미국 `US_BENCH` 달러 ETF — 환율 영향을 뺀다). 국내는 네이버 `etfBaseIndex`로 매핑하고, 모르는 지수는 비운다. 같은 잣대(가격 변화 + 받은 분배금, 재투자 없음)로 잰다.
  · **평일 매일 17:05 KST 갱신**(2026-11-12, 그 전엔 매주 월요일 06:00). `income_etfs.yml` cron `5 8 * * 1-5`. 이 시각엔 미국 직전 장이 끝난 지 오래돼 값이 안정적이다 — 아침(07시대)엔 야후가 미국 장 마감 뒤 몇 시간 동안 그날 종가를 비워 줄 수 있다(§81). 마감 브리핑(16:25~16:50)과도 겹치지 않고, 이 작업은 `income_etfs.json` 한 파일만 커밋한다.
  · **날짜 맞추기**: 네이버 1년·3개월 수익률은 장 마감 뒤에도 **전 거래일** 기준이다(`returnPerformanceReferenceDate`). 국내 일봉 곡선을 그 기준일까지만 쓰고(`trim_to`), 곡선 첫 점을 '마지막 봉 날짜의 1년 전' 이하 마지막 종가로 잡아 곡선 끝의 '1년 전보다'가 목록의 1년 가격 변화와 같게 한다(실측 차이 최대 0.02%p). 미국도 1년 기준점을 마지막 종가 날짜에서 잡는다. 보드 머리에 시장별 종가 기준일을 적는다(`asof`).
  · 국내 ETF는 장 마감 뒤(16:00~) 거래가 없어 네이버 일봉 종가 = 15:30 공식 종가다(2026-11-12 069500·472150·133690 1분봉 대조). 종목처럼(§48) 애프터장 교정이 필요 없다.
  · '계산기에 담기'는 기존 수량 시트(`openAddSheet`)로 계산기 보유 목록에 넣는다. 판정 뱃지 색은 1년 가격 하락(옛 이름 원금성)을 빨강→주황으로 바꿨다(빨강은 '가격 상승'과 헷갈린다).
- **GNB 새 소식 점**(2026-11-12) — `main.js`가 새로 바뀐 메뉴('월배당') 글자 오른쪽 위에 작은 빨간 점을 붙인다. 메뉴를 누르거나 그 페이지에 들어가면 브라우저에 본 버전을 저장해 사라진다. 버전(`NEW`)을 올리면 다시 뜬다. 월배당 페이지는 main.js를 싣지 않아 같은 키·버전(`NAV_SEEN`)을 직접 저장한다 — **버전을 바꿀 땐 두 곳을 함께 바꾼다.** main.js를 싣지 않는 페이지(소개·약관·용어집)엔 점이 뜨지 않는다. **2026-11-17 월배당 점을 뺐다**(사용자 요청) — `NEW`를 비워 두었고 장치는 남겼다. 다시 띄울 땐 `NEW`에 메뉴 주소와 새 버전을 넣고 월배당 페이지 `NAV_SEEN`도 맞춘다.
- **'원금성' → '1년 가격 하락'(2026-11-23 외부 지적)** — 판정은 1년 가격 변화와 분배율뿐이라 분배금이 어디서 나왔는지 알 수 없다. 그런데 배지·도움말·계산기 경고·펼친 결론이 "분배금에 원금이 섞였다"고 단정했다. 실례로 분배율 1.38%인 주식·채권 혼합 ETF가 가격 −2.09%로 '원금성 · 분배금 상당 부분이 원금에서 나왔어요'로 나갔고, 리츠·장기채 커버드콜도 시장 하락이 섞인 하락이었다. 배지·칩·도움말·결론 문장·계산기 경고·용어집·소개문을 가격 기준 말로 바꿨다(판정 숫자·기준은 그대로). **분배금 재원은 운용사 공시를 수집해 확인될 때만 따로 표시한다 — 지금은 수집하지 않으므로 어디에도 표시하지 않는다.**
- **건전성 = 1년 가격 변화**(2026-11-12 정정) — 가격이 1년 전 이상이면 건전, 분배율의 절반까지 내리면 주의, 그보다 더 내리면 '1년 가격 하락'. 예전엔 '1년 수익 − 분배율'로 쟀는데 원천마다 1년 수익의 뜻이 달랐다. 국내(네이버 `returnPerformanceList` Y1)는 **분배금이 빠진 가격 변화**라 분배율을 한 번 더 빼 실제보다 나쁘게(60개 중 23개 오판, 단기채권까지 '주의'), 미국은 yfinance `history()` 기본값이 **분배금이 반영된 수정 종가**인데 분배금을 다시 더해 실제보다 좋게(16개 중 13개 '건전') 나왔다. 이제 `price_1y`(가격 변화)를 따로 저장하고 판정·표시는 그 값만 쓴다. `return_1y`는 총수익(가격 변화 + 받은 분배금 ÷ 1년 전 가격, 재투자 없음 — 국내는 `total_from_price`). 미국 일봉은 `auto_adjust=False`. '건전성이 뭔가요' 예시 카드도 박아둔 옛 숫자 대신 실제 데이터(498400)로 채운다(§20).
- **미국 분배율은 정기 분배만**(`regular_dividends`) — 중앙값의 2.5배를 넘는 1회성 특별분배(연말 자본이득)는 빼고, 최근 12회까지만 센다. 점검 당시 QYLG 17.2%·XYLG 12.6%·BST 14.0%가 특별분배 때문에 2~2.5배로 부풀어 있었다(정기분 약 7.5%·5.3%·6.2%). 1년 총수익은 받은 돈 전부(특별분배 포함)로 계산한다. 국내는 네이버 `dividendYieldTtm`을 그대로 쓴다(회차별 금액이 없어 같은 처리를 못 한다).
- **1월 판정** — 네이버는 '올해 지급 월'만 주므로 1월 초엔 모든 ETF가 월배당이 아닌 것으로 판정됐다. 1월에 올해 지급 월이 비어 있으면 직전 파일에서 월배당이던 종목을 그대로 인정한다.
- **0건 가드**(`enough_kr`) — 국내 수집 결과가 직전 파일의 절반 미만이면 덮어쓰지 않고 실패한다(§47). 실패하면 관리자 텔레그램 알림.
- **세전·세후** — 수령액(종목 행·월 인컴·목표 비교·비교 카드)은 세후(국내 15.4%, 미국 15% 현지 원천징수), 금융소득종합과세 2,000만원 판정은 세전. 예전엔 국내 세전·미국 세후를 그대로 더했다.
- **환율을 지어내지 않는다** — `usd_krw`가 없으면 미국 ETF를 그날 목록에서 뺀다. 예전엔 1,360원을 대신 썼다(§0).
- **검색 기본 '순자산 톱20'은 원화로 환산해 비교**한다(국내 조원 · 미국 $B×환율). 미국 대형 ETF가 실제로 더 커서 순위는 크게 바뀌지 않는다.
- **색** — 가격 변화는 상승 빨강·하락 파랑(사이트 규칙). 건전성 뱃지(건전 초록·주의 노랑·1년 가격 하락 빨강)는 상태 색이라 그대로. 목표 대비 부족/초과는 오르내림이 아니라 중립색.
- **'갈아타기 제안' → '건전 ETF와 나란히 보기'** — 상품 추가·기존 종목 제거 버튼을 없애고 같은 금액 기준 세후 월 인컴만 나란히 보인다(매매 권유로 읽히지 않게). 비교 대상은 '건전' 판정 중 분배율이 가장 높은 ETF.
- 진단 리포트의 '생성 중…' 1초 대기는 사용자 결정으로 유지한다.
- 검색용 meta description·og 태그를 넣었다. 데이터를 못 불러오면 빈 화면 대신 안내 문구를 보인다.
- **계산기는 팝업 창이 아니라 따로 된 화면이다**(2026-11-12 사용자 결정, 시안 `docs/prototypes/2026-11-12-income-calc-page.html`). 주소는 `/stocks/income-designer/#calc`이고 뒤로 가기로 목록에 돌아오며, 목록 위치를 되돌린다. 계산 방식(세율·세전/세후 구분)은 그대로다.
  - 맨 위 결과(세후 월 인컴 · 목표까지 남은 금액 · 종목 색으로 나눠 칠한 목표 막대 · 세전 월)가 폰에서는 스크롤해도 위에 붙고, 넓은 화면에서는 오른쪽 칸이 따라 내려온다. 예전 도넛·KPI 세 칸·도넛 범례는 뺐다(종목 줄과 같은 내용).
  - **금액은 전부 한 달 기준**이다. 종목 줄도 "월 12.4만"(예전엔 줄은 연간, 결과는 월이라 12로 나눠 봐야 했다).
  - 진단은 버튼 없이 바로 펼쳐 보인다(예전엔 '생성' 버튼 + 1초 대기).
  - 목록 줄마다 **+ 담기**(수량을 물어 담는다, 담긴 종목은 '✓ 담김'), 담으면 알림이 뜨고 **목록 아래 요약 줄**(담은 개수 · 세후 월 · 목표 막대 · 계산기 →)이 바로 바뀐다. 목록 맨 아래 계산기 카드는 이 줄이 대신한다.
  - 요약 줄에 **비우기** 버튼이 있다(2026-11-12 사용자 요청) — 한 번 묻고 담은 것을 모두 지운다. 지운 뒤 새로 들어오면 예시가 다시 보이지만 담은 것으로 치지 않는다.
  - 처음 온 사람에겐 예시 3종목을 보여 준다. 예시는 담은 것이 아니라서 요약 줄을 띄우지 않고 목록의 버튼도 '+ 담기'로 둔다. 목록에서 처음 담으면 예시를 비우고 시작한다. 계산기에서는 "예시 비우기"로 비운다.
  - 이 페이지엔 다른 위젯이 쓰는 `.hold` 클래스가 이미 있어 계산기 종목 줄은 `.cph`를 쓴다.

### 74. 마감 브리핑 본문 수급 금액이 실측과 달랐다 + '신고가 0' (2026-10-28 실사고, 수정 완료)

**증상**: 10/28 마감 브리핑 요약·WHY가 "외국인과 기관이 각각 1조 1,485억원씩", "외국인 1조 1485억원, 기관 1조 1519억원"이라 썼다. 같은 페이지 수급 표(15:40 정규장 확정 실측, 작업 로그 `Investor trading (20261028 1540)`)는 외국인 +8,157억·기관 +9,609억이었다. 본문 숫자의 출처는 찾지 못했다(로그·실측 어디에도 없다 — 모델 생성 또는 뉴스 인용으로 본다). 발행 직전 검사(`_check_supply_scale`)는 100배 스케일 오류만 봐서 통과했다.

**수정**:
- `validate_analysis.fix_supply_amounts()` — 마감 브리핑 본문 전체(제목·요약·WHY 등 모든 문자열)에서 주체(외국인·외인·기관·개인) 바로 뒤에 붙은 금액을 실측(`investor_trading.net`, 백만원→억원)과 대조해 3%(최소 50억) 넘게 다르면 실측값으로 바꾼다. "각각 X씩"처럼 두 주체가 한 금액을 공유하면 "A·B"로 나누고 '씩'을 뺀다. 같은 문장에 '어제·전일·지난·N일간·누적·연속'이나 거래대금·실적 같은 다른 금액이 끼면 건드리지 않는다. 방향(순매수/순매도)이 실측과 어긋나 보이면 경고만 남긴다.
- 기존 100배 스케일 검사는 그대로 두되, 이제 그 경우도 교정이 먼저 일어난다.
- **신고가·신저가 칸 제거** — 원천이 없어 늘 0으로 채운 값이었다(§51 남은 갭 b). 수집(`parse_market_breadth`)에서 키를 빼고, 렌더(`generate_html` 시장 폭)에서 칸을 그리지 않는다. 옛 데이터 파일의 0도 무시한다.
- 10/28 발행본은 그 두 문장의 금액과 신고가·신저가 칸만 고쳤다(§23 선례 — 스냅샷·HTML surgical 편집, 아카이브·RSS는 `--write-list-only`로 다시 생성). 이미 나간 텔레그램은 되돌리지 않는다(§16).
- 테스트 `scripts/test_supply_amounts.py`(실사고 리플레이·정상값 유지·다른 날/기간/금액 제외), `test_validate_analysis.py`의 100배 테스트를 교정 기준으로 갱신.


### 75. 마감 브리핑의 매일 비던 두 섹션 복구 (2026-10-28)

- **거래대금 급증 종목**(예전 '거래대금 급증 + 수급 동반') — 네이버 종목별 일별 순매매(`/api/stock/{code}/trend`)는 오늘 행이 20:00이 지나도 없다(10/28 19:54 실측). 그래서 16:25 마감 작업에선 후보 전부가 '최신 행 ≠ 오늘'로 건너뛰어 섹션이 매일 비었다. 종목별 당일 수급을 그 시각에 주는 원천이 없어(KRX LOGOUT) **수급 조건을 뺐다**. 이제 코스피 거래량 상위 보통주 20개 중 오늘 정규장 거래대금이 지난 거래일 평균(최대 20일, 최소 5일)의 1.5배 이상인 종목을 거래대금 순으로 3개 보인다. 오늘 종가·거래량은 trend에 오늘 행이 없으면 정규장 1분봉(09:00~15:30)으로 채운다(§48). 평균에서 오늘은 뺀다. 내린 종목도 들어오므로 등락은 파랑/빨강으로 칠한다. 10/28 실측 — 삼성전자우 +11.10%·2.1배, 디아이 +14.55%·4.1배, 대우건설 −1.25%·2.0배.
- **사이드바 섹터 로테이션** — 16:00 뒤엔 업종 목록이 애프터장 값이라 비우는 규칙(§51) 때문에 매일 비었다. 이제 16:00 뒤에는 `stock_universe.json` 각 섹터의 앞 3종목(종목 홈 '어디가 이끄나'와 같은 대표 3종목)을 정규장 공식 종가(`kr_official_closes.official_today`)로 평균해 채운다(`sector_reps_after_close`). 세 종목 중 하나라도 공식 종가가 없으면 그 섹터는 뺀다. 머리 오른쪽 표기는 '대표 3종목 평균'. 16:00 전 실행(재실행 등)은 기존처럼 네이버 업종 목록을 쓴다.
- 테스트: `test_naver_market_collectors.py`(dpick 1분봉 채우기·수급 조건 없음, 섹터 대표 3종목 평균·결측 섹터 제외).

### 76. 마감 브리핑 요약을 세 줄로 + 세 브리핑 타이틀 카피 원칙 (2026-10-29 결정)

- **마감 요약 = 타이틀 → 서브 한 문장 → 세 줄(원인·주도·다음).** 예전엔 형식 4개(why_what_so·scenario·qa·signal)를 돌려 썼고 WHY·WHAT·SO? 문단이 길었다. 이제 `analysis_format`은 항상 `brief`다(`FORMAT_POOL_CLOSE = ["brief"]`). 출력 필드는 `market_title`·`dek`(1문장, 40자 안팎)·`brief_lines`(정확히 3개, `{k, text}`, 45자 안팎). 템플릿 `sections/close_brief.html`, 스타일 `.brief3`(li 직접 자식은 span 두 개 — §35).
  - 옛 형식 템플릿·컨텍스트는 이미 발행된 마감 브리핑 재생성용으로 남긴다.
  - 검증: `brief_lines` 원소마다 금지 패턴 검사(위반 줄만 뺀다), 수급 금액 교정(§74)은 모든 문자열을 본다. 세 줄이 다 빠져도 `dek`가 있으면 타이틀+dek로 렌더된다(`FORMAT_BODY_FIELDS["brief"] = ("brief_lines", "dek")`).
  - 텔레그램은 그대로 타이틀 + dek다(§62).
  - 시안 `docs/prototypes/2026-10-29-close-briefing-simpler.html`(A안).
- **타이틀 카피 원칙(세 브리핑 공통)** — 타이틀이 브리핑에서 가장 중요한 한 줄이다. `call_claude.HEADLINE_CRAFT` 한 곳에 두고 코스피 view_title·미국 view_title·마감 market_title 규칙에 끼운다(§30). 비유·의인화·말장난·대구를 적극적으로 쓰되, 비유 때문에 방향·주체·숫자가 달라지면 안 되고 자극적 과장은 쓰지 않는다. 기존 규칙(그날만의 사실·30자 안팎·금지어·코스피 숫자 게이트·미국 숫자 금지)은 그대로다.
- 테스트 `scripts/test_close_brief.py`.
- **어제와 비교·섹터별 오늘 등락·주도주 3종목 추가(같은 날)** — 시안 `docs/prototypes/2026-10-29-close-briefing-simpler.html`의 D·B·E.
  - **어제와 비교**(마감 스냅샷 카드 안, 코스닥·환율 줄 아래)와 **섹터별 오늘 등락**(사이드바 맨 위, 대표 3종목 평균 막대 + 어제 대비 순위 ▲▼)은 종목 홈 '어제랑 비교' 마감 카드와 **같은 값**이다 — 마감 수집(`fetch_closing_kospi.fetch_vs_close`)이 `https://doubleshot.space/api/intraday?vs=close`를 받아 `vs_close`로 저장한다. 계산은 `api/_vs-close.mjs` 한 곳(§30). 응답이 `status: ok`이고 `today.date`가 오늘일 때만 쓰고, 아니면 비운다. 렌더도 `vs_close.today`가 브리핑 날짜와 같을 때만(§14).
  - **주도주 3종목 마감**(요약 아래) — 삼성전자·SK하이닉스·현대차의 정규장 공식 종가·등락(`kr_official_closes.official_today`, §48)과 외국인 5일 순매수(주). 종목별 순매매는 오늘 행이 20:00 뒤에도 없어(§75) **오늘을 뺀 직전 5거래일** 합이고, 카드 아래에 기간을 적는다. 공식 종가가 없는 종목은 뺀다. **종목마다 한 줄**(왼쪽 이름·외국인 5일, 오른쪽 가격·등락)로 쌓는다(2026-11-12 사용자 결정 B안 — 세 칸 타일은 폰에서 숫자가 끼고 위아래가 붙어 보였다). 마크업은 그대로 두고 `style.css`만 바꿔 발행본에도 적용된다.
  - 어제 §75에서 데이터를 고친 '거래대금 급증 종목'과 옛 사이드바 '섹터 로테이션'은 템플릿이 그리지 않는 섹션이었다(예전에 일부러 뺐다). 화면엔 이번에 넣은 섹터 막대만 나온다.
  - 테스트 `scripts/test_close_vs_leaders.py`(10/28 실측 픽스처 `scripts/fixtures/vs_close_20261028.json`).
  - **'어제와 비교' 간격(2026-11-11 사용자 결정 A안)** — 머리줄→문장 8px, 문장→칸 12px, 칸 안 숫자 위아래 3·2px, 칸 배경 `--surface-inset`. 예전엔 4·8px로 문장이 머리줄에 붙어 보였다(`style.css` `.vsl-*`).

### 77. Vercel 하루 배포 한도 초과로 마감 브리핑 미발행 — 취소 배포가 한도를 썼다 (2026-10-29 실사고)

**증상**: 16:25 마감 잡이 분석·HTML·main 커밋까지 정상 완료했는데 `vercel-deploy.yml`이 `Resource is limited - try again in 24 hours (more than 100, code: "api-deployments-free-per-day")`로 실패했다. 페이지가 404라 라이브 확인 스텝이 10분 뒤 실패했고 텔레그램·이메일이 나가지 않았다.

**원인**: Hobby 플랜은 24시간 동안 배포를 100개까지 만든다. 거절 시점 105개 중 실제 반영(CLI, READY)은 41개뿐이고 나머지는 **취소된 배포도 한도에 들어간다**는 것이었다.
- main 푸시마다 Vercel git 연동이 배포를 하나 만들고 `vercel-ignore-build.sh`(§15)가 취소한다 — 46개.
- gh-pages 푸시마다 같은 일이 생긴다 — 37개. `vercel.json`의 `deploymentEnabled: {"gh-pages": false}`는 **gh-pages 브랜치에 vercel.json이 없어서** 먹지 않았다(설정은 그 커밋 안의 vercel.json에서 읽는다).
- 커밋 하나가 배포 2~3개를 만들었고, 그날은 사람 커밋 20개 + 데이터 갱신 23개가 겹쳤다.

**수정**:
- `vercel.json` `git.deploymentEnabled`에 `"main": false` — main 커밋은 git 배포를 만들지 않는다. 프로덕션 배포는 원래대로 `vercel-deploy.yml`(CLI) 하나다.
- gh-pages 배포를 전부 없앴다 — `deploy.yml` 삭제, `daily_report.yml` 브리핑 잡 3곳·옛 장중 뉴스 잡, `kospi-news-live.yml`의 `peaceiris/actions-gh-pages` 스텝 삭제, 쓰지 않게 된 `pages`·`id-token` 권한 삭제. GitHub Pages는 꺼져 있어(§17) 서비스 경로가 아니었고, 9/30엔 이 스텝이 발송을 막기도 했다(§60).
- 이제 커밋 하나 = 배포 하나다.
- `telegram-resend.yml`에 `kospi-close` 선택지 추가(스냅샷 경로 `close/`, `save_closing_telegram_message`).

**복구**: 한도가 풀린 18:15에 `gh workflow run vercel-deploy.yml --ref main`(새 커밋 없이 재배포) → 페이지 확인 → `gh workflow run telegram-resend.yml -f briefing_type=kospi-close -f date=2026-10-29`. 이메일은 재발송 범위 밖이다.

- **방지 룰(한도는 '만든 개수'로 센다)**: 실패·취소된 배포도 한도를 쓴다. 자동 생성되는 부수 배포가 있으면 한도 계산에 넣고, 쓸모없으면 생성 자체를 끈다.
- **방지 룰(브랜치별 설정은 그 브랜치의 파일에서 읽힌다)**: Vercel `git.deploymentEnabled`는 푸시된 커밋 안의 vercel.json을 본다. 다른 브랜치를 끄는 설정을 main에만 두면 효과가 없다.
- **재발 시 진단 순서**: ① `gh run view <vercel-deploy run> --log-failed`에서 `api-deployments-free-per-day`를 찾는다. ② Vercel API `GET /v6/deployments?since=<24시간 전>`으로 개수와 `source`(cli/git)·`meta.githubCommitRef`를 센다. ③ 가장 오래된 배포가 24시간을 넘기는 시각에 한도가 풀린다 — 그때 새 커밋 없이 `vercel-deploy.yml`을 dispatch한다(커밋을 올리면 부수 배포가 먼저 한도를 쓸 수 있다).

### 78. 이메일 발송 중단 (2026-10-29 결정)

브리핑은 텔레그램으로만 보낸다. 이메일 관련 코드를 모두 지웠다 — `scripts/send_email.py`, 구독 API `api/subscribe.mjs`, 구독용 `scripts/update_latest.py`·`web/data/latest.json`, Apps Script `scripts/email_subscribe.gs`, `daily_report.yml`의 이메일·latest.json 스텝과 `RESEND_*` 환경변수, 로컬 `run_kospi.sh`·`run_us.sh`의 같은 단계.
- 화면의 구독 입구는 이미 텔레그램뿐이었다(`/about/` 구독 방법, 브리핑 사이드바·종목 홈 카드).
- **남은 일(사람이 할 것)**: Resend 오디언스·구독 시트의 기존 구독자 이메일 정리, GitHub Secrets `RESEND_API_KEY`·`RESEND_AUDIENCE_ID`와 Vercel 환경변수 삭제.
- 개인정보처리방침·이용약관(개정일 2026-10-29)에서 이메일 수집·발송·Resend 위탁 문구를 뺐고, 구독 기간에 받은 이메일 주소는 파기한다고 적었다 — **Resend·시트의 실제 삭제가 이 문구를 지키는 일이다.**

### 79. 미국 예측 채점 재개 + 선물 구간표 + 이슈 실측 검증 + 하이퍼리퀴드 기록 (2026-11-03 결정)

계기: 11/3 미국 브리핑이 '하락 우위 68%'에 "메모리·장비주 전반이 눌리고 있어요"로 나갔는데 21:16 실측은 MU +2.57%·LRCX +3.12%였다. 시세 수집 시각은 문제가 아니었다 — 계산과 문장이 그 값을 쓰지 않았다. 계획·결정 노트 `docs/plans/2026-11-03-prediction-accuracy/`.

- **미국 채점 재개.** `is_correct`는 S&P500 전일 대비 종가 방향이다. 방향 필드가 없어 up_pct·down_pct 큰 쪽으로 기록한다. 7/27~11/2 발행본 70건을 소급했다(`backfilled: true`, 47건 적중 67.1%, 같은 기간 매일 하락이라고 찍으면 54.3%). 7/15~7/24는 스냅샷이 없어 빠진다. 화면 적중률은 계속 코스피만 쓴다 — `accuracy-summary.json`의 `live_key`.
- **확률은 S&P 선물 구간표에서 출발한다.** `scripts/fit_us_close_prior.py` → `scripts/config/us_close_prior.json`(593거래일, 상승 마감 비율 20·39·45·57·72·76%). 기준가는 라이브와 같은 직전 ES 일봉 종가다. 어제 SOX·VIX는 점수에서 뺐다 — 옛 방식의 종가 방향 적중은 57.7%(VIX는 과거 일봉 근사), S&P 선물 단독은 65.8%, 전날 SOX와 다음 날 S&P 등락의 5년 상관은 -0.009다. **SOXX 프리마켓으로 교체해도 62.9%라 넣지 않았다.**
- **AI는 ±10%p 안에서만 조정하고 50%를 넘어 방향을 뒤집지 못한다**(`clamp_us_up_pct`, 발행 전 게이트). AI와 선물이 갈린 11일에 AI 4건, 선물 7건이었다. 표본이 작으니 쌓이면 다시 본다. 구간표는 -0.2~0% 구간이 앞뒤 기간에 52%·33%로 흔들린다 — 재점검은 `python3 scripts/fit_us_close_prior.py`.
- **종가 대상을 유지한다.** S&P 선물은 시초가 방향을 84.5% 맞히지만 21:15에 선물만 봐도 아는 내용이라 독자에게 새 정보가 없다. 장중 방향은 어떤 신호도 52% 안팎이라 종가 적중률 67~70%가 현실적 상한이다.
- **이슈 실측 검증** `validate_analysis.fix_issue_premarket_contradictions()`. 이슈가 지금 일처럼 쓴 방향("눌리고 있어요")이 영향 종목 2개 이상의 프리마켓 실측(`us_candidates.change_pct`, 3분의 2 이상 반대 + 중앙값 0.5% 이상)과 반대면 본문을 실측 문장으로 바꾸고, 제목까지 그렇게 썼으면 이슈를 뺀다. "밀렸어요"처럼 지난 일로 쓴 문장은 건드리지 않는다. **남은 갭**: dek의 "프리마켓 분위기가 가라앉아 있어요"처럼 종목을 지목하지 않은 문장은 프롬프트로만 막는다.
- **하이퍼리퀴드는 기록만 한다(2026-12-23부터는 예측 1순위 신호다 — §103).** `scripts/hl_signals.py`가 코스피 아침에 KR200·SMSN·SKHX·EWY의 전날 15:30 대비 등락을 `data/hl_signals.json`에 쓰고 예측 행의 `hl`로 옮긴다. 프롬프트·화면에 넣지 않는다. 137일 대조에서 삼성전자 선물 83.3%·83.1%로 안정적이었지만 KR200은 69.4%·86.2%로 갈렸고 네 신호 중 고른 결과다. 20~30거래일 뒤 `python3 scripts/hl_shadow_report.py`로 지금 계산값과 비교해 꾸준히 나을 때만 공식에 넣는다.
- **이슈 ▲▼ 칩 실측 대조(2026-11-05 실사고).** 11/5 1번 이슈가 "은행·에너지·산업재는 웃었다"고 쓰고 CVX·XOM을 ▲에 넣었는데 실측은 XLE −4.74%·XLI −1.09%·XOM −4.62%였다. 지금 일 문장만 보던 위 검증은 지난 장 문장을 통과시켰다. `fix_issue_side_tickers()` — 지난 일로 쓴 이슈의 칩에서 직전 정규장에 반대로 0.5% 넘게 움직인 종목을 뺀다. `us_sector_session`(섹터 ETF 직전 정규장 실측)을 프롬프트에 주고 그와 반대로 쓰지 못하게 했다. **문장 자체는 결정론으로 못 고친다**(프롬프트로만 막는다). 11/3·11/5 발행본은 해당 문장·칩만 고쳤고(§23), 나간 텔레그램은 두었다(§16).
- **연장시간대 ±25% 초과는 쓰지 않는다(2026-11-05 실사고).** 야후가 SOXX 프리마켓을 144달러, 기준가를 분할 전 종가 450달러로 줘 종목 홈에 −67.97%가 나갔다(액면분할로 보이나 야후에 기록이 없어 미확정). `api/stocks-live.mjs implausibleExtended`는 네이버 종가로 넘기고, `fetch_data._extended_hours_price`는 종가를 유지한다.
- 미채점으로 남은 2026-05-16(토요일) 행은 S&P 세션이 없어 매일 건너뛴다. 해롭지 않아 뒀다.

### 79. 종목 홈 '코스피 주도주' 펼치기 정리 — 관련 뉴스만 남긴다 (2026-11-04 결정)

사용자 요청으로 `/stocks/` 코스피 주도주의 펼치기 안에서 **관련 뉴스 말고는 전부 뺐고, 그것만 쓰던 수집도 멈췄다.**

- **지운 화면**: 큰 타일 3장(당일 레인지·거래대금·52주 고점 대비·외국인 5일 순매수, §46), 타일 안 '어제 같은 시각' 블록(`.vs-tb`, §49 — `vs-yesterday.js paintTiles`), 증권사 목표주가(컨센서스·증권사별·추이), 외국계 시각.
- **지운 수집**: `scripts/fetch_stock_targets.py`와 테스트, `web/data/stock-targets.json`, `daily_report.yml`의 목표주가 스텝 2개(아침·마감), `build_stocks_snapshot.py`의 종목별 5일 순매수(`supply5`, 종목당 네이버 1건).
- **남긴 것**: 한 줄 타일 3개(가격·등락 — 장중 `/api/stocks-live`, 마감 후 `/api/hl-night` 추정가), 관련 뉴스(`stock-news.json`, 수집 스케줄 §10 그대로). 한 줄 타일을 누르면 그 종목 뉴스로 바뀐다(`.ld.on`).
- **`ib_korea_views.json`(외국계 시각) 수집은 그대로다** — 코스피 아침 브리핑 '이슈 점검'(§63)이 쓴다. 종목 홈에서 읽지 않게 됐을 뿐이다.
- 되살리려면 이 커밋 이전 git 이력에서 꺼낸다. §20의 목표주가 신선도 가드(`_targets_data_is_stale`)는 상세 페이지(§69)와 함께 이미 없어졌다.
- **같은 날 B안으로 다시 구성했다**(시안 `docs/prototypes/2026-11-04-leaders-redesign.html`). 펼치기를 없애고 한 줄 목록 + 세 종목 뉴스 7개(썸네일, 종목마다 최신 1건은 반드시)를 밖에 둔다. 위 '특이 신호' 목록과 같은 모양이다.
  · **지금 가격**: 장중 09:00~15:30 실시간(`/api/stocks-live`) → 15:31~15:59 종가(KRX 시간외 종가 매매라 체결가가 늘 종가와 같다 — '지금 · 종가', 회색 '종가') → 16:00~19:59 KRX 애프터장 실시간(같은 API가 장이 닫힌 뒤 1분봉 정규장 값에 `after.price`를 붙인다 — `afterHoursOpen`(16:00~20:00)·`closedWithAfter`, 세션이 오늘일 때만) → 20:00~다음 날 09:00·휴장일 하이퍼리퀴드 24h 추정가(`/api/hl-night`). 애프터장 등락은 오늘 공식 종가 대비, 추정가는 종가 대비 추정이다. 각각 초록 '애프터'·보라 '추정' 표시를 붙이고, 애프터장 체결가가 없으면 종가와 회색 '종가'.
  · **비교 칸**: 장중엔 대결판 응답의 `leaders`(같은 확정 분의 오늘·어제 등락, §49). `vs-yesterday.js`가 받은 응답을 `vs:data` 이벤트로 넘겨 같은 API를 두 번 부르지 않는다. 장이 닫힌 뒤엔 1분봉 15:30 봉 세 개(그 세션·직전·그 전, `regularSessionFromBars`의 `prevDate`·`prev2Close`)로 '직전 세션 종가 등락 vs 그 전 세션 종가 등락'을 **날짜와 함께** 보인다. 스냅샷 `spark20`은 날짜가 없고 공식 종가가 없는 봉이 빠질 수 있어(§48) 비교 기준으로 쓰지 않는다. 하나라도 없으면 그 칸은 '—'다(§0).
  · 어제와의 차이(%p)는 회색 막대·회색 글자다(§49).
  · **모바일(≤560px)은 M1 문장형**(같은 날 사용자 결정, 시안 `docs/prototypes/2026-11-04-leaders-mobile.html`) — 한 줄에 숫자를 3개까지만 둔다. 1줄 이름·지금 가격·그 가격의 등락(+애프터·추정 표시), 2줄 장중엔 '어제 이 시각보다 · 12:04 ▬ 차이', 마감 뒤엔 '11/3 종가 −4.15% · 전날보다 ▬ 차이'. 표 머리글 대신 아래 한 줄(`.ldl-foot`)이 차이의 뜻을 적는다. PC 4칸 표는 그대로다. 예전 모바일은 가격·지금 등락·오늘·어제·차이 다섯 숫자에 장중 '오늘'이 두 번(실시간·비교 분) 나왔다.
  · **애프터장 '지금 가격'은 KRX 애프터마켓 체결가다(2026-11-04 16:27~17:12 실측).** 네이버 실시간 응답의 맨 위 값(`closePriceRaw`·시가·거래량)은 KRX이고, 같은 응답의 `overMarketPriceInfo`(`tradingSessionType: AFTER_MARKET`)는 넥스트레이드다(시가 225,500 = 넥스트레이드 08:00 프리마켓 시가, KRX 시가는 226,500).
    - 근거 ① 거래량 — 1분봉 09:00~16:55 거래량 합 21,188,023주가 KRX 누적 21,188,287주와 맞았다(넥스트레이드 누적 11,000,408주는 따로). 1분봉은 KRX다.
    - 근거 ② 같은 시각에 갈린다 — 17:12:04 삼성전자 KRX 219,000 vs 넥스트레이드 218,500, SK하이닉스 1,405,000 vs 1,404,000. 그 순간 KRX 17:11 봉이 219,000에 21,332주 체결됐다. 대개는 같은 값이라 한 번 읽어선 구분되지 않는다.
    - 15:31~15:59 KRX 체결은 전부 종가(시간외 종가 매매)였고 16:00부터 가격이 움직였다. 그래서 `after`는 16:00부터 붙인다.
    - **넥스트레이드 가격을 섞지 않는다** — 한 화면에 시장이 둘이 된다. KRX 애프터장은 거래가 얇아(현대차 16:00~16:55 3,287주) 가격이 몇 분씩 멈출 수 있지만 그대로 둔다.
    - 1분봉 API의 `marketType`·`exchange`·`tradeType=NXT` 인자는 무시된다(같은 KRX 봉을 준다).
  · **A안으로 다시 그렸다(2026-11-23 사용자 결정, 시안 `docs/prototypes/2026-11-23-leaders-compare-variants.html`)** — 한 줄에 숫자 다섯 개(지금·오늘 같은 분·어제·차이 막대)였던 표가 바로 읽히지 않았다. 이제 종목마다 큰 숫자 하나 + 비교 한 문장이고, 넓은 화면·폰이 같은 모양이다.
    - 큰 숫자: 장중 = 지금 실시간 등락(태그 없음), 장 마감 뒤(15:31~·밤·휴장일) = 그 세션 정규장 종가 등락. 큰 숫자 옆 '11/23(월) 종가' 태그는 15:31~15:59에만 단다 — 애프터·추정 시간엔 이름 아래 태그와 머리 줄('11/23(월) 종가 · 11/20(금) 종가와 비교')이 이미 말한다(사용자 결정 같은 날).
    - 이름 아래 작은 줄: 장중·15:31~15:59는 가격만, 16:00~20:00은 초록 '애프터' 태그 + 체결가 + 오늘 종가 대비, 20:00 뒤·휴장일은 보라 '추정' 태그 + 하이퍼리퀴드 추정가 + 종가 대비. **기준이 다른 숫자(애프터·추정)를 큰 숫자 자리에 두지 않는다.**
    - 문장: 장중 '지난 금요일 12:48엔 −5.87%', 마감 뒤 '11/20(금) 종가엔 −5.85%' + 회색 한마디 칩(`cmpWord` — 덜·더 빠졌어요 / 덜·더 올랐어요 / 상승 전환·하락 전환(2026-11-24 사용자 결정 — '그때와 달리 올랐어요'가 어색했다) / 차이 0.5%p 안이면 비슷해요). 칩에 마우스를 올리면 차이 %p. 장중 비교는 확정 1분봉끼리라 큰 숫자(실시간)와 몇 분 다를 수 있어 맨 아래 한 줄로 밝힌다.
    - **애프터장(16:00~20:00)은 장중처럼 같은 시각끼리**(같은 날 사용자 결정) — 큰 숫자 = 지금 애프터장 체결가 ÷ 전 거래일 종가, 문장 = '11/20(금) 18:30엔 −6.36%'(그날 그 시각 애프터장 1분봉 ÷ 그 전 거래일 종가). 서버(`fetchClosedSession`의 `prevAfter`, `afterBarAt`)가 이미 받는 지난 7일 1분봉에서 직전 거래일 16:00~지금 시각 마지막 봉을 고른다 — 추가 조회는 없다. 그 봉이 없으면 종가끼리 비교로 돌아간다. 이름 아래 줄은 '애프터 176,100' 가격만(% 두 개를 한 줄에 두지 않는다). 20:00 뒤 추정 시간은 지난 거래일의 같은 시각 추정 기록이 없어 종가끼리 비교 그대로다.
  · **D안으로 다시 그렸다(2026-12-02 사용자 결정, 시안 `docs/prototypes/2026-12-02-leaders-readability.html`)** — A안은 한 줄에 %가 세 개(밤 추정 −0.41% · 오늘 종가 +1.19% · 어제 +0.78%)이고 기준이 다 달라, 빨강 큰 숫자 옆 파랑 숫자가 서로 반대처럼 읽혔다. 사용자: "종가보다 지금 이 시각 가격이 중요하다." 위 A안 설명은 기록이다.
    - **메인 = 지금 가격 하나**(원, 큰 글씨) + 그 아래 `▲ 2,800 (+1.45%)`. 지금 가격은 장중 실시간 → 15:31~15:59 그날 종가 → 16:00~20:00 KRX 애프터장 체결가 → 그 뒤·휴장일 하이퍼리퀴드 추정가.
    - **메인 등락은 언제나 전 거래일 종가 대비 하나**라 시간대가 바뀌어도 이어진다. 밤 추정가는 그 세션 종가에 앵커됐을 때만(`anchored`이고 추정가 ÷ (1+changePct)가 세션 종가와 0.3% 안) 등락을 내고, 아니면 가격만 둔다.
    - **보조 = 이름 아래 어제 같은 시각 등락**(그 전 거래일 종가 대비, 오르내림 색을 한 단계 연하게). 장중은 대결판의 같은 확정 분, 애프터장은 지난 거래일 같은 시각 애프터 체결가, 밤은 전 거래일 같은 시각 추정 등락(`12/1(화) 22:40엔`), 15:31~15:59와 주말·연휴 밤은 전 거래일 종가 등락(`12/1(화) 종가엔`)이다.
    - **밤 '어제 같은 시각'은 저장하지 않고 다시 계산한다**(2026-12-02 B안). `/api/hl-night`의 `prevNight` = 전 거래일 종가 × (HL 5분봉 어제 같은 시각 ÷ HL 전 거래일 종가시점) ÷ 그 전 거래일 종가 − 1 — 오늘 추정가와 같은 공식이다. 오늘 종가 뒤 17.5시간(다음 날 09:00) 안일 때만, 1분봉 세션 날짜가 맞댄 종가 날짜와 같을 때만 만든다(`_hl-night-core.prevNightTarget`·`prevNightPct`). HL 조회는 (전 거래일 종가, 5분 칸) 키로 인스턴스 안에서 재사용해 3종목 × 5분에 1번이다. 시간마다 저장하는 방식(A안)은 커밋마다 Vercel 배포가 생겨 하루 100회 한도를 쓰고(§77), 첫날이 비어서 택하지 않았다.
    - 어느 가격인지는 배지 하나로만 말한다(실시간 = 회색 + 빨간 점 `.upd-badge`, 애프터장 초록, 종가 회색, 추정 보라). 배지는 제목 줄 오른쪽 끝, `12/1(화) 종가 대비`는 제목 아래 줄(2026-12-07 카드 통일 — 예전엔 배지가 제목 바로 옆, 기준이 오른쪽). 비교 한마디(`cmpWord`)는 뺐다.
    - 테스트 `web/assets/stocks-home.test.mjs`(주도주 D안 5건).


### 80. 예측 성적표(/accuracy/)·방법론(/methodology/) 페이지 (2026-11-05 신설)

계기: 2026-11-04 구글 애드센스가 "가치가 별로 없는 콘텐츠"로 승인하지 않았다. 다른 사이트에 없는 자료 — 매일 채점한 예측 기록과 직접 돌린 백테스트 — 를 사람이 읽는 글로 공개한다. 계획·결정 노트 `docs/plans/2026-11-05-record-pages/`, 시안 `docs/prototypes/2026-11-05-accuracy-methodology.html`.

- **숫자는 전부 파일에서 온다(§0·§20).** 템플릿·코드에 숫자를 박지 않는다.
  · 성적표 — `data/briefings.json`. `scripts/record_pages.build_accuracy()`. 코스피는 시초가 기준 기록만(§57 `is_open_basis`), 종가 기준 옛 기록은 '바꾼 기준' 칸에 따로. 적중률 옆엔 늘 '매일 상승이라고 찍었다면' 기준선을 둔다. 미국 소급 채점분(`backfilled`)은 그렇다고 밝힌다.
  · 방법론 — `scripts/config/kospi_open_prior_backtest.json`(새로, `fit_open_gap_prior.py --write`가 쓴다), `us_close_prior.json`, `monthly_ma5*_backtest.json`, `nasdaq_overheat_backtest.json`, `leading_signal.py`의 가중치·확률식·55/45·±10%p. 파일이 없으면 그 칸만 빠진다.
  · 종가 기준 시절의 시초가·종가·장중 분해(2026-11-05 다시 잰 값 116일: 74.1% · 65.5% · 45.7%)는 `legacy_split()`이 briefings.json과 네이버 지수 일봉으로 계산해 같은 파일에 넣는다. §57의 115일 수치(74.8 · 66.1 · 46.1)와 표본이 하루 다르다.
  · 백테스트 수치를 바꾸려면 스크립트를 다시 돌려 파일을 갱신한다. 숫자를 페이지에서 손으로 고치지 않는다.
- **갱신**: `kospi-accuracy` 잡(평일 09:10)이 채점 직후 `generate_html.py --record-pages`로 두 페이지를 다시 쓰고 `web/accuracy`·`web/methodology`를 함께 커밋한다(`continue-on-error` + `timeout-minutes: 3` — 실패해도 채점 커밋은 계속, 직전 페이지가 남는다. 페이지에 기준 날짜가 보이므로 멈추면 화면에서 드러난다). 채점 기록이 하나도 없으면 성적표를 쓰지 않는다.
- **발행 게이트·sitemap**: `verify_publish_gate.expected_pages()`와 sitemap에 두 주소가 들어 있다. sitemap은 `write_sitemap_xml()`의 고정 목록.
- **들어오는 길**: 생성 페이지 공통 푸터(`base.html`), 종목 홈 푸터, 손으로 만든 정적 페이지 5개(`/about/`·`/glossary/`·`/legal/*`)의 푸터, 서비스 소개의 '성적과 방법을 공개해요' 문단, 브리핑 성적표 카드·모달. 머리 메뉴엔 넣지 않았다(휴대폰 폭).
- 문구 원칙: 기대만큼 안 나온 결과(월봉 5개월선 49.6% vs 50.4%)도 그대로 적는다. '추천'·'수익'처럼 성과를 약속하는 말은 쓰지 않는다.
- 테스트 `scripts/test_record_pages.py` — 집계·기준선·확률 구간·빈 기록이면 페이지 없음·파일 없으면 칸 생략·실데이터로 발행 게이트 통과·sitemap·링크·`legacy_split`.


### 81. 미국 브리핑 'S&P 500 · 200일선 체크' (2026-11-08 결정)

시안 `docs/prototypes/2026-11-08-sp500-ma200.html` A안(본문)·T3(텔레그램). 숫자는 전부 결정론이고 LLM이 끼지 않는다.

- **수집** `scripts/sp500_ma200.py` → `data/sp500_ma200.json`(gitignore). us-briefing 잡의 나스닥 체크 다음 스텝(continue-on-error · timeout 5). 야후 1년 3개월치 일봉을 한 번에 받는다(약 25초).
  - **기준은 직전 정규장 종가**다. 21:15는 미국 프리마켓이라 `session_label.prev_us_session(브리핑 날짜)`의 봉을 쓰고, 그 봉이 없으면 파일을 쓰지 않는다 — 하루 밀린 봉을 쓰지 않는다(§45).
  - **200일선은 분할·배당 반영 종가**(`auto_adjust=True`)의 200거래일 평균이다. 배당을 빼면 배당락이 하락으로 잡혀 11/6 기준 비율이 58.8% → 55.9%로 갈리고 유틸리티 같은 종목이 선 아래로 잘못 나온다. StockCharts의 '200일선 위 비율'과 같은 방식이다.
  - **아래로·위로**는 전 거래일엔 반대편에 있다가 그날 종가로 선을 넘은 종목이다. 화면엔 '새로'를 쓰지 않는다(사용자 결정) — 설명은 섹션 아래 한 줄에 둔다. 시가총액 순으로 칩 8개, 나머지는 '더 보기'.
  - **과열**은 200일선보다 40% 이상 높은 종목(사용자 결정). 오르내림 색(빨강·파랑)과 헷갈리지 않게 주황 '🔥 과열' 표시와 '평균의 N배'로 쓴다.
  - **그날 일봉 종가가 비어 있으면 5분봉 마지막 값으로 채운다**(`fill_session_close`, 2026-11-10). 야후는 미국 장이 끝나고 몇 시간 동안 개별 종목의 그날 일봉 종가를 비워 둔다 — 11/10 07:25 KST(뉴욕 11/9 17:25)에 503종목 모두 비어 있어 아침 갱신이 '계산 불가'로 멈췄다(지수 ^GSPC 일봉은 있었다). 5분봉이 정규장 마지막 봉(15:55)까지 와 있을 때만 채운다. 토요일 아침 주간 리포트도 같은 시간대라 함께 걸려 있었다.
  - **조기 마감일**(추수감사절 다음 날·크리스마스 이브, 13:00 ET)은 마지막 5분봉이 12:55라 그 봉까지만 요구한다 — 표는 `holiday_check.US_EARLY_CLOSE`(2026-11-25). 해마다 NYSE 공지를 보고 날짜를 더한다. 없으면 토요일 주간 리포트 첫 실행에서 S&P 카드가 빠진 채로 굳는다(재실행은 '이미 있음'으로 끝난다).
  - **구성 종목**은 위키피디아 S&P 500 목록을 읽어 `data/sp500_constituents.json`(커밋, 주인은 us-briefing 잡)에 남긴다. 목록을 못 읽거나 480개보다 짧으면 저장본을 쓴다. 200일선을 계산한 종목이 450개 밑이면 파일을 쓰지 않는다(§47 — 빈 결과로 0건을 만들지 않는다).
- **렌더** `generate_html.build_sp500_ma200()` — 스냅샷 1순위, 데이터 파일은 날짜가 브리핑 날짜와 같을 때만(§14). 템플릿 `sections/sp500_ma200.html`, 위치는 나스닥 체크 아래. 묶음마다 종목이 없으면 그 묶음만 빠진다.
  - **브리핑 섹션도 특별한 날에만 싣는다**(2026-11-09 사용자 결정) — 텔레그램과 같은 판정(`sp500_ma200.event_of`, 50%를 넘나든 날·하루 5%p 넘게 움직인 날)을 쓴다. 평범한 날엔 섹션이 빠지지만 데이터는 analysis·스냅샷에 남고, 상세 페이지 `/stocks/sp500-200/`과 종목 홈 줄은 매일 그대로다.
  - 묶음 순서는 **과열 → 200일선 위로 → 200일선 아래로**(2026-11-09 사용자 결정). 60거래일 흐름 그래프는 SVG로 늘려 그리고 점·글자는 HTML이다(§65).
- **텔레그램** `call_claude._sp500_lines()` — 같은 `read_sp500_ma200()`으로 읽어 링크 바로 위에 싣는다. **특별한 날에만 나간다**(2026-11-09 사용자 결정 — 처음 하루는 매일 나갔다): 200일선 위 비율이 **50%를 넘나든 날** 또는 **하루에 5%p 넘게 움직인 날**(`sp500_ma200.event_of`, 기준은 `EVENT_LINE`·`EVENT_JUMP` — 브리핑 섹션과 같은 판정). 2025-01~2026-11 463거래일 중 34일(한 달 1~2번). 전날 비율이 없으면 판단하지 않고 빠진다.
  ```
  📏 S&P 500 200일선 위 48.8% (전날 51.2%)
  절반 아래로 내려왔어요.
  이탈 IBM·AXP·VZ 외 16개
  과열 MRNA·CRL·VEEV
  ```
  둘째 줄은 무슨 일인지다 — '절반 아래로 내려왔어요' / '다시 절반을 넘었어요' / '하루에 N%p 빠졌어요·올랐어요'(둘 다면 '하루에 N%p 빠지며 절반 아래로 내려왔어요'). 이탈·과열 종목이 없는 줄은 빠진다. 페이지 섹션·상세 페이지는 매일 그대로다.
- 테스트 `scripts/test_sp500_ma200.py`.


### 82. 장기 지표 영구 페이지 2개 + 주간 장기 리포트 (2026-11-09 결정)

장기 투자자용 콘텐츠를 앞으로 꺼낸다 — 이미 매일 계산하는 장기 지표를 오래 쌓아 보여주는 영구 페이지와, 토요일마다 한 번 만들고 고치지 않는 주간 리포트. **새 데이터 원천은 없다.** 숫자·문장은 전부 결정론이다(LLM 없음, §0). 시안 `docs/prototypes/2026-11-09-longterm-pages.html`, 계획·결정 `docs/plans/2026-11-09-longterm-pages/`.

- **코스피 체크는 2026-11-15에 완전히 뺐다**(사용자 결정). 페이지(`/stocks/kospi-check/` → `vercel.json` 301로 `/stocks/`)·`scripts/kospi_check.py`·템플릿·마감 잡 스텝·`home-summary.json`의 `kospi_check`·주간 리포트 카드·sitemap·발행 게이트·`market_events.json`의 `kospi`를 모두 지웠다. 이미 발행된 주간 리포트 3주는 저장된 data.json으로 다시 그렸다(카드·문장만 빠지고 다른 숫자는 그대로). 아래는 기록이다 — 되살리려면 이 커밋 이전 git 이력에서 꺼낸다.
- **/stocks/kospi-check/** — 마감 잡의 `build_home_summary.py`가 `kospi_check.fetch()` 결과를 `data/kospi_check.json`(gitignore)에 통째로 쓰고, home-summary에는 월별 기록(`history`)을 뺀 값만 싣는다. 다음 스텝 `generate_html.py --kospi-page --date 오늘`이 페이지를 쓴다. 기준일이 오늘이 아니면 쓰지 않는다(직전 페이지가 남는다, §14).
  - `history` 행: [월, 거리 %, 월말 종가, 5년 평균, 1년 뒤 등락 %, 1년 안 최대 하락 %]. **12개월 뒤가 진행 중인 이번 달이면 결과를 세지 않는다**(`kospi_check.forward`) — 시안 첫 판이 2025-11을 셌다가 바로잡았다.
  - '지금과 비슷했던 때'(B안): 지금 거리가 속한 구간(0% 미만·0~20·20~40·40~60·60% 이상)의 달을 **3개월 이내로 이어지면 한 사례로 묶는다**(`kospi_check.episodes`). 25개월이 사실 7번이고 그중 12개월이 2006~2007년 한 번이었다 — 달 단위 중앙값은 한 시기에 끌려간다. 사례마다 1년 뒤 등락 범위·1년 안 최대 하락. 결론 문장은 오른 사례와 내린 사례가 섞였을 때만 "거리만으로는 갈리지 않았어요"를 쓴다.
  - 주의·경고 기준을 두지 않는 이유(§68 ⑤)가 이 카드다. **나스닥의 60·70 기준을 옮겨 오지 말 것.**
  - **기록은 1994-12부터다**(2026-11-09). 야후 ^KS11은 1996-11부터라 5년 평균이 2001-11에야 시작했다. 그 앞을 네이버 지수 일봉(1990-01~)으로 잇는다(`kospi_check.join_daily` — 겹치는 기간은 야후, 네이버 일봉은 2006~2007년 저가가 0인 날이 있다). 이걸로 40~60% 구간에 1999-12 사례(1년 뒤 −50.9%)가 들어와 사례가 7번 → 8번이 됐다. 네이버가 실패하면 야후만 쓴다(기록이 짧아질 뿐이다).
- **/stocks/sp500-200/** — 미국 잡의 `sp500_ma200.py`가 그날 값(`data/sp500_ma200.json`, 섹터별·분포 추가)과 **누적 기록 `data/sp500_breadth_history.json`(커밋)**을 쓴다. 누적 기록은 매일 최근 60거래일을 다시 계산해 날짜 기준으로 덮어쓴다(upsert). 2020-08-24 이전 1,560일은 `--backfill`로 한 번 채웠다 — **지금 구성 종목으로 계산한 과거**라 생존 편향이 있고 페이지에 밝힌다. 페이지는 브리핑 렌더(`--type us`) 때 나스닥 체크 페이지 다음에 함께 쓴다.
  - 분포는 **반올림 전 값으로 센다**(`dist_of`) — 시안에서 −0.04%가 '위'로 들어가 선 위 종목이 296개(실제 294개)로 나왔다.
  - '지금 vs 보통'은 누적 기록의 중앙값과 비교한다. 지금보다 많았던 날이 25% 미만이면 '많은 편', 75% 초과면 '적은 편'. 이 표시는 오르내림이 아니라서 빨강·파랑을 쓰지 않는다.
  - 눈여겨볼 종목 순서는 과열 → 위로 → 아래로(사용자 결정). 브리핑 섹션(§81)의 순서는 그대로다.
  - 각 묶음 안은 **섹터별 표**다(2026-11-23 사용자 결정 — 이슈 점검의 '간밤 미국장' 표처럼 섹터 머리 + 종목 줄, 폰 2열·넓은 화면 3열). 종목이 많은 섹터가 먼저, 섹터 안은 원래 순서(위로·아래로는 시가총액, 과열은 거리). 섹터는 수집기가 종목마다 붙이는 `sec`(`longterm_pages.by_sector`). 미국 브리핑의 'S&P 500 · 200일선 체크' 섹션(§81)도 위로·아래로를 같은 섹터별 표로 보이고(같은 함수), '더 보기' 접기는 없앴다. 과열도 같은 섹터별 표다(값은 거리 %, 옆에 '평균의 N배'). 옛 칩 스타일(`.spx-chip`)은 이전 발행본이 쓰므로 남긴다.
  - **저점에서 무슨 일이 있었나**(2026-11-23 사용자 요청) — 설명은 한 문장(같은 날 사용자 요청). '비율의 흐름' 그래프가 찍는 연도별 저점(35% 밑) 아래에 그때 일을 적는다. 모양은 중간선거 '연초 대비 흐름'과 같다 — 저점마다 번호와 세로 점선을 찍고 아래 목록 줄과 짝지어, 그래프를 짚으면 14px 안의 번호와 목록 줄이 함께 강조된다(같은 날 사용자 결정). 글은 `scripts/config/sp500_breadth_lows.json`(월 키, 제목·본문)이고, 본문의 S&P 500 숫자는 야후 일봉으로 확인한 것만 쓴다. 석 달(63거래일) 뒤 비율은 누적 기록에서 잰다. 설명이 없는 달은 목록에 나오지 않는다 — 새 저점이 생기면 확인한 뒤 파일에 넣는다(`test_sp500_low_notes_file_months_are_marked_lows`가 파일의 달이 실제 저점인지 지킨다).
- **/weekly/{금요일}/ + /weekly/** — `.github/workflows/weekly-report.yml`이 토요일 08·11·14시 KST에 `weekly_report.py`를 돌린다(GHA cron 누락 대비 세 번 — 이미 있으면 바로 끝난다). **깨끗한 체크아웃에서 돈다** — gitignore된 data 파일에 기대지 않고 코스피 종가(네이버)·미국 지수·코스피/나스닥 체크(야후)를 그 자리에서 받고, S&P는 `sp500_ma200.py`를 돌려 금요일 세션을 누적 기록에 넣는다. 월봉 5개월선은 그 주 브리핑 스냅샷, 섹터 주간 등락은 home-summary(날짜가 맞을 때만).
  - 모은 값은 `web/weekly/{금요일}/data.json`에 남기고, 다시 그릴 땐(`--render-only`) 그 파일만 읽는다 — 발행 뒤 숫자가 바뀌지 않는다. 이미 있는 주는 `--force` 없이는 다시 모으지 않는다.
  - 헤드라인 = "코스피 한 주 X%" + 이번 주 선을 넘은 사건 하나(우선순위: 미국 지수 200일선 교차 → 나스닥 체크 단계 변화 → S&P 200일선 위 비율 50% 교차). 사건이 없으면 코스피 등락만.
  - '지난 주' 링크는 만들 때 그 주 페이지가 있을 때만 단다. 다음 주 링크는 없다(발행본을 고치지 않기 위해 — 목록 페이지가 대신한다).
  - **이번 주를 만들 때는 금요일 종가로 나스닥 체크·S&P 500 200일선 상세 페이지와 홈 줄 파일(`nasdaq-home.json`·`sp500-home.json`)도 다시 쓴다**(`refresh_live_pages`, 2026-11-09). 미국 잡은 금요일 밤에 목요일 세션까지만 반영해서, 안 하면 주말 내내 홈과 리포트의 기준일이 갈린다. 지난 주를 채울 때(`--week-end`)는 하지 않는다 — 옛 종가로 덮지 않는다.
  - 커밋 대상은 `web/weekly`·`web/sitemap.xml`·`web/stocks/index.html`·위 상세 페이지 2개와 홈 줄 파일·`data/sp500_breadth_history.json`이다(§18). 실패하면 관리자 알림.
  - **텔레그램은 보내지 않는다**(2026-11-13 사용자 결정 — 2026-11-09부터 토요일 09:00에 보냈다). 워크플로우의 발송 스텝(판단·메시지·라이브 확인·발송·발송 기록)을 지웠다.
    · Cloudflare 워커(`workers/cron`)는 그대로 토 07:25·09:00에 `telegram=on`으로 dispatch한다. 입력은 남겨 두되 쓰지 않으므로 09:00 실행은 이미 만든 리포트를 보고 바로 끝난다. 워커를 고치려면 `cd workers/cron && npx wrangler deploy`로 따로 배포해야 한다.
    · 메시지를 만드는 `weekly_report.telegram_text`·`--telegram-message`와 `send_telegram --type weekly`는 코드에 남아 있다. 다시 보내려면 이 커밋 이전 워크플로우의 발송 스텝을 되살린다.
- '이번 주 시장'은 코스피를 종목 홈 주말 카드와 같은 큰 계단 그림(거래한 날만 칸, 시작·끝 종가와 가장 크게 움직인 날의 포인트)으로, 미국 지수 4개는 그 아래 요일 계단(A안)으로 그린다(2026-11-09 사용자 결정). 종목 홈 주말 카드도 같은 구성이다(§68 ⑥). 미국 요일 계단도 홈과 같이 **줄마다 따로 눈금**(그 지수 최저·최고에 여유 12%), 칸 높이 112px, 칸 가운데 얇은 막대다(2026-11-15 — `longterm_pages._weekly_rows`). 이미 발행된 주는 저장된 data.json으로 다시 그렸다(숫자는 그대로).
- sitemap·발행 게이트(`expected_pages`)에 두 상세 페이지, sitemap에 /weekly/와 각 주가 들어간다.
- **큰 시장 사건 표시**(2026-11-12) — 나스닥 체크·코스피 체크 그래프에 세로 점선과 이름표(나스닥: 닷컴 버블 정점·리먼 파산·코로나 폭락·금리 인상 시작 / 코스피: IMF 외환위기·닷컴 버블 정점·리먼 파산·코로나 폭락). 목록은 `scripts/config/market_events.json` 한 곳(월·짧은 이름·높이 row·위치 pos — 그래프에 숫자를 지어 붙이지 않는다). 읽는 함수는 `longterm_pages.market_events` 하나를 두 페이지가 같이 쓴다. 폰은 번호만 찍고 그래프 아래에 목록.
- 테스트 `scripts/test_longterm_pages.py`.
- 종목 홈에서 들어오는 길: 장기 신호 블록(§68 ⑤)·주말 카드의 주간 장기 리포트 버튼(§68 ⑥). 시안 `docs/prototypes/2026-11-09-home-longterm-entry.html`. 홈 맨 아래 '최근 브리핑'에 가장 최근 주간 리포트 한 줄(`build_recent_weekly` — 14일 넘게 새 리포트가 없으면 빠진다). 발행 순서대로 끼운다 — 토요일 아침 발행이라 그 주 금요일 브리핑들 바로 위, 다음 주 월요일 브리핑 아래다. 파란 바·요약은 맨 위 1편(가장 최근 발행)에만 붙는다(2026-11-09 사용자 지적 — 처음엔 주간 리포트를 늘 맨 위에 파란 바로 붙였다). 브리핑 발행 때와 주간 리포트 작업이 이 목록을 다시 쓴다 — 그래서 주간 리포트 작업도 `web/stocks/index.html`을 커밋한다(토요일이라 브리핑 잡과 겹치지 않는다, §43).


### 83. 미국 브리핑 이슈가 줄어든 이유 — 뉴스 수집 보강 (2026-11-09 결정)

**증상**: 미국 브리핑의 '오늘 점검할 이슈'가 10/23까지는 매일 4~5개였는데, 10/26부터는 1~5개로 들쭉날쭉해졌다. 월요일과 11/4에는 1~2개뿐이었고 11/9에는 뉴스가 하나도 없었다.

**원인 (세 가지가 겹쳤다)**:
1. **데이터형 이슈를 하루 1개로 제한하면서(§66) 얇은 뉴스가 드러났다.** 그 전엔 금리·VIX·이동평균선 이슈가 빈자리를 채웠다.
2. **RSS 수집이 하루 0~3건만 남겼고, 대부분 지수 마감 요약이었다.** 선별 상한이 4개였다. 그렇게 고른 뒤에야 발행일을 확인했는데, 4개 중 1~3개가 거기서 빠졌다. WSJ·Bloomberg·investing.com 등이 401/403으로 막아 발행일을 읽을 수 없었기 때문이다. '기사 밖 주장' 게이트에서 빠진 것도 있었다. 검색어도 지수·매크로 위주라 기업 실적·종목 급등락 기사가 적었다.
3. **11/8 18:00 ~ 11/9 동안 Gemini 결제가 밀려 있었다**(403 PERMISSION_DENIED, outstanding balance). 이 오류를 일시적 오류로 보고 재시도했고 알림도 보내지 않았다. 뉴스 없이 발행됐지만 아무도 몰랐다.

**수정** ([fetch_news.py](../scripts/fetch_news.py), [news_sources.py](../scripts/news_sources.py)):
- **발행일을 먼저 확인하고 그다음에 고른다** (`_verify_articles`).
  - 모은 기사 전부를 병렬(8개)로 원문 리졸브하고, 실제 발행일을 확인한다.
  - 30시간 안에 나온 기사만 선별 단계로 넘긴다(`_is_recent`, −12h~+30h). 시간대가 없는 값은 KST로 본다.
  - 그 전에는 고른 다음에 확인했기 때문에, 확인에 실패하면 그 자리가 그대로 빈 채로 남았다.
  - 확인 결과(`verified_url`·`verified_published`)는 출처를 붙일 때(`_attach_verified_sources`) 다시 쓴다. 같은 주소를 두 번 조회하지 않는다.
  - 로그에 "모은 기사 N건 중 M건 통과"가 남는다.
- **원문 페이지를 읽지 못하면 주소에 박힌 날짜로 판정한다** (`published_from_url`).
  - 인식하는 패턴은 `/2026-11-09/`(Bloomberg), `-2026-11-09/`(Reuters), `/2026/11/09/`(CNBC·조선비즈)다.
  - 시각은 모르므로 그날 정오 UTC로 둔다. 그래서 '어제 날짜'까지만 30시간 창을 통과한다.
  - 8자리 연속 숫자(`20261106000826`)는 기사 번호와 구분할 수 없어 날짜로 보지 않는다.
  - RSS `pubDate`는 여전히 판정에 쓰지 않는다(Google News 재크롤링 원칙).
- **선별 상한을 4개에서 7개로 늘렸다** (`RSS_SELECT_MAX`). 선별 프롬프트에는 "지수 마감 요약보다 기업 실적·가이던스·종목 급등락 사유를 우선하고, 지수 요약은 최대 1개만"을 넣었다.
- **미국 검색어 4개를 추가했다**: `premarket movers stocks`, `stocks making biggest moves premarket`, `shares earnings beat guidance`, `미국 실적 발표 주가 급등락`.
- **Gemini가 결제·권한 오류로 막히면 브리핑을 만들지 않는다** (`_is_billing_error`, `alert_gemini_failure`, 2026-11-09 사용자 결정).
  - 해당하는 오류는 PERMISSION_DENIED, BILLING, outstanding balance, API_KEY_INVALID, 403이다. 기다려도 풀리지 않으니 재시도하지 않는다.
  - `fetch_news.py`는 관리자 텔레그램에 오류 내용과 다시 만드는 명령을 보내고(평문, §37), `GITHUB_OUTPUT`에 `blocked=true`를 쓰고 종료 코드 3으로 끝난다.
  - 세 브리핑 잡 모두 뉴스 스텝(`id: news`) 바로 다음에 `⛔ Gemini 막힘` 스텝이 있다. 이 스텝이 잡을 실패시켜 분석·발행·구독자 텔레그램이 모두 멈춘다.
  - **§27의 "뉴스 없이 발행해도 된다"는 일시 오류(429·500·파싱 실패)에만 남는다.** 11/8~9처럼 키가 통째로 막히면 뉴스뿐 아니라 종목 뉴스·주도주 근거·증권가 시황까지 함께 멈추므로, 반쪽 브리핑을 내보내지 않는다.
  - 풀린 뒤 다시 만들기: `gh workflow run daily_report.yml -f briefing_type={kospi|kospi-close|us}`. 정해진 시각이 지났으면 `-f dry_run=true`로 텔레그램 없이 페이지만 만든다.
- 기존 게이트(익명 주어·실측 반대·실적 예고·기사 밖 주장 등)는 하나도 완화하지 않았다.
- 테스트는 `scripts/test_us_news_rss.py`(15)다.

- **방지 룰(검증으로 빠질 것을 고른 뒤에 검증하지 않는다)**: 선별에 상한을 두는 파이프라인에서 검증을 선별 뒤에 하면, 검증에 실패한 자리를 채울 방법이 없다. 버려질 수 있는 것은 고르기 전에 걸러야 한다.
- **방지 룰(결제·권한 오류는 일시적 오류가 아니다)**: 429·500은 기다리면 풀리지만 403·결제 오류는 사람이 손대야 풀린다. 둘을 같은 재시도 경로에 두면 무음 실패가 된다. 외부 API 오류는 "기다리면 풀리는가"로 나누고, 안 풀리는 쪽에는 알림을 붙인다(§40).
- **재발 시 진단 순서**:
  1. us 잡 로그에서 `발행일 확인 — 모은 기사 N건 중 M건 통과`를 본다. M이 작으면 어느 매체가 막혔는지 확인한다.
  2. 그다음 선별 결과 개수와 게이트별 제외 로그를 차례로 본다.
  3. 뉴스가 0건이면 Gemini 오류부터 확인한다(`403`·`outstanding balance`).


### 84. 전체 데이터 점검 — 오류 5건 교정 (2026-11-10)

11/10 발행된 브리핑 세 편(코스피 아침·마감·미국)과 홈·장기 지표·채점 기록을 실측(야후·네이버·경제 캘린더)과 대조했다.

**맞았던 것**: 미국 지수·VIX·환율·DRAM·EWY 등락, CPI 시각(22:30)과 예상치, 이슈 채점 티커 등락, 코스피·코스닥 종가, 주도주 공식 종가, 시장 폭, 15:40 확정 수급, 시초가 채점(11/3~11/9), 미국 지수 200일선 위치, S&P 200일선 위 비율, 나스닥·코스피 체크, 사이트맵 241개 주소(전부 200), 데이터 파일 신선도.

**틀렸던 것과 수정**:

1. **코스피 아침 수급 단위** — "외국인 6,895**백만원** 순매도"(실제 6,895억원, 100배 작음). 10/26에도 같았다(−9,934백만원 → −9,934억원).
   - 원인: 아침 프롬프트가 `investor_trading`을 백만원 그대로 줬고 모델이 100으로 나눈 숫자에 '백만원'을 붙였다. 마감 브리핑은 억원으로 바꿔 주고 교정 게이트(§74)도 있었지만 아침엔 둘 다 없었다.
   - 수정: `call_claude._investor_to_eok()`를 두 브리핑이 같이 쓴다. `fix_supply_amounts`가 '백만원'을 금액으로 읽고, 값이 맞아도 억원으로 바꿔 쓴다. 코스피 아침에도 적용한다 — 아침은 실측 자체가 전 거래일이라 '전일·어제'는 건너뛰지 않고, 요일·지난주·날짜(`_SUPPLY_SKIP_MORNING`)가 끼면 건드리지 않는다.
2. **지수 종가가 15:30 봉이 아니었다** — 11/9 코스피 15:30 봉 5,019.78, 공식 종가는 15:32 봉 5,018.85. '어제와 비교' 마감 카드(`api/_vs-close.mjs`)가 15:30 봉을 써서 −0.81% 대신 −0.79%가 나갔고, 11/10 마감 타이틀("어제 −0.79%는 잊어라")까지 번졌다.
   - 수정: 지수는 15:35까지 받아 마지막 봉 값을 15:30 봉에 얹는다(`indexFinal`). 지수엔 애프터장이 없어서 가능하다. 종목은 그대로 15:30 봉이다(§48).
3. **6일 전 실적이 미국 이슈로** — "맥도날드 실적 호조로 소비재 안도감 확산"(실적 11/4).
   - 원인: 수집 단계 실적 게이트는 회사 이름을 티커로 바꾸는 이름표(`_NAME_TO_TICKER`)에 기대는데 맥도날드가 없었다(fail-open).
   - 수정: `validate_analysis.drop_stale_earnings_issues()` — 실적·어닝·가이던스를 말하는 이슈 카드의 ▲▼ 티커로 최근 발표일을 다시 보고, 전부 4일보다 오래됐으면 뺀다. 발표 전 예고(앞두고·예정)는 두고, 발표일을 못 읽으면 판단하지 않는다.
4. **'전종목·전 섹터'** — 11/10 마감 타이틀 "코스피 전종목이 들고 일어나", dek "전 섹터가 동시에 뛰며". 실제로는 하락 175종목, 바이오 −1.69%였다.
   - 수정: `fix_all_claims()` — 시장 폭에 하락 종목이 있으면 '전종목·모든 종목' → '대부분 종목', 섹터에 내린 곳이 있으면 '전 섹터·전 업종' → '대부분 섹터'. 문장은 다시 쓰지 않는다.
5. **마감 브리핑에 아침 리포트** — +4.39% 오른 날 "Eugene Daily Snapshot - 코스피 5천 가까스로 사수 … 하락하며"가 '오늘 증권가 시황'에 실렸다. 아침 리포트는 그날 날짜를 달고 전 거래일 장을 정리한다.
   - 수정: `fetch_research_reports._MORNING` — 제목에 daily·morning·snapshot·모닝·데일리·아침·장전·개장 전이 있으면 뺀다(원천에 발행 시각이 없어 제목으로 거른다).

**발행본 정정**(§23 방식 — 틀린 문구·숫자만): 11/10 마감(타이틀·dek·비교 카드·유진 리포트·공유 카드), 11/9 마감(비교 카드 −0.81%), 11/10 미국(맥도날드 카드), 10/26 코스피(수급 단위), 11/10 코스피 스냅샷(화면엔 안 나오는 복기 문장). 목록·아카이브·RSS·홈 최근 브리핑은 `--write-list-only`로 다시 만들었다. 이미 나간 텔레그램은 두었다(§16).

**고치지 않은 것(작아서 기록만)**:
- 코스피 아침 "DRAM ETF +6.82%"는 07:25 시간외 가격이라 정규장 종가 등락(+6.34%)과 다르다.
- 브리핑 목록(`briefings-list.json`)의 코스피 헤드라인은 `reason_title`이고 페이지·아카이브는 `view_title`이라 서로 다르다.
- 사이드바 '예측 정확도란?' 설명(`acc-modal`)이 "실제 종가와 비교"라고 적혀 있다 — 지금은 성적표 카드가 대신해서 쓰이지 않는다.

테스트 `scripts/test_data_audit_20261110.py`(8), `scripts/test_research_reports_filter.py`(1), `api/_vs-close.test.mjs`(indexFinal).

- **실적 게이트는 주어로 판정한다(2026-11-18 실사고).** `drop_stale_earnings_issues`가 카드의 ▲▼ 칩(영향 종목)만 봐서 "엔비디아 매출 전망 상향에 월가 안도"를 칩 MU·KLAC·LRCX·AMAT의 6일 전 실적으로 지웠다(엔비디아 실적은 그날 06:20 KST). 이제 제목에 회사 이름·괄호 티커가 있으면 그 회사로만 판정하고, 없을 때만 칩을 본다(§31 방관자 티커와 같은 계열). 11/18 미국 브리핑은 남은 카드가 이사회·VIX 둘뿐이라 제목이 이사회 이야기로 쏠렸다 — 제목만 '이사회가 문 걸어 잠그자 엔비디아가 다시 웃었다' → 'CEO는 못 돌아와도 실적은 돌아왔다'로 바꿨다(§23 방식, 카드는 되살리지 않았다 — 원문이 남지 않았다). 텔레그램은 그대로 뒀다(§16).


### 85. 야후가 나스닥 종목 프리마켓 봉을 비워 줘 엔비디아가 어제 등락(−5.47%)으로 보였다 (2026-11-11 실사고, 수정 완료)

**증상**: 19:10 KST(뉴욕 05:10 프리마켓) 종목 홈 '밤사이 미국'에서 엔비디아가 −5.47%였다. 실제로는 프리마켓 +4.36%(176.25달러)였다(사용자 발견). 같은 화면 12칸 중 9칸(SOXX·SKHY·MU·SNDK·NVDA·AMD·AVGO·ASML·QQQ)이 같은 상태였고, EWY·DRAM·TSM만 프리마켓 값이었다.

**원인**: 그날 야후는 **나스닥 상장 종목 전부**의 1분·2분·5분봉을 비워 줬다(meta는 정상, 봉 0개). NYSE·Arca 종목은 정상이었다.
- 홈 API(`api/stocks-live.mjs`)는 프리장인데 체결이 없으면 null을 돌려주고 네이버로 넘어갔다. 그런데 네이버 폴백이 `closePrice`·`fluctuationsRatio`, 곧 **어제 정규장 종가 등락**을 썼다. 같은 응답의 `overMarketPriceInfo`(프리·애프터장 체결가)는 보지 않았다.
- 미국 브리핑 수집(`fetch_data._get_realtime_price`)은 더 위험했다. 5분봉 이틀치의 '마지막 봉'이 **어제 애프터장 체결**이었고, 12시간 신선도 검사를 통과해 그 값이 '지금 프리마켓'으로 쓰일 상황이었다. 21:15 브리핑의 프리마켓 띠(NVDA·AAPL·MSFT·AMZN·META·GOOGL)와 이슈 실측 검증이 모두 영향을 받는다.

**수정 — 두 경로에 같은 규칙**(§30):
- **야후에 오늘(뉴욕 날짜) 연장시간대 체결이 3시간 안에 없으면 네이버 프리·애프터장 체결가를 쓴다.** 네이버 값은 `tradingSessionType`이 PRE_MARKET·AFTER_MARKET이고 `overMarketStatus`가 OPEN이며 3시간 안에 체결된 것만 쓴다.
  - 기준가는 `closePrice`다. 프리장엔 직전 정규장 종가, 애프터장엔 그날 정규장 종가다.
  - ±25% 가드(§79)는 그대로 적용한다.
- 홈 API: `naverExtendedQuote()`. 야후가 연장시간대라고 판정했는데 네이버에도 체결이 없으면 **그 종목을 뺀다** — 어제 종가 등락을 '지금'으로 보이지 않는다(§0).
- 미국 브리핑 수집: `naver_extended_quote()`·`_yahoo_extended_fresh()`. 미국 개별주·ETF만 해당하고 선물·지수(`=`·`^`)는 그대로다. 네이버 거래소 접미사(.O·없음·.N·.K)는 차례로 시도해 기억한다.
- 실측 확인(19:30 KST) — 홈 12칸 모두 프리마켓 값(엔비디아 +4.64%). 브리핑 수집은 나스닥 6종을 네이버로, NYSE 3종(TSM·JPM·XOM)은 야후로 계산했다.
- **관리자 알림**(2026-11-11 사용자 요청) — 브리핑 수집(`fetch_data.py --type kospi|us`)이 끝날 때, 야후가 연장시간대 체결을 못 줘 네이버로 대신한 종목과 네이버에도 없어 어제 종가로 남은 종목을 모아 관리자 텔레그램으로 **한 번** 알린다(`FEED_ISSUES`·`alert_feed_issues`, 평문 §37). 문제가 없으면 보내지 않는다. 홈 API(`/api/stocks-live`)는 요청마다 돌아 알림을 보내지 않는다 — 같은 원천이라 브리핑 수집(07:25·21:15) 알림이 홈 상태도 함께 알려 준다.
- **'3시간 안'이 아니라 '오늘(뉴욕 날짜)' 체결로 판정한다**(2026-11-16 잘못 울린 알림). NYSE 은행주는 이른 프리마켓에 체결이 드물다 — MS는 04:00 ET 189.50 뒤 07:05까지 체결이 없어, 07:16 수집에서 야후·네이버 모두 '3시간 넘은 체결'로 버려졌다. 실제로 쓴 값은 오늘 04:00 체결가라 맞았는데 알림은 "어제 종가 기준"이라고 했다. 11/11 사고는 *어제* 애프터장 봉을 오늘로 쓴 것이라 날짜만 보면 막힌다. 파이썬(`_yahoo_extended_fresh`·`naver_extended_quote`)과 홈 API(`naverExtendedQuote`)가 같은 규칙이다(§30).
  · 야후·네이버 모두 오늘 체결이 없으면 야후 시계열의 마지막 봉(어제 애프터장)을 쓰지 않고 직전 정규장 종가로 남긴다 — 그때만 알림 문구가 "직전 정규장 종가로 남은"이라고 쓴다.
  · 알림은 그런 종목이 있거나 네이버로 대신한 종목이 3개 이상일 때만(`FEED_ALERT_MIN_SUB`) 보낸다. 한두 종목 대신은 체결이 드물거나 야후 봉이 늦게 올라온 것이라 로그에만 남긴다(11/16 GS — 네이버 907.00이 야후 07:10 봉과 같았다).
- 테스트: `scripts/test_us_extended_fallback.py`(6), `api/_stocks-live.test.mjs`(naverExtendedQuote).

- **방지 룰(폴백은 같은 세션의 값이어야 한다)**: 1순위가 '지금 값'을 못 줄 때 2순위가 **다른 세션의 값**(어제 종가 등락)을 주면 폴백이 아니라 오류다. 폴백 원천에서도 같은 세션의 필드를 찾고, 없으면 비운다.
- **방지 룰(신선도는 나이만이 아니라 날짜로도 본다)**: '12시간 안 체결'은 어제 애프터장 봉도 통과시킨다. 연장시간대 값은 **그 세션의 날짜**인지까지 확인한다.
- **재발 시 진단 순서**: ① `/api/stocks-live?us=NVDA.O`의 `source`·`state`를 본다. naver·closed인데 프리장 시간이면 이 사고다. ② 야후 `chart/NVDA?range=1d&interval=1m&includePrePost=true`의 `timestamp` 개수를 본다. ③ 네이버 `api.stock.naver.com/stock/NVDA.O/basic`의 `overMarketPriceInfo`를 본다.


### 86. 중간선거 해 비교 — 2018 vs 2026 (2026-11-15 결정)

'트럼프 1기 중간선거 뒤와 닮았을까?' — 2026년 S&P 500을 같은 대통령의 첫 중간선거 해였던 2018년과 겹쳐 보고, 2018년 선은 2019년 말까지 이어 그린다(그때 실제로 일어난 일 — 2027년 예측선이 아니다). 시안 `docs/prototypes/2026-11-15-midterm-2018.html`, 검토·결정 `docs/plans/2026-11-15-midterm-2018/`. 숫자·문장은 전부 결정론이다(LLM 없음, §0).

- **수집** `scripts/midterm_compare.py --date {KST}` → `data/midterm_2018.json`(gitignore). 기준은 직전 미국장 종가(`prev_us_session`)이고 그 날짜 S&P 500 봉이 없으면 쓰지 않는다(§45).
  · S&P 500은 1950년부터 받는다(이 스크립트의 `fetch_daily`) — `nasdaq_overheat.fetch_daily`는 `period1=0`(1970년)부터라 1950~1966년 중간선거 5번이 빠졌다(처음 구현 때 14번으로 잡혔다).
  · 기준금리는 FRED 연준 목표 범위 상단(DFEDTARU). **FRED는 결정 다음 날 값이 바뀌어 하루 빼서 결정일로 쓴다**(2019-08-01 → 7/31 인하, 2026-09-17 → 9/16 인상). 파이썬 urllib이 FRED에 붙지 못하는 경로가 있어(로컬 실측: curl 0.3초, urllib 시간 초과) curl로 한 번 더 받는다. 그래도 실패하면 기준금리 칸만 빠진다.
  · 2027-12-31이 지나면 쓰지 않는다 — 비교할 2019년이 끝난다. 그 뒤 홈 줄은 10일 신선도 가드로 빠진다. 페이지·줄을 내릴 때 이 섹션을 함께 고친다.
- **상세 페이지** `/stocks/midterm-2018/` — `generate_html.py --midterm-page --date {KST}`(`write_midterm_page`, 기준일이 직전 미국장이 아니면 쓰지 않는다), 템플릿 `pages/midterm_2018.html`, 화면 계산 `longterm_pages.midterm_context`.
  · 그래프 기간 버튼(나스닥 체크와 같은 모양): 2년(1월~이듬해 12월) · 선거 해(1~12월) · 선거 전후(10월~이듬해 6월, 2026-12-13 사용자 요청 — 예전 9~3월). 기간마다 세로 눈금·사건 번호·월 이름을 다시 잡는다.
  · **나스닥 100 카드(2026-12-13 사용자 요청)** — S&P 500 '연초 대비 흐름' 바로 아래에 같은 그래프 하나 더(`midterm_compare.flow` → `data.ndx`, 화면은 `mt.flows`). 기준일 종가가 없거나 못 받으면 그 카드만 빠진다. 사건 목록은 같이 쓰되 등락률처럼 지수마다 다른 이름은 `midterm_events.json`의 `ndx`에 따로 적는다(null이면 뺀다, `only: ndx`는 나스닥 100에만). 맨 위 숫자·같은 날 표·12개월 막대·홈 줄은 S&P 500 그대로다.
  · 2026-12-13 검증 — S&P 500 741거래일·나스닥 100 743거래일을 야후와 FRED(SP500·NASDAQ100)로 맞대 봤다. 다른 날은 S&P 2019-08-12 하루(0.04%p)뿐이었다. 12/9 FOMC는 인상(4.00 → 4.25%)이라 이름을 고쳤다.
  · 사건 목록은 `scripts/config/midterm_events.json` — 날짜와 짧은 이름만. **2026년 사건은 확인된 것만** 넣는다(선거 결과·발언 인용은 원문 확인 뒤). 아직 오지 않은 날짜는 '(예정)'·'아직'으로 나온다. 2026년 연중 고점은 파일에 박지 않고 데이터에서 매일 계산한다.
  · **탭마다 사건이 다르다**(2026-11-20 사용자 요청) — 2년 탭은 `tabs` 없는 기본 사건만(예전 목록 그대로), 선거 해·선거 전후 탭은 `midterm_events.json`의 `tabs`로 지정한 사건과 2026년 연중 저점(데이터에서 계산)을 더해 **그 창 안의 사건만** 보이고 번호도 탭마다 새로 매긴다. 사건 목록도 탭마다 따로 그려지고, 그래프 강조는 보이는 탭의 목록에서만 찾는다. 2018년 사건 날짜·하루 등락은 S&P 500 일봉으로 확인했다. 지금 점이 그래프 오른쪽 72%를 넘으면 '지금' 글자를 점 왼쪽에 놓는다(휴대폰에서 카드 밖으로 넘쳤다).
  · '같은 날 나란히' 표(연초 대비·그해 고점에서·10년물·기준금리)와 그 아래 문장은 숫자에서 정해진 틀로 만든다. 중간선거 19번(1950~2022) 선거일 뒤 12개월 막대와 아무 날 12개월 기준선(오른 비율·평균)을 함께 보인다. 그 끝에 **2026 칸을 '진행 중'으로** 둔다(2026-11-15 사용자 요청) — 선거일(11/3) 종가 → 지금 등락(`midterm_live`)을 검은 작은 막대로, 칸 전체는 옅은 빗금으로 그린다. 진행 중이라 평균·'19번 모두 올랐어요'에는 넣지 않는다. 막대 그래프 아래 칸(음수)은 2% 넘게 빠졌을 때만 늘린다.
- **홈 줄** — `home-hero.js midtermRow`, 원천 `web/data/midterm-home.json`(페이지를 쓸 때 함께 씀, 2년 곡선은 사흘마다 한 점). 큰 숫자 = 2026 연초 대비, 옆에 2018년 같은 날. 줄 이름은 상세 페이지 타이틀과 같은 '트럼프 1기 중간선거 뒤와 닮았을까?'(2026-11-15 사용자 요청).
- **갱신** — 평일 07:25 `us-longterm-morning` 잡(나스닥 체크·S&P 200일선과 같은 스텝, 하나가 실패해도 다른 것은 커밋), 토요일 주간 리포트의 `refresh_live_pages`(금요일 종가). sitemap·발행 게이트(`expected_pages`) 대상이다.
- 2018년 이미지(유튜브 캡처)의 "2018년 10월 10년 금리 첫 3% 돌파"는 틀렸다(첫 3% 종가 4/25) — 화면에 쓰지 않는다.
- **트럼프 1기 vs 2기 그래프**(2026-11-19 사용자 요청) — **2026-11-21에 새 페이지 `/stocks/trump-terms/`로 옮겼다(§92). 중간선거 페이지엔 그 페이지로 가는 링크만 남는다.** 아래는 옮기기 전 기록이다. '연초 대비 흐름' 카드 바로 아래. S&P 500을 **취임 직전 거래일 종가**(1기 2017-01-19, 2기 2025-01-17 — 1/20은 휴장)를 0%로 두고 **취임 뒤 날수**를 맞춰 겹친다. 1기 선은 4년 끝(2021-01-19)까지 실제 기록이다.
  · 수집은 같은 스크립트(`midterm_compare.build_terms` → `data/midterm_2018.json`의 `terms`), 화면은 `longterm_pages.terms_context`(기간 버튼 '같은 기간'=2기 지금+60일 · '1년차'·'2년차'(확대, 눈금 2개월 간격) · '4년 전체'). 문장은 정해진 틀이다 — 지금 값, 1기 같은 날 값, 두 곡선 상관, 1기 4년 끝 값.
  · 사건은 `scripts/config/trump_terms_events.json` + 2기 저점·고점(데이터에서 계산). 저점·고점은 S&P 500 일봉, 기준금리 날짜는 FRED로 확인했다. 2026년 사건은 `midterm_events.json`과 같은 확인된 것만.
  · 그래프를 지나가다 사건 번호 14px 안에 들어오면 그 번호(커지고 테두리)·세로선과 아래 목록 줄이 함께 강조된다(2026-11-19 사용자 요청). 위 '연초 대비 흐름' 그래프도 같다. 목록 줄은 `data-n`(번호)으로 짝짓는다 — 두 그래프 모두 번호가 겹치지 않게 매긴다.
  · 2026-11-18 기준: 취임 뒤 667일 2기 +22.1%, 1기 같은 날(18/11/16) +20.9%, 상관 0.91, 1기 4년 끝 +67.8%.
  · 테스트 `scripts/test_midterm_compare.py`(취임 기준가·같은 날·번호).
- 테스트 `scripts/test_midterm_compare.py`, `web/assets/home-hero.test.mjs`(midtermRow).



### 87. 해설 글 `/guides/` (2026-11-16 신설)

애드센스 재신청 준비(§80·§33). 매일 같은 틀의 자동 브리핑 말고, 이 사이트의 기록·백테스트로 쓴 오래 남는 글을 쌓는다. 주제 목록은 `docs/plans/2026-11-13-adsense-articles/topics.md`.

- **손으로 쓴 정적 페이지다** — 생성기가 다시 쓰지 않는다. 숫자는 글을 쓴 날 저장소 파일에서 뽑고 본문 머리에 기준일을 적는다(첫 글은 11/13 채점분). 숫자가 바뀌어도 고쳐 쓰지 않고 성적표·장기 지표 페이지로 보낸다.
- 모양은 `/about/`(`.legal-*`)을 따른다. `<head>`에 애드센스 로더(§70)·네이버 인증·canonical·og·Article/BreadcrumbList JSON-LD, 제목 끝 `| 더블샷(Double-Shot)`.
- 새 글을 올리면 `write_sitemap_xml()` 고정 목록에 주소를 넣고, 관련 페이지에서 링크한다.
- 첫 글 `/guides/accuracy-baseline/` — 적중률을 기준선과 나란히 읽는 법. 예측 성적표 상단 안내문에서 링크한다. 초안은 `draft-01-accuracy.md`, "운영자 한마디" 칸은 운영자가 쓰면 넣는다.
- 2·3번 글부터는 `scripts/build_guides.py`가 초안 md(`docs/plans/2026-11-13-adsense-articles/draft-*.md`)를 페이지로 바꾼다. 머리·스타일·메뉴·푸터는 1번 글 HTML에서 가져오고, 그래프는 SVG로 그려 넣는다(2번은 같은 폴더 `data/`의 11/13 삼성전자 1분봉, 3번은 `scripts/fixtures/nasdaq_monthly_20261023.json`). 초안의 "운영자 한마디" 인용(`> `)은 싣지 않는다. 새 글은 스크립트의 `GUIDES`에 한 줄 추가한다.
  · 글 목록: `/guides/`(같은 스크립트가 쓴다). 2번 `/guides/aftermarket-close/`(애프터마켓 이후 종가의 뜻), 3번 `/guides/nasdaq-5y-average/`(나스닥 5년 평균 대비 거리 — 나스닥 체크 페이지 '어떻게 계산하나요'에서 링크), 4번 `/guides/kospi-open-us-signals/`(코스피 시초가와 밤사이 미국 신호 — 2026-11-17 `fit_open_gap_prior.py`로 다시 잰 727거래일, 그래프 원천 `data/kospi_open_gap_20261117.json`, 방법론 페이지 원/달러 문단에서 링크). 글마다 발행일은 `GUIDES`의 `date`(없으면 11/16). 2026-11-26에 5~7번을 더했다 — `/guides/monthly-ma5-test/`(월봉 5개월선 속설 15년 검증), `/guides/sp-futures-close/`(밤 9시 S&P 선물과 그날 종가), `/guides/income-etf-yield/`(월배당 분배율과 1년 가격 변화). 그래프 원천은 같은 폴더 `data/*_20261126.json` 사본이다(원본 설정 파일이 바뀌어도 글은 그대로다). 같은 날 8~11번도 더했다 — `/guides/open-vs-close/`(시초가 갭과 장중 분해), `/guides/sp500-breadth/`(200일선 위 종목 비율 읽는 법), `/guides/investor-flow-timing/`(수급 숫자의 시각), `/guides/ewy-double-count/`(EWY 코스피 반영분). 해설 글은 모두 11편이다.
  · 공통 푸터(`base.html`)·종목 홈 푸터에 '해설 글' 링크가 있다.


### 88. 미국 브리핑 '돌파 관찰 목록' (2026-11-16 결정)

쿨라매기 조건(크게 오른 뒤 좁게 쉬는 종목)을 채운 S&P 500 종목이 최근 10일 최고가를 넘는지 지켜보고, 넘은 뒤 터틀 규칙(2N 손절·20일 최저가 청산)으로 어떻게 끝났는지를 보여준다. 숫자·문장은 전부 결정론이다(LLM 없음). 시안 `docs/prototypes/2026-11-16-breakout-watch-clear.html`, 계획·결정 `docs/plans/2026-11-16-breakout-watch/`, 근거 백테스트 `docs/plans/2026-11-15-turtle-review/`.

- **추천 목록이 아니다.** 2016년부터 S&P 500에서 이 규칙은 2025년을 빼면 아무 날에나 산 것과 거의 같았다(+0.22R vs +0.16R, 이긴 비율 31%). 그 문장은 섹션 맨 아래 **근거와 면책 고지**(기본 접힘, 계산 방법과 함께)의 주황 상자에 둔다(2026-11-16 사용자 결정 — 처음엔 늘 펼쳐 보였다). 숫자는 `scripts/config/breakout_watch_backtest.json`에서만 읽고(§20), **그 파일이 없으면 섹션째 뺀다** — 성적 없이 종목만 보이면 '사라'로 읽힌다(§61과 같은 이유). '추천'이라는 말을 쓰지 않는다. **텔레그램에는 넣지 않는다**(종목 이름이 매수 신호로 읽힌다).
- **수집** `scripts/breakout_watch.py` → `data/breakout_watch.json`(gitignore). us-briefing 잡의 S&P 500 200일선 다음 스텝(continue-on-error · timeout 5). 직전 미국 정규장(`prev_us_session`) 봉 기준, 분할·배당 반영 일봉 OHLC 15개월. 구성 종목은 `sp500_ma200.fetch_constituents()`를 쓴다. 그날 봉이 없거나 종목이 450개 밑이면 파일을 쓰지 않는다(§47).
- **정의는 백테스트(`hy_bt.py`·`hy_state.py`)와 같아야 한다** — 바꾸면 위 성적이 이 화면의 근거가 아니게 된다. 조건은 1·3·6달 상승률 중 하나가 상위 2% · 6달 저점에서 +30% · 종가 > 10일선 > 20일선 · 최근 10일 폭 < 앞 20일 폭의 60% · 저점 높아짐 · 10일 최고가에서 8% 안 · 하루 평균 움직임 3%↑. 돌파는 조건일로부터 5거래일 안에 그날 10일 최고가를 처음 넘은 날(같은 종목 10거래일 안 중복 제외), 산 가격 = max(기준선, 시가), 손절 = 산 가격 − 2N(전날 N), 추세 끝 = 20일 최저가 이탈(다음 날부터). **돌파한 날 저가가 손절선 아래면 그날 손절**로 보고 '오늘 돌파'가 아니라 결과 칸에 넣는다(백테스트의 불리한 가정).
  · 2026-11-16 재현 확인 — 11/5·11/13 결과가 11/15 시안과 숫자까지 같다. 다른 점은 하나, **이미 돌파해 진행 중인 종목은 '기다리는 종목'에서 뺐다**(11/5 시안에서 에퀴팩스가 두 칸에 함께 나와 헷갈렸다).
- **화면** `generate_html.build_breakout_watch()` → `sections/breakout_watch.html`, 위치는 S&P 500 200일선 체크 아래(이슈 아래 묶음). 1 기다리는 종목(6개까지 + 'N종목 더') → 2 오늘 돌파한 종목 → 3 돌파한 뒤 결과(최근 60거래일 돌파 중 진행 중 + 끝난 지 5거래일 안, 10개까지). **세 목록 모두 시가총액 큰 순**(2026-11-16 사용자 결정 — `breakout_watch.order_by_cap`, 야후 `fast_info.marketCap`, 못 읽은 종목은 뒤로)이고, 결과 타일은 진행 중 먼저·끝난 것 뒤로 나눈 뒤 각 묶음 안에서 시가총액 순이다. 기다림·오늘 돌파 카드엔 종목 옆에 '시총 $1,480억'처럼 달러로 적는다. 종목마다 한 문장 설명, 이름표 붙은 가격 선(손절선·지금·넘을 선), '왜 골랐나'(접힘). '오늘 돌파' 종목의 종가가 기준선 아래면(장중에만 넘은 날) '넘었어요' 대신 '장중에 기준선을 넘었다가 그 아래로 끝났어요(기준선보다 N% 아래)'로 쓴다(2026-11-26, `below`). 결과는 R 대신 돌파 가격 대비 %와 이김·짐이고, **2열 타일**(넓은 화면 4열 — 종목마다 이름·큰 %·상태·돌파일, 진행 중 먼저·끝난 것 뒤)로 그린다(2026-11-16 사용자 결정 D안, 시안 `docs/prototypes/2026-11-16-breakout-results-mobile.html` — 이름은 왼쪽 끝, 상태·%는 오른쪽 끝에 있던 한 줄 목록이 모바일에서 읽기 어려웠다). 제목 앞 아이콘은 🔭. 맨 위 단계 요약은 **진행 표시줄**이다 — 동그라미 셋(기다리는 중·오늘 돌파·그 뒤 결과)을 선으로 잇고 종목이 있는 단계만 검은 원, 라벨 앞 작은 번호가 아래 ①②③ 묶음과 같다(2026-11-16 사용자 결정 A안, 시안 `docs/prototypes/2026-11-16-breakout-step-combined.html` — 큰 칸 셋은 0인 날 큰 0 두 개가 아래 '없어요'와 겹쳐 보였다). 아래 묶음 구조는 그대로다. 스냅샷 1순위, 파일은 날짜가 같을 때만(§45). 세 묶음이 모두 비면 섹션을 뺀다. 한글 종목명은 보여줄 종목만 네이버(`fetch_data._naver_us_basic`), 못 읽으면 영문 회사명.
- **화면은 요약 문장 + 표 한 장이다(2026-11-26 사용자 결정 P2 — 같은 날 B8+B6 타일 안을 거쳐 바꿨다).** 맨 위 두 문장 요약(`_bw_summary`, 규칙 문장 — LLM 없음) 아래, 맨 위 '지금 프리마켓' 띠와 같은 흰 테두리 상자에 표 하나. 묶음 줄은 프리마켓 띠 머리처럼 회색 태그(`.ic-tag.fact`) + 회색 설명(`.pm-asof`)이고 묶음 사이는 같은 점선이다. 줄 = 종목(+티커·기준선 위/장중만) · 오늘 등락(결과는 돌파 뒤 %) · 손절선~기준선 막대(`_bw_meter`) · 손절까지 %. 장중에만 넘은 종목과 끝난 결과는 흐리게 뒤에 둔다. 예전 진행 표시줄·큰 카드·가격 선·종목별 '왜 골랐나'는 뺐다 — 고르기 조건은 '근거와 면책 고지'에 있다. 예전 CSS(`.bw-step`·`.bw-card`·`.bw-line`)는 이전 발행본이 쓰므로 남긴다(§33).
- **백테스트와 어긋나던 두 곳을 맞췄다(2026-11-26 점검).** ① 같은 종목은 앞 돌파가 끝나기 전엔 새 돌파로 세지 않는다 — 예전엔 '10거래일 안 중복만 빼기'라 11/24 젠 디지털이 '진행 중(10/30 돌파)'과 '오늘 돌파'에 함께 나왔다. 겹침을 가리려고 돌파 후보는 최근 120거래일을 훑고, 결과 칸엔 최근 60거래일 돌파만 싣는다. ② 넘기 전에 종가가 10일선 아래로 내려가면 그 조건은 무효다(백테스트 `hy_bt.py`의 `c[j] < sm[j]`). 11/24 다시 돌리니 오늘 돌파 6 → 4종목(젠 디지털·아이덱스 빠짐, 아이덱스는 '기다리는 중'으로).
- **'장중에만 넘음'은 기준선(넘은 10일 최고가, `pivot`)으로 판정한다** — 시가가 기준선 위에서 열린 날은 산 가격(`entry` = 시가)이 더 높아, 산 가격으로 재면 기준선을 지킨 종목까지 '장중만'이 된다. 수집기가 `pivot`·`open`을 함께 남긴다(예전 스냅샷엔 없어 `entry`로 대신한다).
- 장중에만 넘은 종목은 흐린 줄로, 종가까지 지킨 종목 뒤에 둔다(2026-11-26 사용자 지적 — 노란 칸이 오히려 눈에 먼저 띄었다).
- 페이지 안 다른 섹션과 맞췄다(같은 날 점검) — 묶음 제목은 S&P 200일선·이슈 점검의 열 제목처럼 12.5px·굵게 + 아래 가는 선, 요약 문장 13.5px, '이 목록 읽는 법'은 '근거와 면책 고지'와 같은 회색 접기. **타일 막대는 빨강·파랑을 쓰지 않는다** — 막대는 '기준선 위·아래'인데 같은 칸의 등락 숫자가 빨강·파랑이라 뜻이 겹쳤다(장중만 넘은 종목이 +2.2% 빨강 숫자에 파란 막대). 기준선 위는 초록(`--ok`), 아직 아래는 호박색, 기준선은 진한 점선(같은 날 사용자 지적 — 회색은 너무 죽어 보였다). 줄 간격은 위아래 12px에 가는 선으로 나누고, 종목명 14px·보조 11.5px로 키웠다(가독성).
- **2026-11-28 점검·정리(사용자 요청)** — 11/27 발행본을 다시 계산해 숫자가 그대로 나오고, 백테스트 규칙을 따로 짠 계산과 결과 9건이 날짜·상태·%까지 같음을 확인했다. 고친 것 넷이다.
  · **묶음 사이 구분** — 머리 태그를 진한 검정(`--ink` 바탕)으로, 묶음 사이를 점선 대신 2px 실선으로(종목 사이 가는 선과 구분이 안 됐다).
  · **% 기준 하나로** — 오늘 돌파의 %도 그 뒤 결과처럼 돌파한 가격(산 가격) 대비다(`gain`). 예전엔 오늘 돌파만 하루 등락이라 같은 표에서 기준이 갈렸다(11/25 차터 하루 +8.4% vs 돌파 가격 대비 +3.3%).
  · **요약 문장** — 진행 중 결과를 앞 3개만 나열하던 것("5개는 이어지고(+0.1%·+0.8%·+2.3%)")을 평균 하나로 쓴다. 한 개면 '평균'을 붙이지 않는다.
  · **기다리는 중 = 다음 거래일에 돌파로 셀 수 있는 종목 전부**(`breakout_watch.pending`) — 오늘 조건만 보면 조건이 며칠 전에만 맞았던 종목이 전날 목록에 없다가 '오늘 돌파'에 나왔다(지난 200거래일 돌파 후보 326건 중 23건 → 0건). 조건일은 최근 5거래일, 그 뒤 기준선을 넘지 않았고 10일선 아래로 마감하지 않았어야 한다. 조건일이 여럿이면 기준선이 가장 낮은 날을 쓰고 `since`에 그 날짜를 남긴다. 하루 목록은 중앙값 3 → 4종목.
  · 알아둘 점 — 가격은 배당 반영 값이라 배당락 주간엔 표의 고점이 차트 고점보다 배당만큼 낮다(11/25 CDW 0.4%). 백테스트와 같은 기준이라 그대로 둔다.
- **VCP 탭 + 읽는 법 설명 창(2026-11-29 사용자 결정 A안, 시안 `docs/prototypes/2026-11-29-vcp-watch.html`)** — 검토·결과는 `docs/plans/2026-11-29-vcp-watch/context-notes.md`.
  · 한 상자 안에 탭 두 개 — '흔들림 줄어든 종목(VCP)'·'급등 뒤 쉬는 종목(쿨라매기)'. **VCP가 앞 탭이고 처음 열리는 탭이다**(2026-12-02 사용자 결정 — 이긴 비율이 2016~ 36% vs 30%, 2024·2026도 VCP가 높고 쿨라매기는 2025년만 높았다). 2026-12-02 오전 VCP를 한 번 뺐다가 같은 날 되돌렸다. 표·막대·묶음은 같고 규칙만 다르다. 탭 전환은 `main.js`(`[data-bw-tab]`·`[data-bw-pane]`).
  · VCP 규칙은 `scripts/vcp_watch.py`(백테스트 `vcp.py`와 같은 정의 — 바꾸면 성적을 다시 잰다): 200일선 위·상승, 50일선 > 200일선, 52주 고점 25% 안·저점 30% 이상, 3% 지그재그로 잡은 흔들림이 2번 이상 매번 15% 넘게 얕아짐(처음 40%·마지막 10% 이하), 10일 거래량 < 50일 평균. 기준선 = 마지막 흔들림 고점, 손절선 = 마지막 바닥 × 0.995(8%보다 멀면 안 삼 — 그런 종목은 '기다리는 중'에도 두지 않는다), 끝 = 손절·20일 최저가.
  · **미너비니 방식과 맞춰 본 결과(2026-12-04, `docs/plans/2026-12-04-vcp-minervini/`)** — 흔들림·마른 거래량·기준선·손절 위치는 원칙대로다. 손절 상한만 10% → 8%로 줄였다(성적 거의 같음, 1,209 → 1,190건). 돌파한 날 거래량은 오늘 돌파 줄에 '거래량 평소의 N배'로 보여주기만 하고 거르지 않는다. 150일선 정렬·상대강도 70 이상·돌파량 1.4배 거르기는 시험에서 모두 성적을 깎아(RS 70 넣으면 2021~ −0.18R) 넣지 않았다. **이 셋을 다시 넣으려면 같은 시험을 먼저 돌린다.**
  · **'지금 시장' 한 줄(2026-12-04 사용자 결정 가안 — 거르지 않고 보여주기만)** — VCP 탭 맨 위에 직전 정규장 SPY가 상승 국면(종가 > 200일선 · 50일선 > 200일선)인지 굵은 제목 한 줄만 적는다('지금 시장 · 상승 국면' / '… 상승 국면 아님', 같은 날 사용자 결정 — 성적 문장은 뺐다. 뜻은 ? 설명 창에). 판정 `vcp_watch.market_state()`, 수집기가 SPY 15개월 일봉으로 `vcp.market`에 넣는다. 국면이 없으면 줄이 빠진다. 국면별 성적은 `breakout_watch_backtest.json` `vcp.regime`에 기록만 한다. 시험(`regime_bt.py`): 상승 국면 돌파 1,103번 +0.20R, 아닐 때 87번 −0.22R(이긴 비율 30%) — 아무 날 매수도 국면이 아닐 때 약해지지만(+0.10R → +0.04R, 2025 제외) 돌파 쪽 차이(+0.20R → −0.22R)가 훨씬 크다. 쿨라매기 탭은 시험하지 않아 붙이지 않았다.
  · 아무 날 기준선은 시드 30개 평균이다(같은 날 — 5번 평균은 시드에 따라 2021~ 값이 0.0~0.13R로 흔들려, 화면이 '못했어요'(+0.10R)라고 쓰던 비교가 실제로는 '거의 같았어요'(+0.07R)였다).
  · 돌파한 날 거래량(50일 평균 대비)은 VCP 오늘 돌파 줄의 흔들림 줄 끝에 적는다.
  · 표 아래 막대·숫자 설명은 '막대·숫자 읽는 법' 접기로(기본 접힘, '근거와 면책 고지' 위), '그 뒤 결과' 줄의 'N거래일째 진행'은 오른쪽 정렬(같은 날 사용자 요청).
  · `breakout_watch.py`가 같은 일봉(이제 거래량 포함)으로 부르고 결과 파일의 `vcp`에 담는다. VCP 계산이 실패하면 그 탭만 빠진다.
  · 과거 성적은 `breakout_watch_backtest.json`의 `vcp`(없으면 탭을 붙이지 않는다). **2021년 이후 +0.09R로 아무 날(+0.21R)보다 못했다** — 이 문장을 '근거와 면책 고지'에 늘 싣는다. 두 규칙이 고르는 종목은 거의 겹치지 않는다(1,427건 중 8건).
  · VCP 종목 줄 아래 한 줄에 흔들림 작은 막대(가장 큰 흔들림 14px 기준, 진한 막대가 마지막)와 '흔들림 18 → 8 → 4%'.
  · 제목 옆 '?' → `_modals.html`의 `bw-guide`(막대 색 뜻·세 묶음·규칙). 예전 '이 목록 읽는 법' 접힘은 이 설명 창으로 옮기고 뺐다. 두 규칙이 모두 비면 섹션째 빠지고, 한쪽만 비면 그 탭에 '지금 이 조건에 맞는 종목이 없어요.'
  · 이미 발행된 브리핑은 다시 만들지 않는다(§33) — 새 미국 브리핑부터 적용된다.
- **과거 성적을 '산 날 S&P 500에 있던 종목'으로 다시 쟀다(2026-11-29 사용자 요청)** — 예전 숫자(쿨라매기 928건 +0.22R 등)는 지금 명단으로 과거를 시험해, 크게 오른 뒤 편입된 종목(LITE +973% 2026-03 편입 등)이 섞여 부풀어 있었다. 조건을 채운 날 구성 종목만(위키백과 편입일), 상승률 순위도 그날 종목끼리, 아무 날 기준선도 같은 범위.
  · 2016~ 2025년 제외: 쿨라매기 −0.02R(아무 날 +0.17R보다 못함, 714건·승률 30%), VCP +0.20R(아무 날 +0.09R보다 나음, 1,209건·36%) — 단 VCP도 2021년 이후 +0.04R로 아무 날(+0.10R)보다 못하다. 숫자는 `breakout_watch_backtest.json`, 계산은 `docs/plans/2026-11-29-vcp-watch/bt_pit.py`.
  · 고지의 비교 말('나았어요·거의 같았어요·못했어요')은 템플릿이 숫자로 정한다(±0.05R 안이면 거의 같음). 숫자를 고치면 문장이 따라 바뀐다.
  · 그 사이 지수에서 빠진 종목은 자료에 없어 여전히 실제보다 조금 좋게 나온 쪽이다 — 고지에 그렇게 적는다.
- **끝나는 선까지 남은 거리 + 손절선보다 더 잃은 기록(2026-12-12 사용자 결정)** — 래리 윌리엄스 변동성 돌파 문서로 점검했다(`docs/plans/2026-12-12-williams-check/`).
  · '그 뒤 결과'의 진행 중 종목에 손절선과 20일 최저가 중 **가까운(높은) 쪽**까지 남은 %를 적는다('손절까지 0.7%'·'20일 최저가까지 5.0%'). 많이 오른 종목은 20일 최저가에서 먼저 끝난다. 수집기가 `stop`·`low20`(다음 거래일에 볼 값)·`close`를 남기고, 예전 스냅샷엔 없어 그 줄이 빠진다.
  · '근거와 면책 고지'에 정해 둔 손실보다 크게 잃은 비율·가장 큰 손실·연속 손실을 적는다. 숫자는 `breakout_watch_backtest.json`의 `tail`에서만 읽는다.
  · 막대 색(같은 날 사용자 결정) — 기준선 위는 초록 대신 중립 회색(`.abv`), 막대 아래에 '기준선 위·아래'를 글자로 적는다. 초록이 '오를 종목'으로 읽혔다. 예전 `.over`는 이전 발행본이 쓴다. 막대 위치별 성적(`meter_pos.py`): 많이 찰수록 5거래일 안에 넘는 비율은 높지만(VCP 7% → 83%) 넘은 뒤 이긴 비율은 34~40%로 비슷했다.
  · **화면 A안(같은 날 사용자 결정, 시안 `docs/prototypes/2026-12-12-breakout-watch-ui.html`)** — 표 한 장 대신 세 상자(오늘 돌파·기다리는 중·그 뒤 결과), 종목마다 가로로 긴 막대와 양 끝 가격(`.bw3-*`). 넓은 화면은 이름 | 막대 | 숫자 한 줄이라 종목이 하나여도 오른쪽이 비지 않는다(두 열로 놓지 않는다). 표(`.bw2-tbl`) 스타일은 이전 발행본이 쓰므로 남긴다.
  · **기다리는 중은 막대가 많이 찬 순**(예전 시가총액 순). 6개로 자르는 것도 이 순서다. 종목마다 '과거 5일 안에 넘은 비율'(`near`, 성적 파일)을 적고, 넘은 뒤 성적은 위치에 따라 뚜렷이 다르지 않았다는 안내를 늘 붙인다 — 이 순서는 '더 오를 순서'가 아니다. 오늘 돌파·그 뒤 결과는 시가총액 순 그대로다.
  · **탭을 없애고 VCP(흔들림 줄어든 종목)만 보인다(같은 날 사용자 결정)** — 쿨라매기(급등 뒤 쉬는 종목)는 2025년을 빼면 −0.02R로 아무 날 매수(+0.17R)보다 나빴다. **계산·기록·과거 성적 값도 모두 지웠다** — 위 쿨라매기 관련 설명(고르기 조건·10일 최고가 기준선·2N 손절·`pending`·탭)은 기록이고, 되살리려면 2026-12-12 이전 git 이력에서 꺼낸다. 수집 파일·스냅샷은 `vcp` 하나만 담는다. VCP 계산이 실패하거나 보여줄 종목이 없으면 섹션째 빠진다. `vcp`가 없는 예전 스냅샷(11/29 이전)을 다시 그리면 이 섹션이 빠진다. 최근 120거래일 중 26%는 기다리는 종목·오늘 돌파가 모두 없어 '그 뒤 결과'만 보인다.
  · 문서의 '처음 이익 난 시가에 팔기'·'손절 = 전날 변동폭 절반'·'시가가 기준선 위면 안 사기'는 시험에서 낫지 않아 넣지 않았다. **다시 넣으려면 같은 시험을 먼저 돌린다.**
- 테스트 `scripts/test_breakout_watch.py`(픽스처 `scripts/fixtures/breakout_watch_20261105.json`), `scripts/test_vcp_watch.py`(픽스처 `scripts/fixtures/vcp_watch_20261125.json`).

### 89. 코스피 아침이 06:20 엔비디아 실적을 놓쳤다 — RSS 보강·실적 게이트 보정·시간외 분리 (2026-11-18 실사고, 수정 완료)

**증상**: 엔비디아가 11/17 미국 장 마감 뒤(한국 시간 11/18 06:20쯤) 3분기 실적을 냈다(매출 1,158억 달러, 4분기 가이던스 상회). 07:25 기준 시간외 엔비디아 +3.4%, VRT·DELL +3.8%, MU +2.5%였다. 그런데 07:28 코스피 아침 브리핑은 실적을 한 줄도 다루지 않고 "엔비디아 전 CEO 사임 여진"으로 하락 쪽 이야기만 썼다(사용자 발견).

**원인 세 가지**
1. **코스피 아침만 Gemini 검색이 뉴스를 모았다.** 07:27 검색이 엔비디아 실적 기사를 하나도 못 찾았다. 같은 시각 구글 뉴스 RSS엔 실적 기사가 한국어 55건·영어 65건 있었다(07:18 "엔비디아 매출 103% 증가…시간외 2% 상승" 등). 프롬프트의 '간밤 빅테크 실적은 결과를 최우선으로'(§23) 지시는 검색이 못 찾으면 소용이 없다. 대신 "나스닥 −2.49%"(실제 −0.74%)를 가져와 게이트가 지웠다.
2. **찾았더라도 실적 게이트가 지웠을 것이다.** `_days_since_last_earnings`는 야후 실적 기록으로 '오래된 실적'을 거르는데, 야후는 발표 직후 며칠 동안 이번 발표를 싣지 않는다 — 엔비디아 직전 발표가 8/26(84일 전)로 나왔다. 실제 기사 문장을 넣으니 '84일 전 실적'으로 제거됐다. 같은 함수를 쓰는 발행 직전 게이트(`drop_stale_earnings_issues`)도 같은 날 밤 미국 브리핑의 엔비디아 이슈를 지울 상황이었다.
3. **시간외 움직임이 정규장 등락과 섞였다.** 엔비디아 등락은 '어제 종가 대비 지금 시간외 가격' 한 숫자였다. 정규장 하락과 실적 뒤 시간외 상승이 한 값에 섞여 분석이 실적 반응을 알 수 없었다.

**수정**
- `news_gate_earnings._vendor_lag_age()` — 기록상 직전 발표가 60일 넘게 묵었는데 야후 일정(`calendar['Earnings Date']`)상 발표일이 오늘 기준 −1~+3일이면 방금 발표(0일)로 본다. 41일 지난 마이크론(§31)처럼 다음 발표가 한참 남은 진짜 옛 실적은 그대로 걸러진다. 일정이 아직 멀면(발표 전) 그대로라, 아직 안 나온 실적을 지어낸 기사도 계속 막힌다.
- **코스피 아침 RSS 보강** — `fetch_and_summarize_rss("kospi")`가 직전 코스피 거래일 16:00 KST 뒤(월요일이면 금요일 오후부터) 기사를 '실적·시간외·after hours' 검색어로 모으고, 발행 시각을 확인한 뒤 LLM이 고른다(장 마감 뒤 실적·시간외 반응을 먼저). `fetch_news.merge_rss_catalysts()`가 그 결과를 Gemini 결과 앞에 붙이고, 같은 사건을 다룬 Gemini 항목은 뺀다. Gemini는 국내 트랙·key_indicators를 계속 맡는다. RSS 쪽이 실패해도 브리핑은 Gemini 결과로 계속 간다. `news_sources.fetch_rss(since=)`가 날짜 하나 대신 시작 시각 창을 받는다.
- **시간외 분리** — `price_quotes.get_ticker_full`이 미국 종목의 지금 가격이 직전 정규장 종가와 다르면 `regular_close`·`regular_change_pct`·`since_close_pct`를 함께 낸다. 코스피 아침 데이터에 AI 인프라 `ai_infra`(MU·AVGO·TSM·DELL·VRT)를 더했고, `prompt_directives._after_hours_directive()`가 마감 뒤 1% 넘게 움직인 종목을 "정규장 −0.44% 마감 → 마감 뒤 시간외 +4.09%"처럼 적어 주며, 마감 뒤 원인(실적 등)을 정규장 서사보다 먼저 다루게 한다.
- 실측 확인(11/18 09:50): 코스피 RSS가 엔비디아 실적·시간외 반응 기사 4건을 맨 앞에 골랐다(06:24 뉴스1 등). 테스트 `scripts/test_overnight_catch.py`.

- **예측 점수에도 넣었다(같은 날)** — 문장만 고쳐서는 방향이 안 바뀐다(방향은 계산식이 정하고 AI는 ±10%p만 조정, §57). AI 반도체 시간외 평균을 점수에 더했다 — 근거와 수치는 §57.
- **대상 넓히기(같은 날 사용자 요청 — "엔비디아만이 아니라 빅테크 실적 전반이 삼성전자·SK하이닉스와 연동된다")** — 시간외 표시 대상에 AMD·오라클을 더했다(`market_universe.BIGTECH_TICKERS`·`AI_INFRA_TICKERS`, 바꾸면 `_AFTER_HOURS_NAMES`도 함께). `econ_calendar.fetch_earnings_near()`가 이 13개 회사 중 야후 일정상 직전 미국장~오늘 사이 실적 발표 후보를 `earnings_near`로 넘기고, 지시문이 "결과를 뉴스에서 찾아 HBM·메모리 수요로 이어지는 흐름을 먼저 다루되, 뉴스로 확인되지 않으면 발표됐다고 쓰지 않는다"를 붙인다. 야후 일정은 하루 어긋나기도 해서(엔비디아 11/17 발표를 11/18로 적음) 후보로만 쓴다.

**남은 한계**
- 07:25 이후에 나온 기사·움직임(09시 넘어 VRT·DELL +5.6%)은 발행 시각상 담을 수 없다.
- 실적 '예고' 기사 게이트(`_drop_preview_after_release`)도 같은 야후 기록을 쓰므로 발표 직후엔 예고 기사를 못 거른다. 고르는 단계 프롬프트("결과 기사를 고른다")에 맡긴다.
- 11/18 발행본은 고치지 않았다(§33). 이미 나간 텔레그램도 두었다(§16).


### 90. 코스피 아침이 '지수 혼조' 한 줄로 끝났고 앤트로픽 상장을 놓쳤다 — 간밤 미국장 카드·AI 큰 사건 검색어 (2026-11-19, 수정 완료)

**증상(사용자 지적)**: 11/19 코스피 아침은 미국장을 "S&P500 −0.23%, 나스닥 +0.42%, 혼조 마감"으로만 썼다. 같은 밤 안에서는 엔비디아 −2.89%(실적 뒤 차익실현)·AMD +5.31%·브로드컴 +3.64%, 에너지 −3.27%·헬스케어 −2.20%·보안 +4.72%로 돈이 크게 옮겨갔다. 전날 밤 21:00~23:00에 나온 앤트로픽 상장 기사(공모가 83달러, 역대 최대 IPO) 수십 건도 하나도 담지 못했다.

**원인**: ① 코스피 아침 데이터엔 섹터 ETF 등락이 없었고(미국 브리핑만 `us_sector_session`), 지수 뒤 자금 이동을 짚으라는 지시도 없었다. ② 코스피 아침 RSS 검색어가 '뉴욕증시 마감·실적·시간외'뿐이라 AI 기업 상장·투자 기사가 들어오지 않았다.

**수정**
- **간밤 미국장 카드** `scripts/us_session_map.py` — 직전 미국 정규장(`prev_us_session`) 날짜 봉만으로 지수 4개·AI 칩 6개·빅테크 6개·섹터 ETF 13개(11개 + 보안 BUG·소프트웨어 IGV, 기술은 VGT·부동산은 VNQ — 영역 지도 대표 ETF와 같다, 2026-12-09) 정규장 종가 등락을 모은다(`fetch_data._regular_session_change`, 프리·애프터장 제외). 다른 날 봉은 빼고, 지수가 둘 미만이면 카드를 뺀다.
  · 제목·한 문장은 숫자에서 규칙으로만 만든다(LLM 없음) — "지수는 혼조, 안에서는 크게 갈렸어요 / AI 칩은 엔비디아·마이크론이 내리고 AMD·브로드컴이 올랐어요. 섹터는 보안이 가장 많이 오르고 에너지가 가장 많이 내렸어요." 이름에 붙는 조사는 받침으로 고르고 영문은 L·M·N·R만 받침으로 본다.
  · 화면은 '오늘의 이슈 점검' **기존 카드 형식 그대로**(사용자 결정 2026-11-19), '간밤 미국 · 실측' 묶음 맨 앞. 숫자는 칩 대신 첫 페이지 'AI 인프라 주식'처럼 **열을 맞춘 표**(이름 왼쪽·등락 오른쪽, 같은 날 사용자 요청) — 열 4개(지수 · AI 칩 · 빅테크 · 섹터 = 많이 오른 3 + 많이 내린 3), 휴대폰 2열·넓은 화면(≥720px) 4열(`.ic-cols`). 넓은 화면 열이 약 130px라 마이크로소프트는 'MS'로 쓴다. 스냅샷 1순위, 시장 데이터는 브리핑 날짜와 같을 때만(§14). **텔레그램에는 넣지 않는다**(사용자 결정).
  · 같은 표를 분석 프롬프트에도 준다(`us_session_map.directive`) — 지수 뒤 자금 이동을 key_drivers·복기에서 한 번은 짚되 숫자는 표에 있는 것만.
- **AI 산업 큰 사건 검색어** `news_rss._AI_EVENT_QUERIES`(앤트로픽·오픈AI·AI 상장 공모·AI 데이터센터 투자 계약·Anthropic·OpenAI·AI IPO)를 코스피 아침·미국 브리핑 RSS 양쪽에 붙였다. 기사 고르는 지시에 'AI 산업 큰 사건은 시황 기사보다 먼저'와 '언어가 달라도 같은 회사의 같은 일은 하나만'을 넣었다(시험 수집에서 앤트로픽 기사 세 건을 따로 골랐다). 분석 프롬프트에도 AI 큰 사건을 AI 투자 심리 → AI 인프라·HBM 수요 흐름으로 다루라는 줄을 더했다. 지켜볼 회사가 바뀌면 `_AI_EVENT_QUERIES`만 고친다.
- **수급 금액 깨짐**: 같은 날 복기가 "외국인은 코스피에서 3,338억 4천억원 넘게 순매도"로 나갔다. 모델이 쓴 "1조 4천억원"에서 교정 정규식이 '1조'만 금액으로 읽어 실측으로 바꾸고 '4천억원'을 남겼다. `gate_close._SUPPLY_AMOUNT_RE`가 '4천'·'4천5백' 같은 한글 자릿수를 억 앞 숫자로 함께 읽는다(`_eok_value`).
- 테스트 `scripts/test_us_session_map.py`, `test_overnight_catch.py`(검색어), `test_supply_amounts.py`(한글 자릿수).
- 11/19 발행본은 고치지 않았다(§33). 시안 `docs/prototypes/2026-11-19-us-overnight-map-in-page.html`.


### 91. 수능일 — 장이 1시간 늦게 열고 닫힌 날의 마감 브리핑 (2026-11-19)

수능일(2026-11-19)은 코스피가 10:00에 열려 16:30에 닫혔다. 마감 코드는 '15:30 종가 봉'·'15:31~15:40 수급 행'을 고정으로 찾아서, 그대로 두면 16:25 잡이 **장이 열려 있는 동안** 돌고 15:30 장중 가격을 종가로 집는다. 오늘 1분봉 조회(09:00~15:39)엔 16:30 종가 봉이 아예 없다.

- **장 시간 표 한 곳** `kr_official_closes.SHIFTED_SESSIONS = {"20261119": ("1000", "1630", "1639")}` — `session_hours(날짜)`가 (개장, 마감, 종가 봉 마지막)을 준다. 여기 없는 날은 09:00~15:30이다. 장 시간이 바뀌는 날(다음 수능일 등)은 이 표와 아래 워커 표에 날짜를 더한다.
- 이 표를 따르는 곳: 공식 종가 봉·정규장 거래량(`closing_bar`·`regular_session`·`regular_close`·`last_closed_session`·`official_day_rows`·`official_today`), 마감 수급 창(`investor_flow.regular_window` — 16:31~16:40), 마감 수집(`fetch_closing_kospi` — 목록 가격 정규장 창 마감+30분, 장중 흐름 개장~마감−10분, dpick 1분봉 범위, 같은 날 보존 기준), 무버 수집(`fetch_movers_why`), 마감 페이지 카드의 '10:00 ~ 16:30 정규장' 표기.
- **장중 그래프는 네이버 지수 1분봉**(개장 ~ 마감 10분 전, 5분마다 한 점)이다. 야후 5분봉은 바뀐 장 시간을 따르지 않아 수능일 14:55에서 끊겼다(막판 상승이 빠졌다). 야후는 네이버를 못 받았을 때만 쓴다. 그래프 아래 시각도 그날 장 시간에서 만든다(`sections_close.intraday_axis` — 평일 09:00 · 10:30 · 12:00 · 13:30 · 15:20, 수능일 10:00 · 11:30 · 13:00 · 14:30 · 16:20). 11/19 발행본은 그래프 숫자·눈금만 고쳤다.
- **'어제와 비교' 카드는 그날 뺀다** — 그 값을 만드는 `api/_vs-close.mjs`는 15:30 봉을 종가로 쓴다. 서버 쪽은 고치지 않았다.
- **실행 시각** — Cloudflare 워커(`workers/cron/src/worker.js`)의 `CLOSE_AT` 표에 있는 날은 16:25 대신 그 시각(17:25)에 마감 잡을 부른다. 워커는 `cd workers/cron && npx wrangler deploy`로 따로 배포해야 한다.
- **다음 수능일(장 시간이 바뀌는 날)에 할 일** — ① `kr_official_closes.SHIFTED_SESSIONS`(파이썬) ② `api/_kr-regular-session.mjs SHIFTED_SESSIONS`(JS) ③ 워커 `CLOSE_AT`(마감 실행 시각)에 그 날짜를 넣고 워커를 배포한다. 2026-11-19 항목은 ①②에 남겨 둔다 — 그날 1분봉을 볼 때만 쓰이고 평일엔 아무 일도 하지 않는다. 워커 항목은 지났으니 지웠다(2026-11-20).
- **다음 날 종목 홈이 깨졌다(2026-11-20 사용자 발견)** — JS 쪽은 '종가 봉 = 15:30~15:39'·'09:00 개장'이 고정이었다. ① 장중 대결판·주도주의 '어제 같은 시각'이 09:00~09:59엔 통째로 비었다(어제는 10:00 개장). ② 전일 종가를 11/19 15:30 장중 봉(삼성전자 194,500)으로 잡아 오늘 등락이 틀렸다(실제 종가 196,900 — −3.65% vs −4.82%). ③ 15:30 뒤 마감 세션(주도주·특이 신호·섹터)·마감 대결판도 어제 종가를 15:30 봉으로 볼 상황이었다.
  · `api/_kr-regular-session.mjs`에 같은 표(`SHIFTED_SESSIONS`·`sessionHours`)를 두고 `isCloseWindow(hm, 날짜)`·전일 종가(`_vs-prices.prevClose`)·마감 세션(`regularSessionFromBars`·`fetchLastRegularSession`·`lastClosedSessions`)·마감 대결판(`_vs-close`, 어제 수급 16:31~16:40 행)이 그날 장 시간을 따른다. **날짜를 더할 땐 파이썬 표·이 표·워커를 함께 고친다.**
  · 어제 장 시간이 다르면 대결판은 **어제도 09:00에 시작한 것처럼** 개장 뒤 같은 시각끼리 맞댄다(오늘 09:35 ↔ 어제 10:35 봉, 어제 16:30 종가 ↔ 15:30 자리). 곡선 x도 개장 뒤 분이다. 화면엔 수능일 표시 없이 평소처럼 '어제 09:35'로 보인다(2026-11-20 사용자 결정 — 처음엔 '10:00 개장' 표시를 붙였다가 뺐다).
  · 테스트 `api/_shifted-session.test.mjs`.
- **남은 것**: 그날 당일 종목 홈의 장중·마감 판정(`api/_market-calendar.mjs krMarketOpen`)은 09:00~15:30 고정이라 그날 15:30~16:30엔 장이 닫힌 것처럼 보인다. 아침 브리핑(07:25)은 영향이 없다.
- 테스트 `scripts/test_shifted_session.py`.


### 92. 트럼프 1기 vs 2기 S&P500 비교 — 새 페이지와 장기 신호 넷째 줄 (2026-11-21 결정)

> **2026-12-10 사용자 결정으로 페이지·홈 줄·수집을 모두 뺐다.** `/stocks/trump-terms/`는 `vercel.json`에서 `/stocks/`로 301, 수집(`trump_terms.py`)·화면 계산(`longterm_pages.trump_context`·`terms_context`)·`midterm_compare.build_terms`·사건 파일·`trump-home.json`·아침 갱신·주간 리포트 스텝·sitemap·발행 게이트에서 지웠다. 중간선거·나스닥 100 베어 마켓 페이지의 링크도 뺐다. 아래는 기록이다 — 되살리려면 이 커밋 이전 git 이력에서 꺼낸다.

중간선거 페이지 안에 있던 '트럼프 1기 vs 2기' 그래프(§86)를 `/stocks/trump-terms/`로 떼어 내고 정보를 더했다. 시안 `docs/prototypes/2026-11-21-trump-terms-page.html`·`-home-row.html`(C3안). 숫자·문장은 전부 결정론이다(LLM 없음, §0).

- **수집** `scripts/trump_terms.py --date {KST}` → `data/trump_terms.json`(gitignore). 기준은 직전 미국장 종가이고 그 날짜 S&P 500 봉이 없으면 쓰지 않는다(§45). 취임 기준·경로 계산은 `midterm_compare`의 `TERMS`·`term_path`·`build_terms`를 그대로 쓴다(§30).
  · 자산 10개(야후 일봉): 미국 증시 표(S&P 500·나스닥·다우·러셀 2000·필라델피아 반도체)와 코스피·달러·금 표(코스피·원/달러·달러 지수·금·WTI). **한 표·한 문장에 미국 증시와 코스피를 섞지 않는다**(사용자 지적 2026-11-21). 마지막 값이 직전 미국장보다 4일 넘게 오래된 자산은 뺀다.
  · **금리는 넣지 않는다**(사용자 결정 2026-11-21 — 기준금리 걸음 칸·10년물 줄을 뺐다).
  · 역대 대통령 임기 19개(1953~): 1월 20일 시작으로 맞추고, 중간에 대통령이 바뀐 임기는 한 칸. 취임 뒤 같은 날수 값과 4년 끝 값.
  · 1기 같은 날 뒤: 3개월 안 최저·6개월·1년·4년 끝(같은 날 종가 기준). 한 번뿐인 사례라는 안내를 늘 붙인다.
- **페이지** `generate_html.py --trump-page --date {KST}`(`standalone_pages.write_trump_page`, 기준일이 직전 미국장이 아니면 쓰지 않는다), 템플릿 `pages/trump_terms.html`, 계산 `longterm_pages.trump_context`. 그래프 스타일은 중간선거 페이지와 같이 쓰는 `pages/_mtp_css.html`.
  · 취임 뒤 흐름 탭: 같은 기간 · 1년차 · 2년차 · 3년차 · 4년차 · 4년 전체. 2기가 아직 오지 않은 해(3·4년차)는 1기 선만 보이고 안내 문장이 붙는다.
  · **사건 목록은 탭마다 그 기간 사건만** 보인다. 번호는 모든 탭에서 같다. 그래프를 짚으면 툴팁(취임 뒤 N일, 1기·2기 그날 날짜·값)이 뜨고, 14px 안 사건 번호와 그 탭 목록 줄이 함께 강조된다. '고점에서 얼마나 빠졌나' 그래프도 같은 툴팁이다.
- **홈 넷째 줄** — `home-hero.js trumpRow`, 원천 `web/data/trump-home.json`(페이지를 쓸 때 함께 씀). 이름 '트럼프 1기 vs 2기 S&P500 비교', 큰 숫자 2기 지금, 옆에 1기 같은 날. 작은 그래프는 **C3안 막대** — 1·2·3·4년 칸마다 1기 그해 끝 값(분홍)과 2기 그해 끝 값(검정), 진행 중인 해는 2기 지금(빗금). 끝난 해에는 2기 막대도 그린다(사용자 지적 — 처음 시안은 1년 칸에 2기 막대가 없었다). 바로 위 중간선거 줄(선 두 개)과 헷갈리지 않게 막대로 그린다. 막대 클래스는 `p1`·`p2` — `.lt-g .a`는 S&P 줄 면 채우기(투명도 .06)라 겹친다.
- **갱신** — 평일 07:25 `us-longterm-morning` 잡(다른 장기 지표와 같은 스텝, 하나가 실패해도 다른 것은 커밋), 토요일 주간 리포트의 `refresh_live_pages`(금요일 종가). sitemap·발행 게이트(`expected_pages`) 대상이다.
- 테스트 `scripts/test_trump_terms.py`, `scripts/test_midterm_compare.py`(탭·탭별 사건), `web/assets/home-hero.test.mjs`(trumpRow).



### 93. 종목 홈에 남아 있던 KODEX 200 예시 화면 제거 (2026-11-22)

외부 지적으로 `/stocks/` HTML 안에 2026-06에 손으로 박아 둔 **KODEX 200 ETF 상세 화면(`#etf-detail`)**이 남아 있는 걸 확인했다. 진입 링크는 없었지만 `/stocks/#etf-detail`로 열렸고, 크롤러도 그 글을 읽었다.

- 값이 전부 예시였다 — '06-12 종가', 가격 곡선, 총보수 연 0.0099%(운용사 자료는 연 0.150%), 건전성 '원금 잠식이 없어요'(지수형 ETF도 원금 손실이 날 수 있다). §0·§20 위반이다.
- 화면 HTML, 그 화면만 쓰던 `stocks-home.js`의 차트 탭·툴팁(`switchTab`·`CHART_DATA`)과 `stocks-home.css` 규칙(차트 탭·도넛·보유 종목·상품 정보 표)을 함께 지웠다. 그 화면 안의 `go('income')` 링크도 이미 없는 화면을 가리키고 있었다.
- 옛 주소 `/stocks/#etf-detail`는 없는 화면이라 홈으로 열린다(`ds-subnav.test.mjs`가 이 동작을 지킨다).
- **방지 룰**: 시안 단계에서 페이지에 박아 둔 화면은 실데이터로 바꾸지 않을 거면 그날 지운다. 진입 링크가 없어도 주소 해시·크롤러로 열린다(§20·§36과 같은 계열).


### 94. 나스닥 100 베어 마켓 전후 비교 — 장기 신호 첫째 줄 (2026-12-01 결정)

종목 홈 장기 신호의 'S&P 500 · 200일선 위 종목 비율' 줄을 이것으로 바꾸고 맨 위(나스닥 체크 앞)에 뒀다(사용자 결정 — `/stocks/sp500-200/` 페이지와 수집은 그대로다). 블룸버그 'NASDAQ100 베어 마켓 전후 비교' 그림을 본떴다. 시안 `docs/prototypes/2026-12-01-ndx-bear.html`, 결정 노트 `docs/plans/2026-12-01-ndx-bear/`. 숫자·문장은 전부 결정론이다(LLM 없음, §0).

- **수집** `scripts/ndx_bear.py --date {KST}` → `data/ndx_bear.json`(gitignore). 야후 ^NDX 일봉(1985-10~), 기준은 직전 미국장 종가이고 그 봉이 없으면 쓰지 않는다(§45).
  · 하락장 = 그때까지 고점에서 종가가 20% 넘게 빠진 때, 바닥에서 20% 넘게 오르면 끝. 앞 바닥 뒤 252거래일 안에 다시 −20%면 같은 하락장(2000~2002·2008·2022). 끝나지 않은 하락장은 평균에 넣지 않는다.
  · 경기 침체 = NBER 판정(`NBER` 표 — 새 판정이 나오면 더한다). 고점 ~ −20% 날 뒤 252거래일 사이에 겹치면 '경기 침체 때'.
  · 2026-11-30 기준 하락장 9번(침체 4·없음 5). 고점 뒤 250거래일 평균 — 침체 −14%, 없음 +7%. 블룸버그 방식 +200일 — 침체 +16%, 없음 +33%, 전체 +25%(블룸버그 그림과 같다).
- **페이지** `generate_html.py --ndx-page --date {KST}`(`standalone_pages.write_ndx_page`, 기준일이 직전 미국장이 아니면 쓰지 않는다), 템플릿 `pages/ndx_bear.html`, 그래프·문장 `ndx_bear.context`.
  · 맨 위 게이지는 **왼쪽 −25% → 오른쪽 고점 0**(2026-12-02 사용자 결정 — 오른쪽으로 갈수록 회복이 보이게). −20% 아래 빨간 띠는 왼쪽 끝. 좁은 화면(600px 이하)은 '이번 하락 최저' 이름표를 한 줄 위로 올린다(겹침 방지).
  · 게이지 아래 문장의 '베어 마켓 문턱 앞'은 **지금** 고점 대비 −15% 아래일 때만 쓴다(2026-12-21 — 11/20 −19.8%에서 −10.9%로 되돌아온 뒤에도 '지금은 문턱 앞'이라고 썼다). 바닥에서 되돌아왔으면 '−20%를 N%p 앞두고 되돌아섰어요. 지금은 고점에서 X%예요.'
  · 그래프 탭: 최근 60일(기본) · 고점 기준 1년 · −20% 날 기준(블룸버그 방식). 이번이 아직 −20%에 닿지 않았으면 블룸버그 탭엔 이번 선이 없고 그렇다고 적는다. 닿으면 자동으로 그려진다.
  · 툴팁은 세 탭 모두. 고점 기준 그림엔 이번 선 위에 사건 번호를 찍고, 짚으면 아래 '지나온 일' 목록의 같은 줄이 강조된다(중간선거 페이지와 같은 방식).
  · 사건은 `scripts/config/ndx_bear_events.json`(날짜·짧은 이름, 확인된 것만). 고점·이번 가장 낮은 종가는 일봉에서 계산한다. 고점 전 사건은 빠지고, 아직 오지 않은 날은 '예정'·점선 동그라미. **새 고점이 나면 사건 목록은 그 뒤 것만 남으니, 새 하락이 시작되면 파일을 정리한다.**
- **홈 줄** `home-hero.js ndxRow`, 원천 `web/data/ndx-bear-home.json`. 큰 숫자 = 지금 고점 대비, 설명 = 고점 뒤 거래일·이번 하락 최저. 작은 그래프는 고점(위 0선)에서 이번 하락이 내려온 깊이를 면으로 칠하고 −20% 아래를 빨간 띠로 둔다 — 선 두 개를 겹치는 중간선거 줄과 헷갈려(사용자 지적) 과거 평균선은 넣지 않는다. 10일 넘게 멈추면 줄을 뺀다(§20).
- **갱신** 평일 07:25 `us-longterm-morning` 잡(다른 장기 지표와 같은 스텝), 토요일 주간 리포트 `refresh_live_pages`. sitemap·발행 게이트 대상.
- 테스트 `scripts/test_ndx_bear.py`, `web/assets/home-hero.test.mjs`(ndxRow).

### 95. 월봉 5개월선 안착 상세 페이지 `/stocks/monthly-ma5/` (2026-12-01 결정)

종목 홈 장기 신호의 월봉 5개월선 줄(§61·§68 ⑤)을 누르면 들어가는 상세 페이지. 제목은 **"석 달 넘게 5개월 평균 위에서 마감한 종목"**이고, 홈 줄 이름도 같다(사용자 결정). 시안 `docs/prototypes/2026-12-01-ma5-page.html`.

- **원본은 발행된 코스피 아침 브리핑 스냅샷이다**(`standalone_pages.ma5_months`) — 새 수집이 없다. 달마다 그달 처음 실린 종목을 모은다(같은 종목은 한 달에 한 번만, §61).
- 화면: 이번 달 명단(이번 달에 실린 종목이 있을 때만) → 달 탭(최신 달 먼저, 종목마다 브리핑과 같은 12개월 막대·구간·이격·처음 실린 날) → 지난 15년 결과(백테스트 파일, 1년 뒤 오른 비율 vs 아무 달) → 고르는 규칙. 지난 달 그래프·숫자는 그 종목이 처음 실린 날 그대로다.
- **백테스트 파일이 없거나 실린 종목이 하나도 없으면 페이지를 쓰지 않는다**(§61 — 결과 문장 없이 종목만 보이면 '오른다'로 읽힌다).
- **갱신**: 코스피 아침 브리핑 렌더 때 함께 쓴다(`generate_html` kospi 분기, 실패해도 발행 계속). 수동은 `generate_html.py --ma5-page --date {KST}`. sitemap·발행 게이트 대상.
- **홈 다섯째 줄**(2026-12-02 사용자 결정 A안, 시안 `docs/prototypes/2026-12-02-ma5-home-row.html`) — 장기 신호 맨 아래(트럼프 1기 vs 2기 다음)에 **하루 종일** 보인다. 예전엔 그날 코스피 브리핑에 종목이 실린 날만 보여 한 달에 하루쯤만 나왔다.
  · 원천 `web/data/ma5-home.json`(상세 페이지를 쓸 때 함께 씀 — 가장 최근 달 명단·첫 종목 연속 개월·최근 석 달 명단). 10일 넘게 멈추면 줄을 뺀다(§20).
  · 큰 글씨 = 가장 최근 달 첫 종목(+ 외 N종목) · N개월째, 설명 = '12월 1종목 · 11월 3종목 · 10월 2종목', 그래프 = 석 달 칸(칸 하나가 종목 하나, 가장 최근 달 파랑). 이번 달 명단이 아직 없으면 지난달이 '11월 명단'으로 보인다.
  · 줄 이름은 넓은 화면에선 페이지 제목 그대로, 휴대폰(719px 이하)에선 '석 달 넘게 5개월 평균 위'(한 줄에 들어가게).
- 템플릿 `pages/monthly_ma5.html`(그래프는 style.css `.m5a-*` 공용). 탭 데이터 키는 `stocks` — **`items`로 쓰지 말 것**(Jinja가 dict.items를 먼저 잡는다, §4).
- 테스트 `scripts/test_monthly_ma5_page.py`, `web/assets/home-hero.test.mjs`(ma5Row 링크·제목).



### 96. '환율 26개월 최고'로 나간 원화 강세 — 환율 최고·최저 주장 대조 (2026-12-04 실사고, 수정 완료)

**증상**: 12/4 코스피 아침 타이틀이 "수출 1,216억 달러 찍은 날, 환율도 26개월 최고를 찍었다", 보조 문장이 "원/달러 환율이 26개월 만에 최고 수준으로 올랐는데 … 수출기업 달러 매도가 만든 '좋은 강세'"였다. 실제 원/달러는 1,317원으로 2024-10 이후 26개월 만의 **최저**였다 — 최고였던 건 원화 가치다(사용자 발견). 문장 뒷부분(달러 매도 → 원화 강세)과도 방향이 반대였다.

**원인**: 뉴스 요약(Gemini)이 "원화 가치 26개월 만에 최고"를 "원/달러 환율 26개월 만에 최고치, 원화 강세 지속"으로 옮겼고, 분석이 그대로 썼다. 지수 최상급 게이트(§28)는 지수만 보고 환율은 보지 않았다.

**수정**
- `gate_superlative.fix_fx_extreme_claims()` — 같은 문장 안 '환율 … 최고·최저(고점·저점)' 주장을 원/달러 일봉(야후 KRW=X 3년)과 대조한다. 기간은 문장의 'N개월·N년'(없으면 12개월). 지금이 그 기간 고점의 99% 이상이면 최고, 저점의 101% 이하면 최저로 본다.
  · 정반대 끝이면 주어를 '원화 가치'로 바꾼다('환율이' → '원화 가치가', 조사도 맞춘다) — 환율 최저 = 원화 가치 최고라 한 단어로 사실이 된다.
  · 어느 끝도 아니면 리스트 항목은 빼고, 스칼라 산문은 발행을 막는다(§28과 같다).
  · 주장이 없으면 조회하지 않고, 조회에 실패하면 판단하지 않는다.
- 세 브리핑 공통 타이틀 규칙(`HEADLINE_CRAFT`)에 "원화 강세 = 환율 하락, '환율 강세' 대신 '원화 강세'·'환율 하락'"을 넣었다.
- 12/4 발행본은 타이틀·보조 문장·'오늘 볼 것'(환율 강세 → 원화 강세)·공유 카드만 고쳤다(§23). 이미 나간 텔레그램은 두었다(§16).
- 남은 갭: '환율 강세'처럼 방향이 모호한 말은 게이트가 고치지 않는다(프롬프트로만 막는다).
- 테스트 `scripts/test_fx_extreme_claims.py`.
- **같은 날 점검 — '달러 강세·약세' 대조 추가.** 미국 92편·마감 88편엔 환율 최고·최저 주장이 없었지만, 9/9 미국 이슈 제목 "국채금리·달러 강세 속 금값도 뛴다"가 실측(달러 인덱스 직전 정규장 99.16 → 98.84, −0.32%)과 반대였다. 같은 제목이 9/10 코스피 '간밤 미국 · 실측' 카드에도 실렸다. 두 발행본의 제목만 "국채금리 오르는데 금값도 뛴다"로 고쳤다.
  · `gate_superlative.fix_dollar_direction_claims()` — '달러 강세·약세'(원/달러·원달러 제외)를 달러 인덱스(야후 DX-Y.NYB) 마지막 봉의 등락과 대조한다. 07:25엔 직전 미국장, 21:15엔 그날 진행 중인 봉이다. 0.15% 넘게 반대로 움직였으면 리스트 항목은 빼고 스칼라 산문은 발행을 막는다. 바로 뒤에 '진정·꺾·완화·우려·전망'처럼 끝나거나 조건인 말이 붙으면 판단하지 않는다.
  · 발행본 전체(270편)에서 이 표현은 위 두 건뿐이었다. 테스트 `scripts/test_dollar_direction.py`.


### 97. 실적 이벤트 페이지 `/earnings/{id}/` + 홈 '실적 발표' 블록 (2026-12-06 결정)

"브로드컴 실적 발표일"처럼 그 주에 검색이 몰리는 말로 들어오는 사람을 받는다. 1차는 브로드컴(미국 12/9)·오라클(12/14)·마이크론(12/17) 3개, 1~2월 실적 시즌에 넓힌다. 시안 `docs/prototypes/2026-12-06-avgo-earnings-event.html`, 계획·결정 `docs/plans/2026-12-06-earnings-event-page/`.

- **회사 공시·공지 사실은 `scripts/config/earnings_events.json` 한 곳** — 미국 발표일, 일정 문구(`timeline`·`date_note`), 지난 분기(`last_q`, SEC 8-K), 회사 전망(`guide`), 야후가 비워 준 EPS(`eps_override`), 한국 반도체 연결 설명(`why`), 발표 전 타이틀(`title_pre`). 출처를 문구에 적는다.
  · 발표일을 회사 공지 원문으로 확인하지 못했으면 `date_status: "reported"`로 두고 페이지에 "보도 기준"이라고 쓴다(오라클·마이크론 2026-12-06 기준).
  · 야후 `calendar`의 발표일은 한국 날짜로 하루 밀려 있었다(브로드컴 12/10 vs 공지 12/9) — 쓰지 않는다.
- **나머지 숫자는 실측** — `scripts/earnings_pages.py`가 야후(일봉·1시간봉·애널리스트 집계)·네이버(코스피 지수 일봉)로 채워 `web/earnings/{id}/data.json`에 남기고 페이지와 `web/data/earnings-home.json`을 쓴다.
  · **한국이 보는 건 다음 날 정규장이 아니라 시간외다** — 한국 장(09:00)이 미국 정규장(23:30)보다 먼저 열린다. 그래서 '시간외(한국 07시)' 칸을 둔다: 미국 발표일 22:00 UTC(07:00 KST)에 끝나는 1시간봉 종가 ÷ 그날 정규장 종가. 야후 1시간봉이 2년치라 그 앞은 비운다.
  · 한국 반응일 = 미국 발표일 다음 한국 거래일. SK하이닉스·삼성전자는 야후 `.KS` 종가(공식 종가와 같다, §48), 코스피 시초가는 네이버 지수 일봉 시가 ÷ 전일 종가(§57).
  · 모든 칸은 그 날짜의 값만 쓰고, 없으면 비운다(§45 날짜 고정).
  · 반응일 15:40 전엔 SK하이닉스·삼성전자를 비운다(`kr_closed`) — 야후 오늘 봉이 장중 값이라 종가로 쓰면 안 된다. 16:25 마감 잡이 채운다. 발표 뒤 홈 줄 작은 글씨엔 실제 EPS와 예상을 함께 적는다(2026-12-10).
  · 시장 예상(야후 집계)은 발표 전까지 매일 갱신하고, 발표 뒤엔 직전 파일 값을 그대로 둔다(그때 야후는 다음 분기 예상을 준다).
- **타이틀이 메시지의 중심이다** — 발표 전엔 `title_pre`(지난 반응 실측에서 뽑은 사실로 손으로 쓴다 — 예 "EPS는 12전 12승, 주가는 6승 6패"). `test_earnings_pages.py`가 타이틀 속 숫자와 저장된 실측 요약이 같은지 지킨다 — 분기를 바꿔 타이틀을 고치면 테스트도 고친다. 발표 뒤엔 `post_title()`이 시간외 반응(±3% 기준 웃었다·미끄러졌다·덤덤했다)과 그날 SK하이닉스(나란히·거꾸로)로만 쓴다. LLM은 쓰지 않는다.
- **홈 블록은 2026-12-21에 뺐다**(사용자 결정 — 그 자리에 '거장들의 시장 전망'이 들어갔다, §101). 페이지·수집·`earnings-home.json`은 그대로 돈다. 아래는 기록이다.
- **홈 블록** — `#earn-sig`, 맨 아래 최근 브리핑 바로 위(모든 시간대 `order:98`, 2026-12-06 사용자 결정 — 검색 유입 시험용이라 위쪽에 두지 않는다), 줄 형식도 장기 신호와 같다(`ltRow`). 큰 글씨 자리에 타이틀, 작은 글씨는 EPS 예상 + 회사마다 타이틀과 겹치지 않는 사실 하나(설정 `home_fact` — 회사 전망 한 항목이나 지난 발표 다음 날 가장 큰 움직임), 오른쪽 위 D-day(반응일 당일 '오늘 새벽', 결과가 들어오면 '발표 끝남'), 작은 그래프는 지난 발표 다음 날 등락 막대. 한국 반응일 뒤 3일까지만 보이고, 줄이 없으면 블록째 숨긴다.
- **갱신** — 평일 07:25 `us-longterm-morning`(시장 예상·시간외·미국 다음 날 종가)과 16:25 `kospi-close-briefing`(한국 종가). 두 잡이 같은 파일을 쓰지만 시각이 겹치지 않는다(§18). 실패하면 직전 파일을 둔다. 사이트맵·발행 게이트(`expected_pages`)는 설정의 회사 목록을 그대로 읽는다.
- **홈 줄만 빼기** — 설정 항목에 `"home": false`를 넣으면 홈 블록에서만 빠지고 페이지·수집은 그대로다(2026-12-16 오라클, 사용자 결정).
- **회사를 더할 때** — 설정에 한 항목을 넣는다(공시 확인 필수). 같은 회사의 다음 분기는 주소를 그대로 두고 `us_date`·`last_q`·`guide`·`title_pre`만 바꾼다 — 주소가 오래 살아야 검색에 유리하다.
- **'무엇을 기대하나요'·'지난 분기는 어땠나요'는 막대그래프 + 아래 숫자 칸**(2026-12-07 사용자 결정 — 카드마다 따로). 기대 카드는 지표마다 지난 분기 실제(옅은 회색)·회사 전망(검정)·시장 예상(회색, 범위는 눈금선), 지난 분기 카드는 1년 전(옅은 회색)·그 분기(검정). 오르내림이 아니라 빨강·파랑을 쓰지 않는다.
  · 숫자는 설정의 `guide.bars`(`last`·`guide` 숫자 또는 `{v,lo,hi}`·`cons`=data.json `consensus`의 rev·eps)와 `last_q.bars`(`prev`=1년 전 같은 분기, `now`), 출처는 `last_q.prev_source`. 1년 전 매출·EPS는 야후 분기 실적(`quarterly_income_stmt`)·`past`로 확인했고, 사업부 숫자는 1년 전 발표문 값이다. 숫자 칸 문자열과 어긋나면 테스트가 잡는다.
  · 회사 전망이 증가율(%)뿐인 지표(오라클 매출·클라우드)는 막대에 넣지 않는다 — 절대값으로 바꾸면 회사가 말하지 않은 숫자가 된다. 범위만 있는 전망은 막대를 가운데까지 그리고 글자는 범위 그대로 쓴다. 값이 둘 미만인 묶음은 뺀다.
  · 회사를 더하거나 다음 분기로 넘길 때 `bars`도 함께 고친다(`earnings_pages.bar_groups`).
- **EPS 분기별 세로 막대**(2026-12-07 사용자 요청) — '지난 분기는 어땠나요' 아래 카드 'EPS는 분기마다 어떻게 늘었나'. 지난 12번 실제 조정 EPS(오래된 것부터, 막대 위 회색 눈금 = 발표 전 시장 예상)와 끝 칸 '이번'. 이번 칸은 발표 전엔 시장 예상(점선 막대 + 범위), 발표 뒤 실제가 들어오면 실제(파랑) — 시장 예상은 발표 전 마지막 값으로 굳는다. 마이너스 분기(마이크론 2023)는 0선 아래로 그린다. 값 글자는 끝 두 칸만, 나머지는 툴팁. 숫자는 data.json `past`·`consensus`·`result` 그대로(`earnings_pages.eps_chart`, 기록이 4개 미만이면 카드를 뺀다).
- **1~2월 시즌 확장 + 일정표 `/earnings/`(2026-12-22 사용자 요청)** — 마이크로소프트·메타·애플·AMD·알파벳·아마존·엔비디아를 더했다(모두 10곳). 숫자는 회사 발표문·8-K·콘퍼런스콜에서 읽은 것만 넣었다.
  · **7곳 모두 다음 발표일을 아직 안 알렸다.** `date_status: "expected"`면 `us_date`는 야후 추정일일 뿐이고, 화면은 '날짜 미정 · 1월 말 예상'(`when`)과 지난해 같은 분기 날짜(`year_ago`)로 쓴다. D-day를 달지 않고, 추정일이 지나도 발표된 것으로 치지 않으며(결과 칸을 채우지 않는다), 홈 줄에도 나오지 않는다.
  · **회사가 날짜를 알리면** `date_status`를 confirmed(공지 확인)·reported(보도)로 바꾸고 `us_date`·`date_note`·`timeline`을 채운다. 추정일 14일·7일 전 아침에 아직 expected면 관리자 텔레그램으로 알린다(`date_reminder`).
  · 회계 기준 EPS로 집계되는 회사(메타·애플·알파벳·아마존)는 `eps_kind: "gaap"` — 화면에서 '(조정)'이 빠진다. EPS 기준이 바뀌었거나 일회성이 크면 `eps_note`.
  · 설비투자는 회사마다 정의가 다르다(금융리스 포함 여부) — 한 그래프에 회사끼리 나란히 놓지 않는다. 1년 전과 비교는 같은 회사 안에서만.
  · 메타는 2027-01-19 클래스 C 주식 배당(사실상 2대 1 분할)이 있어 4분기 발표 무렵 주가·EPS 기록이 바뀔 수 있다 — 그때 `past` 값을 확인한다.
  · 일정표의 동조 점은 '한국 07시 시간외 방향 = 그날 SK하이닉스 종가 방향'이다. 제목 숫자는 데이터에서 매번 계산한다(`hub_title`의 {n}·{same}). 페이지가 없는 회사(삼성전자·SK하이닉스·TSMC)는 설정 `others`에 지난해 날짜로 둔다.
- 테스트 `scripts/test_earnings_pages.py`.


### 98. 미국 23시간 거래 — '지금 미국' 영역 지도 + 미국 브리핑 '정규장 전 흐름' (2026-12-07 시작)

나스닥·NYSE Arca가 2026-12-06(일) 21:00 ET부터 23시간 거래를 시작했다. 일요일 21:00 ET ~ 금요일 20:00 ET, 월~목 20:00~21:00 ET 휴식. 겨울 기준 한국 시각으로 애프터장 06:00~10:00 · 휴식 10:00~11:00 · 오버나이트 11:00~18:00 · 프리마켓 18:00~23:30 · 정규장 23:30~06:00(서머타임엔 1시간씩 당겨진다). 계획·결정 노트 `docs/plans/2026-11-30-kr-us-semis-sync/`, `docs/plans/2026-11-30-us-23h-signals/`.

**데이터 원천 — 첫 세션 실측(2026-12-07 11:20 KST)**

| 원천 | 지금 가격 | 지난 봉(오버나이트) |
| --- | --- | --- |
| 야후 1분봉(`includePrePost`) | 없음 — 금요일 애프터장에서 멈춤 | 없음 |
| 네이버 `basic` | `overMarketPriceInfo.tradingSessionType: 'OVERNIGHT'` | 미국 종목 분봉 API(`chart/foreign/.../minute`)는 정규장도 빈 배열 |
| 로빈후드 `marketdata/quotes`(`bounds=24_5`) | 있음 | — |
| 로빈후드 `marketdata/historicals`(`interval=5minute&span=day&bounds=24_5`) | — | **있음** — 세션 이름(overnight·pre·reg·post)·거래량·체결 없는 봉은 `interpolated` |

- 지난 흐름이 필요한 곳(30분 띠·18:00 경계)은 **로빈후드 5분봉**을 쓴다. 공식 API가 아니라 막힐 수 있다 — 막히면 그 칸·줄만 빠진다(§0).
- 지수 선물은 야후 1분봉이 원래 24시간이라 그대로 쓴다. 로빈후드의 'ES'는 선물이 아니라 종목(에버소스)이다.
- 네이버 `naverExtendedQuote`(api·파이썬)는 PRE_MARKET·AFTER_MARKET만 받아 'OVERNIGHT'는 지나친다. 오버나이트 지금 가격은 지금처럼 로빈후드 `withOvernight`가 맡는다(§68 ④). 고칠 땐 두 구현을 함께(§30).
- 한국 시간 11:00 전(월요일은 일요일 20:00 ET부터) 로빈후드 체결은 거래소 세션 전 자체 시장 값이라 얇다 — 10:09 MU 709 vs 11:00 뒤 720.

**종목 홈 '지금 미국' 박스 맨 아래 '지금 돈은 어디로'**(2026-12-07 사용자 결정 B3안, 시안 `docs/prototypes/2026-12-07-us-sector-flow-b3.html`)
- 같은 날 아침 넣었던 '한미 반도체'(삼성전자·SK하이닉스 vs MU·SNDK, 30분 띠)는 "뻔한 이야기"라는 사용자 판단으로 화면·API(`band=1`, `_kr-us-band.mjs`)째 뺐다. 되살리려면 이 커밋 이전 git 이력에서 꺼낸다.
- **미국엔 한국 같은 투자 주체별 매매(개인·기관·외국인)·ETF 자금 유입 공개 자료가 없다.** 그래서 '수급'은 최근 정규장 거래대금이 어느 영역에 몰렸는지로 본다. 화면 맨 아래에도 그렇게 적는다.
- **지도는 4안이다**(2026-12-07 사용자 결정, 시안 `docs/prototypes/2026-12-07-sector-map-themes-v3.html`). 그날 보안주가 다 같이 +3% 오르는데 '기술' 칸(애플·마이크로소프트가 정하는 평균 +0.3%) 안에 묻혀 안 보였다. 처음 B3안(칸 안 = 시총 상위 3 + 거래 급증 1, 🔥 배지, 휴대폰 '평소보다 거래가 몰린 종목' 줄)은 같은 날 이 4안으로 바꿨다.
  · 묶음: 테마(반도체·빅테크·소프트웨어·보안·AI 인프라)를 `api/_us-sector-flow.mjs`의 `THEMES` 종목 목록으로 먼저 떼어 내고, 나머지는 GICS 영역에 남긴다. 반도체는 업종 Semiconductors + 장비·메모리·저장장치(AMAT·LRCX·KLAC·TER·SNDK·STX·WDC). 남은 '기술'은 'IT 하드웨어·서비스'로 부른다. **테마 목록은 손으로 관리한다(S&P 500 종목만)** — 로빈후드 업종으로는 '보안'이 생기지 않는다(PANW·CRWD는 Packaged Software, FTNT는 IT Services).
  · 칸 = 묶음 이름·평균 등락(크게) + 아래 띠(소속 종목 지금 등락을 큰 순으로 한 칸씩 칠함, 높이 92px·폭 96px 이상 칸만) + '7종목 · ▲2%↑ 5'. 칸 크기 = 거래대금 몫, 색 = 평균 등락 9단계(경계 ±0.25·±0.75·±1.5%). 몫 3% 미만은 '그 밖' 칸에 목록으로 묶는다.
  · **쏠림**(`hotOf`) — 묶음 평균 ±1% 이상, 같은 방향으로 2% 넘게 움직인 종목이 3개 이상이면서 지금 가격이 있는 종목의 40% 이상. 지도 위 '지금 쏠린 묶음' 단추로 꺼내고, 칸은 오른쪽 위 주황 '쏠림' 딱지(좁은 칸은 점), 작아도 '그 밖'으로 접지 않고 칸을 최소 7%로 키운다(설명에 밝힌다). 쏠린 묶음이 없으면 단추 대신 한 줄 판정(가장 많이 오른·내린 묶음).
  · **모양은 A안 파스텔 색 + D안 테두리 카드**(2026-12-08 사용자 결정, 시안 `docs/prototypes/2026-12-08-sector-map-styles.html`·`-boxes.html`) — 칸 사이 2.5px·모서리 13px, 칸마다 같은 계열의 진한 1.5px 테두리(고른 칸은 검정 2.5px), 색은 옅게 깔고 숫자만 진하게(9단계 경계는 그대로), 점은 흰 띠 없이 가는 선 위, 쏠림 단추는 흰 바탕 + 주황 점. 칸 숫자 크기는 칸 폭에 맞춘다(container query `cqi`, 좁은 칸에서 잘리지 않게).
  · 칸·단추·'그 밖' 줄을 누르면 지도 아래 그 묶음 종목 12개가 펼쳐진다(`list` — 묶음 방향으로 크게 움직인 순, 거래가 평소의 1.5배 이상이면 '🔥 12/7 거래 N배'(2026-12-08 — '🔥 1.7배'가 주가로 읽혀 '거래'를, 실시간 등락 옆에서 실시간 거래로 읽혀 정규장 날짜를 붙였다. 거래 배수는 직전 정규장 하루치이고 주간거래 거래량은 로빈후드가 주지 않는다), 나머지는 '외 N종목 더 보기'). 그 줄을 누르면 묶음 종목이 모두 펼쳐지고 끝에 '접기'가 붙는다(2026-12-08 사용자 결정 — 반도체 23종목 중 19번째였던 브로드컴이 안 보였다). 그래서 API는 묶음 종목을 모두 보내고(응답 약 52KB → 134KB, gzip 15KB → 37KB) 화면이 앞 12개만 먼저 그린다. 막대 눈금은 펼치기 전후 같다(전체 종목으로 잰다). PC 말풍선은 펼치면 목록만 안에서 스크롤하고(스크롤바는 숨긴다, 2026-12-09), 그때 옆 카드는 닫힌다. 같은 것을 다시 누르면 닫히고, 고른 칸은 검은 2px 테두리(3px은 두꺼웠다). 2분마다 다시 그려도 고른 묶음은 유지한다.
  · 화면 클래스 `.usm-lgr`(목록) — 범례 `.usm-lg`와 겹치면 범례가 깨진다.
  · **펼친 목록 맨 위 대표 ETF 한 줄**(2026-12-07 사용자 결정 A안, 시안 `docs/prototypes/2026-12-07-sector-map-etf.html`) — 묶음마다 1개(`GROUP_ETF`: 반도체 SOXX·빅테크 MAGS·소프트웨어 IGV·보안 BUG(2026-12-09 사용자 결정, 처음엔 CIBR)·AI 인프라 DTCR·IT 하드웨어 VGT·부동산 VNQ, 나머지 섹터 SPDR). 같은 로빈후드 시세로 한 번 더 받고(16개 1번), 직전 종가일이 종목들과 같고 그 뒤 체결이 있을 때만 붙인다. 실패하면 그 줄만 빠진다. ETF는 묶음 평균과 범위가 달라(DTCR엔 전력·냉각이 없고, VGT·XLC·XLY는 테마로 떼어 낸 종목까지 담는다) '평균보다 0.2%p 덜 빠짐'을 함께 적는다. 숫자는 오른쪽 끝이 아니라 이름 바로 옆에 둔다 — PC는 머리 한 줄('반도체 23종목 평균 −4.58% | 대표 ETF SOXX −3.60% 평균보다 1.0%p 덜 빠짐'), 폰(560px 이하)은 머리 + ETF 줄(같은 날 사용자 결정, 시안 `docs/prototypes/2026-12-07-sector-list-head.html`). 오른쪽 끝에 두면 아래 종목 숫자 열과 섞여 읽히지 않았다.
  · 거래대금 몫 3% 미만 영역을 모은 칸 이름은 '거래 적은 영역 · 몫 3%↓'(같은 날 사용자 결정 — 예전 '그 밖 N개 영역').
  · 칸 아래는 종목 점 분포다(2026-12-07 사용자 결정 A안, 시안 `docs/prototypes/2026-12-07-sector-band-variants.html` — 예전 색 띠는 ±1.5%에서 색이 끝나 −11%와 −2%가 같아 보였고 종목이 많으면 뭉개졌다). 종목마다 점 하나를 −6%~+6% 축에(밖이면 끝에 붙이고 ‹ ›), 가운데 0선, 검은 막대 = 묶음 평균. 제목 옆 ?와 용어집 `#us-sector-map`에 읽는 법.
  · 점은 칸 폭 96px 이상에서, 높이 130px 이상이면 점·눈금·종목 수 줄을 다 그리고 86~129px이면 점만 그린다(눈금·종목 수 줄을 넣으면 낮은 칸에서 이름이 잘렸다). 칸 내용은 `justify-content:safe center`라 넘쳐도 이름은 남는다.
  · PC의 '거래 적은 영역' 칸은 영역이 많아 넘치면 칸 안에서 스크롤한다(스크롤바 숨김, 제목은 위에 붙여 두고, 아래가 더 있으면 끝을 흐리게 — `etcFade`). 휴대폰은 아래 전체 폭 띠라 잘리지 않는다.
  · **칸을 누르면 그 칸 옆 말풍선에 종목이 나온다**(2026-12-08 사용자 결정 B안, 시안 `docs/prototypes/2026-12-08-sector-map-drilldown.html` — 예전엔 지도 아래에 나와 누른 칸과 멀었다). PC는 칸 오른쪽(자리가 없으면 왼쪽), 휴대폰은 칸 바로 아래 전체 폭(종목은 PC·휴대폰 모두 2열), 화살표가 누른 칸을 가리키고 나머지 칸은 흐려진다. 다른 칸·쏠림 단추·거래 적은 영역 줄을 누르면 그 묶음으로 바뀌고, 말풍선 밖을 누르거나 ×·Esc로 닫힌다(`placePop`·`closePop`).
  · 휴대폰에서 종목 줄을 누르면 상세 카드가 **그 줄 바로 아래**에 열린다(2026-12-08 사용자 요청 — 목록 맨 아래에 뜨면 긴 목록에서 열렸는지 안 보였다). 화면 밖이면 보이는 데까지 스크롤한다.
  · **종목 상세(PC 툴팁·휴대폰 카드)는 다듬은 T2+T3안**(2026-12-08 사용자 결정, 시안 `docs/prototypes/2026-12-08-sector-map-stock-card.html`) — 가격 24px + 등락 배지, 무엇 대비인지 한 줄(체결 시간대·시각 · 직전 종가), 칸 셋(정규장 거래 배수 · 52주 최고보다 · 최저보다 — 1.5배 이상이면 주황 칸), 회색 52주 막대 + 작은 손잡이와 위치 말. 최고·최저보다는 거리라 빨강·파랑을 쓰지 않는다. 클래스는 `ut-`로 시작한다(페이지 공용 `.hot`이 칸을 깼다).
  · **말풍선 종목 목록은 P2안**(2026-12-08 사용자 결정, 시안 `docs/prototypes/2026-12-08-sector-map-popover.html`) — 폭 440px, 한 줄에 한 종목(줄 높이 약 32px, 번갈아 옅은 바탕)과 0선 기준 막대(막대 끝 = 목록 안 가장 크게 움직인 종목). 줄이 좁아 마우스를 올리면 옆 줄로 어긋나던 것을 고쳤다. '외 N종목' 줄에 페이지 공용 `.more` 규칙이 겹쳐 붙던 가운데 정렬·윗선을 껐다.
  · 맨 아래 설명('이 지도는 이렇게 만들었어요')은 기본 접힘이고, 펼쳐 두면 2분마다 다시 그려도 펼친 채로 둔다.
  · 휴대폰(560px 이하)은 몫 5% 미만 영역(쏠린 묶음 제외)을 지도 칸에서 빼 지도 아래 전체 폭 띠('거래 적은 영역 · 몫 5%↓', 두 줄 칸)로 둔다(같은 날 사용자 결정 — 좁은 칸에서 'IT 하…'·'헬…'로 잘렸다). 띠의 줄을 눌러도 그 묶음 종목이 펼쳐진다. PC는 그대로 지도 안 칸, 3% 기준이다.
- 원천: 로빈후드 공개 시세(quotes)·종목 정보(fundamentals, 시총·거래량·30일 평균·업종) — 100종목씩 각 5번. 종목 정보는 인스턴스에서 1시간 재사용. 공식 API가 아니라 막히면 이 영역만 빠진다.
- **지금 등락 = 직전 종가일(`previous_close_date`) 16:00 ET 뒤 체결(정규장·연장시간대 중 나중 것) ÷ 직전 종가.** 그 뒤 체결이 없는 종목은 비운다 — 직전 정규장 마지막 체결은 종가 경매 전 가격이라(NVDA 138.63 vs 공식 종가 138.81) 쓰면 거짓 등락이 생긴다. ±25% 가드(§79). 영역 등락은 지금 가격이 있는 종목의 시총 가중 평균. 날짜 라벨은 가장 많은 `previous_close_date`('12/4(금) 종가 대비'). 가장 최근 체결이 10분 안이면 그 앞에 지금 미국 배지와 같은 회색 태그(`.upd-badge`, 빨간 점 + 주간거래·프리장·정규장·애프터장 — 체결의 뉴욕 시각으로 정한다)를 붙인다 — 날짜만 보이면 종가 기준 화면으로 읽혔다(2026-12-07 사용자 결정).
- **애프터장 4시간 기준일(2026-12-09 점검)** — 로빈후드는 미국 16:00~20:00 ET(한국 06:00~10:00) 동안 `previous_close_date`를 넘기지 않아, 지도는 '그 전날 종가 대비'(정규장 + 애프터장), 바로 위 박스는 오늘 종가 대비 애프터장만 보였다(MU −2.91% vs −0.91%). `rollQuotes()`가 그날 정규장이 끝난(마지막 체결 15:58 뒤, 지금 16:01 뒤) 종목만 골라 야후 spark(한 번에 20종목)의 그날 공식 종가로 기준을 넘긴다 — 박스와 같은 원천이다(§30). 종가를 못 구한 종목은 기준을 비워 지도에서 뺀다(두 날짜를 섞지 않는다). 종가는 날짜마다 인스턴스 메모리에 두어 하루 한 번만 받는다.
- 한 줄 판정은 가장 많이 오른·내린 영역으로 고르는 고정 문구(LLM 없음).
- **보이는 시간은 한국 시각 05:30 ~ 다음 날 01:30**(2026-12-09 사용자 결정 — 처음엔 08:00 ~ 01:00이었다). 01:30~05:30엔 영역을 빼고(`hidden`, 내용 비움) 화면이 부르지 않으며, API도 `{sectors:null}`을 내고 로빈후드를 부르지 않는다(`sectorWindowOpen`, 화면 `shownAt` — 두 곳이 같은 규칙). 화면은 그 사이 5분마다 시각만 보다가 05:30에 다시 부른다.
- API: `/api/stocks-live?sectors=1`(새 라우트 아님). 10분 안 체결이 있으면 s-maxage 60+50초(화면 값이 최대 2분 늦다 — 2026-12-07 사용자 결정, 처음 30+20초에서 Active CPU를 절반으로), 아니면 5분. 한 번에 CPU 약 50~60ms로 박스 시세와 비슷하고, 누군가 페이지를 열어 둔 시간에 비례한다. 화면(`web/assets/us-sector-map.js`)은 장이 열려 있으면 2분(캐시와 맞춰 한 사람이 봐도 2분에 한 번 계산), 아니면 5분마다, 백그라운드 탭에선 건너뛴다.
- 구성 종목 목록은 `api/_sp500-sectors.mjs`(생성물). `data/sp500_constituents.json`이 바뀌면 `python3 scripts/gen_us_sector_members.py`로 다시 만든다(분기 리밸런싱 정도라 자동화하지 않았다). 이 스크립트가 한글 회사명도 네이버(`stockName`)에서 받아 `data/sp500_names_ko.json`에 쌓는다 — 이미 받은 종목은 다시 부르지 않는다. 2026-12-07 기준 502종목 중 500개(AES·TECH는 네이버에 없어 영문명).
- **종목 툴팁**(2026-12-07 사용자 결정, 시안 `docs/prototypes/2026-12-07-sector-map-tooltip.html`) — 4안에선 펼친 목록의 종목 줄에 붙는다. 줄을 누르면 카드가 열린다 — 휴대폰은 그 줄 바로 아래, PC는 종목 창 오른쪽(자리가 없으면 왼쪽, 양옆 다 없으면 줄 아래)에 누른 줄 높이로 뜨고 화살표가 그 줄을 가리킨다. 아래쪽 줄이라 카드가 종목 창·화면 아래를 넘으면 카드를 위로 끌어올리고 화살표만 그 줄에 둔다 — 페이지를 스크롤하지 않는다(2026-12-08 사용자 지적)(2026-12-08 사용자 결정 S1안, 시안 `docs/prototypes/2026-12-08-sector-map-side-card.html`. 같은 날 PC 마우스 오버 툴팁을 뺐다 — 카드가 커져 종목 창·지도를 가리고 옆 줄로 어긋났다). 다시 누르거나 ×로 닫고, 2분마다 다시 그려도 열린 카드는 유지한다. 네 줄 — ① 티커·한글명(없으면 영문명)·영문명 ② 지금 체결가·등락·세션·한국 시각(종가 뒤 체결이 없으면 직전 종가와 '그 뒤 체결 없음') ③ 최근 정규장 거래량·30일 평균 대비 배수(1.5배 이상 주황) ④ 52주 최고·최저 막대와 위치·최고 대비 %(올해가 아닌 날짜엔 연도). 막대 양 끝 가격 앞에 '최저'·'최고'를 붙인다(2026-12-08 사용자 요청 — 어느 쪽이 높은지 헷갈렸다).
  · 숫자는 API가 목록 종목마다 붙이는 `t`(`tipOf` — 이미 받는 로빈후드 시세·종목 정보 값)라 조회가 늘지 않는다. 값이 없는 줄은 뺀다.
  · 툴팁 안 클래스는 `ut-`로 시작한다 — 페이지에 `.row{display:flex}` 같은 짧은 이름 규칙이 있어 겹치면 줄이 꺾인다.
  · 52주 최고·최저는 로빈후드 값 그대로다(분할·배당 조정 여부는 확인하지 않았다).
- 정규장 중(23:30~06:00)에 fundamentals 거래량이 실시간으로 늘어나는지는 아직 확인하지 않았다 — 늘지 않으면 칸 크기는 늘 직전 정규장 몫이다.
- 테스트 `api/_us-sector-flow.test.mjs`, `web/assets/us-sector-map.test.mjs`.

**미국 브리핑 '정규장 전 흐름 · 실측'**(2026-12-04 A안) — 돌파 관찰 목록 바로 위.
- `scripts/us_premarket_flow.py`(us-briefing 잡, fetch_data 다음) → `data/us_premarket_flow.json` → 스냅샷 1순위·날짜 같을 때만(§45).
- 합계 = fetch_data 값 그대로(맨 위 '지금 프리마켓' 띠와 같은 숫자, §30). 경계 = 그날 04:00 ET(겨울 18:00·서머타임 17:00 KST) 앞 마지막 체결 봉. 오버나이트 칸 = 직전 정규장 종가 → 경계(애프터장 포함), 프리마켓 칸 = 합계 − 오버나이트. 경계 봉이 없으면 그 줄을 빼고, 4줄 미만이면 섹션을 뺀다. ±25% 가드(§79).
- 한 줄 요약은 MU·SNDK 두 칸 부호로 고르는 고정 문구. 텔레그램엔 넣지 않는다.
- 남은 것: 맨 위 '지금 프리마켓' 띠와 숫자가 겹친다(유지 여부 미정), 분석 프롬프트에 이 표 넣기, 3번 신호 기록(`data/us_overnight_log.json`).
- 테스트 `scripts/test_us_premarket_flow.py`.


### 99. 좋아요 버튼 — 사이트 전체 누적 숫자 (2026-12-08 신설)

사용자 반응을 받으려고 하트 버튼을 넣었다. 여러 번 연달아 누를 수 있고, 누른 횟수는 사이트 전체 숫자 하나로 계속 쌓인다. 시안 `docs/prototypes/2026-12-08-like-button.html`(하트 팡팡 + 콤보).

- **자리**: 종목 홈 맨 아래(실적 발표 → 좋아요 `#like-sig` → 최근 브리핑, 모든 시간대 `order:98`)와 세 브리핑 본문 끝·광고 위(`sections/_like.html`). 이미 발행된 브리핑엔 붙지 않는다(§33) — 새 발행분부터다.
- **화면** `web/assets/like-btn.js` 하나가 `[data-like-box]` 자리에 버튼·문구·스타일을 그린다(`data-like-variant="brief"`면 가운데 정렬). 누를 때마다 하트·☕·✨이 튀고, 연타하면 '+N 콤보!', 10번째마다 크게 터지고 10·50·100번째엔 화면 가운데 한마디. '내가 누른 하트 N번'은 브라우저 저장소(`ds-like-mine`)에만 있다.
- **저장** — Cloudflare 워커 `doubleshot-cron`의 Durable Object `LikeCounter`(SQLite, 무료 플랜), 주소 `https://doubleshot-cron.pulum0083.workers.dev/likes`(GET 숫자 / POST `{"n":N}` 더하기). 페이지가 워커를 **직접** 부른다(CORS는 doubleshot.space·localhost만). Vercel 리라이트로 감싸면 모든 방문자 IP가 Vercel 하나로 보여 아래 분당 상한이 사이트 전체에 걸린다 — 감싸지 말 것. git 커밋으로 쌓지 않는 이유는 누를 때마다 배포가 생겨 하루 100회 한도에 걸리기 때문이다(§77).
- **연타 묶음·상한** — 화면은 손을 멈추고 0.8초 뒤(또는 50개가 차면, 페이지를 떠날 때) 모아서 한 번에 보낸다. 워커는 한 번에 50, 같은 IP는 1분에 300까지만 더한다(`LIKE_MAX_PER_POST`·`LIKE_MAX_PER_MIN`, 화면의 `MAX_SEND`와 같은 값). 숫자를 부풀리기 어렵게 하는 장치일 뿐 막지는 못한다 — 피드백 지표로만 쓴다.
- 숫자를 못 받으면 '지금까지 N번' 줄만 빠진다(숫자를 지어내지 않는다, §0). 0이면 '첫 하트를 기다리고 있어요.'
- GA4 이벤트 `like_tap`(value = 한 번에 보낸 수).
- **워커 배포**: `cd workers/cron && npx wrangler deploy` — 크론 4개도 같은 워커라 함께 올라간다. 배포 전에 로컬 워커 코드가 마지막 배포 이후 커밋과 같은지 확인한다(`npx wrangler deployments list`).


### 100. 전체 데이터 QA — 금리 방향 날조·VIX 카드·묵은 종가·토스 환율 (2026-12-09)

발행된 브리핑 네 편(12/8 코스피·마감·미국, 12/9 코스피)·종목 홈 실시간 API·장기 지표 페이지·사이트맵 111개 주소를 실측과 대조했다. 지수·수급·공식 종가·채점(시초가 41건 불일치 0)·장기 지표 숫자는 맞았다. 틀린 것과 고친 것:

- **FOMC 금리 방향 날조** — 12/8 미국 이슈 "모레 새벽 FOMC, 금리 **인하** 폭이 최대 변수 — 금리 선물은 인하를 기정사실화". 기준금리는 9/17 인상(4.00%)이었고 시장은 12/9 회의 인상을 90% 넘게 반영했다. 뉴스 요약엔 FOMC 항목이 없었다 — 모델이 지어냈고, 다음 날 코스피 '간밤 미국' 카드 제목으로 옮겨 갔다. 수치가 없어 어떤 게이트도 보지 않았다(§28 '숫자 없는 주장').
  · `gate_fed.py` — ① 프롬프트에 FRED 기준금리 범위와 마지막 결정 방향을 넣고 "다음 결정의 방향은 뉴스 근거가 있을 때만" 지시(`fed_directive`, 세 브리핑). ② 발행 직전 '연준·FOMC + 인상/인하 + 전망 말(기대·예상·폭·선물·변수 등)'이 한 문장에 있는데 그날 `data/news_summary_{type}.json`에 같은 방향 말(인상/hike, 인하/cut)이 없으면 리스트 항목은 빼고, 산문은 그 문장을 지운다(한 문장뿐이면 발행을 막는다). 지난 결정만 말한 문장('9월 인상 이후')·다른 중앙은행(한은·ECB 등)은 보지 않는다. 뉴스 파일이 없으면 판단하지 않는다.
  · 7/27~12/9 발행본에서 이 판정에 걸리는 문장은 6개뿐이었다.
- **VIX만 있는 이슈 제목** — 12/9 코스피 카드 "VIX는 꺾였지만 지수는 여전히 20일선 아래"가 "지수 전반은 내렸어요"(실제 S&P500 +0.48%). 제목 지수가 VIX뿐이면 판정에서 VIX를 빼고 남는 게 없어 VIX로 되돌아갔다. 이제 '지수 전반' 대리값(S&P500)을 앞에 더해 그걸로 판정한다(`score_us_issues.build_cards`).
- **야후가 비워 준 최근 종가** — 트럼프 1기 vs 2기 페이지 코스피 칸이 '지금 12/8'인데 12/7 값(+107.0%, 실제 +111.1%). 야후 `^KS11` 12/8 close가 None이라 직전 봉이 '지금'으로 나갔다. 코스피는 네이버 지수 일봉으로 최근 40일을 덮어쓰고, 나머지 자산(미국 지수·환율·금·유가)은 그 미국장 날짜 값이 아니면 뺀다(`trump_terms.py`).
- **기업 실적 날짜** — §72에 적었다.
- **영역 지도 애프터장 기준일** — §98에 적었다.
- **토스 환율 등락 0 고정** — `api/market.mjs`의 1순위 토스(midRate)는 전일 값을 주지 않아 등락을 늘 `0`으로 보냈다. 네이버(하나은행 고시, 지금·전일 값)를 1순위로 바꾸고 토스는 2순위·등락 `null`이다. 화면은 등락을 모르면 비운다(`main.js chgText`, 종목 홈은 원래 0이면 비웠다).
- 발행본 정정(§23 — 틀린 문구만, 텔레그램은 그대로 §16): 12/8 미국(FOMC 인상, CPI '모레 밤'), 12/8 코스피(보조 문장 자금 흐름 방향 — 반도체에서 플랫폼으로, 외국계 요약 '코스피 2000선 하락' → '목표치 9000 → 7000 하향'), 12/9 코스피(브로드컴 '내일 새벽', VIX 카드, FOMC 카드 제목).
- **같은 날 후속(의심 1~3)**:
  · '간밤 미국' 카드 제목은 대표 지수(S&P500·나스닥·다우)로만 방향을 정한다. SOX가 반대로 움직이면 '지수는 올랐지만 반도체는 내렸어요'(`us_session_map.title_of`). 12/9는 세 지수 상승·SOX 하락인데 '지수는 혼조'였다.
  · 채점 카드 문장·칩 묶음 이름에서 세션·방향 말을 뗀다(`score_us_issues.display_label` — '반도체 프리마켓 반등' → '반도체', '지수 전반(선물 반등)' → '지수 전반', '약세 빅테크' → '빅테크'). 정규장 종가로 잰 결과에 '프리마켓 반등은 나란히 내렸어요'가 붙어 모순으로 읽혔다. 떼어 낸 뒤 두 묶음 이름이 같아지면 한 묶음으로 합친다. 대리 지수를 고를 땐 원래 라벨을 쓴다.
  · 앞으로의 일('~될 수 있어요')로 쓴 미국 이슈도 ▲▼ 칩을 본다 — 직전 정규장과 발행 시점 프리마켓 **둘 다** 반대로 0.5% 넘게 움직인 종목만 뺀다(`fix_issue_side_tickers`). 12/8 'AI 챗봇 오남용·NSA 경고'의 ▼ 칩 MSFT·GOOGL·META가 그랬다.
  · 발행본: 12/9 코스피(지도 제목, 첫 카드 문장·칩 묶음, 칩이 다 빠진 'AI 플랫폼·챗봇' 카드 삭제), 12/8 미국(이슈 3번 ▼ 칩 삭제).
- **코스피 타이틀이 밋밋해진 원인(같은 날)** — 발행 직전 숫자 게이트(`fix_view_title_figures`, §62)가 근거를 key_drivers·recap에서만 찾고, 없으면 제목을 key_drivers[0] 첫 문장으로 **통째로 바꿨다**. 11/27~12/9 코스피 6편이 그렇게 바뀌었다("오라클 -9.4%, AI 랠리 주연이 가장 많이 울었다" → "VIX가 하루 만에 급등하며 리스크오프 신호를 켰어요." — 오라클 -9.4%는 실측이었다). 이제 근거를 실측(시장 데이터·간밤 미국장 표·예측 근거 신호)까지 넓히고 반올림한 숫자('-9.4%' = -9.37%)도 인정한다. 그래도 근거 없는 숫자는 **그 숫자만 지우고** 조사를 앞말에 맞춘다('MS +3.99%가' → 'MS가'). 타이틀 원칙(`HEADLINE_CRAFT`)에 '촌철살인'과 사용자가 좋다고 한 실제 타이틀 예시를 넣었다(2026-12-09 사용자 요청).
- **남은 의심 정리(같은 날)**:
  · **'프리마켓에서 반등' vs 흐름 표** — 12/8 미국 이슈 1번 "오늘 프리마켓에서는 NVDA·AMD·마이크론 일제히 반등"은 직전 종가 대비로는 맞았지만 같은 페이지 '정규장 전 흐름' 표의 프리마켓 칸(18:00 뒤)은 셋 다 마이너스였다(한국 낮 주간거래에서 오르고 18:00 뒤 반납). 분석 프롬프트에 두 구간을 나눠 준다(`us_premarket_flow.directive` — '프리마켓에서'는 18:00 뒤, 직전 종가 대비 합계는 '밤사이'). 발행 직전 `fix_premarket_words()`가 문장 속 종목의 프리마켓 칸이 3분의 2 이상 반대이고 합계는 맞으면 '프리마켓에서'를 '밤사이'로 바꾼다(숫자는 손대지 않는다). 맨 위 '지금 프리마켓' 띠는 직전 종가 대비 합계 그대로다.
  · **외국계 요약 오독** — `fetch_ib_korea_views._summary_misread()`: 요약의 지수 수준이 실제 코스피와 ±30% 넘게 벌어지거나(후보 단계와 같은 판정) 요약의 숫자가 기사 제목·요약에 없으면 그 카드를 버린다. 프롬프트에 'Np 뚝·N포인트 하향은 목표치를 바꾼 폭'을 넣었다.
  · **S&P 200일선 누적 기록** — 매일 60일을 다시 계산해 덮어써 배당 반영 가격이 바뀔 때마다 지난 값이 0.1~0.2%p 움직였다. 이제 가장 최근 날만 다시 쓰고 그 앞은 굳힌다(`upsert_history`, `--backfill`만 전부). 주간 리포트 금요일 5개 값(10/30·11/13·11/20·11/27·12/4)은 발행된 리포트 값으로 맞췄다.
  · **`ai_ah` 기록** — 예측 행 `signals`에 `ai_ah`(와 미국 휴장 다음 날의 `stale_keys`)를 남긴다. 11/19~12/9 14편은 스냅샷 `prior_signals`에서 채웠다.
  · **EWY 시간외** — 코스피 아침 프롬프트에 EWY·DRAM ETF의 정규장 등락과 시간외를 늘 나눠 적는다(`_after_hours_directive`). 예측 점수는 백테스트와 같은 change_pct(시간외 포함)를 그대로 쓴다(§57).
  · **생성 시각** — 코스피 요약 카드 '생성' 시각을 분석 시각(목록·아카이브와 같은 값)으로 바꿨다. 시장 지표 패널은 수집 시각 그대로다.
  · **밋밋해진 코스피 타이틀 6편 되살림** — 11/27·11/30·12/1·12/3·12/7·12/9 발행본 타이틀을 모델이 처음 쓴 문장으로 되돌렸다(새 숫자 게이트로 다시 걸러 근거 없는 숫자만 뺐다). 스냅샷·HTML·공유 카드·목록·RSS. 텔레그램은 그대로 뒀다(§16).
  · **고치지 않음** — 12/8 마감 '어제와 비교' 거래량(발행 +4.3%, 지금 다시 계산 +13.1%)은 네이버가 나중에 1분봉 거래량을 고친 것으로 보인다. 발행본은 스냅샷 값 그대로이고 그 시각 값을 되살릴 방법이 없다.
- 테스트 `scripts/test_gate_fed.py`, `test_us_issue_scoring.py`(VIX), `test_trump_terms.py`(종가 비면 뺌·네이버 덮어쓰기), `test_event_when.py`(실적), `api/_market-forex.test.mjs`, `api/_us-sector-flow.test.mjs`(기준일 넘기기).


### 101. 거장들의 시장 전망 — 유명 투자자 발언 점검 페이지 `/views/{id}/` (2026-12-21 신설)

> 2026-12-24에 홈 블록 이름을 **'시장 전망'**(🧭)으로 바꿨다(사용자 결정 — 거장의 말이 아닌 글도 들어온다, §104). 주소·파일·GA 영역 이름(`investor_views`)은 그대로다.

종목 홈 '실적 발표' 블록 자리에 '🎙️ 거장들의 시장 전망'을 넣었다. 유명 투자자가 시장을 두고 한 말과, 그 뒤 실제로 지수가 어떻게 움직였는지를 숫자로 점검한다. 첫 사람은 빌 애크먼(`/views/bill-ackman/`)이고, 다음은 2027년 전망 모음이다(사용자 계획). 시안 `docs/prototypes/2026-12-21-ackman-calls.html`.

- **발언은 손으로, 숫자는 계산으로** — 날짜·원문·맥락·출처는 `scripts/config/investor_views.json`에만 적는다(출처 링크 필수, 원문을 찾지 못한 발언은 싣지 않는다 — 벤징가가 쓴 애크먼 '11월 빗나간 발언'은 원문이 없어 뺐고, 주의할 점에 그렇게 적었다). 지수 등락은 `scripts/investor_views.py`가 야후 일봉으로 계산해 `web/views/{id}/data.json`에 남긴다(§0).
  · 기준 = 발언 날(주말·휴장이면 직전 거래일) 종가. 바닥 = 기준일과 그 뒤 20거래일 중 가장 낮은 종가 — 20거래일이 지나기 전엔 '진행 중'(다음 날 등락·지금까지 등락만). 1·3·6개월·1년 = 21·63·126·252거래일 뒤 종가, 아직 오지 않은 칸은 '진행 중'. 1년 고점 대비 = 기준일까지 252거래일 중 최고 종가와의 거리.
  · 마지막 일봉이 직전 미국장이 아니면 쓰지 않는다(직전 파일·페이지가 남는다). 야후가 마지막 종가를 비우면 `midterm_compare.fill_last_close`가 채운다.
  · 발언 종류는 매수(`buy`)·경고(`warn`)·둘 다(`both`). '싸다' 요약(발언 수·바닥까지 걸린 날·1년 뒤)은 buy·both만 센다 — 애크먼 2025-04 '경제 핵겨울'은 매수가 아니라 경고라 빼고, 맞았는지 판정할 수 없다고 적었다.
- **타이틀은 손으로 쓴다**(`title`). 숫자가 들어가면 `title_days`처럼 대조 값을 함께 적고, `test_investor_views.py`가 실측과 같은지 지킨다.
- **페이지** — 그래프(첫 발언 해부터, 주간 종가 + 기준일·바닥일)에 발언 번호와 실제 바닥(파란 동그라미). 번호에 마우스를 올리거나 누르면 툴팁에 발언 요약이 뜨고, 아래 카드 목록에서 그 카드가 맨 위로 올라온다(나머지는 번호 순, 사용자 요청). 그래프는 SVG로 늘려 그리고 글자·번호는 HTML이다(§65). 카드마다 원문·맥락·바닥·1·3·6개월·1년·한 줄 설명·출처, 아래 '읽을 때 주의할 점'(맞은 것만 모았을 수 있다·자기 종목 이야기·이해관계).
- **홈 블록** `#views-sig`(모든 시간대 `order:97`, 최근 브리핑 위) — 사람마다 한 줄. 큰 글씨 = 가장 최근 발언, 작은 글씨 = 그 뒤 지수 등락과 지난 '싸다'의 바닥까지 걸린 날, 작은 그래프 = 최근 2년 주간 종가와 발언 점. 맨 아래 흐린 '다음 차례' 줄은 설정 `home_next`. 원천 `web/data/views-home.json`, 10일 넘게 멈추면 블록째 뺀다(§20). GA 영역 이름 `investor_views`.
- **갱신** — 평일 07:25 `us-longterm-morning`(직전 미국장 종가), 토요일 주간 리포트의 `refresh_live_pages`(금요일 종가). 사이트맵·발행 게이트는 설정의 사람 목록을 읽는다.
- **사람을 더할 때** — 설정에 한 항목(`id`·`symbol`·`index_name`·발언 목록·주의할 점)을 넣고 `python3 scripts/investor_views.py --date {KST}`. 지수가 S&P 500이 아니면 `symbol`만 바꾼다.
- 테스트 `scripts/test_investor_views.py`, `web/assets/home-hero.test.mjs`(viewsRow·viewsHtml).
- **월가 연말 목표치 `/views/wall-street-2027/`**(2026-12-22 사용자 결정, 시안 `docs/prototypes/2026-12-22-wallst-2027.html`, 노트 `docs/plans/2026-12-22-wallst-2027/`) — 하우스 20곳의 2027년 말 S&P 500 목표치, 지난 예상(2008~, 2009 없음)과 실제, 올해 평균 목표치와 지수. 홈 블록 맨 위 줄(점 하나가 한 곳, 점선이 지금 지수).
  · 목표치·발표일·근거·해마다 예상 평균은 `scripts/config/street_targets.json`(출처 필수), 지금 지수·연말 종가·개수·가운데값·타이틀은 `scripts/street_targets.py`가 계산한다. `investor_views.py`가 함께 부르므로 작업 스텝을 따로 두지 않는다(`views-home.json`의 주인은 하나다).
  · **목표가 바뀌면** `target`을 고치고 바로 앞 값을 `was`에, `when`·`source`·`listed_until`도 고친다. `cut_note`(손으로 쓴 문장)의 숫자는 테스트가 목표치와 대조한다. 목록끼리 숫자가 다르면 날짜를 본다 — 12/1 로이터 목록은 12/14~15 하향 전이라 평균이 8,591이었다.
  · **해가 바뀌면 저절로 넘어간다** — '오른다'의 기준이 지금 지수에서 2026년 마지막 종가로 바뀌고, 2026년(예상 7,555)이 지난 기록에 들어가 17번 → 18번이 된다. 2027년 칸의 예상은 같은 계열인 블룸버그 조사 평균(`consensus`)이고, 하우스 가운데값과는 다른 숫자다.
  · '17번 모두 오른다'는 연말 조사 기준이다. 2022년 12월 초 블룸버그 평균은 잠깐 하락을 가리켰다 — 주의할 점에 적어 둔다. 지우지 말 것.
  · `checked: false`인 해(2010·2011·2014·2015·2019·2021~2023·2025)는 원문 사이트(퍼스트트러스트)가 응답하지 않아 추적표로만 확인했다. 원문을 읽으면 true로 바꾼다 — 화면 문장도 따라 바뀐다.
  · 2028년 목표치를 만들 때는 새 주소(`id`)로 설정을 하나 더 두는 쪽이 검색에 유리하다(지금 코드는 설정 하나만 읽는다).
  · 테스트 `scripts/test_street_targets.py`, `web/assets/home-hero.test.mjs`(streetRow).


### 102. 지수 선물 만기 주간 — 지금 값과 전일 종가의 월물이 달라 등락이 부풀었다 (2026-12-22 발견, 수정 완료)

야후 `ES=F`·`NQ=F`·`YM=F`는 만기 주(3·6·9·12월 셋째 금요일이 든 주) 월요일에 지금 값이 새 월물로 넘어가는데, 일봉은 만기일까지 옛 월물이다. 월물 차이(약 0.9%)만큼 등락이 부풀었다.

- 12/14~12/21 미국 브리핑의 S&P 선물: +1.14%(실제 +0.34%) · +1.46%(+0.42%) · +1.37%(+0.53%) · +2.12%(+1.29%) · +0.81%(−0.10%) · +2.76%(+0.57%). 코스피 아침은 12/15부터 나스닥 선물이 약 1%p씩, 만기일 정산가를 기준으로 쓴 12/22엔 +2.92%(실제 +0.19%)로 나가 확률이 53% → 58%가 됐다. 기존 롤오버 가드(3% 넘게 벌어질 때)는 이 크기를 못 잡는다.
- 고침: `price_quotes._index_future_prev_close()` — 야후 이름('… Mar 27')으로 지금 월물(ESH27.CME)을 알아내 **같은 월물의 일봉**에서 전일 종가를 잡는다. 사이드바·`get_ticker_full`·마감 수집(`get_closing_price`)이 함께 쓴다. 월물을 못 알아내면 예전 방식(연속 심볼)으로 돌아간다.
- 확률 구간표(`us_close_prior.json`)는 그대로 둔다 — 594일 중 만기 주간 66일을 빼고 다시 재도 구간별 상승 비율이 1~4%p만 바뀌었다.
- 이미 나간 브리핑은 고치지 않았다(§33). 원유·금 선물은 월물 이름이 없는 것이 있어(BZ=F) 대상에 넣지 않았다.
- 테스트 `scripts/test_index_future_roll.py`.


### 103. 코스피 예측 — 밤사이 한국 주식 선물 + 분석 모델 Sonnet 5.6 (2026-12-22 결정, 12-23 아침부터)

**① 밤사이 선물이 1순위 신호다.** 하이퍼리퀴드 코스피200·삼성전자·SK하이닉스·EWY 선물의 전날 정규장 마감 → 07:25 등락 평균으로 시초가 상승 확률을 정한다. P = 1/(1+exp(0.143 − 0.919 × 평균)).

| 기간 | 미국장 식(예전) | 선물 넷 평균 |
| --- | --- | --- |
| 141일(5/29~12/22, 1시간봉) | 73.8% | 83.7% |
| 69일(9/11~, 30분봉 — 기준 정확히 15:30) | 69.6% | 87.0% |
| 173일(4/10~, 2시간봉) | 76.3% | 80.9% (앞 절반은 82.6% 대 80.2%로 예전 식이 조금 나았다) |

- 갈린 26일(141일 중)은 선물 20 대 예전 식 6. 두 식을 섞어도 나아지지 않아 바꿔 쓴다. 넷 중 가장 좋은 하나를 고르지 않는다 — 기간마다 바뀐다.
- **흐름**: `hl_signals.py`(fetch_data 다음)가 `latest_kospi.json`의 `night_futures`에 넣고, `leading_signal.compute_prior()`가 읽는다. 예측·검증(방향·±10%p)·요약 카드가 모두 이 함수 하나를 쓴다(§30).
- **넷이 다 있을 때만 쓴다.** 하나라도 없거나(조회 실패·마지막 체결 3시간 넘음) ±25%를 넘으면 미국장 식(§57)으로 돌아가고 관리자에게 알린다.
- **08:00 뒤에 다시 돌려도 08:00까지의 값만 쓴다** — 오늘 장이 반영된 선물로 시초가를 맞히지 않게(`CUTOFF_HOUR`).
- 요약 카드의 '예측 근거 신호' 자리는 '밤사이 한국 주식 선물' 네 개로 바뀐다. 선물을 못 쓴 날은 예전 신호가 나온다. 본문엔 넷의 평균만 쓴다 — '삼성전자 −0.9%'로 쓰면 어제 주가로 읽힌다.
- 예측 행에 `prior_source`(night·us)·`prior_base_up_pct`(같은 날 미국장 식의 확률)·`hl`을 남긴다. 두 식의 실전 성적은 이 값으로 비교한다.
- 다시 재기: `python3 scripts/fit_night_futures.py --write` → `scripts/config/kospi_night_prior.json`(방법론 페이지가 읽는다). 계수를 바꿀 땐 `leading_signal.NIGHT_A·NIGHT_B`도 함께(테스트가 대조한다). 상장 1년이 안 된 선물이라 표본이 짧다 — 2027년 3월쯤 다시 본다.

**② 분석 모델을 Sonnet 5 → Sonnet 5.6으로 바꾸고 요청문을 줄였다.**
- 8일 비교에서 사실 오류가 없었고 타이틀이 나았다(`docs/plans/2026-12-22-model-test/`). 단가는 같다. Opus 5.6은 비용이 두 배라 쓰지 않는다.
- 부르는 곳은 `call_claude.ask_claude()` 하나다. 5.6은 생각하기를 끌 수 없어(끄면 400) `effort: low`로 부르고, 생각한 양이 `max_tokens`에 들어가 마감도 16000으로 올렸다. 5.6이 거절·오류·깨진 JSON을 두 번 내면 Sonnet 5로 한 번 더 부른다.
- **요청문에서 뺀 것** — JSON 들여쓰기, 화면 그래프용 숫자 배열(`*sparkline*`), 쓰이지 않던 '다양성 가이드', 거의 재사용되지 않아 저장 할증만 내던 프롬프트 캐시. 시장 데이터가 코스피 약 25,400 → 10,000토큰, 미국 30,000 → 9,000토큰이 됐다. **모델에 줄 값을 새로 넣을 때 이름에 `sparkline`이 들어가면 빠진다**(`compact_json`).
- 하루 비용은 약 0.22달러 → 0.17달러(12/21~22 운영 로그와 12/22 실제 호출 4건 기준).
- 테스트 `scripts/test_night_futures.py`, `scripts/test_call_claude_truncation.py`.


### 104. 산타랠리와 7,428 — 시장 전망 글 `/views/santa-7428/` (2026-12-24 결정)

유튜브 '경제명탐정'의 틀(산타랠리에 S&P 500이 7,428을 넘느냐로 보는 2027년 1분기 세 갈래)을 1950년부터의 기록과 맞춰 보고, 지금 자리를 매일 표시한다. 시안 `docs/prototypes/2026-12-24-santa-7428.html`, 결정 `docs/plans/2026-12-24-santa-7428/`. 숫자·문장은 전부 결정론이다(LLM 없음, §0). 그림·상표는 쓰지 않고 출처만 적는다.

- **7,428** = 2026-12-02 장중 고점 7,427.36. 11/20·12/15 두 바닥(종가 6,910·6,893) 사이의 목선이다.
- **파일** — 날짜·선·출처 `scripts/config/santa_7428.json`(손), 과거 기록 `santa_7428_backtest.json`(`backtest_santa_7428.py --write`, 12/23까지만 써서 언제 돌려도 같다), 매일 판정·페이지 `scripts/santa_line.py`. 템플릿에 과거 숫자를 박지 않는다(§20).
- **판정은 종가만** — 7,428을 넘으면 1 / 산타 구간(12/24~1/5)이 끝났는데 플러스고 못 넘었으면 2 / 마이너스로 끝나거나, 넘었다가 50일 평균 아래로 마감하거나, 두 바닥(6,893) 아래로 마감하면 3. 3이 된 뒤에도 다시 넘으면 1이다. 원래 그림엔 어느 평균선인지 없어 50일로 정했고, '바닥이 깨지면 3'은 우리가 더한 규칙이다. 제목·홈 줄·카드 강조가 이 판정을 따른다(`TITLES`).
- **그래프의 점선 셋 = 카드 1·2·3**(사용자 결정) — 색·번호·3월 말 숫자가 같은 값(`chart.lines`)이다. 같은 조건이던 해들의 58거래일(1/5 → 3/31) 평균 경로를 12/23 지수에 옮긴 것이고, 날이 지나도 움직이지 않는다. 검은 선만 매일 이어진다. 카드를 누르면 가운데 절반 범위가 보인다.
- **조사 결과** — 산타 구간 76번 중 58번 상승(평균 +1.25%). 그 뒤 석 달은 산타가 온 해 +1.6%, 안 온 해 +1.7%로 거의 같았다. 쌍바닥 목선을 넘은 11번은 9번 올랐고 평균 +4.2%(아무 날 +2.1%). 표본이 11번뿐이라는 말을 뺀 채로 쓰지 않는다.
- **'왜 하필 7,428일까'는 쌍바닥(W자) 그래프다**(2026-12-24 사용자 결정 — 처음엔 지금·50일·200일·7,428을 한 줄에 놓은 선이었다). 11/2부터 종가 선 위에 바닥 둘과 사이 고점(장중)을 잇는 굵은 W를 옅게 깐다(`santa_line.wshape`). 62거래일을 넘으면 거기서 멈춰 W가 찌그러지지 않게 한다.
- **갱신** — `investor_views.py`가 함께 부른다(평일 07:25 `us-longterm-morning`, 토요일 `refresh_live_pages`). 마지막 일봉이 직전 미국장이 아니면 직전 페이지가 남는다. 3/31 종가에서 멈추고, 4/14 뒤 홈 줄이 빠진다(페이지는 남는다). 사이트맵·발행 게이트 대상.
- **홈 줄** — `home-hero.js lineRow`(`type: 'line'`). 지금 지수를 크게(사용자 결정), 작은 그래프는 9/30부터 종가와 7,428 점선. 다른 줄과 기준일이 다를 수 있어 자기 `asof`를 쓴다.
- 테스트 `scripts/test_santa_line.py`, `web/assets/home-hero.test.mjs`(lineRow).


### 105. 모건스탠리 반도체 겨울 — 시장 전망 글 `/views/ms-memory-winter/` (2026-12-24 결정)

모건스탠리의 메모리·반도체 경고 세 번(2021-08-11 · 2024-09-15 · 2026-07-06) 뒤 SK하이닉스·삼성전자 주가가 실제로 어떻게 움직였는지. 시안 `docs/prototypes/2026-12-24-ms-winter.html`, 확인한 사실과 결정 `docs/plans/2026-12-24-ms-winter/`. 등락·표·그래프는 전부 계산이고 LLM은 쓰지 않는다(§0).

- **파일** — 경고 날짜·목표가·출처 `scripts/config/ms_winter.json`(손), 2021-07~2026-12-23 종가 `ms_winter_prices.json`(바뀌지 않는다), 그 뒤 종가는 `web/views/ms-memory-winter/data.json`에 쌓인다. 계산·페이지 `scripts/ms_winter.py`.
- **갱신은 16:25 마감 잡이다**(한국 종가라 아침 잡이 아니다). 두 종목 공식 종가(`kr_official_closes`)와 코스피가 모두 그날 것까지 와야 쓰고, 하루 31% 넘게 튀면(액면분할 등) 멈춘다. 다른 시장 전망 글과 달리 홈 파일(`views-home.json`)에서 **자기 줄만** 고친다. 아침의 `investor_views.py`는 저장된 종가로 줄만 다시 낸다 — 두 잡의 시각이 겹치지 않는다(§18).
- **기준** — 보고서 날(쉬는 날이면 직전 거래일) 종가, 3·6·12개월은 달력 같은 날, 바닥은 2년 안 최저 종가. 겹쳐 보기 그래프는 +150%에서 자른다.
- **목표가가 바뀌면** `targets`의 두 목록 끝에 한 줄씩 더한다(기사로 확인한 것만, 바꾸기 전 값을 모르면 `from: null`). '지금은 어디쯤' 칸은 마지막 줄을 읽는데, 그 위 설명(숀 킴이 의견은 비중확대로 뒀다·2028년 이익)은 2026-11-09 보고서 이야기라 템플릿 문장도 함께 고친다.
- 세 번째 경고는 '겨울'이라는 말도, 쓴 사람도 기사에 없다 — 글에 그렇게 적어 뒀다. 확인 없이 고치지 말 것.
- **위나 옆에 색 선이 붙은 박스는 쓰지 않는다**(같은 날 사용자 결정, 사이트 전체 새 화면에 적용). 색으로 나눠야 하면 번호 동그라미·글자색·가는 회색 선을 쓴다.
- **그래프에서 선이나 이름표를 고르면(마우스를 올리거나 누르면) 그 카드가 그래프 바로 아래로 올라온다**(같은 날 사용자 결정, 산타랠리 글 §104도 같다). 나머지는 번호 순, 마우스를 떼도 순서는 그대로 둔다. 카드 쪽에 올렸을 땐 순서를 바꾸지 않는다. 선은 보이지 않는 18px 선(`.ht`)으로 잡는다.
- 홈의 '다음 차례' 줄은 비워 뒀다(`investor_views.json`의 `home_next`). 다음 글이 정해지면 적는다.
- 테스트 `scripts/test_ms_winter.py`, `web/assets/home-hero.test.mjs`(callRow).


### 106. 글 페이지 상단 공유 버튼 (2026-12-24 결정)

시장 전망·해설 글·실적 페이지·장기 지표 상세·주간 리포트의 제목 윗줄(crumb) 오른쪽 끝에 '공유' 버튼이 있다.

- 마크업·스타일은 `sections/_share.html` 하나, 동작은 `web/assets/share-btn.js` 하나다. 템플릿은 crumb 안에서 include하고, 해설 글은 `build_guides.py`가 같은 파일을 읽는다. **새 글 템플릿을 만들면 crumb 안에 include 한 줄을 넣고** `scripts/test_share_btn.py` 목록에 더한다. 1번 해설 글(`accuracy-baseline`)은 손으로 쓴 파일이라 조각을 고치면 함께 고친다.
- 휴대폰(터치)은 기기 공유 창, PC는 링크 복사('링크 복사됨' 2초). 공유하는 주소는 canonical, 제목은 og:title이다 — 추적 값이 붙은 주소를 퍼뜨리지 않는다. 공유 창을 못 열면 복사, 복사도 막히면 주소를 보여 준다.
- GA4 이벤트 `share`(method = native·copy, item_id = 페이지 경로).
- 브리핑·목록 페이지(`/guides/`·`/weekly/`)·성적표·방법론엔 넣지 않았다.


### 107. 타이틀이 반도체로 쏠리지 않게 (2026-12-28 결정)

사용자 지적 — 12월 발행 타이틀 57개 중 39개(68%), 코스피 아침은 19개 중 15개가 반도체였다. 비유(잔치·숙취·몸살·산타)도 되풀이됐다.
원인은 둘이다. ① 지시문의 좋은 예시와 출력 예시가 대부분 반도체였다. ② 모델이 앞서 나간 타이틀을 몰랐다.

- `claude_prompts.HEADLINE_CRAFT` — 예시에서 반도체를 둘로 줄이고 "주인공은 매일 새로 고른다"(가장 큰 등락이 아니라 어제와 달라진 것)를 넣었다. 시장과 상관없는 소식을 끌어오지 않는다. **예시를 더할 때 반도체로 채우지 않는다**(테스트가 지킨다).
- `prompt_directives._title_variety_directive()` — 먼저 발행된 타이틀 6개를 디스크 발행본에서 읽어 보여주고, 그중 반도체가 2개 이상이면 이번 타이틀에는 반도체·반도체 기업 이름을 넣지 않게 한다. 예외는 지수가 하루 3% 이상 움직였고 원인이 반도체인 날뿐이다. 세 브리핑 모두 쓴다.
- **타이틀에만 적용한다.** 예측·보조 문장·본문·이슈에서 반도체를 다루는 양은 그대로다.
- 어겨도 고쳐 쓰지 않고 로그만 남긴다(`warn_semi_title`) — 예외인 날이 있어서다. 되풀이되면 그때 게이트를 검토한다.
- 12/28 자료로 새 지시문을 돌린 결과(발행 안 함) 16개 모두 반도체가 아니었다.
- 테스트 `scripts/test_title_variety.py`.


### 108. 휴장일 목록은 해마다 네 파일에 넣는다 (2026-12-30)

목록이 2026-12-31에서 끝나 있어 2027-01-01에 코스피·미국 브리핑이 나갈 뻔했다(사용자가 휴장을 물어 발견).

- 네 곳 — `scripts/holiday_check.py`(한국·미국·미국 조기 마감), `api/_market-calendar.mjs`(한국), `api/_us-market-calendar.mjs`(미국), `web/assets/stocks-home.js` 맨 위 `H`(한국). 서로 다르면 `scripts/test_holiday_lists.py`가 실패한다(새해를 넣을 때 `YEARS`와 개수도 고친다).
- 한국은 정부 월력요항의 평일 공휴일·대체공휴일 + 12월 31일, 미국은 nyse.com/markets/hours-calendars. 노동절·제헌절도 2026년부터 대체공휴일이 붙는다. 임시공휴일(선거일 등)은 정해지는 날 더한다.
- 다음 해가 비어 있으면 `usage-snapshot.yml`이 12월 월요일마다 관리자 텔레그램으로 알린다.


### 109. 새해 첫 거래일은 10시에 연다 (2026-12-31)

2027-01-04(월)은 개장식 때문에 10:00에 열고 마감은 평소와 같은 15:30이다. 수능일(§91)은 개장과 마감이 함께 밀리지만 이날은 개장만 늦다.

- **날짜를 넣는 곳 넷** — `api/_market-calendar.mjs SHIFTED_SESSIONS`(서버의 장중 판정·종가 봉·비교가 모두 읽는다), `scripts/kr_official_closes.py SHIFTED_SESSIONS`, `web/assets/stocks-home.js`와 `web/assets/main.js`(브리핑 옆 주도주 칸)의 `KR_LATE_OPEN`(개장이 늦은 분). 섹터 페이지는 만들 때 파이썬 표를 읽어 따로 넣지 않는다 — 날짜를 더하면 다음 마감 작업부터 반영된다. 서로 다르면 `scripts/test_shifted_session.py`가 실패한다. 마감이 그대로면 워커 `CLOSE_AT`은 고치지 않는다. 해마다 12월에 거래소 공지를 보고 더한다.
- **맞대는 법은 `pairSessions()` 하나가 정한다.** 개장·마감이 함께 밀리면 개장 뒤 같은 시각끼리(수능일), 개장만 늦으면 같은 시계 시각끼리. 개장만 늦은 날에 한 시간을 옮기면 어제 쪽이 15:30을 넘는다.
- 거래한 시간이 한 시간 다르므로 1/4·1/5 장중엔 거래량과 진폭을 어제와 비교하지 않고 오늘 값만 둔다.
- 1/5 09:00~09:59엔 어제 값이 없다. 칸을 비우고 '어제 장은 10:00에 열렸어요'라고 적는다.
- 1/4 09:00~10:00엔 종목 홈이 아침 카드와 추정가를 그대로 둔다. 섹터 페이지와 브리핑 옆 주도주 칸도 10시부터 장중으로 본다.
- 테스트 `api/_shifted-session.test.mjs`, `web/assets/*.test.mjs`, `scripts/test_shifted_session.py`.
