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
  { key: 'semi', name: '반도체', theme: true, share: 27.5, now: -1.54, n: 4, members: 4, up2: 0, dn2: 1, band: [-1, -1.6, -2.2, -2.4],
    list: [{ s: 'AMD', now: -2.39 }, { s: 'MU', now: -2.21 }, { s: 'NVDA', now: -1.57, t: { ko: '엔비디아' } }, { s: 'AVGO', now: -0.99 }] },
  { key: 'tech', name: 'IT 하드웨어·서비스', share: 22, now: -0.27, n: 1, members: 1, band: [-0.1], list: [{ s: 'IBM', now: -0.07 }] },
  { key: 'stap', name: '필수소비재', share: 4.3, now: 0.01, n: 1, members: 1, band: [0.2], list: [{ s: 'WMT', now: 0.17 }] },
  { key: 'energy', name: '에너지', share: 2.3, now: 0.13, band: [], list: [] },
  { key: 're', name: '부동산', share: 1.4, now: -0.43, band: [], list: [] },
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

test('휴대폰 — \'거래 적은 영역\'은 지도 칸이 아니라 아래 전체 폭 띠', () => {
  const h = m.html({ date: '2026-12-04', groups: G }, 360);
  assert.doesNotMatch(h, /usm-t usm-etc/);
  assert.match(h, /usm-etcw[\s\S]*거래 적은 영역[\s\S]*data-g="energy"/);
  assert.ok(h.indexOf('usm-etcw') > h.indexOf('usm-map'));
  const pc = m.html({ date: '2026-12-04', groups: G }, 840);
  assert.match(pc, /usm-t usm-etc/);
  assert.doesNotMatch(pc, /usm-etcw/);
});

test('맨 아래 설명은 기본 접힘', () => {
  const h = m.html({ date: '2026-12-04', groups: G }, 840);
  assert.match(h, /<details class="usm-ftd"><summary>[^<]+<\/summary><p class="usm-ft">/);
});

test('점 분포 — 0이 가운데, ±6% 밖은 끝에 붙이고 ‹ › 표시', () => {
  const b = m.band({ now: -2, band: [0, -3, -11.3], dn2: 2 });
  assert.match(b, /class="fl" style="left:50.0%"/);
  assert.match(b, /class="dn" style="left:25.0%"/);
  assert.match(b, /class="dn" style="left:0.0%"/);
  assert.match(b, /<b style="left:33.3%">/);
  assert.match(b, /class="o l"/);
  assert.doesNotMatch(b, /class="o r"/);
  assert.equal(m.band({ band: [] }), '');
});

test('점만 그리기 — 낮은 칸은 눈금·종목 수 줄 없이', () => {
  const b = m.band({ now: -2, band: [-1, -3], dn2: 1 }, false);
  assert.match(b, /usm-dots/);
  assert.doesNotMatch(b, /usm-ax|usm-bk/);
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
  assert.match(h, /거래 적은 영역<small>몫 3%↓/);
  assert.match(h, /data-g="semi"/);
  assert.match(h, /usm-dots/);                 // 큰 칸엔 종목 점 분포
  assert.match(h, /class="help-q" href="\/glossary\/#us-sector-map"/);
  assert.doesNotMatch(h, /usm-lst/);           // 고르기 전엔 목록이 없다
  assert.match(h, /usm-say/);                  // 쏠린 묶음이 없으면 한 줄 판정
  assert.equal(m.html({ date: '2026-12-04', groups: G.slice(0, 3) }, 840), '');
  assert.equal(m.html(null, 840), '');
});

