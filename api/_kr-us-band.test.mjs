// 한미 반도체 30분 띠 데이터 — 로빈후드 5분봉 파싱·경계 점 계산(두 종목 필요·체결 없는 30분은 비움)
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { parseRobinhood, bandPoints } from './_kr-us-band.mjs';

const day0 = Date.UTC(2026, 11, 7, 0, 0);          // 2026-12-07 09:00 KST
const at = (m) => new Date(day0 + m * 60000).toISOString();

test('로빈후드 5분봉 — 체결 없는 봉(interpolated)을 빼고 봉 끝 시각으로', () => {
  const r = parseRobinhood({ results: [{ symbol: 'MU', previous_close_price: '727.08', historicals: [
    { begins_at: at(60), close_price: '709.0', interpolated: false },
    { begins_at: at(65), close_price: '709.0', interpolated: true },
  ] }, null] });
  assert.equal(r.MU.base, 727.08);
  assert.deepEqual(r.MU.bars, [[day0 + 65 * 60000, 709]]);
});

test('경계 점 — 두 종목이 다 있어야, 미국은 그 30분 안 체결만, 지금 뒤 경계는 없다', () => {
  const kr = {
    '005930': { base: 100, bars: [{ t: '0900', v: 101 }, { t: '0930', v: 102 }, { t: '1000', v: 99 }] },
    '000660': { base: 200, bars: [{ t: '0900', v: 200 }, { t: '0930', v: 204 }, { t: '1000', v: 198 }] },
  };
  const ms = (m) => day0 + m * 60000;
  const us = {
    MU: { base: 100, bars: [[ms(25), 101], [ms(55), 103]] },          // 09:30 경계 앞 30분에 체결, 10:00 경계 앞에도
    SNDK: { base: 50, bars: [[ms(25), 50.5]] },                        // 10:00 경계 앞 30분엔 체결 없음
  };
  const p = bandPoints(kr, us, day0, ms(65));
  assert.deepEqual(p.kr, [[0, 0.5], [30, 2], [60, -1]]);
  assert.deepEqual(p.us, [[30, 1]]);                                   // 09:00은 체결 없음, 10:00은 SNDK가 없어 평균을 내지 않는다
});
