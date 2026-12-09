// '지금 미국' 박스 '지금 돈은 어디로' — S&P 500 테마·영역별 지금 등락·거래대금 몫·쏠림·종목 목록(stocks-live?sectors=1)
//
// 2026-12-07 사용자 결정 B3안 → 같은 날 4안(docs/prototypes/2026-12-07-sector-map-themes-v3.html)으로 바꿨다.
// 보안주가 다 같이 +3% 오르는데 '기술' 칸(애플·MS가 정하는 평균 +0.3%) 안에 묻혀 안 보였다 — 그래서
//   · 테마(반도체·빅테크·소프트웨어·보안·AI 인프라)를 THEMES 종목 목록으로 먼저 떼어 내고, 나머지는 GICS 영역에 남긴다.
//   · 쏠림(hot) — 묶음 평균이 ±1% 넘고, 같은 방향으로 2% 넘게 움직인 종목이 3개 이상이면서 묶음의 40% 이상.
//   · 칸 안 종목 대신 band(소속 종목 지금 등락, 큰 순)와 list(펼칠 때 보일 종목 전부, 묶음 방향으로 큰 순 + 툴팁 정보)를 내린다.
// 미국은 개인·기관·외국인 매매를 공개하지 않는다. 그래서 '수급'은 최근 정규장 거래대금이 어느 영역에 몰렸는지로 본다.
// 원천은 로빈후드 공개 시세(quotes)·종목 정보(fundamentals) — 공식 API가 아니라 막히면 이 영역만 빠진다(§0).
//   · 칸 크기 = 영역 거래대금(거래량 × 직전 종가) ÷ 전체. 거래량은 fundamentals의 최근 정규장 값이다.
//   · 지금 등락 = 직전 종가(previous_close_date) 이후 체결가 ÷ 직전 종가. 그 뒤 체결이 없는 종목은 비운다.
//     직전 정규장 마지막 체결(종가 경매 전 가격)은 쓰지 않는다 — 공식 종가와 달라 거짓 등락이 생긴다.
//   · 영역 등락 = 지금 가격이 있는 종목들의 시가총액 가중 평균.
//   · 반도체는 GICS '기술' 안에서 업종이 Semiconductors인 종목 + THEMES.semi(장비·메모리·저장장치).
//   · 목록 종목의 거래가 평소(30일 평균)의 1.5배 이상이면 vr로 내려 화면이 '거래 N배'로 적는다.
//   · 목록 종목마다 툴팁 정보(t)를 붙인다 — 이름(한글 네이버·영문), 지금 체결가·시각, 직전 종가·날짜, 최근 정규장 거래량·30일 평균,
//     52주 최고·최저와 날짜(2026-12-07 사용자 결정, docs/prototypes/2026-12-07-sector-map-tooltip.html). 전부 받아 둔 값이라 조회가 늘지 않는다.
import { SP500_MEMBERS, SP500_NAMES } from './_sp500-sectors.mjs';

const RH = 'https://api.robinhood.com/marketdata';
export const SURGE_MIN = 1.5;           // '거래 급증' 기준 — 평소(30일 평균) 거래량의 몇 배 이상
// 테마 — 종목 목록을 손으로 관리한다(S&P 500 종목만). 한 종목은 한 묶음에만 든다(먼저 적힌 테마가 이긴다).
export const THEMES = {
  semi: { name: '반도체', syms: ['AMAT', 'LRCX', 'KLAC', 'TER', 'SNDK', 'STX', 'WDC'] },   // + 업종 Semiconductors
  big: { name: '빅테크', syms: ['AAPL', 'MSFT', 'GOOGL', 'AMZN', 'META', 'TSLA'] },
  sw: { name: '소프트웨어', syms: ['ORCL', 'CRM', 'NOW', 'ADBE', 'INTU', 'WDAY', 'PLTR', 'ADSK', 'SNPS', 'CDNS', 'DDOG', 'PTC', 'TYL', 'FICO', 'ROP', 'APP', 'IT', 'TWLO', 'TRMB'] },
  sec: { name: '보안', syms: ['PANW', 'CRWD', 'FTNT', 'OKTA', 'GEN', 'FFIV', 'AKAM'] },
  ai: { name: 'AI 인프라', syms: ['VRT', 'ETN', 'GEV', 'VST', 'CEG', 'NRG', 'ANET', 'DELL', 'SMCI', 'APH', 'GLW', 'PWR', 'HPE', 'CIEN', 'COHR', 'LITE', 'JCI'] },
};
const THEME_OF = {};
for (const [k, t] of Object.entries(THEMES)) for (const s of t.syms) if (!THEME_OF[s]) THEME_OF[s] = k;
export function groupKey(sym, key0, industry) {
  if (THEME_OF[sym]) return THEME_OF[sym];
  return key0 === 'tech' && industry === 'Semiconductors' ? 'semi' : key0;
}
export const GROUP_NAMES = {
  semi: '반도체', big: '빅테크', sw: '소프트웨어', sec: '보안', ai: 'AI 인프라',
  tech: 'IT 하드웨어·서비스', comm: '커뮤니케이션', disc: '경기소비재', stap: '필수소비재', health: '헬스케어',
  fin: '금융', ind: '산업재', energy: '에너지', mat: '소재', re: '부동산', util: '유틸리티',
};