test('쏠린 묶음 — 단추로 위에 꺼내고, 작아도 \'그 밖\'으로 접지 않는다', () => {
  const g = [...G.slice(0, 4), { key: 'sec', name: '보안', theme: true, share: 2.7, now: 3.06, n: 7, members: 7, hot: 6, band: [4, 3, 3, 3, 2.9, 2.5, 1.7], list: [] }, G[4]];
  const h = m.html({ date: '2026-12-04', groups: g }, 840);
  assert.match(h, /<button type="button" class="usm-pill" data-g="sec">보안 <b class="up">\+3\.06%<\/b><small>6\/7종목 \+2%↑<\/small>/);
  assert.match(h, /usm-g [^"]*usm-hot[^"]*" data-g="sec"/);
  assert.doesNotMatch(h, /usm-say/);           // 쏠린 묶음이 있으면 판정 문장 대신 단추
  assert.equal(m.groupsOf(g).find((x) => x.etc).etc.length, 2);   // 에너지·부동산만 접힌다
});

test('펼친 목록 — 고른 묶음 종목, 거래 배수, 나머지 종목 수', () => {
  const h = m.html({ date: '2026-12-04', groups: G }, 840, 'semi');
  assert.match(h, /<div class="usm-lst" data-g="semi">/);
  assert.match(h, /<div class="usm-stage">[\s\S]*<div class="usm-pop" role="dialog"[^>]*><button type="button" class="usm-px"[\s\S]*usm-lst/);   // 지도 옆 말풍선 안
  assert.match(h, /class="usm-map dim"/);                                   // 나머지 칸은 흐리게
  assert.match(h, /data-s="NVDA"><span><b>NVDA<\/b> 엔비디아<\/span>/);
  const l = m.listHtml({ key: 'sec', name: '보안', now: 3, n: 15, members: 15, list: [{ s: 'FFIV', now: 4.1, vr: 2.3 }] });
  assert.match(l, /🔥 거래 2\.3배/);   // 정규장 날짜를 모르면 날짜 없이
  assert.match(m.listHtml({ key: 'fin', name: '금융', now: 0, n: 1, list: [{ s: 'KEY', now: 1.05, vr: 1.7, t: { md: '2026-12-07' } }] }), /🔥 12\/7 거래 1\.7배/);   // 거래 배수는 그 정규장 하루치(실시간 아님)
  assert.match(l, /외 14종목/);
  assert.equal(m.listHtml(null), '');
});

test('펼친 목록 — 앞 12개만 먼저, 외 N종목 더 보기를 누르면 전부·접기', () => {
  const list = Array.from({ length: 23 }, (_, i) => ({ s: 'S' + i, now: 5 - i * 0.2 }));
  list[19] = { s: 'AVGO', now: 1.2, t: { ko: '브로드컴' } };
  const g = { key: 'semi', name: '반도체', now: 2, n: 23, members: 23, list };
  const a = m.listHtml(g);
  assert.equal((a.match(/class="usm-li" data-s=/g) || []).length, 12);
  assert.doesNotMatch(a, /AVGO/);
  assert.match(a, /<button type="button" class="usm-li more usm-more" data-ga="더 보기 · 반도체"><span>외 11종목 더 보기 ›<\/span><\/button>/);
  const b = m.listHtml(g, true);
  assert.equal((b.match(/class="usm-li" data-s=/g) || []).length, 23);
  assert.match(b, /data-s="AVGO"><span><b>AVGO<\/b> 브로드컴/);
  assert.match(b, /class="usm-lgr all"/);
  assert.match(b, /data-ga="접기 · 반도체"><span>접기 ‹/);
  // 막대 눈금은 펼쳐도 같다(묶음 전체로 잰다)
  assert.equal(a.match(/data-s="S0">[\s\S]*?width:([\d.]+)%/)[1], b.match(/data-s="S0">[\s\S]*?width:([\d.]+)%/)[1]);
  // 12개 이하면 버튼이 없다
  assert.doesNotMatch(m.listHtml({ key: 'sec', name: '보안', now: 1, n: 3, list: list.slice(0, 3) }), /usm-more/);
});

test('종목 줄 막대(P2안) — 0선 기준, 가장 크게 움직인 종목이 끝까지', () => {
  const l = m.listHtml({ key: 'semi', name: '반도체', now: -1, n: 3, list: [{ s: 'MU', now: -4 }, { s: 'AMD', now: 2 }, { s: 'TXN', now: null }] });
  assert.match(l, /data-s="MU">[\s\S]*?<span class="usm-bw"><i class="dn" style="right:50%;width:50\.0%"><\/i><\/span><b class="dn">-4\.0%<\/b>/);
  assert.match(l, /data-s="AMD">[\s\S]*?<i class="up" style="left:50%;width:25\.0%">/);
  assert.match(l, /data-s="TXN">[\s\S]*?<i class="z" style="left:50%;width:0\.0%">/);   // 값이 없으면 빈 막대
});

test('보이는 시간 — 한국 05:30 ~ 다음 날 01:30', () => {
  const kst = (h, mi = 0) => Date.parse(`2026-12-08T${String(h).padStart(2, '0')}:${String(mi).padStart(2, '0')}:00+09:00`);
  assert.equal(m.shownAt(kst(1, 29)), true);
  assert.equal(m.shownAt(kst(1, 30)), false);
  assert.equal(m.shownAt(kst(5, 29)), false);
  assert.equal(m.shownAt(kst(5, 30)), true);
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

test('종목 툴팁 — 이름·지금 체결가·거래 배수·52주 위치, 없는 값은 그 줄을 뺀다', () => {
  sb.Intl = Intl;
  const it = { s: 'ORCL', now: -0.46, vr: 1.8, t: {
    ko: '오라클', en: 'Oracle Corporation', px: 97.07, at: '2026-12-07T10:06:00Z', cl: 97.52, cd: '2026-12-04',
    vol: 56803968, avg: 31559405, md: '2026-12-04', hi: 250.25, hid: '2026-06-01', lo: 96.66, lod: '2026-12-04' } };
  const NOW = Date.parse('2026-12-07T10:10:00Z');
  const h = m.tipHtml(it, false, NOW);
  assert.match(h, /<b>ORCL<\/b><span>오라클<\/span>/);
  assert.match(h, /Oracle Corporation/);
  assert.match(h, /\$97\.07<\/b><span class="ut-pill dn">-0\.46%.*프리장 19:06 체결/);   // 05:06 ET = 프리장, 한국 19:06
  assert.match(h, /<div class="ut-tl ut-hot"><span>12\/4 거래<\/span><b>1\.8배<\/b><small>5,680만 주<\/small>/);   // 평소의 1.5배 이상이면 주황 칸
  assert.match(h, /최고보다<\/span><b>-61\.2%/);
  assert.match(h, /52주 범위<\/span><b>최저 근처<\/b>/);
  assert.match(h, /<em>최저<\/em>\$[\d.,]+/);
  assert.match(h, /<em>최고<\/em>\$[\d.,]+/);
  assert.match(h, /\$96\.66 \(12\/4\).*\$250\.25 \(6\/1\)/);
  assert.doesNotMatch(h, /class="ut-x"/);
  assert.match(m.tipHtml(it, true, NOW), /class="ut-x"/);
  // 지난해 날짜엔 연도를 붙인다
  assert.match(m.tipHtml({ ...it, t: { ...it.t, lod: '2025-12-17' } }, false, NOW), /\$96\.66 \(2025\/12\/17\)/);
  // 종가 뒤 체결이 없으면 직전 종가, 한글명이 없으면 영문명, 거래·52주가 없으면 그 줄이 없다
  const h2 = m.tipHtml({ s: 'AES', now: null, t: { en: 'AES Corporation', cl: 12.3, cd: '2026-12-04' } }, false, NOW);
  assert.match(h2, /<span>AES Corporation<\/span>/);
  assert.match(h2, /\$12\.30.*12\/4 종가 · 그 뒤 체결 없음/);
  assert.doesNotMatch(h2, /ut-tiles|52주/);
  assert.equal(m.shares(3.5e8), '3.5억 주');
  assert.equal(m.where(260, 96, 250), '52주 최고보다 위');
  assert.equal(m.where(140, 100, 250), '52주 범위 아래쪽');
  assert.equal(m.where(150, 100, 250), '52주 범위 중간');
});

test('0.0%로 보이는 값은 회색 — 색은 보이는 자릿수로 정한다', () => {
  assert.equal(m.cls(0.04, 1), 'z'); assert.equal(m.cls(-0.04, 1), 'z');
  assert.equal(m.cls(0.04), 'up');   // 소수 두 자리(+0.04%)로 보이면 빨강
  assert.equal(m.cls(0.004), 'z'); assert.equal(m.cls(0.06, 1), 'up');
  assert.equal(m.tone(0.049), 't0'); assert.equal(m.tone(-0.049), 't0'); assert.equal(m.tone(0.06), 'u1');
  // 펼친 목록 — ULTA +0.03%는 '0.0%' 회색
  assert.match(m.listHtml({ key: 'disc', name: '경기소비재', now: 0.2, n: 1, list: [{ s: 'ULTA', now: 0.03 }] }), /<b class="z">0\.0%<\/b>/);
});

test('펼친 목록 맨 위 대표 ETF 한 줄 — 묶음 평균과의 차이', () => {
  const g = { key: 'semi', name: '반도체', now: -4.45, n: 23, members: 23, list: [{ s: 'NVDA', now: -5.4 }], etf: { s: 'SOXX', name: 'iShares 반도체 ETF', now: -4.25 } };
  const h = m.listHtml(g);
  assert.match(h, /usm-lh usm-pc[\s\S]*평균[\s\S]*-4\.45%[\s\S]*대표 ETF[\s\S]*SOXX[\s\S]*-4\.25%/);   // PC 한 줄
  assert.match(h, /usm-etf usm-mo[\s\S]*SOXX<\/b> iShares 반도체 ETF/);   // 폰 ETF 줄
  assert.match(h, /평균보다 0\.2%p 덜 빠짐/);
  assert.ok(h.indexOf('usm-etf') < h.indexOf('usm-lgr'));   // 종목 칸보다 위
  assert.equal(m.etfCmp(1.2, 0.8), '평균보다 0.4%p 더 오름');
  assert.equal(m.etfCmp(0.5, 0.8), '평균보다 0.3%p 덜 오름');
  assert.equal(m.etfCmp(-5, -4.4), '평균보다 0.6%p 더 빠짐');
  assert.equal(m.etfCmp(0.81, 0.8), '평균과 같음');
  assert.doesNotMatch(m.listHtml({ ...g, etf: undefined }), /usm-etf/);   // ETF 값이 없으면 줄째 빠진다
});
