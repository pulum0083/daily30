// vs-yesterday.js 렌더·폴링 창 회귀 테스트 — node:vm 샌드박스에서 실제 파일을 로드한다(stocks-home.test.mjs와 같은 방식)
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, existsSync } from 'node:fs';
import { createContext, runInContext } from 'node:vm';

const noop = () => {};
function load(nowMs, tiles, hooks) {
  hooks = hooks || {};
  const root = { hidden: true, innerHTML: '' };
  const FixedDate = class extends Date { constructor(...a) { super(...(a.length ? a : [nowMs])); } static now() { return nowMs; } };
  const sb = {
    document: { getElementById: (id) => (id === 'vs-root' ? root : null), querySelectorAll: () => tiles || [], hidden: hooks.hidden || false, addEventListener: hooks.onDocEvent || noop },
    fetch: hooks.fetch || (() => Promise.reject(new Error('no network'))),
    setInterval: noop, clearInterval: noop, setTimeout: noop, console: { log: noop, warn: noop, error: noop },
    Date: nowMs ? FixedDate : Date, Intl, Math, JSON, String, Number,
  };
  sb.window = sb;
  runInContext(readFileSync(new URL('./vs-yesterday.js', import.meta.url), 'utf8'), createContext(sb));
  return { api: sb.window.__vsIntraday, root, sb };
}
const kst = (s) => Date.parse(s + 'Z') - 9 * 3600 * 1000;

const PAYLOAD = {
  status: 'ok', time: '11:00',
  today: { date: '2026-09-14', label: '9/14(월)' }, prev: { date: '2026-09-11', label: '9/11(금)', rel: '지난 금요일' },
  verdict: { title: '지난 금요일과 비슷해요', sub: '코스피가 같은 시각 기준 거의 같은 자리예요(−0.14%p) · 외국인 누적 순매수는 8,693억 원 적어요', judge: 'same' },
  kospi: { t: -2.56, y: -2.42, diff: -0.14, judge: 'same', curveT: [[0, -2], [120, -2.56]], curveY: [[0, -1.5], [120, -2.42]] },
  flow: { t: { 개인: 22500, 외국인: -20900, 기관: -6453 }, y: { 개인: 17100, 외국인: -12300, 기관: -10600 }, time: '10:58', foreignDiff: -8600, judge: 'weak' },
  leaders: [{ code: '005930', name: '삼성전자', t: -2.89, y: -4.28, diff: 1.39, pxT: 252000, pxY: 257500 }],
  avg: null,
  issues: null, // C2 — 서버 응답은 항상 null(SERVICE_RULES §49)
};

test('ok 응답이면 결론·비교 칸을 그리고 옛 달라진 것 카드는 없다', () => {
  const { api, root } = load(kst('2026-09-14T11:00:00'));
  api.render(PAYLOAD);
  assert.equal(root.hidden, false);
  // '오늘이 약함'(옛 외국인 누적 순매수 칸의 판정 배지)은 F2로 뺐다 — 대신 heroWhy 가격 줄의 '더 낮아요'로 확인한다.
  for (const s of ['지난 금요일 11:00 vs 오늘 11:00', '지난 금요일과 비슷해요', '더 낮아요', '−2.56%']) {
    assert.ok(root.innerHTML.includes(s), `빠짐: ${s}`);
  }
  // 옛 가로 막대 수급 카드는 누가 사는가와 겹쳐 뺐다(2026-09-17).
  assert.ok(!root.innerHTML.includes('달라진 것'));
  assert.ok(!root.innerHTML.includes('vs-flow'));
});

test('이슈는 null이면 이슈 섹션을 그리지 않는다(C2)', () => {
  const { api, root } = load(kst('2026-09-14T11:00:00'));
  api.render(PAYLOAD);
  assert.ok(!root.innerHTML.includes('장중 이슈'));
  assert.ok(!root.innerHTML.includes('vs-chip'));
});

test('주도주 표는 대결판 카드에 없다', () => {
  const { api, root } = load(kst('2026-09-14T11:00:00'));
  api.render(PAYLOAD);
  assert.ok(!root.innerHTML.includes('vs-table'));
  assert.ok(!root.innerHTML.includes('주도주 · 전일 종가 대비'));
});

test('축 라벨 — 09:00·11:00·13:00·15:30을 0·120·240·390분 위치에 절대 배치, 마지막은 오른쪽 정렬(작은 것)', () => {
  const { api, root } = load(kst('2026-09-14T11:00:00'));
  api.render(PAYLOAD);
  const axis = root.innerHTML.match(/<div class="vs-axis">[\s\S]*?<\/div>/)[0];
  assert.match(axis, /left:0%[^>]*>09:00</);
  assert.match(axis, /left:30\.77%[^>]*>11:00</);
  assert.match(axis, /left:61\.54%[^>]*>13:00</);
  assert.match(axis, /right:0[^>]*>15:30</);
});

test('주도주 평균이 없으면 그 칸을 그리지 않는다(§0)', () => {
  const { api, root } = load(kst('2026-09-14T11:00:00'));
  api.render(PAYLOAD);
  assert.ok(!root.innerHTML.includes('주도주 3종목 평균'));
});

test('closed·waiting·실패는 영역을 숨긴다', () => {
  const { api, root } = load(kst('2026-09-14T11:00:00'));
  for (const p of [{ status: 'closed' }, { status: 'waiting' }, null]) {
    root.hidden = false; api.render(p);
    assert.equal(root.hidden, true);
    assert.equal(root.innerHTML, '');
  }
});

test('폴링 창 — 평일 09:00~15:31만', () => {
  assert.equal(load(kst('2026-09-14T08:59:00')).api.shouldPoll(), false);
  assert.equal(load(kst('2026-09-14T09:00:00')).api.shouldPoll(), true);
  assert.equal(load(kst('2026-09-14T15:31:00')).api.shouldPoll(), true);
  assert.equal(load(kst('2026-09-14T15:32:00')).api.shouldPoll(), false);
  assert.equal(load(kst('2026-09-13T11:00:00')).api.shouldPoll(), false);
});

