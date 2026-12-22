// 특이 신호 행의 존재-게이트 회귀 테스트 — 상세 페이지가 있는 종목만 링크한다(§36)
//
// 신호 스캔 유니버스는 46종목이고 상세 페이지는 3종목뿐이다. 전부 <a>로 그리면 대부분의
// 클릭이 막다른 길이 되므로, 페이지가 없는 종목은 링크가 아닌 <div>로 그리고 화살표도 뺀다.
// sector-screen.test.mjs와 같은 node:vm 패턴 — 프로덕션 파일을 그대로 실행해 훅을 꺼낸다.
//
// 실행: node --test web/assets/sig-home-link.test.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createContext, runInContext } from 'node:vm';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const HERE = dirname(fileURLToPath(import.meta.url));
const noop = () => {};

function mkEl() {
  const e = {
    classList:{add:noop,remove:noop,toggle:noop,contains:()=>false},
    dataset:{}, style:{}, children:[], innerHTML:'', textContent:'', hidden:false,
    addEventListener:noop, removeEventListener:noop, appendChild:noop, insertBefore:noop,
    setAttribute:noop, getAttribute:()=>null, remove:noop, focus:noop,
    closest:()=>null, contains:()=>false,
    getBoundingClientRect:()=>({top:0,left:0,width:0,height:0}),
    querySelector:()=>null, querySelectorAll:()=>[],
  };
  e.parentNode = {insertBefore:noop, removeChild:noop, appendChild:noop};
  return e;
}

function load() {
  const win = {
    location:{pathname:'/stocks/', hash:'', href:'https://x/stocks/'},
    addEventListener:noop, removeEventListener:noop,
    setInterval:()=>0, clearInterval:noop, setTimeout:()=>0, clearTimeout:noop,
    fetch:()=>Promise.reject(new Error('no network in test')),
    matchMedia:()=>({matches:false, addEventListener:noop}),
    sessionStorage:{getItem:()=>null, setItem:noop},
    localStorage:{getItem:()=>null, setItem:noop},
    Intl, Date, Math, JSON, console:{log:noop, warn:noop, error:noop},
    navigator:{userAgent:'node'},
    history:{pushState:noop, replaceState:noop},
    document:{
      readyState:'complete',
      getElementById:()=>mkEl(), querySelector:()=>mkEl(), querySelectorAll:()=>[],
      createElement:()=>mkEl(), addEventListener:noop,
      body:mkEl(), documentElement:mkEl(), head:mkEl(),
    },
  };
  win.window = win;
  const ctx = createContext(win);
  try { runInContext(readFileSync(join(HERE,'stocks-home.js'),'utf8'), ctx); } catch { /* 로드 시 DOM 접근 실패 무시 — 훅만 필요 */ }
  win.__sigHome.__win = win;
  return win.__sigHome;
}

const sig = (code) => ({code, name:'테스트', sector:'반도체', pct:3.2, dir:'up', badges:['거래량 급증'], why:'왜'});

test('모든 종목을 섹터 페이지로 보낸다 — 종목 상세 페이지는 없다(2026-10-26 제거)', () => {
  const { sigItemHtml } = load();
  // 예전에 상세 페이지가 있던 3종목(005930·000660·005380)도 이제 섹터 페이지로 간다.
  for (const code of ['005930', '000660', '005380', '042700', '000270', '035420', '068270']) {
    const hero = sigItemHtml(sig(code), 0);
    const row  = sigItemHtml(sig(code), 1);
    assert.match(hero, /^<a class="sig-hero is-sector" href="\/stocks\/sector\/semicon\/"/, `${code} 히어로가 섹터 링크여야 한다`);
    assert.match(row,  /^<a class="sig-row is-sector" href="\/stocks\/sector\/semicon\/"/,  `${code} 행이 섹터 링크여야 한다`);
    assert.ok(!hero.includes('goStock') && !hero.includes(`/stocks/${code}/`), '상세 페이지 링크가 남으면 안 된다');
    assert.ok(row.includes('반도체 보기 →'));
  }
});

