// 환율 순서 테스트 — 네이버(등락 있음)가 1순위, 토스(전일 값 없음)는 2순위이고 등락을 0으로 지어내지 않는다(2026-12-09 점검)
import test from 'node:test';
import assert from 'node:assert/strict';
import { fetchForex } from './market.mjs';

test('네이버가 되면 네이버 값과 등락', async () => {
  const out = await fetchForex(async () => ({ price: 1323, changePct: 0.27 }), async () => { throw new Error('안 불려야 한다'); });
  assert.deepEqual(out, { price: 1323, changePct: 0.27 });
});

test('네이버가 실패하면 토스 — 등락은 null', async () => {
  const out = await fetchForex(async () => { throw new Error('down'); }, async () => ({ price: 1322.5, changePct: null }));
  assert.equal(out.changePct, null);
});