// 묶음마다 대표 ETF 1개 — 펼친 목록 맨 위 한 줄(2026-12-07 사용자 결정 A안, docs/prototypes/2026-12-07-sector-map-etf.html).
// 2026-12-09 사용자 결정: 보안 BUG · 반도체 SOXX · IT VGT · 부동산 VNQ · 빅테크 MAGS · AI 인프라 DTCR(테마 대표, 가장 큰 ETF 기준이 아니다).
// 묶음 평균과 범위가 다를 수 있다(DTCR은 전력·냉각이 없고, VGT·XLC·XLY는 테마로 떼어 낸 종목까지 담는다) — 그래서 화면이 평균과의 차이를 함께 적는다.
export const GROUP_ETF = {
  semi: ['SOXX', 'iShares 반도체 ETF'], big: ['MAGS', '라운드힐 매그니피센트 7 ETF'], sw: ['IGV', 'iShares 소프트웨어 ETF'],
  sec: ['BUG', '글로벌X 사이버보안 ETF'], ai: ['DTCR', '글로벌X 데이터센터·디지털 인프라 ETF'],
  tech: ['VGT', '뱅가드 정보기술 ETF'], comm: ['XLC', 'SPDR 커뮤니케이션 섹터 ETF'], disc: ['XLY', 'SPDR 경기소비재 섹터 ETF'],
  stap: ['XLP', 'SPDR 필수소비재 섹터 ETF'], health: ['XLV', 'SPDR 헬스케어 섹터 ETF'], fin: ['XLF', 'SPDR 금융 섹터 ETF'],
  ind: ['XLI', 'SPDR 산업재 섹터 ETF'], energy: ['XLE', 'SPDR 에너지 섹터 ETF'], mat: ['XLB', 'SPDR 소재 섹터 ETF'],
  re: ['VNQ', '뱅가드 부동산 ETF'], util: ['XLU', 'SPDR 유틸리티 섹터 ETF'],
};

// 뉴욕 현지 날짜(YYYY-MM-DD) h시의 실제 시각(ms) — 서머타임 자동
export function nyMs(ymd, h) {
  const [y, mo, d] = ymd.split('-').map(Number);
  const guess = Date.UTC(y, mo - 1, d, h, 0, 0);
  const p = new Intl.DateTimeFormat('en-US', {
    timeZone: 'America/New_York', hourCycle: 'h23',
    year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit',
  }).formatToParts(new Date(guess));
  const g = (t) => Number(p.find((x) => x.type === t)?.value);
  const asUtc = Date.UTC(g('year'), g('month') - 1, g('day'), g('hour'), g('minute'), g('second'));
  return guess - (asUtc - guess);
}

// 시세 하나 → { pct, at, price } | null. 직전 종가일 16:00 ET 뒤 체결만 쓴다(정규장·연장시간대 중 나중 것).
export function quoteNow(q) {
  if (!q) return null;
  const pc = parseFloat(q.adjusted_previous_close || q.previous_close);
  const day = q.previous_close_date;
  if (!(pc > 0) || !/^\d{4}-\d{2}-\d{2}$/.test(day || '')) return null;
  const after = nyMs(day, 16);
  const cands = [
    [parseFloat(q.last_trade_price), Date.parse(q.venue_last_trade_time || '')],
    [parseFloat(q.last_non_reg_trade_price), Date.parse(q.venue_last_non_reg_trade_time || '')],
  ].filter(([p, at]) => p > 0 && isFinite(at) && at > after);
  if (!cands.length) return null;
  const [price, at] = cands.sort((a, b) => b[1] - a[1])[0];
  const pct = (price / pc - 1) * 100;
  if (Math.abs(pct) > 25) return null;   // 데이터 문제로 본다(§79)
  return { pct, at, price };
}