test('섹터를 모르면 예전처럼 막는다', () => {
  const { sigItemHtml } = load();
  const row = sigItemHtml({ ...sig('042700'), sector: '기타' }, 1);
  assert.match(row, /^<div class="sig-row is-nolink"/);
});

test('닫는 태그가 여는 태그와 일치한다', () => {
  const { sigItemHtml } = load();
  assert.ok(sigItemHtml(sig('005930'), 0).endsWith('</a>'));
  assert.ok(sigItemHtml(sig('042700'), 0).endsWith('</a>'));
  assert.ok(sigItemHtml(sig('005930'), 2).endsWith('</a>'));
  assert.ok(sigItemHtml({ ...sig('042700'), sector: '기타' }, 2).endsWith('</div>'));
});

test('홈은 상승률순 위 3개만(2026-10-27)', () => {
  const { SIG_HOME_N, sigByRise } = load();
  assert.equal(SIG_HOME_N, 3);
  const list = [{ code: 'a', pct: -2 }, { code: 'b', pct: 5.1 }, { code: 'c', pct: 0.4 }, { code: 'd', pct: 9 }];
  assert.deepEqual(Array.from(sigByRise(list), (s) => s.code), ['d', 'b', 'c', 'a']);
  assert.equal(list[0].code, 'a', '원본 배열은 건드리지 않는다');
});


test('섹터 막대 — 등락 큰 순, 섹터 페이지 링크, 0을 가운데 둔 막대(§68 ③)', () => {
  const { sectorBarsHtml } = load().__win.__sectorBars;
  const html = sectorBarsHtml([
    { key: 'semicon', label: '반도체', avg: -1.2 }, { key: 'defense', label: '방산', avg: 2.4 }, { key: 'bio', label: '바이오', avg: NaN },
  ]);
  assert.ok(html.indexOf('방산') < html.indexOf('반도체'), '등락 큰 순');
  assert.ok(html.includes('href="/stocks/sector/defense/"') && html.includes('href="/stocks/sector/semicon/"'));
  assert.ok(!html.includes('바이오'), '값이 없는 섹터는 그리지 않는다');
  assert.ok(html.includes('width:50.0%;left:50%') && html.includes('width:25.0%;right:50%'));
  assert.ok(html.includes('+2.40%') && html.includes('−1.20%'));
  assert.equal(sectorBarsHtml([]), '');
});

// 장 마감 뒤 섹터 막대 — 스냅샷(어제 종가)이 아직 안 바뀐 구간에도 /api/signals가 주는 오늘 공식 종가 값을 쓴다(2026-10-29).
// 예전엔 15:30~16:31 동안 어제 스냅샷만 그려 장이 끝났는데 어제 막대가 보였다.
async function loadAt(isoUtc, { snapDate, sigDate }) {
  const FIXED = Date.parse(isoUtc);
  class FakeDate extends Date { constructor(...a) { super(...(a.length ? a : [FIXED])); } static now() { return FIXED; } }
  const els = {};
  const byId = (id) => (els[id] ||= mkEl());
  const snap = { generated_at: `${snapDate}T16:32:40+09:00`, stocks: {
    '005930': { name: '삼성전자', sector: 'semicon', change_pct: 1.0, close: 100, vol: 10 },
  } };
  const sigs = { phase: 'closed', asOf: { date: sigDate, label: sigDate.slice(5).replace('-', '/'), isToday: false }, signals: [], sectors: { semicon: { avg: -2.5, wavg: -2.5, up: 0, dn: 3, total: 3 } } };
  const win = {
    location:{pathname:'/stocks/', hash:'', href:'https://x/stocks/'},
    addEventListener:noop, removeEventListener:noop,
    setInterval:()=>0, clearInterval:noop, setTimeout:()=>0, clearTimeout:noop,
    fetch:(url)=>{
      if (String(url).includes('/api/signals')) return Promise.resolve({ ok:true, json:()=>Promise.resolve(sigs) });
      if (String(url).includes('stocks-snapshot')) return Promise.resolve({ ok:true, json:()=>Promise.resolve(snap) });
      return Promise.reject(new Error('no network'));
    },
    matchMedia:()=>({matches:false, addEventListener:noop}),
    sessionStorage:{getItem:()=>null, setItem:noop}, localStorage:{getItem:()=>null, setItem:noop},
    Intl, Date: FakeDate, Math, JSON, console:{log:noop, warn:noop, error:noop},
    navigator:{userAgent:'node'}, history:{pushState:noop, replaceState:noop},
    document:{ readyState:'complete', getElementById:byId, querySelector:()=>mkEl(), querySelectorAll:()=>[],
      createElement:()=>mkEl(), addEventListener:noop, body:mkEl(), documentElement:mkEl(), head:mkEl() },
  };
  win.window = win;
  try { runInContext(readFileSync(join(HERE,'stocks-home.js'),'utf8'), createContext(win)); } catch { /* 훅만 필요 */ }
  for (let i = 0; i < 10; i++) await new Promise((r) => setImmediate(r));
  return { bars: byId('sb-bars').innerHTML, badge: byId('sbx-live').innerHTML, sigTitle: byId('sig-title').textContent };
}

