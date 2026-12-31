// home-hero.js 시간대 판정·카드 회귀 테스트 — node:vm 샌드박스에서 실제 파일을 로드한다(§68)
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createContext, runInContext } from 'node:vm';

const noop = () => {};
function load(hooks = {}) {
  const root = { hidden: true, innerHTML: '' };
  const cl = new Set();
  const home = { classList: { toggle: (c, on) => (on ? cl.add(c) : cl.delete(c)) } };
  const sb = {
    document: { getElementById: (id) => (id === 'home-hero' ? (hooks.noRoot ? null : root) : id === 'home' ? home : null),
                hidden: false, addEventListener: noop },
    location: { search: hooks.search || '' }, URLSearchParams,
    fetch: hooks.fetch || (() => Promise.reject(new Error('no network'))),
    setInterval: noop, console: { log: noop, warn: noop, error: noop }, Date, Math, JSON, String, Number, Promise,
  };
  sb.window = sb;
  runInContext(readFileSync(new URL('./home-hero.js', import.meta.url), 'utf8'), createContext(sb));
  return { api: sb.window.__homeHero, root, cl, sb };
}
const kst = (s) => new Date(Date.parse(s + 'Z') - 9 * 3600 * 1000);
const { api } = load({ noRoot: true });
const slot = (s, o) => { const r = api.homeSlot(kst(s), o); return r.slot + ' ' + r.date; };

test('평일 경계 — 07:29/07:30, 08:59/09:00, 15:30/15:31', () => {
  assert.equal(slot('2026-10-27T07:29:00'), 'evening 2026-10-26');   // 화 07:29 → 월요일 밤 미국 브리핑
  assert.equal(slot('2026-10-27T07:30:00'), 'morning 2026-10-27');
  assert.equal(slot('2026-10-27T08:59:00'), 'morning 2026-10-27');
  assert.equal(slot('2026-10-27T09:00:00'), 'intraday 2026-10-27');
  assert.equal(slot('2026-10-27T15:30:00'), 'intraday 2026-10-27');
  assert.equal(slot('2026-10-27T15:31:00'), 'close 2026-10-27');
});

test('미국 브리핑 발행 전후 — 발행되면 미국 카드', () => {
  const ready = { usReady: (d) => d === '2026-10-27' };
  assert.equal(slot('2026-10-27T21:20:00'), 'close 2026-10-27');
  assert.equal(slot('2026-10-27T21:20:00', ready), 'evening 2026-10-27');
  assert.equal(slot('2026-10-27T23:59:00', ready), 'evening 2026-10-27');
});

test('주말 — 토 07:30 전은 금요일 밤 미국, 그 뒤·일요일·월 07:30 전은 이번 주 정리', () => {
  assert.equal(slot('2026-10-31T07:29:00'), 'evening 2026-10-30');
  assert.equal(slot('2026-10-31T07:30:00'), 'weekend 2026-10-31');
  assert.equal(slot('2026-11-01T12:00:00'), 'weekend 2026-11-01');
  assert.equal(slot('2026-11-02T07:29:00'), 'weekend 2026-11-02');   // 일요일 밤엔 미국 브리핑이 없다
  assert.equal(slot('2026-11-02T07:30:00'), 'morning 2026-11-02');
});

test('한국 휴장일 — 코스피 카드는 빼고 미국 브리핑이 나오면 미국 카드(§13)', () => {
  const hol = { krHoliday: (d) => d === '2026-12-25' };
  assert.equal(slot('2026-12-25T08:00:00', hol), 'weekend 2026-12-25');
  assert.equal(slot('2026-12-25T10:00:00', hol), 'weekend 2026-12-25');
  assert.equal(slot('2026-12-25T21:30:00', { ...hol, usReady: () => true }), 'evening 2026-12-25');
  assert.equal(slot('2026-12-26T07:00:00', hol), 'evening 2026-12-25');  // 휴장일 다음 날 07:30 전(토)
});