const r2 = (v) => Math.round(v * 100) / 100;

// 쏠림 — 평균 ±1% 이상, 같은 방향 2% 넘게 움직인 종목 3개 이상이면서 묶음(지금 가격이 있는 종목)의 40% 이상. 아니면 0.
export function hotOf(now, nows) {
  if (typeof now !== 'number' || !nows.length) return 0;
  const k = nows.filter((v) => (now > 0 ? v >= 2 : v <= -2)).length;
  return Math.abs(now) >= 1 && k >= 3 && k / nows.length >= 0.4 ? k : 0;
}
// 펼칠 종목 — 묶음 방향으로 크게 움직인 순(오르는 묶음은 많이 오른 순, 내리는 묶음은 많이 내린 순).
// 지금 가격이 있는 종목을 모두 내린다 — 화면이 앞 12개만 보이고 '외 N종목'을 누르면 나머지를 펼친다(2026-12-08 사용자 결정 — 브로드컴·엔비디아가 12위 밖이라 안 보였다).
export function listOf(st, now) {
  const up = !(typeof now === 'number' && now < 0);
  return st.filter((x) => typeof x.now === 'number').sort((a, b) => (up ? b.now - a.now : a.now - b.now))
    .map((x) => Object.assign({ s: x.s, now: x.now }, x.vr >= SURGE_MIN ? { vr: Math.round(x.vr * 10) / 10 } : {}, x.t ? { t: x.t } : {}));
}
const r1 = (v) => Math.round(v * 10) / 10;

// 툴팁 정보 — 값이 없는 칸은 빼고(화면이 그 줄을 건너뛴다), 숫자는 받은 그대로 쓴다.
export function tipOf(sym, q, f, now, names = {}) {
  const num = (v) => { const n = parseFloat(v); return isFinite(n) && n > 0 ? n : null; };
  const nm = names[sym] || [];
  const t = {
    ko: nm[0] || null, en: nm[1] || null,
    px: now ? r2(now.price) : null, at: now ? new Date(now.at).toISOString() : null,
    cl: num(q.adjusted_previous_close || q.previous_close), cd: q.previous_close_date || null,
    vol: num(f.volume) && Math.round(num(f.volume)), avg: num(f.average_volume_30_days) && Math.round(num(f.average_volume_30_days)), md: f.market_date || null,
    hi: num(f.high_52_weeks), hid: f.high_52_weeks_date || null, lo: num(f.low_52_weeks), lod: f.low_52_weeks_date || null,
  };
  for (const k of Object.keys(t)) if (t[k] == null) delete t[k];
  return t;
}

// members: [[sym, key]], quotes: {SYM: quote}, funds: {SYM: fundamentals}
// etfQuotes: {SYM: quote} — 묶음 대표 ETF. 기준 날짜(직전 종가일)가 종목들과 같고 그 뒤 체결이 있을 때만 붙인다.
export function buildSectorFlow(members, quotes, funds, names = {}, etfQuotes = {}) {
  const acc = {};
  const dates = {};
  let latest = 0;
  for (const [sym, key0] of members) {
    const f = funds[sym], q = quotes[sym];
    if (!f || !q) continue;
    const key = groupKey(sym, key0, f.industry);
    const pc = parseFloat(q.adjusted_previous_close || q.previous_close);
    const cap = parseFloat(f.market_cap), vol = parseFloat(f.volume), avg = parseFloat(f.average_volume_30_days);
    if (!(pc > 0) || !(cap > 0)) continue;
    if (q.previous_close_date) dates[q.previous_close_date] = (dates[q.previous_close_date] || 0) + 1;
    const a = acc[key] || (acc[key] = { dv: 0, adv: 0, cw: 0, cwp: 0, n: 0, st: [] });
    if (vol > 0) a.dv += vol * pc;
    if (avg > 0) a.adv += avg * pc;
    const now = quoteNow(q);
    if (now) { a.cw += cap; a.cwp += cap * now.pct; a.n += 1; latest = Math.max(latest, now.at); }
    a.st.push({ s: sym, cap, t: tipOf(sym, q, f, now, names), now: now ? r2(now.pct) : null, vr: vol > 0 && avg > 0 ? vol / avg : null });
  }
  const tot = Object.values(acc).reduce((s, a) => s + a.dv, 0);
  const tota = Object.values(acc).reduce((s, a) => s + a.adv, 0);
  if (!(tot > 0)) return null;
  const groups = Object.entries(acc).map(([key, a]) => {
    const now = a.cw > 0 ? r2(a.cwp / a.cw) : null;
    const nows = a.st.map((x) => x.now).filter((v) => typeof v === 'number');
    const g = {
      key, name: GROUP_NAMES[key] || key, theme: !!THEMES[key],
      share: r1((a.dv / tot) * 100),
      ushare: tota > 0 ? r1((a.adv / tota) * 100) : null,
      ratio: a.adv > 0 ? r2(a.dv / a.adv) : null,
      now, n: a.n, members: a.st.length,
      up2: nows.filter((v) => v >= 2).length, dn2: nows.filter((v) => v <= -2).length,
      band: nows.slice().sort((x, y) => y - x).map((v) => Math.round(v * 10) / 10),   // 칸 안 띠 — 소속 종목 지금 등락, 큰 순
      list: listOf(a.st, now),
    };
    const hot = hotOf(now, nows);
    if (hot) g.hot = hot;
    return g;
  }).sort((x, y) => y.share - x.share);
  const date = Object.entries(dates).sort((a, b) => b[1] - a[1])[0]?.[0] || null;
  for (const g of groups) {
    const e = GROUP_ETF[g.key], q = e && etfQuotes[e[0]];
    if (!q || !date || q.previous_close_date !== date) continue;
    const n = quoteNow(q);
    if (n) g.etf = { s: e[0], name: e[1], now: r2(n.pct) };
  }
  return { date, latestAt: latest ? new Date(latest).toISOString() : null, groups, themes: Object.fromEntries(Object.entries(THEMES).map(([k, t]) => [k, t.syms])) };
}

