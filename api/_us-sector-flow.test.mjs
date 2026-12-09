// _us-sector-flow.mjs '지금 돈은 어디로' — 지금 등락 기준·영역 집계·반도체 분리 회귀 테스트(네트워크 없음)
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { quoteNow, buildSectorFlow, nyMs, sectorWindowOpen, tipOf, hotOf, listOf, groupKey } from './_us-sector-flow.mjs';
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

test('영역 집계 — 거래대금 몫·시총 가중 등락·종목 띠·목록, 반도체는 기술에서 떼어 낸다', () => {
  const q = (sym, px, pc = 100) => ({ symbol: sym, last_non_reg_trade_price: String(px), venue_last_non_reg_trade_time: '2026-12-07T04:00:00Z', previous_close: String(pc), previous_close_date: '2026-12-04' });
  const f = (cap, vol, avg, industry = 'X') => ({ market_cap: String(cap), volume: String(vol), average_volume_30_days: String(avg), industry });
  const members = [['NVDA', 'tech'], ['IBM', 'tech'], ['XOM', 'energy'], ['CVX', 'energy']];
  const quotes = { NVDA: q('NVDA', 98), IBM: q('IBM', 101), XOM: q('XOM', 102), CVX: { ...q('CVX', 0), venue_last_non_reg_trade_time: '2026-12-04T20:00:00Z' } };
  const funds = { NVDA: f(300, 6, 6, 'Semiconductors'), IBM: f(100, 2, 4), XOM: f(30, 1, 1), CVX: f(10, 1, 1) };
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
  assert.equal(by.energy.members, 2);
  assert.deepEqual(by.energy.band, [2]);                 // 띠 — 지금 가격이 있는 종목만
  assert.deepEqual(by.energy.list.map((x) => x.s), ['XOM']);   // 목록 — 지금 가격이 없는 CVX는 빠진다
  assert.equal(by.energy.list[0].t.px, 102);             // 툴팁 정보가 목록 종목에 붙는다
  assert.equal(by.tech.name, 'IT 하드웨어·서비스');
  assert.equal(by.semi.theme, true);
  assert.equal(r.groups[0].key, 'semi');      // 거래대금 몫 큰 순
});

test('캐시 — 10분 안 체결이 있으면 60+50초, 아니면 5분', () => {
  const now = Date.parse('2026-12-07T04:20:00Z');
  assert.equal(sectorCacheControl({ latestAt: '2026-12-07T04:15:00Z' }, now), 's-maxage=60, stale-while-revalidate=50');
  assert.equal(sectorCacheControl({ latestAt: '2026-12-05T01:00:00Z' }, now), 's-maxage=300, stale-while-revalidate=60');
  assert.equal(sectorCacheControl(null, now), 's-maxage=300, stale-while-revalidate=60');
});

test('수집 시간 — 한국 05:30 ~ 다음 날 01:30, 01:30~05:30엔 하지 않는다', () => {
  const kst = (h, m) => Date.parse(`2026-12-08T${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}:00+09:00`);
  assert.equal(sectorWindowOpen(kst(1, 29)), true);
  assert.equal(sectorWindowOpen(kst(1, 30)), false);
  assert.equal(sectorWindowOpen(kst(5, 29)), false);
  assert.equal(sectorWindowOpen(kst(5, 30)), true);
  assert.equal(sectorWindowOpen(kst(12, 0)), true);
  assert.equal(sectorWindowOpen(kst(23, 40)), true);
});

test('테마 — 종목 목록이 먼저, 그다음 업종 반도체, 나머지는 원래 영역', () => {
  assert.equal(groupKey('PANW', 'tech', 'Packaged Software'), 'sec');
  assert.equal(groupKey('FTNT', 'tech', 'Information Technology Services'), 'sec');
  assert.equal(groupKey('AMAT', 'tech', 'Industrial Machinery'), 'semi');   // 장비는 업종이 달라도 반도체
  assert.equal(groupKey('NVDA', 'tech', 'Semiconductors'), 'semi');
  assert.equal(groupKey('GOOGL', 'comm', 'Internet Software/Services'), 'big');
  assert.equal(groupKey('VST', 'util', 'Electric Utilities'), 'ai');
  assert.equal(groupKey('IBM', 'tech', 'Information Technology Services'), 'tech');
});

test('쏠림 — 평균 ±1% 이상, 같은 방향 2% 넘게 3종목 이상이면서 40% 이상', () => {
  assert.equal(hotOf(3.06, [4.1, 3.5, 3.1, 3.1, 2.9, 2.5, 1.7]), 6);   // 2026-12-07 보안
  assert.equal(hotOf(-2.81, [-4.5, -4, -3.6, -3.3, -2.7, -2.5, -2.2, -2.1, -2, -1.9, -1.8, -1, -1, -0.5, -0.3, -0.2, 0, 0.1, 0.2, 0.3, 0.5, -1.5, -1.2]), 0);   // 23종목 중 9개 — 40% 미만
  assert.equal(hotOf(0.8, [3, 3, 3, 3]), 0);    // 평균이 1% 안
  assert.equal(hotOf(2, [3, 2.5, 1]), 0);        // 2종목뿐
  assert.equal(hotOf(null, [3, 3, 3]), 0);
});