const KSNAP = { generated_at: '2026-10-23T07:29:20+09:00',
  prediction: { direction: '하락 우위', up_pct: 7, down_pct: 93, confidence: 82, basis: 'open' },
  todays_view: { view_title: '메타發 AI 투자 공포', dek: '어제 코스피가 <b>-3.52%</b> 급락했어요.<script>x</script>' } };

test('아침 카드 — 스냅샷 그대로, 큰 확률·신뢰도·신뢰 한 줄', () => {
  const h = api.cardMorning(KSNAP, '2026-10-23', '2026-10-23', { basis: 'open', scored: 9, hit: 7, pct: 78 }, { time: '07:29' });
  for (const s of ['오늘 07:29 · 코스피 시초가 예측', '새 브리핑', '↓ 하락 우위', '93%', '신뢰도 82%', '메타發 AI 투자 공포',
                   '<b>-3.52%</b>', '/briefings/2026-10-23/kospi/', '시초가 예측 적중 <b>7/9</b> (78%)', '07:25·16:25·21:15']) assert.ok(h.includes(s), s);
  assert.ok(!h.includes('<script>'), 'dek의 <b> 말고는 이스케이프');
});

test('아침 카드 — 채점 5건 미만이면 신뢰 한 줄 없음, 헤드라인 없으면 카드 없음', () => {
  assert.ok(!api.cardMorning(KSNAP, '2026-10-23', '2026-10-23', { basis: 'open', scored: 4, hit: 4, pct: 100 }).includes('적중'));
  assert.equal(api.cardMorning({ prediction: KSNAP.prediction, todays_view: {} }, '2026-10-23', '2026-10-23'), '');
});

test('마감 카드 — 제목(market_title→reason_title), 아침 예측 채점 칩', () => {
  const sum = { scores: [{ date: '2026-10-23', direction: '하락 우위', open_pct: -2.36, ok: true }] };
  const h = api.cardClose({ reason_title: '장 초반 4% 급락한 코스피, 어떻게 버텼나', generated_at: '2026-10-23T16:32:00+09:00' },
                          '2026-10-23', '2026-10-23', sum);
  for (const s of ['오늘 16:32 · 코스피 마감', '장 초반 4% 급락한 코스피', '📝 아침 시초가 예측 하락 우위', '−2.36%', '✓ 적중', '/briefings/2026-10-23/close/'])
    assert.ok(h.includes(s), s);
  assert.equal(api.morningChip(sum, '2026-10-22'), '');           // 그날 기록이 없으면 칩을 뺀다
});

test('미국 카드 — 큰 쪽 확률·나스닥 체크 칩, 다른 날이면 날짜 표기', () => {
  const us = { generated_at: '2026-10-23T21:17:00+09:00', prediction: { up_pct: 32, down_pct: 68 },
               todays_view: { view_title: '반도체가 먼저 맞았다', dek: '직전 정규장에서…' }, nasdaq_overheat: { gap_pct: 72.4 } };
  const h = api.cardEvening(us, '2026-10-23', '2026-10-24');
  for (const s of ['10/23(금) 21:17 · 미국 시장 브리핑', '↓ 하락 우위', '68%', '반도체가 먼저 맞았다', '나스닥 체크 <b>+72.4%</b> · 🚨 경고', '/briefings/2026-10-23/us/'])
    assert.ok(h.includes(s), s);
  assert.ok(!h.includes('새 브리핑'));
  // 정상(60% 미만)은 칩을 달지 않는다 — 미국 브리핑 페이지와 같다(§65)
  assert.ok(api.nasdaqChip({ gap_pct: 59.9 }) === '' && api.nasdaqChip({ gap_pct: 60 }).includes('⚠️ 주의'));
});

