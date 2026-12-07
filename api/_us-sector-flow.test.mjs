// _us-sector-flow.mjs '지금 돈은 어디로' — 지금 등락 기준·영역 집계·반도체 분리 회귀 테스트(네트워크 없음)
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { quoteNow, buildSectorFlow, nyMs, sectorWindowOpen, pickTop, tipOf } from './_us-sector-flow.mjs';
import { sectorCacheControl } from './stocks-live.mjs';

// 2026-12-07 13:15 KST 실측 모양(NVDA) — 직전 정규장 마지막 체결은 종가 경매 전 가격이라 쓰지 않는다
const NVDA = {
  symbol: 'NVDA', last_trade_price: '138.630000', venue_last_trade_time: '2026-12-04T20:59:59.998Z',
  last_non_reg_trade_price: '136.630000', venue_last_non_reg_trade_time: '2026-12-07T04:15:04.718Z',
  previous_close: '138.810000', adjusted_previous_close: '138.810000', previous_close_date: '2026-12-04',
};

test('지금 등락 — 직전 종가일 16:00 ET 뒤 체결 중 나중 것 ÷ 직전 종가', () => {
  assert.equal(nyMs('2026-12-04', 16), Date.parse('2026-12-04T21:00:00Z'));   // 겨울 ET = UTC−5
  const r = quoteNow(NVDA);
  assert.equal(Math.round(r.pct * 100) / 100, -1.57);
  // 종가 뒤 체결이 없으면 비운다 — 15:59:59 정규장 마지막 체결로 −0.13%를 만들지 않는다
  assert.equal(quoteNow({ ...NVDA, venue_last_non_reg_trade_time: '2026-12-04T20:30:00Z' }), null);
  // ±25% 넘는 값은 데이터 문제로 본다
  assert.equal(quoteNow({ ...NVDA, last_non_reg_trade_price: '90' }), null);
  // 정규장 중엔 오늘 정규장 체결이 더 나중이다
  const reg = quoteNow({ ...NVDA, last_trade_price: '140', venue_last_trade_time: '2026-12-07T15:00:00Z' });
  assert.equal(Math.round(reg.pct * 100) / 100, 0.86);
});

test('영역 집계 — 거래대금 몫·시총 가중 등락·칸 안 종목, 반도체는 기술에서 떼어 낸다', () => {
  const q = (sym, px, pc = 100) => ({ symbol: sym, last_non_reg_trade_price: String(px), venue_last_non_reg_trade_time: '2026-12-07T04:00:00Z', previous_close: String(pc), previous_close_date: '2026-12-04' });
  const f = (cap, vol, avg, industry = 'X') => ({ market_cap: String(cap), volume: String(vol), average_volume_30_days: String(avg), industry });
  const members = [['NVDA', 'tech'], ['AAPL', 'tech'], ['XOM', 'energy'], ['CVX', 'energy']];
  const quotes = { NVDA: q('NVDA', 98), AAPL: q('AAPL', 101), XOM: q('XOM', 102), CVX: { ...q('CVX', 0), venue_last_non_reg_trade_time: '2026-12-04T20:00:00Z' } };
  const funds = { NVDA: f(300, 6, 6, 'Semiconductors'), AAPL: f(100, 2, 4), XOM: f(30, 1, 1), CVX: f(10, 1, 1) };
  const r = buildSectorFlow(members, quotes, funds);
  assert.equal(r.date, '2026-12-04');
  const by = Object.fromEntries(r.groups.map((g) => [g.key, g]));
  assert.deepEqual(Object.keys(by).sort(), ['energy', 'semi', 'tech']);
  assert.equal(by.semi.name, '반도체');
  assert.equal(by.semi.share, 60);           // 600 / 1000
  assert.equal(by.tech.ratio, 0.5);           // 오늘 200 / 평소 400
  assert.equal(by.semi.now, -2);
  assert.equal(by.energy.now, 2);             // 종가 뒤 체결이 없는 CVX는 가중에서 빠진다
  assert.equal(by.energy.n, 1);
  assert.deepEqual(by.energy.top.map(({ s, now }) => ({ s, now })), [{ s: 'XOM', now: 2 }, { s: 'CVX', now: null }]);   // 시총 순
  assert.equal(by.energy.top[0].t.px, 102);   // 툴팁 정보가 칸 종목에 붙는다
  assert.equal(by.energy.top[1].t.px, undefined);   // 종가 뒤 체결이 없으면 지금 가격을 비운다
  assert.equal(r.groups[0].key, 'semi');      // 거래대금 몫 큰 순
});

