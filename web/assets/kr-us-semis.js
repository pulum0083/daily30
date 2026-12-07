// 종목 홈 '지금 미국' 박스 안 '한미 반도체' — 한국 메모리 vs 미국 메모리(23시간 거래) 같은 방향인지(2026-11-30 B안, 12-07 지금 미국에 합침)
// 숫자는 지금 미국 박스가 받은 /api/stocks-live 응답 그대로다(stocks-home.js가 codes를 붙여 부르고 render를 호출한다). 한국은 전일 공식 종가 대비, 미국은 직전 정규장 종가 대비(주간거래·프리마켓 포함).
// 문장은 숫자 부호로 고르는 고정 문구다(LLM 없음, §0). 값이 하나라도 없으면 그 칸·문장을 비운다.
(function () {
  'use strict';
  var KR = [{ code: '005930', nm: '삼성전자' }, { code: '000660', nm: 'SK하이닉스' }];
  var US = [{ sym: 'MU.O', tk: 'MU', nm: '마이크론' }, { sym: 'SNDK.O', tk: 'SNDK', nm: '샌디스크' }, { sym: 'NVDA.O', tk: 'NVDA', nm: '엔비디아' }];
  var PAIRS = [['005930', 'MU.O'], ['000660', 'SNDK.O']];   // 엔비디아는 바로 아래 AI 인프라 주식에 있어 뺐다(2026-12-07 나안)
  var FLAT = 0.1;                 // 이 안쪽 움직임은 '보합'(%p)
  var US_LIVE = { open: 1, pre: 1, post: 1, overnight: 1 };

  function pct(v) { return (v > 0 ? '+' : v < 0 ? '−' : '') + Math.abs(v).toFixed(2) + '%'; }
  function cls(v) { return v > 0 ? 'up' : v < 0 ? 'dn' : 'flat'; }
  function avg(a) { for (var i = 0; i < a.length; i++) if (typeof a[i] !== 'number') return null;
    return a.length ? a.reduce(function (s, v) { return s + v; }, 0) / a.length : null; }
  function dir(v) { return Math.abs(v) < FLAT ? 0 : (v > 0 ? 1 : -1); }

  // 한국 종목 등락 — 장중은 실시간, 장 마감 뒤는 오늘 정규장 공식 종가 ÷ 전일 공식 종가(§48). 오늘 세션이 아니면 비운다.
  function krPct(p, today) {
    if (!p || typeof p.price !== 'number') return null;
    if (typeof p.changePct === 'number') return p.changePct;
    if (p.session === 'regular-closed' && p.sessionDate === today && p.prevSessionClose > 0)
      return Math.round((p.price / p.prevSessionClose - 1) * 10000) / 100;
    return null;
  }
  // 미국 종목 등락 — 장이 닫혀 있고 주간거래 체결도 없으면 어제 종가 등락이라 '지금'으로 쓰지 않는다.
  function usPct(q) { return q && typeof q.changePct === 'number' && US_LIVE[q.state] ? q.changePct : null; }

  // 한 줄 판정 — slot: 'intraday'(한국 장중) | 'close'(한국 마감 뒤)
  function sayLine(kr, us, slot) {
    if (kr == null || us == null) return '';
    var k = dir(kr), u = dir(us);
    var uw = u > 0 ? '오르고 있어요' : u < 0 ? '내리고 있어요' : '거의 그대로예요';
    if (slot === 'close') {
      var kw = k > 0 ? '올라 끝났고' : k < 0 ? '내려 끝났고' : '보합으로 끝났고';
      return '한국 메모리는 ' + kw + ', 미국 메모리는 지금 ' + uw;
    }
    if (k === 0) return '한국 메모리는 보합, 미국 메모리는 ' + uw;
    if (u === 0) return '한국 메모리가 ' + (k > 0 ? '오르는' : '내리는') + ' 동안 미국 메모리는 거의 그대로예요';
    if (k === u) return '미국 메모리도 같은 방향으로 ' + (k > 0 ? '오르고 있어요' : '내리고 있어요');
    return k > 0 ? '한국은 오르는데 미국 메모리는 내리고 있어요' : '한국은 내리는데 미국 메모리는 오르고 있어요';
  }
  function pairWord(a, b) {
    if (a == null || b == null) return '';
    var x = dir(a), y = dir(b);
    if (!x || !y) return '한쪽 보합';
    return x === y ? '같음' : '반대';
  }

  // 30분 칸 — kr·us: 30분 경계 점 [[분(09:00=0), 등락%], ...](/api/stocks-live?band=1, _kr-us-band.mjs). 09:00~15:30 13칸.
  // 칸마다 시작·끝 경계 점의 변화 방향을 맞댄다. 경계 점이 없으면 앞 값을 끌어 쓰지 않는다 — 미국은 그 30분에 체결이 없었다는 뜻이라
  // 10:00~11:00(미국 쉬는 시간)이면 '쉼', 아니면 비운다(§0).
  function exact(pts, m) { for (var i = 0; i < pts.length; i++) if (pts[i][0] === m) return pts[i][1]; return null; }
  function bandCells(kr, us, upto) {
    var out = [];
    for (var a = 0; a < 390; a += 30) {
      var b = Math.min(a + 30, 390), hm = (9 + Math.floor(a / 60)) + ':' + (a % 60 ? '30' : '00');
      if (upto != null && b > upto) { out.push({ t: hm, st: 'todo' }); continue; }
      var k0 = exact(kr, a), k1 = exact(kr, b), u0 = exact(us, a), u1 = exact(us, b);
      if (k0 == null || k1 == null) { out.push({ t: hm, st: 'na' }); continue; }
      if (u0 == null || u1 == null) { out.push({ t: hm, st: a >= 60 && a < 120 ? 'rest' : 'na' }); continue; }
      var dk = dir(k1 - k0), du = dir(u1 - u0);
      out.push({ t: hm, st: !dk || !du ? 'flat' : dk === du ? 'same' : 'diff' });
    }
    return out;
  }
  var CELL = { same: '같음', diff: '반대', flat: '보합', rest: '쉼', na: '—', todo: '' };

  function kstNow() { return new Date(Date.now() + 9 * 3600000); }
  function todayKst() { return kstNow().toISOString().slice(0, 10).replace(/-/g, ''); }

  function build(live, slot, today) {
    var kp = {}, up = {};
    (live && live.prices || []).forEach(function (p) { kp[p.code] = krPct(p, today); });
    (live && live.us || []).forEach(function (q) { up[q.sym] = usPct(q); });
    var kr = avg(KR.map(function (x) { return kp[x.code]; }));
    var us = avg([up['MU.O'], up['SNDK.O']]);
    var name = {}; KR.forEach(function (x) { name[x.code] = x.nm; }); US.forEach(function (x) { name[x.sym] = x.tk; });
    return {
      kr: kr, us: us, say: sayLine(kr, us, slot),
      pairs: PAIRS.map(function (p) { return { a: name[p[0]], av: kp[p[0]], b: name[p[1]], bv: up[p[1]], w: pairWord(kp[p[0]], up[p[1]]) }; })
        .filter(function (p) { return p.av != null && p.bv != null; }),
    };
  }

  function bigCell(k, v, s) {
    return '<div class="kus-c"><div class="k">' + k + '</div><div class="v">' + (v == null ? '<span class="flat">—</span>' : '<span class="' + cls(v) + '">' + pct(v) + '</span>') +
      '</div><div class="s">' + s + '</div></div>';
  }
  function html(m, slot, band) {
    // 2026-12-07 나안 — 판정 문장은 소제목보다 작게(13.5px), 무엇을 비교하는지는 소제목 오른쪽, 설명은 '읽는 법'으로 접는다.
    var h = '<div class="ue-st"><h4>한미 반도체</h4><span>삼성전자·SK하이닉스 vs MU·SNDK</span></div>';
    if (m.say) h += '<p class="kus-say">' + m.say + '</p>';
    h += '<div class="kus-big">' + bigCell('한국 메모리', m.kr, slot === 'close' ? '오늘 종가' : '전일 종가 대비') +
      '<div class="kus-vs">vs</div>' + bigCell('미국 메모리', m.us, '직전 정규장 종가 대비') + '</div>';
    if (band && band.length) {
      h += '<p class="kus-sh">30분마다 같은 방향이었나</p><div class="kus-strip">' +
        band.map(function (c) { return '<div class="' + c.st + '">' + CELL[c.st] + '</div>'; }).join('') + '</div><div class="kus-sx">' +
        band.map(function (c, i) { return '<span>' + (i % 2 === 0 ? (i ? c.t.split(':')[0] : '9시') : '') + '</span>'; }).join('') + '</div>';
    }
    if (m.pairs.length) {
      h += '<div class="kus-pairs">' + m.pairs.map(function (p) {
        var wc = p.w === '같음' ? ' same' : p.w === '반대' ? ' diff' : '';
        return '<div class="kus-pair"><span>' + p.a + ' <b class="' + cls(p.av) + '">' + pct(p.av) + '</b></span><span>' + p.b + ' <b class="' + cls(p.bv) + '">' + pct(p.bv) + '</b></span><span class="w' + wc + '">' + p.w + '</span></div>';
      }).join('') + '</div>';
    }
    h += '<details class="kus-rd"' + (rdOpen ? ' open' : '') + '><summary>읽는 법</summary><p>' + (slot === 'close'
      ? '한국은 15:30 정규장 종가로 멈췄고, 미국은 지금 거래 중인 가격이에요(한국 시간 11:00~18:00 오버나이트, 18:00부터 프리마켓).'
      : '미국은 한국 시간 11:00부터 오버나이트로 거래돼요(10:00~11:00은 쉬는 시간). 미국 등락은 직전 정규장 종가 대비예요.') +
      (band && band.length ? ' 30분 칸은 그 30분 동안 두 쪽이 같은 방향이었는지예요. 둘 중 하나라도 0.1%p 안으로 움직였으면 보합이에요. \'—\'은 그 30분에 체결이 없었던 칸이에요.' : '') + '</p></details>';
    return h;
  }

  // 지금 미국 박스가 부를 때 — 한국 장중·마감 뒤(미국 브리핑 전)에만 한국 코드를 붙인다.
  function slotNow() {
    var home = typeof document !== 'undefined' && document.getElementById('home');
    if (!home) return null;
    return home.classList.contains('slot-intraday') ? 'intraday' : home.classList.contains('slot-close') ? 'close' : null;
  }
  // 노드를 붙잡아 두고 그릴 때마다 자리를 확인한다.
  var rootEl = null, rdOpen = false;   // '읽는 법' 펼침 상태 — 60초마다 다시 그려도 유지
  function getRoot() {
    if (!rootEl && typeof document !== 'undefined') {
      rootEl = document.getElementById('kr-us-semis');
      if (rootEl && rootEl.addEventListener) rootEl.addEventListener('toggle', function (e) { if (e.target && e.target.tagName === 'DETAILS') rdOpen = e.target.open; }, true);
    }
    return rootEl;
  }
  // 자리는 AI 인프라 주식(그리드 마지막)과 그 아래 환율·시세 기준 줄(#ue-cap) 다음 — 박스 맨 아래(2026-12-07 사용자 결정, 코스피 선행 ETF → AI 인프라 → 한미 반도체)
  function place() {
    var root = getRoot(), cap = root && document.getElementById('ue-cap');
    if (cap && cap.nextSibling !== root) cap.parentNode.insertBefore(root, cap.nextSibling);
  }
  function render(live) {
    var root = getRoot();
    if (!root) return;
    place();
    var slot = slotNow();
    var m = slot && live ? build(live, slot, todayKst()) : null;
    if (!m || (m.kr == null && m.us == null)) { root.hidden = true; return; }   // 둘 다 없으면 뺀다
    var bd = live.band, band = null;
    if (bd && Array.isArray(bd.kr) && Array.isArray(bd.us) && bd.kr.length) {
      band = bandCells(bd.kr, bd.us, bd.kr[bd.kr.length - 1][0]);
      if (!band.some(function (c) { return c.st === 'same' || c.st === 'diff' || c.st === 'flat'; })) band = null;   // 판정한 칸이 하나도 없으면 띠를 빼둔다
    }
    root.innerHTML = html(m, slot, band);
    root.hidden = false;
  }
  function codes() { return slotNow() ? KR.map(function (x) { return x.code; }) : []; }

  window.__krus = { sayLine: sayLine, pairWord: pairWord, bandCells: bandCells, krPct: krPct, usPct: usPct, build: build, html: html,
                   render: render, codes: codes, place: place };
  // home-hero.js가 시간대 클래스를 바꾸면 지금 미국 박스를 바로 다시 불러 한국 코드를 붙이거나 뗀다.
  var home = typeof document !== 'undefined' && document.getElementById('home');
  var last = home ? slotNow() : null;
  if (home && typeof MutationObserver === 'function') new MutationObserver(function () {
    var s = slotNow();
    if (s !== last) { last = s; if (typeof window.__ueLoad === 'function') window.__ueLoad(); }
  }).observe(home, { attributes: true, attributeFilter: ['class'] });
  // 지금 미국 박스(stocks-home.js)가 이 파일보다 먼저 첫 요청을 보내 한국 코드가 빠져 있었다 — 시간대가 이미 정해져 있으면 한 번 더 부른다
  // (그대로 두면 첫 화면에서 다음 60초 갱신까지 이 섹션이 비었다, 2026-12-07 라이브 확인).
  if (last && typeof window.__ueLoad === 'function') window.__ueLoad();
})();