test('오늘 브리핑이 ready가 아니면 옛 날짜로 대체하지 않고 카드를 뺀다', async () => {
  const list = { slots: { '2026-10-26': { kospi: { state: 'pending' } }, '2026-10-23': { kospi: { state: 'ready' } } } };
  const t = load({ search: '?slot=morning&d=2026-10-26',
                   fetch: (u) => Promise.resolve({ ok: true, json: () => Promise.resolve(u.includes('briefings-list') ? list : {}) }) });
  await new Promise((r) => setTimeout(r, 20));
  assert.equal(t.root.hidden, true);
  assert.ok(!t.cl.has('hero-on'));
});

// ── 구조 신호(§68 ⑤) ───────────────────────────────────────────────────
test('구조 신호 — 가장 최근 ready 날짜만, 10일보다 오래되면 뺀다(옛 날짜로 거슬러 가지 않는다)', () => {
  const slots = { '2026-10-23': { us: { state: 'ready' }, kospi: { state: 'ready' } },
                  '2026-10-26': { us: { state: 'pending' }, kospi: { state: 'ready' } } };
  assert.equal(api.latestReady(slots, 'kospi', '2026-10-26'), '2026-10-26');
  assert.equal(api.latestReady(slots, 'us', '2026-10-26'), '2026-10-23');
  assert.equal(api.latestReady(slots, 'us', '2026-11-05'), null);          // 13일 전 발행 — 수집이 멈춘 것으로 본다
  assert.equal(api.latestReady({}, 'us', '2026-10-26'), null);
});

