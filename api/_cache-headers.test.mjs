// 폴링 API가 엣지 공유 캐시를 설정하는지 검증하는 회귀 테스트 — 2026-08-16 Vercel 차단 사고 방지
//
// 배경: 2026-08-16 01:58 KST에 Vercel 팀이 FAIR_USE_LIMITS_EXCEEDED(fluidCpuDuration)로
// 소프트 차단돼 doubleshot.space 전체가 402를 반환했다. 클라이언트가 10~120초 주기로 때리는
// 엔드포인트 중 6개가 Cache-Control: no-store 여서, 폴링 1회 = 서버리스 함수 실행 1회로
// 직결돼 있었다. 엣지 캐시가 걸리면 동시 접속자 N명의 요청이 함수 실행 1회로 합쳐진다.
//
// s-maxage를 폴링 주기 이하로 잡으므로 단일 뷰어 기준 추가 지연은 0이다 —
// 클라이언트가 그보다 빨리 새 값을 받아갈 일이 애초에 없다.
//
// 실행: node --test api/_cache-headers.test.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';

// 검증 대상 — 클라이언트가 주기적으로 폴링하는 읽기 전용 엔드포인트.
// board.mjs는 폴링 대상이 아니고 POST 쓰기를 겸하므로 제외한다.
// pollSec = 그 엔드포인트를 **가장 짧은 주기로 부르는 소비자**의 주기.
// s-maxage가 이 값을 넘으면 화면이 약속한 신선도보다 낡은 값이 나가 표기가 거짓이 된다
// (운영 규칙 0 · SERVICE_RULES §10 "표기와 스케줄의 1:1 대응").
// 폴링 주기를 바꾸면 여기도 같이 바꿔야 한다 — 그게 이 테스트의 존재 이유다.
// kospi-live·signals는 장이 끝나면 일부러 5분 캐시다 — 주기 검사는 장중 헤더로 한다.
const krOpenCc = async () => (await import('./_market-calendar.mjs')).krIndexCacheControl(Date.parse('2026-12-11T10:00:00+09:00'));
const POLLED = [
  // stocks-live는 열린 장이 없으면 일부러 5분 캐시다(아래 별도 테스트) — 주기 검사는 '장이 열린 응답' 헤더로 한다.
  { name: 'stocks-live', mod: './stocks-live.mjs', pollSec: 60,  strict: true, req: { query: { codes: '005930', us: '' } },
    liveCc: async () => (await import('./stocks-live.mjs')).liveCacheControl({ codes: 1, krLive: true, us: [] }) },
  { name: 'market',      mod: './market.mjs',      pollSec: 60,  strict: true, req: { query: {} } },   // 밤사이 미국 60초
  { name: 'kospi-live',  mod: './kospi-live.mjs',  pollSec: 60,  strict: true, req: { query: {} }, liveCc: krOpenCc },   // LIVE 지수 카드 60초
  { name: 'hl-night',    mod: './hl-night.mjs',    pollSec: 120, strict: true, req: { query: {} } },   // 주도주·사이드바 2분
  { name: 'signals',     mod: './signals.mjs',     pollSec: 60,  strict: true, req: { query: {} }, liveCc: krOpenCc },
  { name: 'data',        mod: './data.mjs',        pollSec: 300, req: { query: { f: 'briefings-list' } } },
  { name: 'intraday?vs', mod: './intraday.mjs', pollSec: 120, req: { query: { vs: 'intraday' }, headers: {} } },   // vs-yesterday.js 2분
];

// 상류 fetch를 즉시 실패시켜 네트워크 없이 핸들러를 끝까지 돌린다.
// 캐시 헤더는 성공·실패 경로 양쪽에서 설정돼야 한다 — 상류가 흔들릴 때야말로
// 엣지 캐시(stale-while-revalidate)가 함수 폭주를 막아주는 구간이기 때문이다.
function fakeRes() {
  const headers = {};
  const res = {
    statusCode: null,
    setHeader(k, v) { headers[k.toLowerCase()] = String(v); },
    status(c) { res.statusCode = c; return res; },
    json() { return res; },
    end() { return res; },
    get(k) { return headers[k.toLowerCase()]; },
  };
  return res;
}

async function callHandler(modPath, req) {
  const { default: handler } = await import(modPath);
  const realFetch = globalThis.fetch;
  globalThis.fetch = async () => { throw new Error('offline (test stub)'); };
  const res = fakeRes();
  try {
    await handler({ headers: { host: 'doubleshot.space' }, method: 'GET', ...req }, res);
  } finally {
    globalThis.fetch = realFetch;
  }
  return res;
}