// 로빈후드는 미국 애프터장(16:00~20:00 ET) 동안 previous_close_date를 넘기지 않는다 — 그 4시간(한국 06:00~10:00)
// 지도는 '그 전날 종가 대비'(정규장 등락 + 애프터장)를, 바로 위 '지금 미국' 박스는 오늘 종가 대비 애프터장만 보여
// 한 카드에 기준이 둘이었다(2026-12-09 점검 — MU 지도 −2.91% vs 박스 −0.91%).
// 그 시간에만 오늘 정규장이 끝난 종목을 골라 야후 공식 종가로 기준을 넘긴다(박스와 같은 원천, §30).
export function nyDate(ms) {
  const p = new Intl.DateTimeFormat('en-CA', { timeZone: 'America/New_York', year: 'numeric', month: '2-digit', day: '2-digit' })
    .format(new Date(ms));
  return p;   // YYYY-MM-DD
}

export function rollDate(q, nowMs = Date.now()) {
  const d0 = q?.previous_close_date, t = Date.parse(q?.venue_last_trade_time || '');
  if (!d0 || !isFinite(t)) return null;
  const d1 = nyDate(t);
  if (!(d1 > d0)) return null;
  const close = nyMs(d1, 16);
  // 그날 정규장 마지막 체결(15:58 뒤)이고, 지금이 16:01을 넘었을 때만 — 장중의 15:58~16:00을 마감으로 보지 않는다
  return t >= close - 120e3 && nowMs >= close + 60e3 ? d1 : null;
}

const yfSym = (s) => s.replace(/\./g, '-');
let closeMemo = { date: null, map: {} };
export function _resetCloseMemo() { closeMemo = { date: null, map: {} }; }

// 야후 spark — 한 번에 20종목, 그날(뉴욕 날짜) 봉의 종가만 쓴다. 실패한 묶음은 빼고 나머지로 간다.
export async function yahooCloses(date, syms, fetchFn = fetch) {
  if (closeMemo.date !== date) closeMemo = { date, map: {} };
  const need = syms.filter((s) => !(s in closeMemo.map));
  const chunks = [];
  for (let i = 0; i < need.length; i += 20) chunks.push(need.slice(i, i + 20));
  await Promise.all(chunks.map(async (c) => {
    try {
      const r = await fetchFn(`https://query1.finance.yahoo.com/v8/finance/spark?range=1d&interval=1d&symbols=${c.map((x) => encodeURIComponent(yfSym(x))).join(',')}`,
        { headers: { 'User-Agent': 'Mozilla/5.0' }, signal: AbortSignal.timeout(6000) });
      if (!r.ok) return;
      const j = await r.json();
      for (const s of c) {
        const e = j?.[yfSym(s)];
        const ts = e?.timestamp?.at(-1), cl = e?.close?.at(-1);
        closeMemo.map[s] = ts && cl > 0 && nyDate(ts * 1000) === date ? cl : null;
      }
    } catch { /* 이 묶음은 기준을 못 넘긴다 */ }
  }));
  return closeMemo.map;
}