test('장기 신호 · 나스닥 체크 — 단계 알약·설명·미니 게이지, 상세 페이지로 간다, 값이 없으면 줄을 뺀다', () => {
  const ok = api.nasdaqRow({ gap_pct: 48.92 });
  assert.match(ok, /href="\/stocks\/nasdaq-check\/"/);
  assert.match(ok, /\+48\.9%<span class="pill ok">✓ 정상/);
  assert.match(ok, /주의 기준 60%보다 아래예요/);
  assert.match(api.nasdaqRow({ gap_pct: 60 }), /pill caution">⚠️ 주의[\s\S]*주의 구간/);
  assert.match(api.nasdaqRow({ gap_pct: 71.2 }), /pill warn">🚨 경고[\s\S]*경고 구간/);
  assert.equal(api.nasdaqRow(null), '');
  assert.equal(api.nasdaqRow({ gap_pct: null }), '');
});

test('장기 신호 · 나스닥 체크 — 기준일을 적고, 홈 파일과 스냅샷 중 더 최근 것을 쓴다(2026-11-09)', () => {
  assert.match(api.nasdaqRow({ gap_pct: 48.92, asof: '2026-11-06' }, '2026-11-09'), /<em>11\/6\(금\) 종가<\/em>/);
  assert.match(api.nasdaqRow({ gap_pct: 48.96, last_date: '2026-11-05' }, '2026-11-09'), /11\/5\(목\) 종가/);
  assert.equal(api.nasdaqRow({ gap_pct: 48.9, asof: '2026-10-20' }, '2026-11-09'), '');   // 10일 넘게 멈췄으면 뺀다
  const home = { gap_pct: 48.92, asof: '2026-11-06' }, snap = { gap_pct: 48.96, last_date: '2026-11-05' };
  assert.equal(api.pickNasdaq(home, snap), home);
  assert.equal(api.pickNasdaq({ gap_pct: 50, asof: '2026-11-04' }, snap), snap);
  assert.equal(api.pickNasdaq(null, snap), snap);
  assert.equal(api.pickNasdaq(home, null), home);
});

const NBH = { asof: '2026-11-30', peak: '2026-10-06', days: 38, now: -13.32, deep: -19.84, deep_date: '2026-11-20',
  cur: [0, -1.5, -6, -13.32] };
test('장기 신호 · 나스닥 100 베어 마켓 — 지금 고점 대비·고점 뒤 거래일·이번 하락 최저, 기준일, 상세 페이지(2026-12-01)', () => {
  const h = api.ndxRow(NBH, '2026-12-01');
  assert.match(h, /href="\/stocks\/ndx-bear\/"/);
  assert.match(h, /고점에서 20% 빠지면 그다음은\?/);
  assert.match(h, /11\/30\(월\) 종가/);
  assert.match(h, /<span class="lt-v">−13\.3%<\/span>/);
  assert.match(h, /10\/6 고점 뒤 38거래일 · 이번 하락 최저 −19\.8%\(11\/20\)/);
  assert.match(h, /class="lt-g nb"/);
  assert.match(h, /class="bz"/);                                    // −20% 아래 빨간 띠
  assert.doesNotMatch(h, /class="rec"|class="non"/);                // 과거 평균선은 상세 페이지에만
  assert.doesNotMatch(api.ndxRow({ ...NBH, deep: -13.32, deep_date: '2026-11-30' }, '2026-12-01'), /이번 하락 최저/);   // 지금이 최저면 되풀이하지 않는다
  assert.match(api.ndxRow({ ...NBH, days: 0, now: 0, deep: 0, cur: [0] }, '2026-12-01'), /지금이 고점이에요/);
  assert.equal(api.ndxRow(NBH, '2026-12-14'), '');                    // 10일 넘게 멈춘 값
  assert.equal(api.ndxRow(null, '2026-12-01'), '');
});

test('월봉 5개월선(A안) — 최근 달 명단·석 달 칸(칸 하나가 종목 하나), 휴대폰용 짧은 이름, 오래되면 뺀다', () => {
  const m5 = { asof: '2026-12-02', label: '12월', names: ['메리츠금융지주'], streak: 5,
    months: [{ label: '12월', names: ['메리츠금융지주'] }, { label: '11월', names: ['삼성화재', '메리츠금융지주', 'SK이노베이션'] }, { label: '10월', names: ['메리츠금융지주', '삼성화재'] }] };
  const h = api.ma5Row(m5, '2026-12-02');
  assert.match(h, /href="\/stocks\/monthly-ma5\/"/);
  assert.match(h, /<span class="k-l">석 달 넘게 5개월 평균 위에서 마감한 종목<\/span><span class="k-s">석 달 넘게 5개월 평균 위<\/span>/);
  assert.match(h, /<em>12월 명단<\/em>/);
  assert.match(h, /메리츠금융지주<span class="pill nb">5개월째/);
  assert.match(h, /12월 1종목 · 11월 3종목 · 10월 2종목/);
  assert.equal((h.match(/<i><\/i>/g) || []).length, 6);                   // 칸 하나가 종목 하나
  assert.ok(h.indexOf('10월 2</small>') < h.indexOf('12월 1</small>'));    // 그래프는 오래된 달부터
  assert.match(h, /class="c now"[^>]*title="12월/);
  assert.match(api.ma5Row({ ...m5, names: ['가', '나'] }, '2026-12-02'), /가 외 1종목/);
  assert.equal(api.ma5Row(m5, '2026-12-14'), '');                         // 10일 넘게 멈춘 값
  assert.equal(api.ma5Row({ ...m5, names: [] }, '2026-12-02'), '');
  assert.equal(api.ma5Row(null, '2026-12-02'), '');
});

// ── 중간선거 해 비교(2026-11-15) ──────────────────────────────────────
const MT = { asof: '2026-11-13', years: [2018, 2026], now: 10.46, same: { date: '2018-11-13', pct: 1.82 }, ups: 19, n_mid: 19,
  a: [[1, 0.5], [100, 5], [365, -6.2], [729, 20.8]], b: [[1, 0.2], [100, 8], [316, 10.46]] };
test('장기 신호 · 중간선거 해 비교 — 2026 연초 대비·2018년 같은 날·19번 모두 오름, 두 선 그래프', () => {
  const h = api.midtermRow(MT, '2026-11-15');
  assert.match(h, /href="\/stocks\/midterm-2018\/"/);
  assert.match(h, /트럼프 1기 중간선거 뒤와 닮았을까\?/);              // 상세 페이지 타이틀과 같은 이름(2026-11-15)
  assert.match(h, /11\/13\(금\) 종가/);
  assert.match(h, /\+10\.5%<small>2018년 같은 날 \+1\.8%<\/small>/);
  assert.match(h, /1950년 이후 19번 모두 올랐어요/);
  assert.match(h, /class="p18"/);
  assert.match(api.midtermRow({ ...MT, ups: 17 }, '2026-11-15'), /19번 중 17번 올랐어요/);
  assert.equal(api.midtermRow(MT, '2026-11-30'), '');               // 10일 넘게 멈춘 값
  assert.equal(api.midtermRow(null, '2026-11-15'), '');
});

test('장기 신호 블록 — 나스닥 100 베어 마켓 → 나스닥 체크 → 중간선거 → 월봉 순, 트럼프 1기 vs 2기 없음, S&P 500 200일선 없음, 코스피 체크 없음, 주간 리포트 링크, 줄이 없으면 블록째 뺀다', () => {
  const m5 = { asof: '2026-11-06', label: '11월', names: ['삼성화재'], streak: 6, months: [{ label: '11월', names: ['삼성화재'] }] };
  const h = api.structHtml({ gap_pct: 48.9 }, { ...NBH, asof: '2026-11-06' }, m5, '2026-11-08', { ...MT, asof: '2026-11-06' });
  const at = (s) => h.indexOf(s);
  assert.ok(at('나스닥 100 ·') < at('나스닥 체크') && at('나스닥 체크') < at('트럼프 1기 중간선거') && at('트럼프 1기 중간선거') < at('석 달 넘게 5개월 평균'));
  assert.match(h, /장기 신호/);
  assert.match(h, /07:30 갱신/);
  assert.match(h, /href="\/weekly\/">주간 장기 리포트 ›/);
  assert.doesNotMatch(h, /구조 신호|200일선|sp500-200|코스피 체크|kospi-check|trump-terms|1기 vs 2기/);
  assert.equal(api.structHtml(null, null, null, '2026-11-08'), '');
  assert.doesNotMatch(api.structHtml({ gap_pct: 48.9 }, null, null, '2026-11-08'), /ndx-bear/);
});

// ── 주말 카드(§68 ⑥) ───────────────────────────────────────────────────
const SUM = {
  kospi_days: [
    { date: '2026-10-16', close: 5668.0, pct: 0.5, open_pct: 0.1 },
    { date: '2026-10-19', close: 5767.8, pct: 1.76, open_pct: 0.4 },
    { date: '2026-10-20', close: 5552.7, pct: -3.73, open_pct: -1.0 },
    { date: '2026-10-21', close: 5735.66, pct: 3.29, open_pct: 1.2 },
    { date: '2026-10-22', close: 5533.77, pct: -3.52, open_pct: -1.14 },
    { date: '2026-10-23', close: 5550.3, pct: 0.3, open_pct: -2.36 }],
  scores: [{ date: '2026-10-16', ok: true }, { date: '2026-10-22', ok: false }, { date: '2026-10-23', ok: true }],
  sectors_week: [{ key: 'ship', label: '조선', pct: 4.12, n: 5 }, { key: 'bio', label: '바이오', pct: -1 }],
};

test('주말 카드 — 계단 그림·헤드라인(시작→끝 종가·가장 큰 하루), 주간 등락·이번 주 예측 성적·가장 강한 섹터', () => {
  const h = api.cardWeekend(SUM, '2026-10-24', '2026-10-24', false);
  assert.match(h, /이번 주 정리 · 10\/19~10\/23/);
  assert.match(h, />주말</);
  assert.match(h, /5,668 → 5,550, 화요일 하루에 <span class="dn">−215p<\/span>/);   // 5552.7 − 5767.8
  assert.doesNotMatch(h, /\+1\.76% → −3\.73%/);                                   // 옛 화살표 나열 문장은 없다
  assert.match(h, /<div class="hh-steps"[^>]*><div class="st-plot"/);
  assert.match(h, /<b class="dn">−2\.08%<\/b>/);                         // 5550.3 / 5668 - 1
  assert.match(h, /5,668 → 5,550/);
  assert.match(h, /<b>1\/2<\/b>/);                                       // 10/16은 지난 주라 빠진다
  assert.match(h, /조선/);
  assert.match(h, /5거래일 중 3일 오르고 2일 내려/);
  assert.match(h, /href="\/briefings\/"/);
});

// 미국 지수 요일 계단(2026-11-09) — 주간 장기 리포트 data.json의 idx를 읽는다
const WK = { end: '2026-10-23', monday: '2026-10-19', idx: {
  '^GSPC': [['2026-10-16', 100], ['2026-10-19', 101], ['2026-10-20', 99.99], ['2026-10-22', 98], ['2026-10-23', 99]],   // 10/21 휴장
  '^SOX': [['2026-10-16', 100], ['2026-10-23', 90]] } };

test('주말 카드 — 주간 리포트가 있으면 미국 지수 요일 계단과 리포트 링크가 붙는다', () => {
  const h = api.cardWeekend(SUM, '2026-10-24', '2026-10-24', false, WK);
  assert.match(h, /미국 지수 · 이번 주/);
  assert.ok(h.indexOf('st-plot') < h.indexOf('uwk-r'));                  // 코스피 그림이 먼저
  assert.match(h, /S&amp;P 500|S&P 500/);
  assert.match(h, /휴장/);                                               // 수요일 칸
  assert.match(h, /href="\/weekly\/2026-10-23\/"/);
  assert.match(h, /반도체\(SOX\)[\s\S]*−10\.00%/);                     // SOX는 금요일 하루만 있어도 주간 등락
  assert.doesNotMatch(api.cardWeekend(SUM, '2026-10-24', '2026-10-24', false, null), /uwk/);   // 리포트 전엔 코스피만
  assert.doesNotMatch(api.cardWeekend(SUM, '2026-10-24', '2026-10-24', false, { ...WK, monday: '2026-10-12' }), /uwk/);   // 다른 주면 붙이지 않는다
});

test('주말 카드 — 휴장 표기, 지난 주 요약이면·직전 주 종가가 없으면 카드 없음', () => {
  assert.match(api.cardWeekend(SUM, '2026-10-26', '2026-10-26', true), />휴장</);
  assert.equal(api.cardWeekend(SUM, '2026-11-02', '2026-11-02', false), '');   // 10일 지난 요약
  const noPrev = { kospi_days: SUM.kospi_days.slice(1) };
  assert.equal(api.cardWeekend(noPrev, '2026-10-24', '2026-10-24', false), '');
  assert.equal(api.cardWeekend(null, '2026-10-24', '2026-10-24', false), '');
});

test('주말 계단 그림 — 지난주 종가·요일 막대 5개·이번 주 종가, 막대 색은 그날 오르내림', () => {
  const week = SUM.kospi_days.slice(1), prev = SUM.kospi_days[0];
  const svg = api.weekSteps(prev, week);
  assert.equal((svg.match(/class="st-b /g) || []).length, 5);
  assert.equal((svg.match(/class="st-b up"/g) || []).length, 3);
  assert.equal((svg.match(/class="st-b dn"/g) || []).length, 2);
  assert.match(svg, /<b>지난주<\/b>/);
  assert.match(svg, /<b>이번 주<\/b>/);
  assert.match(svg, />5,668<\/span>/);
  assert.match(svg, />5,550<\/span>/);
  assert.match(svg, /class="st-p dn u"[^>]*>−3\.73%</);
  assert.match(svg, /<b>월<\/b>.*<b>금<\/b>/);
  assert.doesNotMatch(svg, /<svg/);                       // SVG는 PC 폭에서 글자까지 커진다
  // 휴장으로 거래일이 적은 주도 그 수만큼만 그린다
  assert.equal((api.weekSteps(prev, week.slice(0, 3)).match(/class="st-b /g) || []).length, 3);
});

test('주말 헤드라인 — 첫날이 가장 크면 지난주 종가 대비 포인트', () => {
  const prev = { date: '2026-10-23', close: 5550.3 };
  const week = [{ date: '2026-10-26', close: 5469.47, pct: -1.46 }, { date: '2026-10-27', close: 5490, pct: 0.38 }];
  assert.equal(api.weekStepHead(prev, week), '5,550 → 5,490, 월요일 하루에 <span class="dn">−81p</span>');
});

// 시장 전망(2026-12-21) — 실적 발표 자리, 장기 신호와 같은 줄 형식. 10일 넘게 멈추면 블록째 뺀다
const VR = { id: 'bill-ackman', name: '빌 애크먼', url: '/views/bill-ackman/', said: '2026-12-16', where: 'X(트위터) 글',
  quote: '주식들이 말도 안 되게 싸다', index_name: 'S&P 500', since: 4.69, past_days: [3, 8, 1],
  spark: [6000, 5800, 6200, 6100], marks: [{ i: 1, kind: 'buy' }, { i: 3, kind: 'warn' }] };
test('시장 전망 줄 — 링크·발언·그 뒤 등락·바닥까지 걸린 날·점', () => {
  const h = api.viewsRow(VR, '2026-12-18');
  assert.match(h, /href="\/views\/bill-ackman\/"/);
  assert.match(h, /빌 애크먼 · 12\/16\(수\) X\(트위터\) 글/);
  assert.match(h, /<em>12\/18\(금\) 종가<\/em>/);
  assert.match(h, /lt-tt">“주식들이 말도 안 되게 싸다”</);
  assert.match(h, /그 뒤 S&amp;P 500 <b class="up">\+4\.7%<\/b>/);
  assert.match(h, /지난 ‘싸다’ 3번은 바닥까지 3·8·1거래일/);
  assert.equal((h.match(/<i class="(buy|warn)"/g) || []).length, 2);
  assert.equal(api.viewsRow({ ...VR, quote: '' }, '2026-12-18'), '');
  assert.equal(api.viewsRow({ ...VR, since: null }, '2026-12-18'), '');
});
test('시장 전망 블록 — 다음 차례 줄, 오래되면 비운다', () => {
  const d = { asof: '2026-12-18', next: '2027년 전망 — 모아 볼 예정', rows: [VR] };
  const h = api.viewsHtml(d, '2026-12-21');
  assert.match(h, /🧭<\/span>시장 전망/);
  assert.match(h, /vw-next"><span>다음 차례<\/span>2027년 전망/);
  assert.notEqual(api.viewsHtml(d, '2026-12-28'), '');
  assert.equal(api.viewsHtml(d, '2026-12-29'), '');
  assert.equal(api.viewsHtml({ ...d, rows: [] }, '2026-12-21'), '');
  assert.equal(api.viewsHtml(null, '2026-12-21'), '');
});
const SR = { type: 'street', url: '/views/wall-street-2027/', k: '월가 20곳 · 2027년 S&P 500 목표치', title: '20곳 중 19곳이 “2027년도 오른다”',
  median: 8450, since: 14.98, past: 17, past_up: 17, now: 1.75, bins: [1, 0, 0, 1, 1, 1, 5, 4, 3, 2, 2] };
test('월가 목표치 줄 — 가운데값·지난 예상·점 20개, 사람 줄과 섞여도 각자 그린다', () => {
  const h = api.streetRow(SR, '2026-12-21');
  assert.match(h, /href="\/views\/wall-street-2027\/"/);
  assert.match(h, /가운데값 8,450, 지금보다 <b class="up">\+15\.0%<\/b> · 지난 17번도 모두 오른다고 했어요/);
  assert.equal((h.match(/<circle/g) || []).length, 20);
  assert.equal((h.match(/#5D97F1/g) || []).length, 1);
  assert.match(api.streetRow({ ...SR, past_up: 16 }, '2026-12-21'), /지난 17번 중 16번 오른다고/);
  assert.equal(api.streetRow({ ...SR, bins: [] }, '2026-12-21'), '');
  const all = api.viewsHtml({ asof: '2026-12-21', rows: [SR, VR] }, '2026-12-22');
  assert.ok(all.indexOf('wall-street-2027') < all.indexOf('bill-ackman') && all.indexOf('bill-ackman') > 0);
});

// 산타랠리와 7,428(2026-12-24) — 지금 지수를 크게 보이고, 넘으면 점선 이름표를 아래로 내린다
const LR = { type: 'line', url: '/views/santa-7428/', asof: '2026-12-23', k: '산타랠리와 7,428 · 1분기 S&P 500', title: '산타는 1분기를 모른다, 볼 선은 7,428',
  now: 7378.44, level: 7428, note: '7,428까지 0.7% 남음 · 산타 구간 오늘 밤 시작', spark: [7652, 7819, 6910, 7401, 6893, 7378] };
test('산타랠리 줄 — 지금 지수·남은 폭·점선, 자기 기준일', () => {
  const h = api.lineRow(LR);
  assert.match(h, /href="\/views\/santa-7428\/"/);
  assert.match(h, /<em>12\/23\(수\) 종가<\/em>/);
  assert.match(h, /지금은 <b class="nowv">7,378<\/b> · 7,428까지 0\.7% 남음 · 산타 구간 오늘 밤 시작/);
  assert.match(h, /<b class="" style="top:[\d.]+%">7,428<\/b>/);
  assert.match(api.lineRow({ ...LR, now: 7450 }), /<b class="below"/);
  assert.equal(api.lineRow({ ...LR, spark: [7378] }), '');
  assert.equal(api.lineRow({ ...LR, now: null }), '');
  const all = api.viewsHtml({ asof: '2026-12-23', rows: [LR, SR, VR] }, '2026-12-24');
  assert.ok(all.indexOf('santa-7428') < all.indexOf('wall-street-2027'));
});

test('모건스탠리 반도체 경고 줄 — 색 점 셋과 자기 기준일, 값이 없으면 뺀다', () => {
  const r = { type: 'call', url: '/views/ms-memory-winter/', asof: '2026-12-23', k: '모건스탠리 · 반도체 경고 세 번', title: '첫 겨울은 늦게 왔고', pre: '2026년 7월 경고 뒤 SK하이닉스',
              since: -49.8, note: '11월 목표가 160만원, 주가 117.7만원', spark: [11.5, 12, 14], marks: [{ i: 0, c: '#475569' }, { i: 2, c: '#7C3AED' }, { i: 1, c: 'red;x' }] };
  const h = api.callRow(r);
  assert.match(h, /12\/23\(수\) 종가/);
  assert.match(h, /<b class="dn">−49\.8%<\/b>/);
  assert.equal((h.match(/<i style=/g) || []).length, 2);
  assert.equal(api.callRow({ ...r, since: null }), '');
  assert.match(api.viewsHtml({ asof: '2026-12-23', rows: [r] }, '2026-12-24'), /첫 겨울은 늦게 왔고/);
});

test('개장이 늦은 날(1/4 10:00) — 9시대는 아침 카드', () => {
  const o = { openMin: (d) => (d === '2027-01-04' ? 600 : 540) };
  assert.equal(slot('2027-01-04T09:59:00', o), 'morning 2027-01-04');
  assert.equal(slot('2027-01-04T10:00:00', o), 'intraday 2027-01-04');
  assert.equal(slot('2027-01-05T09:00:00', o), 'intraday 2027-01-05');
});
