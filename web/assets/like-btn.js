// 좋아요 버튼 — 하트 팡팡 + 콤보, 사이트 전체 누적 숫자는 Cloudflare 워커(LikeCounter)에 쌓는다 (2026-12-08)
(function () {
  var API = 'https://doubleshot-cron.pulum0083.workers.dev/likes';
  var MINE_KEY = 'ds-like-mine';
  var MAX_SEND = 50;      // 워커가 한 번에 받는 상한과 같다
  var IDLE_MS = 800;      // 손을 멈추면 모아서 한 번에 보낸다
  var EMO = ['❤️', '💖', '💗', '☕', '✨', '💕'];

  var CSS =
    '.lk{display:flex;align-items:center;gap:14px;padding:16px}' +
    '.lk-txt{flex:1;min-width:0}' +
    '.lk-q{font-size:15px;font-weight:800;margin:0;color:#0F172A}' +
    '.lk-s{font-size:12.5px;color:#5B6472;margin:3px 0 0;line-height:1.5}' +
    '.lk-s b{color:#E03131;font-variant-numeric:tabular-nums}' +
    '.lk-mine{font-size:11.5px;color:#94A3B8;margin-top:2px;min-height:1em}' +
    '.lk-btn{position:relative;flex:none;width:64px;height:64px;border-radius:50%;border:1.5px solid #FAD4D4;background:#FFF5F5;padding:0;' +
      'display:grid;place-items:center;cursor:pointer;-webkit-tap-highlight-color:transparent;touch-action:manipulation;user-select:none;-webkit-user-select:none}' +
    '.lk-btn svg{width:30px;height:30px;transition:transform .12s}' +
    '.lk-btn .lk-h{fill:#fff;stroke:#E03131;stroke-width:2;transition:fill .15s}' +
    '.lk-btn.on .lk-h{fill:#E03131}' +
    '.lk-btn:active svg{transform:scale(.82)}' +
    '.lk-btn.pop svg{animation:lkpop .32s cubic-bezier(.3,1.8,.5,1)}' +
    '@keyframes lkpop{0%{transform:scale(.8)}50%{transform:scale(1.28)}100%{transform:scale(1)}}' +
    '.lk-ring{position:absolute;inset:-2px;border-radius:50%;border:2px solid #E03131;opacity:0;pointer-events:none}' +
    '.lk-btn.pop .lk-ring{animation:lkring .45s ease-out}' +
    '@keyframes lkring{0%{transform:scale(.9);opacity:.6}100%{transform:scale(1.55);opacity:0}}' +
    '.lk-fx{position:absolute;left:50%;top:50%;pointer-events:none;font-size:18px;line-height:1;will-change:transform,opacity;animation:lkfly var(--d,.9s) ease-out forwards}' +
    '@keyframes lkfly{0%{transform:translate(-50%,-50%) scale(.4) rotate(0);opacity:1}' +
      '100%{transform:translate(calc(-50% + var(--x)),calc(-50% + var(--y))) scale(var(--s,1)) rotate(var(--r));opacity:0}}' +
    '.lk-combo{position:absolute;right:-6px;top:-10px;background:#E03131;color:#fff;font-size:12px;font-weight:900;padding:3px 7px;border-radius:999px;' +
      'white-space:nowrap;pointer-events:none;opacity:0;transform:scale(.6);transition:opacity .15s,transform .15s}' +
    '.lk-combo.show{opacity:1;transform:scale(1)}' +
    '.lk-combo.bump{animation:lkbump .25s}' +
    '@keyframes lkbump{50%{transform:scale(1.3)}}' +
    '.lk-toast{position:fixed;left:50%;top:38%;transform:translate(-50%,-50%) scale(.5);font-size:28px;font-weight:900;color:#E03131;' +
      'text-shadow:0 2px 0 #fff,0 0 18px rgba(255,255,255,.9);pointer-events:none;opacity:0;z-index:9999;white-space:nowrap}' +
    '.lk-toast.go{animation:lktoast 1.1s ease-out forwards}' +
    '@keyframes lktoast{0%{opacity:0;transform:translate(-50%,-50%) scale(.5)}20%{opacity:1;transform:translate(-50%,-50%) scale(1.15)}' +
      '70%{opacity:1;transform:translate(-50%,-60%) scale(1)}100%{opacity:0;transform:translate(-50%,-80%) scale(1)}}' +
    '.lk--brief{flex-direction:column;text-align:center;gap:10px;padding:18px 0 4px}' +
    '.like-card{border-top:1px solid #EEF1F5;margin:28px 0 8px}' +
    '@media (prefers-reduced-motion:reduce){.lk-fx,.lk-btn.pop svg,.lk-btn.pop .lk-ring,.lk-toast.go{animation:none!important}}';

  var HEART = '<svg viewBox="0 0 24 24" aria-hidden="true"><path class="lk-h" d="M12 20.5s-7.5-4.6-7.5-10.2A4.3 4.3 0 0 1 12 7.6a4.3 4.3 0 0 1 7.5 2.7c0 5.6-7.5 10.2-7.5 10.2z"/></svg>';

  var server = null;   // 마지막으로 받은 서버 누적 숫자(없으면 null — 숫자를 지어내지 않는다)
  var pending = 0;     // 아직 보내지 않은 탭
  var inflight = 0;    // 보내는 중인 탭
  var mine = 0;
  var timer = null;
  var boxes = [];
  var toast = null;

  function fmt(n) { return Number(n).toLocaleString('ko-KR'); }
  function readMine() { try { return +localStorage.getItem(MINE_KEY) || 0; } catch (e) { return 0; } }
  function saveMine() { try { localStorage.setItem(MINE_KEY, String(mine)); } catch (e) { /* 저장 못 해도 버튼은 동작 */ } }

  function paint() {
    var total = server == null ? null : server + pending + inflight;
    boxes.forEach(function (b) {
      var t = b.querySelector('[data-lk-total]');
      if (t) t.innerHTML = total == null ? '' : total === 0 ? '첫 하트를 기다리고 있어요.' : '지금까지 <b>' + fmt(total) + '</b>번 받았어요.';
      var m = b.querySelector('[data-lk-mine]');
      if (m) m.textContent = mine ? '내가 누른 하트 ' + fmt(mine) + '번' : '';
      if (mine) b.querySelector('.lk-btn').classList.add('on');
    });
  }

  function load() {
    fetch(API, { cache: 'no-store' }).then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) { if (d && typeof d.count === 'number') { server = d.count; paint(); } })
      .catch(function () { /* 숫자만 빠진다 */ });
  }

  function send(keepalive) {
    clearTimeout(timer); timer = null;
    if (!pending) return;
    var n = Math.min(pending, MAX_SEND);
    pending -= n; inflight += n;
    if (window.gtag) window.gtag('event', 'like_tap', { value: n });
    fetch(API, { method: 'POST', body: JSON.stringify({ n: n }), keepalive: !!keepalive,
      headers: { 'content-type': 'text/plain' } })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) {
        inflight -= n;
        if (d && typeof d.count === 'number') server = d.count;
        paint();
      })
      .catch(function () { inflight -= n; paint(); });
    if (pending) send(keepalive);
  }

  function burst(btn, n, big) {
    for (var i = 0; i < n; i++) {
      var s = document.createElement('span');
      s.className = 'lk-fx';
      s.textContent = EMO[(Math.random() * EMO.length) | 0];
      var a = (-90 + (Math.random() * 140 - 70)) * Math.PI / 180;
      var d = (big ? 90 : 46) + Math.random() * (big ? 80 : 34);
      s.style.setProperty('--x', Math.cos(a) * d + 'px');
      s.style.setProperty('--y', Math.sin(a) * d + 'px');
      s.style.setProperty('--r', (Math.random() * 80 - 40) + 'deg');
      s.style.setProperty('--s', String((big ? 1.3 : 0.9) + Math.random() * 0.5));
      s.style.setProperty('--d', (0.7 + Math.random() * 0.5) + 's');
      btn.appendChild(s);
      setTimeout(function (x) { return function () { x.remove(); }; }(s), 1300);
    }
  }

  function say(t) {
    if (!toast) { toast = document.createElement('div'); toast.className = 'lk-toast'; document.body.appendChild(toast); }
    toast.textContent = t;
    toast.classList.remove('go'); void toast.offsetWidth; toast.classList.add('go');
  }

  function mount(el) {
    var brief = el.getAttribute('data-like-variant') === 'brief';
    var q = brief ? '오늘 브리핑 도움 됐나요?' : '더블샷이 도움 됐나요?';
    var btn = '<button class="lk-btn" type="button" aria-label="좋아요"><span class="lk-ring"></span>' + HEART + '<span class="lk-combo"></span></button>';
    var txt = '<div class="lk-txt"><p class="lk-q">' + q + '</p><p class="lk-s">' + (brief ? '' : '하트로 알려 주세요. 여러 번 눌러도 돼요. ') +
      '<span data-lk-total></span></p><div class="lk-mine" data-lk-mine></div></div>';
    el.innerHTML = '<div class="lk' + (brief ? ' lk--brief' : '') + '">' + (brief ? btn + txt : txt + btn) + '</div>';
    boxes.push(el);

    var b = el.querySelector('.lk-btn');
    var badge = el.querySelector('.lk-combo');
    var combo = 0, comboTimer = null;
    b.addEventListener('click', function () {
      combo++; mine++; pending++; saveMine(); paint();
      b.classList.add('on');
      b.classList.remove('pop'); void b.offsetWidth; b.classList.add('pop');
      var big = mine % 10 === 0;
      burst(b, big ? 14 : 3 + Math.min(combo, 6), big);
      if (navigator.vibrate) { try { navigator.vibrate(big ? [12, 30, 12] : 8); } catch (e) { /* 진동 없음 */ } }
      if (combo >= 2) {
        badge.textContent = '+' + combo + (combo >= 5 ? ' 콤보!' : '');
        badge.classList.add('show');
        badge.classList.remove('bump'); void badge.offsetWidth; badge.classList.add('bump');
      }
      if (mine === 100) say('💯 100번! 고마워요');
      else if (mine === 50) say('🔥 50번! 진심이 느껴져요');
      else if (mine === 10) say('☕ 더블샷 추가!');
      clearTimeout(comboTimer);
      comboTimer = setTimeout(function () { badge.classList.remove('show'); combo = 0; }, 900);
      if (pending >= MAX_SEND) send(false);
      else { clearTimeout(timer); timer = setTimeout(function () { send(false); }, IDLE_MS); }
    });
  }

  function init() {
    var els = document.querySelectorAll('[data-like-box]');
    if (!els.length) return;
    var st = document.createElement('style'); st.textContent = CSS; document.head.appendChild(st);
    mine = readMine();
    for (var i = 0; i < els.length; i++) mount(els[i]);
    paint();
    load();
    // 떠나기 전에 남은 탭을 보낸다
    window.addEventListener('pagehide', function () { send(true); });
    document.addEventListener('visibilitychange', function () { if (document.hidden) send(true); });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
