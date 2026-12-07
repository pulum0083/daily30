// kr-us-semis.js '지금 한미 반도체' 카드 — 판정 문구·30분 칸·등락 기준 회귀 테스트(node:vm으로 실제 파일 로드)
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createContext, runInContext } from 'node:vm';

const sb = { document: { getElementById: () => null, hidden: false, addEventListener() {} }, setInterval() {}, Date, Math, JSON, String, Number };
sb.window = sb;
runInContext(readFileSync(new URL('./kr-us-semis.js', import.meta.url), 'utf8'), createContext(sb));
const k = sb.window.__krus;

test('한 줄 판정 — 같은 방향·반대·보합, 마감 뒤 말투', () => {
  assert.equal(k.sayLine(1.2, 0.8, 'intraday'), '미국 메모리도 같은 방향으로 오르고 있어요');
  assert.equal(k.sayLine(-1.2, -0.3, 'intraday'), '미국 메모리도 같은 방향으로 내리고 있어요');
  assert.equal(k.sayLine(1.2, -0.8, 'intraday'), '한국은 오르는데 미국 메모리는 내리고 있어요');
  assert.equal(k.sayLine(1.2, 0.05, 'intraday'), '한국 메모리가 오르는 동안 미국 메모리는 거의 그대로예요');
  assert.equal(k.sayLine(-0.5, 0.4, 'close'), '한국 메모리는 내려 끝났고, 미국 메모리는 지금 오르고 있어요');
  assert.equal(k.sayLine(null, 0.4, 'intraday'), '');                    // 한쪽이 없으면 문장도 없다
});

test('등락 기준 — 한국 마감 뒤는 오늘 공식 종가 ÷ 전일 공식 종가, 미국은 거래 중일 때만', () => {
  assert.equal(k.krPct({ price: 100, changePct: 1.5 }, '20261207'), 1.5);
  assert.equal(k.krPct({ price: 102, changePct: null, session: 'regular-closed', sessionDate: '20261207', prevSessionClose: 100 }, '20261207'), 2);
  assert.equal(k.krPct({ price: 102, changePct: null, session: 'regular-closed', sessionDate: '20261204', prevSessionClose: 100 }, '20261207'), null);
  assert.equal(k.usPct({ changePct: -2.5, state: 'overnight' }), -2.5);
  assert.equal(k.usPct({ changePct: -2.5, state: 'closed' }), null);   // 어제 종가 등락을 '지금'으로 쓰지 않는다
});

test('평균은 두 종목이 다 있을 때만 — 한 종목이 비면 칸을 비운다', () => {
  const live = { prices: [{ code: '005930', price: 1, changePct: 1 }], us: [{ sym: 'MU.O', changePct: 1, state: 'overnight' }, { sym: 'SNDK.O', changePct: 3, state: 'overnight' }] };
  const m = k.build(live, 'intraday', '20261207');
  assert.equal(m.kr, null);
  assert.equal(m.us, 2);
  assert.equal(m.say, '');
});

test('30분 칸 — 같음·반대·보합·쉼·아직', () => {
  const kr = [[0, 0], [30, 1], [60, 0.5], [90, 1], [120, 1.05], [150, 1.1]];   // 11:00~11:30 한국 +0.05%p → 보합
  const us = [[0, 0], [30, 0.5], [60, 1], [120, 1.1], [150, 1.8]];   // 10:30 경계 점 없음 = 그 30분 체결 없음 → 앞 값을 끌어 쓰지 않는다
  const c = k.bandCells(kr, us, 150);
  assert.deepEqual(Array.from(c.slice(0, 5), (x) => x.st), ['same', 'diff', 'rest', 'rest', 'flat']);
  assert.equal(c[5].st, 'todo');                                       // 아직 안 온 칸
  assert.equal(c.length, 13);
});

test('화면 — 쌍은 두 줄(엔비디아 빼고), 판정 칩은 같음·반대, 설명은 읽는 법으로 접는다(2026-12-07 나안)', () => {
  const live = { prices: [{ code: '005930', price: 1, changePct: 0.26 }, { code: '000660', price: 1, changePct: -0.4 }],
    us: [{ sym: 'MU.O', changePct: -1.72, state: 'overnight' }, { sym: 'SNDK.O', changePct: -1.81, state: 'overnight' }, { sym: 'NVDA.O', changePct: -1.45, state: 'overnight' }] };
  const m = k.build(live, 'intraday', '20261207');
  assert.equal(m.pairs.length, 2);
  const h = k.html(m, 'intraday', k.bandCells([[0, 0], [30, 1]], [[0, 0], [30, 1]], 30));
  assert.ok(!h.includes('NVDA'));
  assert.ok(h.includes('<span class="w diff">반대</span>') && h.includes('<span class="w same">같음</span>'));
  assert.ok(h.includes('<details class="kus-rd"><summary>읽는 법</summary>'));
  assert.ok(h.includes('<span>9시</span>') && h.includes('<span>10</span>'));
});
