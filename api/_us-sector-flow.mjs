// '지금 미국' 박스 '지금 돈은 어디로' — S&P 500 영역별 지금 등락·거래대금 몫·시가총액 상위 4종목(stocks-live?sectors=1)
//
// 2026-12-07 사용자 결정(B3안, docs/prototypes/2026-12-07-us-sector-flow-b3.html).
// 미국은 개인·기관·외국인 매매를 공개하지 않는다. 그래서 '수급'은 최근 정규장 거래대금이 어느 영역에 몰렸는지로 본다.
// 원천은 로빈후드 공개 시세(quotes)·종목 정보(fundamentals) — 공식 API가 아니라 막히면 이 영역만 빠진다(§0).
//   · 칸 크기 = 영역 거래대금(거래량 × 직전 종가) ÷ 전체. 거래량은 fundamentals의 최근 정규장 값이다.
//   · 지금 등락 = 직전 종가(previous_close_date) 이후 체결가 ÷ 직전 종가. 그 뒤 체결이 없는 종목은 비운다.
//     직전 정규장 마지막 체결(종가 경매 전 가격)은 쓰지 않는다 — 공식 종가와 달라 거짓 등락이 생긴다.
//   · 영역 등락 = 지금 가격이 있는 종목들의 시가총액 가중 평균.
//   · 반도체는 GICS '기술' 안에서 업종이 Semiconductors인 종목을 떼어 낸다. 메모리 회사 SNDK는 업종이 달라도 반도체로 둔다(SEMI_EXTRA).
//   · 칸 안 4종목 = 시가총액 상위 3 + 나머지 중 거래가 평소(30일 평균)의 1.5배 이상이고 더 들어온 거래대금이 가장 큰 1종목(
//     없으면 시총 4위). 그날 돈이 몰린 종목을 한 칸 보여 준다(2026-12-07 사용자 결정 3안). 배수는 vr로 내려 화면이 '거래 N배'로 적는다.
//   · 칸 안 종목마다 툴팁 정보(t)를 붙인다 — 이름(한글 네이버·영문), 지금 체결가·시각, 직전 종가·날짜, 최근 정규장 거래량·30일 평균,
//     52주 최고·최저와 날짜(2026-12-07 사용자 결정, docs/prototypes/2026-12-07-sector-map-tooltip.html). 전부 받아 둔 값이라 조회가 늘지 않는다.
import { SP500_MEMBERS, SP500_NAMES } from './_sp500-sectors.mjs';

const RH = 'https://api.robinhood.com/marketdata';
const SEMI_EXTRA = new Set(['SNDK']);   // GICS·업종 분류로는 반도체가 아니지만 메모리 회사라 반도체 칸에 둔다(2026-12-07 사용자 결정)
export const SURGE_MIN = 1.5;           // 넷째 칸 '거래 급증' 기준 — 평소(30일 평균) 거래량의 몇 배 이상
export const GROUP_NAMES = {
  semi: '반도체', tech: '기술', comm: '커뮤니케이션', disc: '경기소비재', stap: '필수소비재', health: '헬스케어',
  fin: '금융', ind: '산업재', energy: '에너지', mat: '소재', re: '부동산', util: '유틸리티',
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

// 시가총액 상위 3 + 나머지 중 거래가 SURGE_MIN배 이상 늘어난 종목 가운데 '평소보다 더 들어온 거래대금'(extra)이 가장 큰 1.
// 배수만으로 고르면 원래 거래가 적은 작은 종목(FFIV·HRL)이 매번 뽑혀 '돈이 몰린 곳'과 어긋났다. 없으면 시총 4위.
export function pickTop(st) {
  const byCap = [...st].sort((x, y) => y.cap - x.cap);
  const pub = (x, vr) => Object.assign({ s: x.s, now: x.now }, vr ? { vr: Math.round(x.vr * 10) / 10 } : {}, x.t ? { t: x.t } : {});
  const out = byCap.slice(0, 3).map((x) => pub(x));
  const rest = byCap.slice(3);
  const surge = rest.filter((x) => x.vr >= SURGE_MIN).sort((x, y) => (y.extra || 0) - (x.extra || 0))[0];
  if (surge) out.push(pub(surge, true));
  else if (rest[0]) out.push(pub(rest[0]));
  return out;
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
export function buildSectorFlow(members, quotes, funds, names = {}) {
  const acc = {};
  const dates = {};
  let latest = 0;
  for (const [sym, key0] of members) {
    const f = funds[sym], q = quotes[sym];
    if (!f || !q) continue;
    const key = SEMI_EXTRA.has(sym) || (key0 === 'tech' && f.industry === 'Semiconductors') ? 'semi' : key0;
    const pc = parseFloat(q.adjusted_previous_close || q.previous_close);
    const cap = parseFloat(f.market_cap), vol = parseFloat(f.volume), avg = parseFloat(f.average_volume_30_days);
    if (!(pc > 0) || !(cap > 0)) continue;
    if (q.previous_close_date) dates[q.previous_close_date] = (dates[q.previous_close_date] || 0) + 1;
    const a = acc[key] || (acc[key] = { dv: 0, adv: 0, cw: 0, cwp: 0, n: 0, st: [] });
    if (vol > 0) a.dv += vol * pc;
    if (avg > 0) a.adv += avg * pc;
    const now = quoteNow(q);
    if (now) { a.cw += cap; a.cwp += cap * now.pct; a.n += 1; latest = Math.max(latest, now.at); }
    a.st.push({ s: sym, cap, t: tipOf(sym, q, f, now, names), now: now ? r2(now.pct) : null, vr: vol > 0 && avg > 0 ? vol / avg : null, extra: vol > 0 && avg > 0 ? (vol - avg) * pc : 0 });
  }
  const tot = Object.values(acc).reduce((s, a) => s + a.dv, 0);
  const tota = Object.values(acc).reduce((s, a) => s + a.adv, 0);
  if (!(tot > 0)) return null;
  const groups = Object.entries(acc).map(([key, a]) => ({
    key, name: GROUP_NAMES[key] || key,
    share: r1((a.dv / tot) * 100),
    ushare: tota > 0 ? r1((a.adv / tota) * 100) : null,
    ratio: a.adv > 0 ? r2(a.dv / a.adv) : null,
    now: a.cw > 0 ? r2(a.cwp / a.cw) : null,
    n: a.n,
    top: pickTop(a.st),
  })).sort((x, y) => y.share - x.share);
  const date = Object.entries(dates).sort((a, b) => b[1] - a[1])[0]?.[0] || null;
  return { date, latestAt: latest ? new Date(latest).toISOString() : null, groups };
}

// 보이는 시간 — 한국 시각 08:00 ~ 다음 날 01:00. 01:00~08:00엔 수집하지 않는다(2026-12-07 사용자 결정, 화면 us-sector-map.js와 같은 규칙).
export function sectorWindowOpen(nowMs = Date.now()) {
  const h = new Date(nowMs + 9 * 3600e3).getUTCHours();
  return h >= 8 || h < 1;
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
  return buildSectorFlow(SP500_MEMBERS, quotes, fundMemo.data, SP500_NAMES);
}