test('곡선 SVG — 두 선을 그린다', () => {
  const svg = load(kst('2026-09-14T11:00:00')).api.chartSvg(PAYLOAD.kospi.curveY, PAYLOAD.kospi.curveT);
  assert.equal((svg.match(/class="vs-line-[ty]\b/g) || []).length, 2);
});

test('마우스 오버 — 가장 가까운 샘플 점의 오늘·어제·차이를 준다(보간 없음)', () => {
  const { api } = load(kst('2026-09-15T09:20:00'));
  const y = [[0, -3.27], [5, -3.17], [10, -3.03], [14, -3.1]];
  const t = [[0, -0.15], [5, -0.89], [10, -0.53], [14, -0.49]];
  const h = api.hoverAt(y, t, 6 / 390);
  assert.equal(h.m, 5);
  assert.equal(h.time, '09:05');
  assert.equal(h.t, -0.89);
  assert.equal(h.y, -3.17);
  assert.equal(h.diff, 2.28);
  const far = api.hoverAt(y, t, 0.9);
  assert.equal(far.m, 14, '곡선이 끝난 오른쪽은 마지막 점에 붙는다');
  assert.equal(far.time, '09:14');
  assert.equal(api.hoverAt([], [], 0.5), null);
});

test('마우스 오버 — 한쪽 곡선에만 있는 점이면 차이를 비운다', () => {
  const h = load(kst('2026-09-15T09:20:00')).api.hoverAt([[0, -1]], [[0, 0.5], [5, 0.7]], 5 / 390);
  assert.equal(h.t, 0.7);
  assert.equal(h.y, null);
  assert.equal(h.diff, null);
});

test('곡선은 말풍선 자리와 함께 그린다(처음엔 숨김)', () => {
  const { api, root } = load(kst('2026-09-14T11:00:00'));
  api.render(PAYLOAD);
  assert.ok(root.innerHTML.includes('class="vs-plot"'));
  assert.ok(/class="vs-tip"[^>]*hidden/.test(root.innerHTML));
});

// ── A안 곡선(2026-09-15) — 차이 색 띠·눈금·선 끝 값·지금 선 ──
const WIDE = { curveT: [[0, 0], [5, -0.2], [120, -0.5]], curveY: [[0, -3], [5, -3.1], [120, -3]] };

test('시안 B — 오늘 곡선과 0%선 사이를 칠한다: 0% 위면 빨강, 아래면 파랑(어제 대비가 아니다)', () => {
  const { api } = load(kst('2026-09-14T11:00:00'));
  // 2026-10-28 실사고 모양 — 오늘이 내내 올랐지만 처음엔 어제보다 낮았다. 옛 H안은 이 구간을 파랗게 칠했다.
  const rose = api.chartSvg([[0, 3.6], [5, 3.9], [10, 3.6]], [[0, 1.97], [5, 2.32], [10, 2.83]]);
  assert.ok(/class="vs-area up"/.test(rose) && !/class="vs-area dn"/.test(rose), '0% 위에서만 움직였는데 파란 면이 생김');
  assert.ok(!rose.includes('vs-band'), '두 곡선 사이 면(H안)이 남음');
  const fell = api.chartSvg(PAYLOAD.kospi.curveY, PAYLOAD.kospi.curveT);
  assert.ok(/class="vs-area dn"/.test(fell) && !/class="vs-area up"/.test(fell));
  assert.ok(/class="vs-line-t dn"/.test(fell), '내리는 날 오늘 선은 파랑');
  assert.ok(/class="vs-line-t up"/.test(rose), '오르는 날 오늘 선은 빨강');
});

test('H안 — 부호가 바뀌면 교차점에서 구간을 나누고, 어제 값이 없는 분에서 끊는다(§0)', () => {
  const { api } = load(kst('2026-09-14T11:00:00'));
  const r = api.bandRuns([[0, 0], [5, 0]], [[0, 1], [5, -1]]);
  assert.equal(JSON.stringify(r.map((x) => x.sg)), '[1,-1]');
  assert.equal(r[0].pts[r[0].pts.length - 1][0], 2.5, '교차점 분');
  const cut = api.bandRuns([[0, 0], [10, 0]], [[0, 1], [5, 1], [10, 1]]);
  assert.equal(cut.length, 0, '가운데 분이 비어 두 점짜리 구간이 안 생긴다');
  assert.ok(api.chartSvg([[0, -1]], [[0, 0], [5, 0.2]]).includes('vs-area up'), '0% 기준 면은 어제 값과 상관없이 그린다');
});

test('차이 막대는 같은 분에 두 값이 모두 있는 점만(§0), 색 없이 회색 진하게·옅게', () => {
  const { api } = load(kst('2026-09-14T11:00:00'));
  assert.equal(JSON.stringify(api.diffPts([[0, -1], [10, 0.2]], [[0, 0.5], [5, 0.7], [10, 0.1]])), '[[0,1.5],[10,-0.1]]');
  const svg = api.diffSvg([[0, -1], [10, 0.2]], [[0, 0.5], [5, 0.7], [10, 0.1]]);
  assert.equal((svg.match(/class="vs-dbar hi"/g) || []).length, 1);
  assert.equal((svg.match(/class="vs-dbar lo"/g) || []).length, 1);
  assert.ok(!/vs-dbar (up|dn)/.test(svg), '차이 막대에 오르내림 색이 남음');
  assert.equal(api.diffSvg([[0, -1]], [[5, 0.2]]), '', '겹치는 분이 없으면 칸째 생략');
});

test('렌더에 차이 막대 칸과 지금 시각 차이 %p를 색 없이 넣는다', () => {
  const { api, root } = load(kst('2026-09-14T11:00:00'));
  api.render(Object.assign({}, PAYLOAD, { kospi: Object.assign({}, PAYLOAD.kospi, WIDE) }));
  const html = root.innerHTML;
  assert.ok(html.includes('class="vs-diffbox"'));
  assert.ok(/vs-diffbox[\s\S]*<b>\+2\.50%p<\/b>/.test(html));
  assert.ok(html.includes('지난 금요일과 차이'), '차이 칸 설명(받침 뒤 과)이 없음');
  assert.ok(html.includes('class="vs-enddot t dn"') && html.includes('class="vs-enddot y"'));
  assert.ok(html.indexOf('vs-diffbox') < html.indexOf('vs-axis'), '시각축은 차이 칸 아래');
});

test('A안 — 장이 남았으면 지금 선·남은 장 음영, 15:30이면 없다', () => {
  const { api } = load(kst('2026-09-14T11:00:00'));
  assert.ok(api.chartSvg(WIDE.curveY, WIDE.curveT).includes('class="vs-rest"'));
  assert.ok(!api.chartSvg([[0, -1], [390, -2]], [[0, 0], [390, 1]]).includes('vs-rest'));
});

test('A안 — 세로 눈금·선 끝 이름을 그리고, 값은 위 세 칸에만 둔다(2026-12-22)', () => {
  const ov = load(kst('2026-09-14T11:00:00')).api.chartOverlay(WIDE.curveY, WIDE.curveT, '어제');
  assert.ok(ov.left.includes('>0%<'));
  for (const s of ['class="vs-end t dn"', '>오늘</span>', '>어제</span>']) assert.ok(ov.right.includes(s), `빠짐: ${s}`);
  assert.ok(!ov.right.replace(/<[^>]+>/g, '').includes('%'), '선 끝에 값이 남음 — 세 칸과 겹친다');
  assert.ok(!ov.plot.includes('vs-gap'), '차이 괄호(옛 A안)가 남음');
  assert.ok(ov.plot.includes('남은 장'));
});

test('A안 — 두 끝 값이 가까우면 괄호를 빼고 라벨끼리 밀어낸다', () => {
  const ov = load(kst('2026-09-14T11:00:00')).api.chartOverlay(PAYLOAD.kospi.curveY, PAYLOAD.kospi.curveT, '지난 금요일');
  assert.ok(!ov.plot.includes('vs-gap'));
  const tops = [...ov.right.matchAll(/top:([\d.]+)%/g)].map((m) => Number(m[1]));
  assert.ok(Math.abs(tops[0] - tops[1]) >= 11.9, `라벨 간격 ${tops}`);
});

test('렌더에 세 칸(오늘·어제 같은 시각·차이)·범례·곡선 상자를 넣는다', () => {
  const { api, root } = load(kst('2026-09-14T11:00:00'));
  api.render(PAYLOAD);
  const html = root.innerHTML;
  assert.ok(html.includes('class="vs-chartbox"'));
  assert.ok(html.includes('0% 위 · 아래'), '0% 기준 면 범례가 없음');
  assert.ok(!html.includes('차이(오늘−'), '옛 차이 범례가 남음');
  for (const s of ['<span class="l">오늘 11:00</span><b class="dn">−2.56%</b>', '지난 금요일 같은 시각', '<b class="y">−2.42%</b>', '−0.14%p', '오늘이 더 낮아요', '지금 값은 맨 위에', '9/11(금)']) {
    assert.ok(html.includes(s), `세 칸에 빠짐: ${s}`);
  }
  assert.ok(html.indexOf('vs-kpis') < html.indexOf('vs-chartbox'), '세 칸은 곡선 위');
});

test('세 칸 — 오늘 코스피 값이 없으면 칸째 뺀다(§0)', () => {
  const { api } = load();
  assert.equal(api.kpiRow({ kospi: { t: null, y: 1 }, prev: { rel: '어제' }, time: '10:00' }), '');
});

test('뒤에서 열린 탭 — 로드 땐 요청하지 않고, 보이는 순간 바로 불러온다', () => {
  const calls = [], handlers = {};
  const hooks = {
    hidden: true,
    onDocEvent: (type, fn) => { handlers[type] = fn; },
    fetch: (url) => { calls.push(url); return Promise.reject(new Error('no network')); },
  };
  const { sb } = load(kst('2026-09-15T11:00:00'), [], hooks);
  assert.equal(calls.length, 0, '숨은 탭에서 요청하면 안 된다');
  assert.equal(typeof handlers.visibilitychange, 'function', 'visibilitychange 미등록');
  sb.document.hidden = false;               // 탭이 보이게 됐다
  handlers.visibilitychange();
  assert.equal(calls.length, 1, '보이는 순간 한 번 불러와야 한다');
  assert.match(calls[0], /vs=intraday/);
  sb.document.hidden = true;                // 다시 가려지면 요청하지 않는다
  handlers.visibilitychange();
  assert.equal(calls.length, 1);
});

test('강도 카드 — 거래량 %·진폭 배수를 크게, 오늘·어제 값을 아래에 적고 판정 뱃지를 단다', () => {
  const { api } = load();
  const html = api.heatCard({ heat: { vol: { t: 152441, y: 116634, diff: 30.7, judge: 'strong' }, amp: { t: 4.93, y: 1.77, diff: 3.16, judge: 'strong' } } });
  for (const s of ['<b>+31%</b>', '<b>2.8배</b>', '152,441천주 · 어제 116,634', '4.93% · 어제 1.77%', '어제보다 뜨거워요']) {
    assert.ok(html.includes(s), `빠짐: ${s} — ` + html);
  }
  assert.ok(!/class="[^"]*\b(up|dn)\b/.test(html), '방향 없는 양(거래량·진폭)에 오르내림 색이 섞임: ' + html);
});

test('강도 판정 — 서버 판정 두 개를 묶어 읽고, 없으면 뱃지를 뺀다', () => {
  const { api } = load();
  assert.equal(api.heatWord('weak', 'weak'), '어제보다 조용해요');
  assert.equal(api.heatWord('same', 'same'), '어제와 비슷해요');
  assert.equal(api.heatWord('strong', 'same'), '거래가 더 붐벼요');
  assert.equal(api.heatWord('same', 'strong'), '더 크게 출렁여요');
  assert.equal(api.heatWord(null, 'weak'), '출렁임이 작아요');
  assert.equal(api.heatWord(null, null), '');
  const html = api.heatCard({ heat: { vol: { t: 1, y: 1, diff: null, judge: null }, amp: { t: 1, y: null, diff: null, judge: null } } });
  assert.ok(!html.includes('vsx-badge'), '판정이 없는데 뱃지가 생김');
});

test('수급 카드 — 판 쪽·산 쪽 막대를 오늘·어제 이 시각 두 줄로, 금액과 기관 구성을 적는다', () => {
  const { api } = load();
  const html = api.flowCard({ flow: { main: { 개인: { t: -17755, y: -9621, turned: false },
    외국인: { t: 7339, y: 3848, turned: false }, 기관: { t: 10365, y: 5226, turned: false } },
    inst: [{ key: '금융투자', t: 6744, y: 3368, turned: false }, { key: '연기금', t: 2356, y: 852, turned: false },
      { key: '기타금융', t: -41, y: 36, turned: true }] } }, 'open', { rel: '어제', etc: { t: 52, y: 546 } });
  for (const s of ['← 판 쪽', '산 쪽 →', '>오늘<', '>어제 이 시각<', '−1.78조', '+7,339억', '+1.04조', '−9,621억',
    '두 막대의 구도가 같고, 오늘 막대가 약 1.9배 길어요.', '기관 안에서는', '기관 합계 <b class="up">+1.04조</b> · 산 곳 2 · 판 곳 1', '어제와 반대로 움직인 곳 · 기타금융']) {
    assert.ok(html.includes(s), `빠짐: ${s} — ` + html);
  }
  assert.ok(!html.includes('기타법인'), '판 쪽·산 쪽 합의 10% 미만인 기타법인은 이름을 적지 않는다');
  // 기관 세부는 기본으로 접고 요약 한 줄(합계 + 가장 많이 산 곳)만 보인다(2026-12-07 다안)
  assert.ok(html.includes('<details class="vsx-instd">'), '기관 세부가 접혀 있지 않음');
  assert.ok(html.includes('금융투자 <b class="up">+6,744억</b>가 가장 많이 샀어요'), html);
  assert.ok(html.includes('data-n="3"'));
});

test('수급 카드 — 기관이 크게 팔고 한 곳만 조금 산 날, 그 한 곳을 100%로 그리지 않는다(2026-10-29)', () => {
  const { api } = load();
  const html = api.flowCard({ flow: { main: { 개인: { t: 5000, y: 1000 }, 외국인: { t: 2000, y: 1000 }, 기관: { t: -7019, y: 3000 } },
    inst: [{ key: '기타금융', t: 96, turned: true }, { key: '금융투자', t: -3914, turned: true }, { key: '연기금', t: -1750, turned: true },
      { key: '투신', t: -1223 }, { key: '보험', t: -140 }, { key: '은행', t: -28 }] } }, 'open', { rel: '어제' });
  assert.ok(!html.includes('100%'), html);
  assert.ok(html.includes('기관 합계 <b class="dn">−7,019억</b> · 산 곳 1 · 판 곳 5'), html);
  // 같은 눈금 — 금융투자(최대)가 50%, 기타금융 +96억은 약 1.23%
  assert.ok(html.includes('right:50%;width:50.00%'), html);
  assert.ok(html.includes('left:50%;width:1.23%'), html);
  assert.ok(html.includes('어제와 반대로 움직인 곳 · 기타금융·연기금·금융투자'), html);
});

test('수급 카드 — 사고판 쪽이 바뀌면 문장이 바뀐다', () => {
  const { api } = load();
  const html = api.flowCard({ flow: { main: { 개인: { t: -9641, y: 5538, turned: true },
    외국인: { t: -13443, y: -12029, turned: false }, 기관: { t: 10502, y: -5890, turned: true } }, inst: [] } }, 'open', { rel: '지난 금요일' });
  assert.ok(html.includes('지난 금요일과 사고판 쪽이 바뀌었고'), html);
  assert.ok(!html.includes('기관 안에서는'), '기관 세부가 없으면 그 칸을 뺀다');
  assert.ok(html.includes('>지난 금요일 이 시각<'), html);
});

test('주도권 카드 — 섹터 대표 3종목 평균을 오늘 등락순 막대로, 순위·이동·코스피 기준선을 그린다', () => {
  const { api } = load();
  const html = api.leadCard({ market: { kosdaq: { t: 3.21 }, kospi200: { t: 7.29 } }, sectors: [
    { key: 'finance', label: '금융', names: ['삼성생명', 'KB금융', '신한지주'], t: 5.66, y: 0.52, rank: 2, prevRank: 7, move: 5, n: 3 },
    { key: 'semicon', label: '반도체', names: ['삼성전자', 'SK하이닉스', '한미반도체'], t: 8.14, y: 5.37, rank: 1, prevRank: 2, move: 1, n: 3 },
    { key: 'ship', label: '조선', names: ['HD현대중공업', '한화오션', '삼성중공업'], t: -0.42, y: 1.2, rank: 3, prevRank: 5, move: -2, n: 3 }] }, { t: 6.53 });
  assert.ok(html.indexOf('반도체') < html.indexOf('금융') && html.indexOf('금융') < html.indexOf('조선'), '오늘 등락순이 아님');
  assert.ok(html.includes('<span class="vsx-rk top">1</span><a class="vsx-sl" href="/stocks/sector/semicon/">반도체</a><small class="up">▲1</small>'), '순위·이동 표시가 없음');
  assert.ok(html.includes('<small class="dn">▼2</small>'));
  assert.ok(html.includes('섹터 대표 3종목 평균'), '평균 정의가 안 드러남');
  assert.ok(html.includes('title="대표 3종목 · 삼성전자 · SK하이닉스 · 한미반도체"'), '대표 종목 이름이 없음');
  assert.ok(html.includes('코스피 +6.53%') && html.includes('코스닥 +3.21%'), '기준선 라벨이 없음');
  assert.ok(/<i class="up" style=[^>]*><\/i><\/div><div class="v up">\+8\.14%/.test(html), '코스피를 넘은 섹터는 진한 빨강');
  assert.ok(html.includes('class="up-l"'), '코스피보다 약한 상승 섹터는 옅은 빨강');
  assert.ok(html.includes('코스피보다 센 섹터는 <b>반도체</b>뿐이에요.'), html);
});

test('주도권 카드 — 순위가 어제와 같으면 –, 어제 순위를 모르면 아무것도 달지 않는다', () => {
  const { api } = load();
  const html = api.leadCard({ sectors: [
    { key: 'power', label: '전력기기', names: [], t: 3.87, y: 4.41, rank: 3, prevRank: 3, move: 0, n: 3 },
    { key: 'bio', label: '바이오', names: [], t: 0.39, y: null, rank: 7, prevRank: null, move: null, n: 3 }] }, { t: 6.53 });
  assert.ok(html.includes('전력기기</a><small class="eq" aria-label="어제와 같은 순위">–</small>'), html);
  assert.ok(html.includes('바이오</a></div>'), '어제 순위가 없는데 표시가 붙음: ' + html);
});

test('주도권 카드 — 섹터 이름은 섹터 페이지로 잇고, 페이지가 없는 키는 글자로 둔다', () => {
  const { api } = load();
  const html = api.leadCard({ sectors: [
    { key: 'bio', label: '바이오', names: [], t: 4.66, rank: 1, n: 3 },
    { key: 'unknown', label: '기타', names: [], t: 1, rank: 2, n: 3 }] }, { t: -4.25 });
  assert.ok(html.includes('<a class="vsx-sl" href="/stocks/sector/bio/">바이오</a>'), html);
  assert.ok(!html.includes('/stocks/sector/unknown/') && html.includes('기타</div>'), html);
  for (const k of ['semicon', 'power', 'defense', 'ship', 'battery', 'auto', 'bio', 'finance'])
    assert.ok(existsSync(new URL(`../stocks/sector/${k}/index.html`, import.meta.url)), `${k} 섹터 페이지가 없다`);
});

test('주도권 카드 — 센 섹터가 절반을 넘으면 약한 쪽을 적는다', () => {
  const { api } = load();
  const sec = (label, t) => ({ key: label, label, names: [], t, y: 0, rank: 1, prevRank: 1, move: 0, n: 3 });
  const html = api.leadCard({ sectors: [sec('반도체', 1), sec('금융', 0.5), sec('조선', -3)] }, { t: -1.8 });
  assert.ok(html.includes('코스피보다 약한 섹터는 <b>조선</b>뿐이에요.'), html);
});

test('축 데이터가 없으면 카드를 그리지 않는다', () => {
  const { api } = load();
  assert.equal(api.heatCard(null), '');
  assert.equal(api.flowCard({ flow: null }), '');
  assert.equal(api.leadCard({ sectors: [] }), '');
});

test('강도·주도권 카드는 데이터가 있으면 코스피 곡선 카드 뒤, 기존 수급 카드 앞 순서로 붙는다', () => {
  const { api, root } = load(kst('2026-09-14T11:00:00'));
  const axes = {
    heat: { vol: { t: 142592, y: 190662, diff: -25.23, judge: 'weak' }, amp: { t: 1.75, y: 1.43, diff: 0.32, judge: 'strong' } },
    market: { kosdaq: { t: -0.12, y: 1.02, diff: -1.14, judge: 'weak' }, kospi200: { t: 1.32, y: -0.70, diff: 2.02, judge: 'strong' } },
    sectors: [{ key: 'semicon', label: '반도체', names: ['삼성전자', 'SK하이닉스', '한미반도체'], t: 1.52, y: -0.47, diff: 1.99, rank: 1, prevRank: 3, move: 2, n: 3 }],
    flow: { main: { 개인: { t: -9641, y: 5538, turned: true }, 외국인: { t: -13443, y: -12029, turned: false }, 기관: { t: 10502, y: -5890, turned: true } },
      inst: [{ key: '금융투자', t: 4226, y: -4336, turned: true }] },
  };
  api.render(Object.assign({}, PAYLOAD, { axes }));
  const html = root.innerHTML;
  const iChart = html.indexOf('코스피 · 전일 종가 대비');
  const iHeat = html.indexOf('얼마나 뜨거운가');
  const iLead = html.indexOf('어디가 이끄나');
  const iFlow = html.indexOf('누가 사는가');
  assert.ok(iChart >= 0 && iHeat > iChart, '강도 카드가 곡선 카드 뒤에 있지 않음');
  assert.ok(iLead > iHeat, '주도권 카드가 강도 카드 뒤에 있지 않음');
  assert.ok(iFlow > iLead, '수급 카드가 주도권 카드 뒤에 있지 않음');
});

test('수급 카드 — 값이 없는 주체·기관 세부는 그리지 않는다(0으로 채우지 않는다)', () => {
  const { api } = load();
  const html = api.flowCard({ flow: { main: { 개인: { t: -1000, y: null }, 외국인: { t: null, y: null }, 기관: { t: 1000, y: null } },
    inst: [{ key: '단독', t: null, y: -1234, turned: null }] } }, 'open', { rel: '어제' });
  assert.ok(!html.includes('어제 이 시각'), '어제 값이 하나도 없는데 어제 막대가 생김');
  assert.ok(!html.includes('외국인'), '값 없는 외국인이 적힘');
  assert.ok(!html.includes('단독'), '값 없는 기관 세부가 적힘');
  assert.ok(!html.includes('구도가'), '어제 막대가 없는데 비교 문장이 생김');
});

test('주도권 카드 — 대표 종목 중 일부가 결측이면 실제 조회된 종목 수를 적는다', () => {
  const { api } = load();
  const html = api.leadCard({ sectors: [{ key: 'auto', label: '자동차', names: ['현대차', '기아'],
    t: -1.2, y: -0.5, diff: -0.7, rank: 2, prevRank: 2, move: 0, n: 2 }] });
  assert.ok(html.includes('<small class="n">2종목</small>') && html.includes('대표 2종목'), 'n=2인데 실제 종목 수가 반영되지 않음: ' + html);
  assert.ok(html.includes('섹터 대표 3종목 평균'), '카드 설명까지 바뀌면 안 됨(고정 문구): ' + html);
});

// ── 시간대별 표시 규칙(§3.2) ──
test('시간대 경계', () => {
  const { api } = load();
  const d = (s) => new Date(kst(s));
  assert.equal(api.slotOf(d('2026-09-16T07:29:00')), 'night');
  assert.equal(api.slotOf(d('2026-09-16T07:30:00')), 'pre');
  assert.equal(api.slotOf(d('2026-09-16T08:59:00')), 'pre');
  assert.equal(api.slotOf(d('2026-09-16T09:30:00')), 'open');
  assert.equal(api.slotOf(d('2026-09-16T15:30:00')), 'open');
  assert.equal(api.slotOf(d('2026-09-16T15:35:00')), 'close');   // early — 카드는 안 그린다
  assert.equal(api.slotOf(d('2026-09-16T17:00:00')), 'close');
  assert.equal(api.slotOf(d('2026-09-16T23:59:00')), 'close');   // 미국 브리핑 발행 여부는 load()가 판정한다
  assert.equal(api.slotOf(d('2026-09-17T00:00:00')), 'night');
  assert.equal(api.slotOf(d('2026-09-19T12:00:00')), 'weekend'); // 토요일
});

test('장 전·밤엔 카드가 없고, 마감 후(미국 브리핑 발행 전)엔 메인 곡선만', () => {
  const { api } = load();
  // cardsFor는 vm 샌드박스의 Array를 반환한다 — 바깥 realm의 assert.deepEqual과 배열 프로토타입이
  // 달라 참조 비교에서 어긋나므로 Array.from으로 이 realm의 배열로 복사해 비교한다.
  assert.deepEqual(Array.from(api.cardsFor('pre')), []);
  assert.deepEqual(Array.from(api.cardsFor('open')), ['hero', 'heat', 'lead', 'flow']);
  assert.deepEqual(Array.from(api.cardsFor('close')), ['hero']);
  assert.deepEqual(Array.from(api.cardsFor('night')), []);
  assert.deepEqual(Array.from(api.cardsFor('weekend')), []);
});

test('엔드포인트 선택 — open은 vs=intraday, close는 vs=close, pre·night·weekend는 호출하지 않는다', () => {
  const { api } = load();
  assert.equal(api.endpointFor('open'), '/api/intraday?vs=intraday');
  assert.equal(api.endpointFor('close'), '/api/intraday?vs=close');
  assert.equal(api.endpointFor('night'), null);
  assert.equal(api.endpointFor('pre'), null);
  assert.equal(api.endpointFor('weekend'), null);
});

test('night 슬롯(자정~)은 아무 카드도 그리지 않는다', () => {
  const { api, root } = load(kst('2026-09-14T20:00:00'));
  api.render(PAYLOAD, 'night');
  assert.equal(root.hidden, true);
  assert.equal(root.innerHTML, '');
});

test('close 슬롯은 메인 곡선만 그린다 — 강도·주도권·수급 카드는 없다', () => {
  const { api, root } = load(kst('2026-09-14T16:10:00'));
  const axes = {
    heat: { vol: { t: 142592, y: 190662, diff: -25.23, judge: 'weak' }, amp: { t: 1.75, y: 1.43, diff: 0.32, judge: 'strong' } },
    market: { kosdaq: { t: -0.12, y: 1.02, diff: -1.14, judge: 'weak' }, kospi200: { t: 1.32, y: -0.70, diff: 2.02, judge: 'strong' } },
    sectors: [{ key: 'semicon', label: '반도체', names: ['삼성전자', 'SK하이닉스', '한미반도체'], t: 1.52, y: -0.47, diff: 1.99, rank: 1, prevRank: 3, move: 2, n: 3 }],
    flow: { main: { 개인: { t: -9641, y: 5538, turned: true }, 외국인: { t: -13443, y: -12029, turned: false }, 기관: { t: 10502, y: -5890, turned: true } },
      inst: [{ key: '금융투자', t: 4226, y: -4336, turned: true }] },
  };
  api.render(Object.assign({}, PAYLOAD, { axes }), 'close');
  const html = root.innerHTML;
  assert.ok(html.includes('class="vs-chartbox"'), '곡선이 없음');
  for (const s of ['얼마나 뜨거운가', '어디가 끄는가', '누가 사는가']) assert.ok(!html.includes(s), `그려짐: ${s}`);
});

test('slot이 pre·weekend면(카드 없음) ok 응답이어도 아무것도 그리지 않는다', () => {
  const { api, root } = load(kst('2026-09-14T11:00:00'));
  api.render(PAYLOAD, 'pre');
  assert.equal(root.hidden, true);
  assert.equal(root.innerHTML, '');
  api.render(PAYLOAD, 'weekend');
  assert.equal(root.hidden, true);
  assert.equal(root.innerHTML, '');
});

test('status가 ok가 아니면 어느 슬롯이든 새 카드를 그리지 않는다', () => {
  const { api, root } = load(kst('2026-09-14T11:00:00'));
  for (const slot of ['open', 'close', 'night']) {
    root.hidden = false; root.innerHTML = 'x';
    api.render({ status: 'closed' }, slot);
    assert.equal(root.hidden, true, slot);
    assert.equal(root.innerHTML, '', slot);
  }
});

test('주도권 카드 — 응답에 코스피가 없으면 그 기준선과 아래 한 줄만 뺀다(지어내지 않는다)', () => {
  const { api } = load();
  const axes = {
    market: { kosdaq: { t: 0.44, y: 0.72, diff: -0.28, judge: 'same' }, kospi200: {} },
    sectors: [{ key: 'semicon', label: '반도체', names: ['삼성전자', 'SK하이닉스', '한미반도체'],
      t: 2.56, y: -0.57, diff: 3.13, rank: 1, prevRank: 3, move: 2, n: 3 }],
  };
  const html = api.leadCard(axes);
  assert.ok(!html.includes('코스피 '), '코스피 데이터가 없는데 기준선이 생김: ' + html);
  assert.ok(!html.includes('코스피보다 센'), '코스피 없이 비교 문장이 생김: ' + html);
  assert.ok(html.includes('코스닥 +0.44%'), '있는 데이터(코스닥)까지 같이 빠짐: ' + html);
});

// ── F2: 결론 카드는 승인 시안대로 근거 4줄(.vsx-why)을 그린다 ──

test('결론 근거 4줄 — 가격·강도·주도권·누가를 그리고, 오늘 코스피 절대값은 다시 적지 않는다(F2)', () => {
  const { api } = load();
  const axes = {
    heat: { vol: { t: 142592, y: 190662, diff: -25.23, judge: 'weak' }, amp: { t: 1.75, y: 1.43, diff: 0.32, judge: 'strong' } },
    sectors: [
      { key: 'semicon', label: '반도체', names: ['삼성전자', 'SK하이닉스', '한미반도체'], t: 1.52, y: -0.47, diff: 1.99, rank: 1, prevRank: 3, move: 2, n: 3 },
      { key: 'battery', label: '2차전지', names: ['LG에너지솔루션', '에코프로비엠', '삼성SDI'], t: -0.30, y: 1.80, diff: -2.10, rank: 4, prevRank: 1, move: -3, n: 3 },
    ],
    flow: { main: { 개인: { t: -9641, y: 5538, turned: true }, 외국인: { t: -13443, y: -12029, turned: false }, 기관: { t: 10502, y: -5890, turned: true } }, inst: [] },
  };
  const d = Object.assign({}, PAYLOAD, { axes });
  const html = api.heroWhy(d, 'open');
  const lis = html.match(/<li>/g) || [];
  assert.equal(lis.length, 4, '근거 줄이 4개가 아님: ' + html);
  assert.ok(html.includes('−2.42%'), '어제 코스피 값(d.kospi.y)이 없음: ' + html);
  assert.ok(html.includes('−0.14%p'), '코스피 차이(d.kospi.diff)가 없음: ' + html);
  assert.ok(!html.includes('−2.56%'), '오늘 코스피 절대값(d.kospi.t)을 다시 적음: ' + html);
  assert.ok(html.includes('반도체'), '주도권 — 오늘 1위(어제 3위)가 안 보임: ' + html);
  assert.ok(html.includes('2차전지'), '주도권 — 어제 1위였던 섹터의 하락이 안 보임: ' + html);
  assert.ok(html.includes('190,662천주'), '강도 — 어제 거래량이 없음: ' + html);
  assert.ok(html.includes('1.75%') && html.includes('1.43%'), '강도 — 오늘·어제 진폭이 없음: ' + html);
  // 계사(이었어요)는 </b> 태그 바깥에 붙는다 — 값 자체는 <b>로 감싸므로 태그를 포함해 확인한다.
  assert.ok(html.includes('5,890억</b>이었어요'), '누가 — 억 단위 계사(이었어요)가 틀림: ' + html);
  assert.ok(html.includes('1.05조'), '누가 — 오늘 기관 순매수가 없음: ' + html);
});

test('결론 근거 — 축 데이터가 일부 없으면 그 줄만 빠진다(F2)', () => {
  const { api } = load();
  const axes = { heat: { vol: { t: 142592, y: 190662, diff: -25.23, judge: 'weak' }, amp: { t: 1.75, y: 1.43, diff: 0.32, judge: 'strong' } } };
  // sectors·flow 없음 — 주도권·누가 줄은 없어야 한다.
  const html = api.heroWhy(Object.assign({}, PAYLOAD, { axes }), 'open');
  assert.ok(html.includes('<span class="k">가격</span>'), '가격 줄이 없음');
  assert.ok(html.includes('<span class="k">강도</span>'), '강도 줄이 없음');
  assert.ok(!html.includes('<span class="k">주도권</span>'), '섹터 데이터가 없는데 주도권 줄이 생김');
  assert.ok(!html.includes('<span class="k">누가</span>'), '수급 데이터가 없는데 누가 줄이 생김');
});

test('결론 근거 — 입력이 하나도 없으면 빈 문자열을 낸다(§0)', () => {
  const { api } = load();
  assert.equal(api.heroWhy({ prev: { rel: '어제' }, kospi: {} }, 'open'), '');
});

test('결론 근거 — close·night 슬롯은 "이 시각"이 아니라 "지난 금요일은"(하루 전체) 표현을 쓴다(F2)', () => {
  const { api } = load();
  const d = Object.assign({}, PAYLOAD);
  assert.ok(api.heroWhy(d, 'open').includes('지난 금요일 이 시각엔'), 'open 표현이 없음');
  assert.ok(api.heroWhy(d, 'close').includes('지난 금요일은'), 'close 표현이 없음(받침 있는 rel 뒤엔 은)');
  assert.ok(!api.heroWhy(d, 'close').includes('금요일는'), 'close인데 받침 뒤 는이 붙음');
  assert.ok(!api.heroWhy(d, 'close').includes('이 시각엔'), 'close인데 이 시각 표현이 남음');
});

test('결론 근거 — close 슬롯에서 받침 없는 rel(어제) 뒤엔 는을 쓴다', () => {
  const { api } = load();
  const d = Object.assign({}, PAYLOAD, { prev: { date: '2026-09-13', label: '9/13(일)', rel: '어제' } });
  assert.ok(api.heroWhy(d, 'close').includes('어제는'), 'close인데 받침 없는 rel 뒤 는이 안 붙음: ' + api.heroWhy(d, 'close'));
});

test('였어요/이었어요 계사 — eok가 내는 조(받침 없음)·억(받침 있음)에 맞춘다', () => {
  const { api } = load();
  assert.equal(api.wasKo('−5,890억'), '이었어요', '억(받침 있음)인데 였어요를 씀');
  assert.equal(api.wasKo('+1.20조'), '였어요', '조(받침 없음)인데 이었어요를 씀');
});

test('josa — 마지막 글자 받침 유무로 이/가·은/는 짝을 고른다', () => {
  const { api } = load();
  assert.equal(api.josa('조선', '이', '가'), '이', '조선(받침 있음)인데 가를 씀');
  assert.equal(api.josa('반도체', '이', '가'), '가', '반도체(받침 없음)인데 이를 씀');
  assert.equal(api.josa('방산', '이', '가'), '이', '방산(받침 있음)인데 가를 씀');
  assert.equal(api.josa('금융', '이', '가'), '이', '금융(받침 있음)인데 가를 씀');
  assert.equal(api.josa('2차전지', '이', '가'), '가', '2차전지(받침 없음)인데 이를 씀');
  assert.equal(api.josa('금요일', '은', '는'), '은', '금요일(받침 있음)인데 는을 씀');
  assert.equal(api.josa('어제', '은', '는'), '는', '어제(받침 없음)인데 은을 씀');
});

test('결론 근거 — 1위가 어제와 같으면 "어제에 이어 1위"로 쓴다', () => {
  const { api } = load();
  const d = Object.assign({}, PAYLOAD, { axes: { sectors: [
    { key: 'semicon', label: '반도체', names: [], t: 1.0, y: 1.0, diff: 0, rank: 1, prevRank: 1, move: 0, n: 3 },
  ] } });
  const html = api.heroWhy(d, 'close');
  assert.ok(html.includes('반도체</b>가 어제에 이어 <b class="up">1위</b>예요'), html);
  assert.ok(!html.includes('1위에서'), html);
});

test('결론 근거 — 주도권 줄의 조사가 받침에 맞는다(조선이·반도체가)', () => {
  const { api } = load();
  // 라벨은 <b>로 감싸므로 조사는 </b> 태그 바깥에 붙는다(위 계사 테스트와 같은 이유).
  const base = { axes: { sectors: [
    { key: 'ship', label: '조선', names: [], t: 1.0, y: -1.0, diff: 2.0, rank: 1, prevRank: 3, move: 2, n: 1 },
  ] } };
  const d1 = Object.assign({}, PAYLOAD, base);
  assert.ok(api.heroWhy(d1, 'open').includes('조선</b>이 어제'), '조선(받침 있음)인데 이가 안 붙음: ' + api.heroWhy(d1, 'open'));

  const base2 = { axes: { sectors: [
    { key: 'semicon', label: '반도체', names: [], t: 1.0, y: -1.0, diff: 2.0, rank: 1, prevRank: 3, move: 2, n: 1 },
  ] } };
  const d2 = Object.assign({}, PAYLOAD, base2);
  assert.ok(api.heroWhy(d2, 'open').includes('반도체</b>가 어제'), '반도체(받침 없음)인데 가가 안 붙음: ' + api.heroWhy(d2, 'open'));
});

test('결론 카드 — 옛 3칸(외국인 누적·주도주 평균)은 없고, 근거 4줄은 마감 후에만 붙는다', () => {
  const { api, root } = load(kst('2026-09-14T11:00:00'));
  api.render(PAYLOAD, 'open');
  assert.ok(!root.innerHTML.includes('<span>외국인 누적 순매수</span>'), '옛 외국인 칸이 남음');
  assert.ok(!root.innerHTML.includes('<span>주도주 3종목 평균</span>'), '옛 주도주 평균 칸이 남음');
  assert.ok(!root.innerHTML.includes('vsx-why'), '장중엔 아래 카드가 같은 내용을 보여주므로 근거 4줄을 빼야 함');
  api.render(PAYLOAD, 'close');
  assert.ok(root.innerHTML.includes('vsx-why'), '마감 후 근거 목록(.vsx-why)이 없음');
});

test('수급 카드 — close·night 슬롯이면 라벨이 "정규장 확정 15:40"으로 바뀐다(F2)', () => {
  const { api } = load();
  const flow = { flow: { main: { 개인: { t: -9641, y: 5538, turned: true } }, inst: [] } };
  assert.ok(!api.flowCard(flow).includes('정규장 확정'), '기본(open)에 마감 라벨이 붙음');
  assert.ok(!api.flowCard(flow, 'open').includes('정규장 확정'), 'open에 마감 라벨이 붙음');
  assert.ok(api.flowCard(flow, 'close').includes('정규장 확정 15:40'), 'close 라벨이 안 바뀜');
  assert.ok(api.flowCard(flow, 'night').includes('정규장 확정 15:40'), 'night 라벨이 안 바뀜');
});

// ── F4: 새 카드 함수는 인라인 static 레이아웃 스타일을 쓰지 않는다 ──

test('강도·주도권·수급 카드는 인라인 grid-template-columns를 쓰지 않는다(F4)', () => {
  const { api } = load();
  const heat = api.heatCard({ heat: { vol: { t: 142592, y: 190662, diff: -25.23, judge: 'weak' }, amp: { t: 1.75, y: 1.43, diff: 0.32, judge: 'strong' } } });
  const lead = api.leadCard({ sectors: [{ key: 'semicon', label: '반도체', names: ['삼성전자', 'SK하이닉스', '한미반도체'],
    t: 1.52, y: -0.47, diff: 1.99, rank: 1, prevRank: 3, move: 2, n: 3 }] });
  const flow = api.flowCard({ flow: { main: { 개인: { t: -9641, y: 5538, turned: true } }, inst: [] } });
  for (const [name, html] of [['heat', heat], ['lead', lead], ['flow', flow]]) {
    assert.ok(html.length > 0, `${name} 카드가 비어 테스트 자체가 무의미함`);
    assert.ok(!/style="[^"]*grid-template-columns/.test(html), `${name} 카드에 인라인 grid-template-columns가 남음: ` + html);
  }
});

// ── F5: 강도 카드는 오늘 값이 둘 다 없으면 카드째 생략한다 ──

test('강도 카드 — 오늘 거래량·진폭이 둘 다 없으면 카드를 통째로 생략한다(F5, §0)', () => {
  const { api } = load();
  const axes = { heat: { vol: { t: null, y: 190662, diff: null, judge: null }, amp: { t: null, y: 1.43, diff: null, judge: null } } };
  assert.equal(api.heatCard(axes), '');
});

test('강도 카드 — 오늘 값이 하나라도 있으면 카드를 그린다(F5 경계)', () => {
  const { api } = load();
  const axes = { heat: { vol: { t: 142592, y: 190662, diff: -25.23, judge: 'weak' }, amp: { t: null, y: 1.43, diff: null, judge: null } } };
  assert.notEqual(api.heatCard(axes), '');
});

test('결론 카드 오른쪽에 ? 버튼을 두고, 설명은 보이는 시간·색 규칙·기준 시각을 담는다', () => {
  const { api, root } = load(kst('2026-09-14T11:00:00'));
  api.render(PAYLOAD, 'open');
  assert.ok(/<p class="vs-eyebrow">[^<]*<button type="button" class="help-q vs-help"/.test(root.innerHTML), '? 버튼이 작은 타이틀 옆에 없음');
  for (const s of ['직전 거래일 같은 시각', '±0.3%p', '빨간색', '파란색', '회색 막대', '오르내림만', '몇 분 늦게', '미국 브리핑 발행 전', '섹터별 대표 종목 바로 위', '미국 브리핑 발행 이후']) {
    assert.ok(api.HELP_HTML.includes(s), `설명에 빠짐: ${s}`);
  }
  assert.equal(api.openHelp(), false, '모달이 없는 페이지에서는 아무것도 하지 않는다');
});

test('제목은 곡선 카드 안에 있고 결론 문장(세 칸과 같은 숫자)은 그리지 않는다(2026-12-22)', () => {
  const { api, root } = load(kst('2026-09-14T11:00:00'));
  for (const slot of ['open', 'close']) {
    api.render(PAYLOAD, slot);
    const h = root.innerHTML;
    assert.ok(h.indexOf('class="vs-card"') < h.indexOf('class="vs-head"') && h.indexOf('class="vs-head"') < h.indexOf('class="vs-kpis"'));
    assert.ok(!h.includes(PAYLOAD.verdict.sub));
  }
});

test('결론 제목 색은 verdict.tone(오늘의 방향)이 있으면 그것을 따른다', () => {
  const { api, root } = load(kst('2026-09-14T11:00:00'));
  api.render(Object.assign({}, PAYLOAD, { verdict: { title: '오르고 있지만 지난 금요일보다 오름폭이 작아요', sub: 's', judge: 'weak', tone: 'up' } }), 'open');
  assert.ok(root.innerHTML.includes('<h2 class="up">오르고 있지만'), '덜 오른 날이 파랑으로 칠해짐');
});

test('응답 전에는 결론·곡선 자리를 먼저 잡는다 — 숫자는 없다(2026-09-22)', () => {
  const { root } = load(kst('2026-09-22T11:00:00'), null, { fetch: () => new Promise(noop) });
  assert.equal(root.hidden, false);
  assert.ok(root.innerHTML.includes('vs-skel'));
  // 빈 카드가 아니라 실제 카드의 부분 모양을 그린다 — 안 그리면 화면엔 흰 여백으로만 보인다(2026-09-23)
  for (const c of ['sk-h2', 'sk-kpis', 'sk-legend', 'sk-chart', 'sk-diff', 'sk-axis']) {
    assert.ok(root.innerHTML.includes(c), `자리 모양 빠짐: ${c}`);
  }
  assert.ok(!root.innerHTML.includes('sk-why'), '장중 카드엔 근거 4줄이 없으니 자리도 없다(2026-10-28)');
  assert.ok(!/\d/.test(root.innerHTML.replace(/<[^>]+>/g, '')), '자리에는 숫자를 넣지 않는다(§0)');
});

test('카드가 없는 시간대(밤)에는 자리도 잡지 않는다', () => {
  const { root } = load(kst('2026-09-22T22:00:00'), null, { fetch: () => new Promise(noop) });
  assert.equal(root.hidden, true);
  assert.equal(root.innerHTML, '');
});

test('응답이 실패하면 자리를 걷고 영역을 숨긴다', async () => {
  const { root } = load(kst('2026-09-22T11:00:00'), null, { fetch: () => Promise.reject(new Error('down')) });
  await new Promise((r) => setImmediate(r));
  assert.equal(root.hidden, true);
  assert.equal(root.innerHTML, '');
});

const LIST = (usState) => ({ slots: { '2026-09-22': { kospi: { state: 'ready' }, us: { state: usState } } } });
function fetchLog(list) {
  const urls = [];
  const fetch = (u) => { urls.push(u); return u.includes('briefings-list') ? Promise.resolve({ ok: true, json: () => list }) : new Promise(noop); };
  return { urls, fetch };
}

test('오늘 미국 브리핑이 발행됐으면 마감 곡선을 숨기고 대결판을 부르지 않는다(2026-09-22)', async () => {
  const f = fetchLog(LIST('ready'));
  const { root } = load(kst('2026-09-22T21:18:00'), null, { fetch: f.fetch });
  await new Promise((r) => setImmediate(r));
  assert.equal(root.hidden, true);
  assert.ok(!f.urls.some((u) => u.includes('vs=close')), f.urls.join());
});

test('미국 브리핑이 아직이면 마감 곡선을 계속 부른다', async () => {
  const f = fetchLog(LIST('pending'));
  const { root } = load(kst('2026-09-22T21:18:00'), null, { fetch: f.fetch });
  await new Promise((r) => setImmediate(r));
  assert.ok(f.urls.some((u) => u.includes('vs=close')));
  assert.ok(root.innerHTML.includes('vs-skel'));
});

test('21:00 전에는 브리핑 목록을 조회하지 않는다', () => {
  const f = fetchLog(LIST('ready'));
  load(kst('2026-09-22T18:00:00'), null, { fetch: f.fetch });
  assert.ok(!f.urls.some((u) => u.includes('briefings-list')));
  assert.ok(f.urls.some((u) => u.includes('vs=close')));
});

test('usPublished — 다른 날짜의 발행은 오늘 발행으로 보지 않는다', () => {
  const { api } = load(kst('2026-09-22T21:18:00'));
  assert.equal(api.usPublished(LIST('ready'), '2026-09-22'), true);
  assert.equal(api.usPublished(LIST('ready'), '2026-09-23'), false);
  assert.equal(api.usPublished(null, '2026-09-22'), false);
});

test('개장이 늦은 날(1/4 10:00) — 10시 전엔 부르지 않고, 1/5 9시대는 까닭을 적는다(§109)', () => {
  const at = (s) => new Date(kst(s));
  const { api, root, sb } = load(kst('2027-01-04T09:30:00'));
  sb.krOpenMinOn = (d) => (d === '2027-01-04' ? 600 : 540);
  assert.equal(api.slotOf(at('2027-01-04T09:30:00')), 'pre');
  assert.equal(api.slotOf(at('2027-01-04T10:00:00')), 'open');
  assert.equal(api.slotOf(at('2027-01-05T09:00:00')), 'open');
  assert.equal(api.shouldPoll(), false);
  api.render({ ...PAYLOAD, time: '09:30', verdict: null, flow: null, leaders: [],
    prev: { date: '2027-01-04', label: '1/4(월)', rel: '어제', openAt: '10:00' },
    kospi: { t: 0.5, y: null, diff: null, judge: null, curveT: [[0, 0.2], [30, 0.5]], curveY: [] } }, 'open');
  assert.equal(root.hidden, false);
  assert.ok(root.innerHTML.includes('어제 장은 10:00에 열렸어요'));
  assert.ok(!/NaN|undefined|null/.test(root.innerHTML));
});