test('캐시 — 10분 안 체결이 있으면 60+50초, 아니면 5분', () => {
  const now = Date.parse('2026-12-07T04:20:00Z');
  assert.equal(sectorCacheControl({ latestAt: '2026-12-07T04:15:00Z' }, now), 's-maxage=60, stale-while-revalidate=50');
  assert.equal(sectorCacheControl({ latestAt: '2026-12-05T01:00:00Z' }, now), 's-maxage=300, stale-while-revalidate=60');
  assert.equal(sectorCacheControl(null, now), 's-maxage=300, stale-while-revalidate=60');
});

test('수집 시간 — 한국 08:00 ~ 다음 날 01:00, 01:00~08:00엔 하지 않는다', () => {
  const kst = (h, m) => Date.parse(`2026-12-08T${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}:00+09:00`);
  assert.equal(sectorWindowOpen(kst(0, 59)), true);
  assert.equal(sectorWindowOpen(kst(1, 0)), false);
  assert.equal(sectorWindowOpen(kst(7, 59)), false);
  assert.equal(sectorWindowOpen(kst(8, 0)), true);
  assert.equal(sectorWindowOpen(kst(23, 40)), true);
});

test('칸 안 4종목 — 시총 상위 3 + 거래 1.5배 이상 중 더 들어온 거래대금이 가장 큰 1, 없으면 시총 4위', () => {
  const st = [
    { s: 'AAPL', cap: 500, now: -0.1, vr: 0.8 }, { s: 'MSFT', cap: 400, now: -0.2, vr: 1.0 },
    { s: 'CSCO', cap: 50, now: -0.5, vr: 0.9 }, { s: 'PLTR', cap: 45, now: -1, vr: 0.7 },
    { s: 'ORCL', cap: 44, now: 2.1, vr: 1.84, extra: 900 }, { s: 'ADBE', cap: 20, now: 0.3, vr: 1.6, extra: 100 },
    { s: 'FFIV', cap: 2, now: 1.2, vr: 2.3, extra: 50 },   // 배수는 가장 크지만 더 들어온 돈이 적다
  ];
  assert.deepEqual(pickTop(st), [{ s: 'AAPL', now: -0.1 }, { s: 'MSFT', now: -0.2 }, { s: 'CSCO', now: -0.5 }, { s: 'ORCL', now: 2.1, vr: 1.8 }]);
  // 시총 상위 3 안의 급증은 넷째 칸을 차지하지 않는다
  const calm = st.map((x) => ({ ...x, vr: x.s === 'AAPL' ? 3 : 1 }));
  assert.deepEqual(pickTop(calm).map((x) => x.s), ['AAPL', 'MSFT', 'CSCO', 'PLTR']);
  assert.equal(pickTop(calm)[3].vr, undefined);
});

test('SNDK는 업종과 상관없이 반도체 칸', () => {
  const q = { last_non_reg_trade_price: '101', venue_last_non_reg_trade_time: '2026-12-07T04:00:00Z', previous_close: '100', previous_close_date: '2026-12-04' };
  const f = { market_cap: '10', volume: '1', average_volume_30_days: '1', industry: 'Electronic Computers' };
  const r = buildSectorFlow([['SNDK', 'tech'], ['AAPL', 'tech']], { SNDK: q, AAPL: q }, { SNDK: f, AAPL: f });
  assert.deepEqual(r.groups.map((g) => g.key).sort(), ['semi', 'tech']);
});

test('툴팁 정보 — 이름·지금 체결가·직전 종가·거래량·52주 범위, 없는 값은 뺀다', () => {
  const f = { volume: '56803968', average_volume_30_days: '31559404.5', market_date: '2026-12-04', high_52_weeks: '250.25', high_52_weeks_date: '2026-06-01', low_52_weeks: '96.66', low_52_weeks_date: '2026-12-04' };
  const t = tipOf('NVDA', NVDA, f, quoteNow(NVDA), { NVDA: ['엔비디아', 'Nvidia'] });
  assert.deepEqual(t, {
    ko: '엔비디아', en: 'Nvidia', px: 136.63, at: '2026-12-07T04:15:04.718Z', cl: 138.81, cd: '2026-12-04',
    vol: 56803968, avg: 31559405, md: '2026-12-04', hi: 250.25, hid: '2026-06-01', lo: 96.66, lod: '2026-12-04',
  });
  // 한글명·지금 체결·52주가 없으면 그 키가 없다
  const t2 = tipOf('ZZZ', NVDA, { volume: '1' }, null, {});
  assert.deepEqual(Object.keys(t2).sort(), ['cd', 'cl', 'vol']);
});
