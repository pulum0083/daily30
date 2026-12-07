// us-sector-map.js '지금 돈은 어디로' — 판정 문구·색 단계·'그 밖' 묶기·칸 나누기 회귀 테스트(node:vm으로 실제 파일 로드)
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createContext, runInContext } from 'node:vm';

const sb = { addEventListener() {}, setInterval() {}, setTimeout() {}, clearTimeout() {}, Date, Math, JSON, String, Number };
sb.window = sb;
runInContext(readFileSync(new URL('./us-sector-map.js', import.meta.url), 'utf8'), createContext(sb));
const m = sb.window.__usm;

const G = [
  { key: 'semi', name: '반도체', share: 27.5, now: -1.54, top: [{ s: 'NVDA', now: -1.57 }, { s: 'AVGO', now: -0.99 }, { s: 'MU', now: -2.21 }, { s: 'AMD', now: -2.39 }] },
  { key: 'tech', name: '기술', share: 22, now: -0.27, top: [{ s: 'AAPL', now: -0.07 }] },
  { key: 'stap', name: '필수소비재', share: 4.3, now: 0.01, top: [{ s: 'WMT', now: 0.17 }] },
  { key: 'energy', name: '에너지', share: 2.3, now: 0.13, top: [] },
  { key: 're', name: '부동산', share: 1.4, now: -0.43, top: [] },
];

test('한 줄 판정 — 숫자에서 고정 문구, 받침에 맞는 조사', () => {
  assert.equal(m.say(G), '반도체가 가장 많이 내리고(-1.54%) 에너지는 가장 많이 올라요(+0.13%).');
  assert.equal(m.say([{ name: '기술', now: -0.3 }, { name: '금융', now: -1 }]), '모든 영역이 내리거나 제자리예요. 금융이 가장 많이 밀려요(-1.00%).');
  assert.equal(m.say([{ name: '기술', now: 1 }]), '');
});

test('색 단계 — ±0.25 · ±0.75 · ±1.5% 경계, 0 근처는 회색', () => {
  assert.equal(m.tone(0.02), 't0'); assert.equal(m.tone(0.2), 'u1'); assert.equal(m.tone(-0.5), 'd2');
  assert.equal(m.tone(1.0), 'u3'); assert.equal(m.tone(-1.54), 'd4'); assert.equal(m.tone(null), 't0');
  assert.equal(m.pc(-0.001), '0.00%');   // −0.00%처럼 부호가 붙지 않게
});

test('3% 미만 영역은 \'그 밖\' 하나로', () => {
  const g = m.groupsOf(G);
  assert.deepEqual([...g.map((x) => x.key)], ['semi', 'tech', 'stap', 'etc']);
  assert.equal(Math.round(g[3].share * 10) / 10, 3.7);
  assert.deepEqual([...g[3].etc.map((x) => x.name)], ['에너지', '부동산']);
});

test('칸 나누기 — 넓이가 값에 비례하고 전체를 꽉 채운다', () => {
  const cells = m.squarify([[6, 'a'], [3, 'b'], [1, 'c']], 100, 50);
  const area = cells.reduce((s, c) => s + c[2] * c[3], 0);
  assert.ok(Math.abs(area - 5000) < 1e-6);
  const a = cells.find((c) => c[4] === 'a');
  assert.ok(Math.abs(a[2] * a[3] - 3000) < 1e-6);
});

test('화면 — 날짜 라벨·지도·범례, 영역이 적으면 그리지 않는다', () => {
  const h = m.html({ date: '2026-12-04', groups: G }, 840);
  assert.match(h, /12\/4\(금\) 종가 대비/);
  assert.match(h, /지금 돈은 어디로/);
  assert.match(h, /그 밖 2개 영역/);
  assert.match(h, /NVDA/);
  assert.equal(m.html({ date: '2026-12-04', groups: G.slice(0, 3) }, 840), '');
  assert.equal(m.html(null, 840), '');
});

test('보이는 시간 — 한국 08:00 ~ 다음 날 01:00', () => {
  const kst = (h) => Date.parse(`2026-12-08T${String(h).padStart(2, '0')}:00:00+09:00`);
  assert.equal(m.shownAt(kst(0)), true);
  assert.equal(m.shownAt(kst(1)), false);
  assert.equal(m.shownAt(kst(7)), false);
  assert.equal(m.shownAt(kst(8)), true);
  assert.equal(m.shownAt(kst(23)), true);
});

test('시간대 표시 — 가장 최근 체결의 뉴욕 시각, 10분 넘게 체결이 없으면 빈칸', () => {
  const now = Date.parse('2026-12-07T05:52:00Z');
  assert.equal(m.sessionName('2026-12-07T05:51:58Z', now), '주간거래');            // 00:51 ET
  assert.equal(m.sessionName('2026-12-07T05:30:00Z', now), '');                    // 22분 전
  const at = (iso) => [iso, Date.parse(iso) + 1000];
  assert.equal(m.sessionName(...at('2026-12-07T10:00:00Z')), '프리장');            // 05:00 ET
  assert.equal(m.sessionName(...at('2026-12-07T15:00:00Z')), '정규장');            // 10:00 ET
  assert.equal(m.sessionName(...at('2026-12-07T22:00:00Z')), '애프터장');          // 17:00 ET
  assert.equal(m.sessionName(...at('2026-12-08T01:30:00Z')), '주간거래');          // 20:30 ET
});

test('휴대폰 전용 거래 급증 줄 — 배수가 있는 종목만, 넓은 화면엔 없다', () => {
  const g = [{ key: 'tech', name: '기술', share: 30, now: -0.3, top: [{ s: 'AAPL', now: -0.3 }, { s: 'ORCL', now: -0.9, vr: 1.8 }] },
    ...G.slice(0, 4)];
  const sl = m.surgeList(g);
  assert.match(sl, /평소보다 거래가 몰린 종목/);
  assert.match(sl, /기술 <b>ORCL<\/b> <span class="dn">-0.9%<\/span> · 거래 1.8배/);
  assert.doesNotMatch(sl, /AAPL/);
  assert.equal(m.surgeList(G), '');
  assert.match(m.html({ date: '2026-12-04', groups: g }, 313), /usm-sl/);
  assert.doesNotMatch(m.html({ date: '2026-12-04', groups: g }, 790), /usm-sl/);
});

test('거래 급증 줄 — 배수 큰 순으로 4개만', () => {
  const vrs = [1.8, 2.2, 1.8, 1.6, 1.5, 1.9, 1.5];
  const g = vrs.map((vr, i) => ({ key: 'k' + i, name: '영역' + i, share: 10, now: 0, top: [{ s: 'T' + i, now: 0, vr }] }));
  const names = [...m.surgeList(g).matchAll(/<b>(T\d)<\/b>/g)].map((x) => x[1]);
  assert.deepEqual(names, ['T1', 'T5', 'T0', 'T2']);
});