test('장 마감 직후(스냅샷은 어제) — 섹터 막대·배지가 오늘 종가 값이다', async () => {
  const { bars, badge } = await loadAt('2026-10-29T06:50:00Z', { snapDate: '2026-10-28', sigDate: '2026-10-29' });
  assert.ok(bars.includes('−2.50%'), '오늘 신호 값');
  assert.ok(!bars.includes('+1.00%'), '어제 스냅샷 값을 쓰지 않는다');
  assert.ok(badge.includes('10/29(목) 종가'), badge);
});

test('장 마감 직후 — 특이 신호 제목도 신호 날짜다(스냅샷 날짜로 덮지 않는다)', async () => {
  const { sigTitle } = await loadAt('2026-10-29T06:50:00Z', { snapDate: '2026-10-28', sigDate: '2026-10-29' });
  assert.equal(sigTitle, '10/29 특이 신호');
});

test('신호가 스냅샷보다 오래되면 스냅샷으로 그린다 — 한 막대에 날짜를 섞지 않는다', async () => {
  const { bars, badge } = await loadAt('2026-10-29T06:50:00Z', { snapDate: '2026-10-29', sigDate: '2026-10-28' });
  assert.ok(bars.includes('+1.00%') && !bars.includes('−2.50%'));
  assert.ok(badge.includes('10/29(목) 종가'), badge);
});

test("수급 배지의 '(전일 기준)'은 배지에서 빼고 카드 설명에 한 번만 적는다(2026-12-22)", () => {
  const api = load(), s = { ...sig('005930'), badges:['역행 상승', '외국인 4일 연속 순매수 (전일 기준)'] };
  const html = api.sigItemHtml(s, 1);
  assert.ok(html.includes('외국인 4일 연속 순매수</span>') && !html.includes('전일 기준'));
  assert.ok(api.flowNote([s]).includes('전 거래일까지'));
  assert.equal(api.flowNote([sig('005930')]), '');
});

test('미국 상승·하락 수 — 한쪽뿐이면 모두, 0인 쪽은 적지 않는다(2026-12-22)', () => {
  const f = load().__win.__ueCount;
  assert.equal(f({up:0, dn:3, n:3}), '<span>3개 <b class="dn">모두 하락</b></span>');
  assert.equal(f({up:3, dn:0, n:3}), '<span>3개 <b class="up">모두 상승</b></span>');
  assert.equal(f({up:1, dn:2, n:3}), '<span>3개 중 <b class="up">1 상승</b> · <b class="dn">2 하락</b></span>');
  assert.equal(f({up:0, dn:2, n:3}), '<span>3개 중 <b class="dn">2 하락</b></span>');
  assert.equal(f({up:0, dn:0, n:0}), '');
});

test('코스피 작은 그래프 — 마지막 하루만 색, 앞은 회색, 며칠치인지 적는다(2026-12-22)', () => {
  const svg = load().__win.__miniSpark([5064, 5131, 5010, 5040, 5154, 5150, 5290, 5207]);
  assert.ok(svg.includes('#2775ED') && !svg.includes('#E03131'), '8일 전보다 높아도 오늘 내렸으면 파랑');
  assert.ok(svg.includes('<em>최근 8일</em>'));
});
