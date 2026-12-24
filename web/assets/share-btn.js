// 글 페이지 상단 공유 버튼 — 휴대폰은 공유 창, PC는 링크 복사 (2026-12-24)
(function () {
  function meta(sel, attr) { var el = document.querySelector(sel); return el ? el.getAttribute(attr) : ''; }

  // 주소 뒤에 붙은 추적 값(?utm…)이 함께 퍼지지 않게 대표 주소를 쓴다
  function shareData() {
    return {
      title: meta('meta[property="og:title"]', 'content') || document.title,
      url: meta('link[rel="canonical"]', 'href') || location.href.split(/[?#]/)[0]
    };
  }

  // 카카오톡 같은 앱 안 브라우저는 클립보드 API를 막기도 해서 옛 방식으로 한 번 더 해 본다
  function oldCopy(text) {
    var t = document.createElement('textarea');
    t.value = text; t.setAttribute('readonly', '');
    t.style.cssText = 'position:fixed;top:0;opacity:0;font-size:16px';
    document.body.appendChild(t); t.select();
    var ok = false;
    try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
    t.remove();
    return ok;
  }
  function copy(text) {
    if (!navigator.clipboard) return Promise.resolve(oldCopy(text));
    return navigator.clipboard.writeText(text).then(function () { return true; }, function () { return oldCopy(text); });
  }

  function log(method) {
    if (typeof gtag === 'function') gtag('event', 'share', { method: method, content_type: 'article', item_id: location.pathname });
  }

  document.querySelectorAll('[data-share]').forEach(function (btn) {
    var label = btn.querySelector('span'), timer = null;
    function copyLink(d) {
      return copy(d.url).then(function (ok) {
        if (!ok) { window.prompt('이 주소를 복사해 주세요.', d.url); return; }
        log('copy');
        label.textContent = '링크 복사됨';
        clearTimeout(timer);
        timer = setTimeout(function () { label.textContent = '공유'; }, 2000);
      });
    }
    btn.addEventListener('click', function () {
      var d = shareData();
      if (navigator.share && matchMedia('(pointer:coarse)').matches) {
        return navigator.share(d).then(function () { log('native'); }, function (e) {
          if (!e || e.name !== 'AbortError') return copyLink(d);   // 사용자가 닫은 것은 그대로 둔다
        });
      }
      return copyLink(d);
    });
  });
})();