for (const { name, mod, pollSec, strict, req, liveCc } of POLLED) {
  test(`${name}: 엣지 공유 캐시를 설정한다 (no-store 금지)`, async () => {
    const res = await callHandler(mod, req);
    const cc = res.get('cache-control');

    assert.ok(cc, `${name}이 Cache-Control을 설정하지 않았다`);
    assert.ok(
      !/no-store/i.test(cc),
      `${name}이 no-store다 — 폴링 1회마다 함수가 깨어난다: "${cc}"`,
    );

    const m = /s-maxage=(\d+)/i.exec(cc);
    assert.ok(m, `${name}에 s-maxage가 없다 — 엣지 캐시가 걸리지 않는다: "${cc}"`);
    assert.ok(Number(m[1]) >= 1, `${name}의 s-maxage가 0이다: "${cc}"`);
  });

  test(`${name}: s-maxage가 최단 소비자 주기(${pollSec}초)를 넘지 않는다`, async () => {
    const cc = liveCc ? await liveCc() : (await callHandler(mod, req)).get('cache-control');
    const ttl = Number(/s-maxage=(\d+)/i.exec(cc)?.[1] ?? -1);

    // 폴링 주기보다 길게 잡으면 사용자가 보는 값이 실제로 낡는다(§0 실측 원칙).
    // 주기 이하면 클라이언트가 어차피 그 사이에 다시 묻지 않으므로 체감 지연이 0이다.
    assert.ok(
      ttl > 0 && ttl <= pollSec,
      `${name}의 s-maxage(${ttl}s)가 폴링 주기(${pollSec}s)를 초과한다 — 화면 값이 낡는다`,
    );
  });

  // 엣지는 s-maxage가 지난 뒤에도 stale-while-revalidate 동안 옛 값을 먼저 준다. 그래서 화면 값의 나이는
  // 최대 s-maxage+swr이고, 이 합이 폴링 주기 이상이면 폴링 두 번에 한 번은 같은 값이 온다
  // (2026-11-13 밤사이 미국 — '60초 갱신' 표기인데 실제 2분마다 바뀌었다). strict 대상만 검사한다.
  if (strict) test(`${name}: s-maxage+swr이 폴링 주기(${pollSec}초)보다 작다`, async () => {
    const cc = liveCc ? await liveCc() : (await callHandler(mod, req)).get('cache-control');
    const ttl = Number(/s-maxage=(\d+)/i.exec(cc)?.[1] ?? 0);
    const swr = Number(/stale-while-revalidate=(\d+)/i.exec(cc)?.[1] ?? 0);
    assert.ok(ttl + swr < pollSec, `${name}: s-maxage ${ttl} + swr ${swr} ≥ ${pollSec}초 — 폴링마다 새 값이 오지 않는다: "${cc}"`);
  });
}

// 2026-12-07 — 열린 장이 하나도 없는 응답은 값이 바뀌지 않으므로 5분 캐시(Vercel Active CPU 절약, 사용자 결정 A안).
test('stocks-live: 열린 장이 없으면 5분, 한국 종목을 물으면 20초, 미국만 물으면(지금 미국 박스 2분 폴링) 60+50초', async () => {
  const { liveCacheControl: cc } = await import('./stocks-live.mjs');
  assert.match(cc({ codes: 1, krLive: false, us: [{ state: 'closed' }] }), /s-maxage=300/);
  assert.match(cc({ codes: 0, krLive: true, us: [] }), /s-maxage=300/);          // 한국 종목을 안 물었으면 한국 장은 상관없다
  for (const state of ['open', 'pre', 'post', 'overnight']) {
    assert.match(cc({ codes: 0, krLive: false, us: [{ state: 'closed' }, { state }] }), /s-maxage=60, stale-while-revalidate=50/);   // 지금 미국 박스 2분 폴링
  }
  assert.match(cc({ codes: 3, krLive: true, us: [] }), /s-maxage=20,/);
});

test('kospi-live·signals: 장이 조용한 시간에만 5분 캐시 — 개장 10분 전부터 15:45까지는 20초', async () => {
  const { krIndexCacheControl: cc } = await import('./_market-calendar.mjs');
  const at = (s) => cc(Date.parse(s + '+09:00'));
  for (const s of ['2026-12-11T08:50:00', '2026-12-11T09:00:00', '2026-12-11T15:44:00']) assert.match(at(s), /s-maxage=20,/, s);
  for (const s of ['2026-12-11T08:49:00', '2026-12-11T15:45:00', '2026-12-12T11:00:00', '2026-12-25T11:00:00']) assert.match(at(s), /s-maxage=300,/, s);
});