test('펼칠 종목 — 묶음 방향으로 큰 순 전부(화면이 앞 12개만 먼저 보인다), 거래 1.5배 이상이면 배수', () => {
  const st = Array.from({ length: 15 }, (_, i) => ({ s: 'S' + i, now: i - 7, vr: i === 0 ? 2.34 : 1 }));
  const up = listOf(st, 1);
  assert.equal(up.length, 15);
  assert.equal(up[0].s, 'S14');
  const dn = listOf(st, -1);
  assert.equal(dn[0].s, 'S0');
  assert.equal(dn[0].vr, 2.3);
  assert.equal(dn[1].vr, undefined);
});

test('SNDK는 업종과 상관없이 반도체 칸', () => {
  const q = { last_non_reg_trade_price: '101', venue_last_non_reg_trade_time: '2026-12-07T04:00:00Z', previous_close: '100', previous_close_date: '2026-12-04' };
  const f = { market_cap: '10', volume: '1', average_volume_30_days: '1', industry: 'Electronic Computers' };
  const r = buildSectorFlow([['SNDK', 'tech'], ['IBM', 'tech']], { SNDK: q, IBM: q }, { SNDK: f, IBM: f });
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

test('대표 ETF — 같은 기준 날짜이고 종가 뒤 체결이 있을 때만 붙인다', () => {
  const q = (sym, px, pc = 100, d = '2026-12-04') => ({ symbol: sym, last_non_reg_trade_price: String(px), venue_last_non_reg_trade_time: '2026-12-07T04:00:00Z', previous_close: String(pc), previous_close_date: d });
  const f = (cap, vol, avg, industry = 'X') => ({ market_cap: String(cap), volume: String(vol), average_volume_30_days: String(avg), industry });
  const members = [['NVDA', 'tech'], ['XOM', 'energy']];
  const quotes = { NVDA: q('NVDA', 98), XOM: q('XOM', 102) };
  const funds = { NVDA: f(300, 6, 6, 'Semiconductors'), XOM: f(30, 1, 1) };
  const r = buildSectorFlow(members, quotes, funds, {}, { SOXX: q('SOXX', 97), XLE: q('XLE', 101, 100, '2026-12-03') });
  const by = Object.fromEntries(r.groups.map((g) => [g.key, g]));
  assert.deepEqual(by.semi.etf, { s: 'SOXX', name: 'iShares 반도체 ETF', now: -3 });
  assert.equal(by.energy.etf, undefined);   // 기준 날짜가 다르면 붙이지 않는다
  assert.equal(buildSectorFlow(members, quotes, funds).groups.find((g) => g.key === 'semi').etf, undefined);
});

// ── 애프터장 기준일 밀림(2026-12-09 점검: 지도 '12/7 종가 대비' vs 박스 12/8 종가 대비) ──
import { rollDate, rollQuotes, _resetCloseMemo } from './_us-sector-flow.mjs';

test('정규장이 끝났는데 기준일이 전날이면 그날로 넘긴다 — 장중 15:59는 넘기지 않는다', () => {
  const q = { previous_close_date: '2026-12-07', venue_last_trade_time: '2026-12-08T20:59:59Z' };   // 15:59:59 ET
  assert.equal(rollDate(q, Date.parse('2026-12-08T22:00:00Z')), '2026-12-08');        // 17:00 ET
  assert.equal(rollDate(q, Date.parse('2026-12-08T20:59:59Z')), null);                // 아직 장중
  assert.equal(rollDate({ previous_close_date: '2026-12-08', venue_last_trade_time: '2026-12-08T20:59:59Z' },
    Date.parse('2026-12-09T01:30:00Z')), null);                                          // 이미 넘어감
});

test('야후 공식 종가로 기준을 바꾸고, 못 구하면 기준을 비운다', async () => {
  _resetCloseMemo();
  const quotes = {
    MU: { symbol: 'MU', previous_close: '678.12', previous_close_date: '2026-12-07', venue_last_trade_time: '2026-12-08T20:59:59Z' },
    'BRK.B': { symbol: 'BRK.B', previous_close: '500', previous_close_date: '2026-12-07', venue_last_trade_time: '2026-12-08T20:59:58Z' },
    AAPL: { symbol: 'AAPL', previous_close: '349.46', previous_close_date: '2026-12-08', venue_last_trade_time: '2026-12-09T01:00:00Z' },
  };
  const ts = Math.floor(Date.parse('2026-12-08T21:00:00Z') / 1000);
  const fake = async (url) => {
    assert.ok(url.includes('spark') && url.includes('MU') && url.includes('BRK-B') && !url.includes('AAPL'));
    return { ok: true, json: async () => ({ MU: { timestamp: [ts], close: [665.15] } }) };
  };
  const n = await rollQuotes(quotes, Date.parse('2026-12-08T22:00:00Z'), fake);
  assert.equal(n, 2);
  assert.equal(quotes.MU.previous_close, '665.15');
  assert.equal(quotes.MU.previous_close_date, '2026-12-08');
  assert.equal(quotes['BRK.B'].previous_close, null);
  assert.equal(quotes.AAPL.previous_close, '349.46');
});