// 밀린 기준을 오늘 공식 종가로 넘긴다. 종가를 못 구한 종목은 기준을 비워(지도에서 빠진다) 두 날짜가 섞이지 않게 한다.
export async function rollQuotes(quotes, nowMs = Date.now(), fetchFn = fetch) {
  const stale = Object.entries(quotes).map(([s, q]) => [s, rollDate(q, nowMs)]).filter(([, d]) => d);
  if (!stale.length) return 0;
  const byDate = {};
  for (const [s, d] of stale) (byDate[d] ||= []).push(s);
  const date = Object.entries(byDate).sort((a, b) => b[1].length - a[1].length)[0][0];
  const closes = await yahooCloses(date, byDate[date], fetchFn);
  for (const [s, d] of stale) {
    const c = d === date ? closes[s] : null;
    quotes[s] = c > 0
      ? { ...quotes[s], previous_close: String(c), adjusted_previous_close: String(c), previous_close_date: d }
      : { ...quotes[s], previous_close: null, adjusted_previous_close: null, previous_close_date: d };
  }
  return stale.length;
}

// 보이는 시간 — 한국 시각 05:30 ~ 다음 날 01:30. 01:30~05:30엔 수집하지 않는다(2026-12-09 사용자 결정, 화면 us-sector-map.js와 같은 규칙).
export function sectorWindowOpen(nowMs = Date.now()) {
  const d = new Date(nowMs + 9 * 3600e3);
  const m = d.getUTCHours() * 60 + d.getUTCMinutes();
  return m >= 330 || m < 90;
}

async function rhGet(path, fetchFn) {
  const r = await fetchFn(`${RH}/${path}`, { headers: { 'User-Agent': 'Mozilla/5.0' }, signal: AbortSignal.timeout(6000) });
  if (!r.ok) throw new Error(`robinhood ${r.status}`);
  return r.json();
}

// 100종목씩 나눠 받는다. 종목 정보(시총·거래량·업종)는 정규장 하루에 한 번 바뀌므로 인스턴스에서 1시간 재사용한다.
let fundMemo = { at: 0, data: null };
export function _resetMemo() { fundMemo = { at: 0, data: null }; }

export async function fetchSectorFlow(fetchFn = fetch, nowMs = Date.now()) {
  const syms = SP500_MEMBERS.map(([s]) => s);
  const chunks = [];
  for (let i = 0; i < syms.length; i += 100) chunks.push(syms.slice(i, i + 100));
  const qj = await Promise.all(chunks.map((c) => rhGet(`quotes/?bounds=24_5&symbols=${c.map(encodeURIComponent).join(',')}`, fetchFn)));
  const quotes = {}, byInst = {};
  for (const j of qj) for (const q of j?.results || []) {
    if (!q?.symbol) continue;
    quotes[q.symbol] = q;
    if (q.instrument_id) byInst[q.instrument_id] = q.symbol;
  }
  if (!fundMemo.data || nowMs - fundMemo.at > 3600e3) {
    const fj = await Promise.all(chunks.map((c) => rhGet(`fundamentals/?symbols=${c.map(encodeURIComponent).join(',')}`, fetchFn)));
    const funds = {};
    for (const j of fj) for (const f of j?.results || []) {
      const id = (f?.instrument || '').match(/instruments\/([^/]+)\//)?.[1];
      const sym = id && byInst[id];
      if (sym) funds[sym] = f;
    }
    if (Object.keys(funds).length < 400) throw new Error('fundamentals too few');
    fundMemo = { at: nowMs, data: funds };
  }
  if (Object.keys(quotes).length < 400) throw new Error('quotes too few');
  await rollQuotes(quotes, nowMs, fetchFn);
  // 대표 ETF — 실패해도 지도는 그대로 낸다(ETF 줄만 빠진다)
  const etfQuotes = {};
  try {
    const ej = await rhGet(`quotes/?bounds=24_5&symbols=${Object.values(GROUP_ETF).map((e) => e[0]).join(',')}`, fetchFn);
    for (const q of ej?.results || []) if (q?.symbol) etfQuotes[q.symbol] = q;
    await rollQuotes(etfQuotes, nowMs, fetchFn);
  } catch { /* ETF 없이 */ }
  return buildSectorFlow(SP500_MEMBERS, quotes, fundMemo.data, SP500_NAMES, etfQuotes);
}
