// '지금 미국' 박스 맨 아래 '지금 돈은 어디로' — S&P 500 영역 지도(칸 크기 = 거래대금 몫, 칸 안 = 시총 상위 3 + 거래 급증 1, 색 = 지금 등락)
// 2026-12-07 사용자 결정 B3안(docs/prototypes/2026-12-07-us-sector-flow-b3.html). 숫자는 /api/stocks-live?sectors=1 그대로.
// 종목 칸 툴팁 — PC는 마우스를 올리면 커서 옆에, 휴대폰은 누르면 지도 아래 카드로(docs/prototypes/2026-12-07-sector-map-tooltip.html).
(function(){
  var SMALL=3;          // 거래대금 몫 3% 미만 영역은 '그 밖' 칸 하나로 묶는다(작은 칸이 찌그러지지 않게)
  var HDR=22;           // 영역 칸 머리 줄 높이(px)
  var POLL_LIVE=120000, POLL_IDLE=300000;   // 장중 2분 — 엣지 캐시(60+60초)와 맞춰 한 사람이 보고 있어도 2분에 한 번만 계산된다(2026-12-07)

  // 색은 보이는 숫자 기준 — 소수 n자리로 0.0%가 되면 회색(0.04%를 '+'색 0.0%로 보이지 않게, 2026-12-07)
  function cls(v,n){ return (typeof v!=='number'||!isFinite(v)||Number(v.toFixed(n==null?2:n))===0)?'z':(v>0?'up':'dn'); }
  function pc(v,n){
    if(typeof v!=='number'||!isFinite(v)) return '—';
    n=n==null?2:n;
    var r=v.toFixed(n); if(Number(r)===0) return (0).toFixed(n)+'%';
    return (v>0?'+':'')+r+'%';
  }
  // 색 9단계 — 경계 ±0.25 · ±0.75 · ±1.5%. 오르내림에만 빨강·파랑을 쓴다.
  function tone(v){
    if(typeof v!=='number'||!isFinite(v)||Number(v.toFixed(1))===0) return 't0';   // 칸은 소수 한 자리로 보인다 — 0.0%면 회색
    var a=Math.abs(v), k=a<0.25?1:a<0.75?2:a<1.5?3:4;
    return (v>0?'u':'d')+k;
  }
  function josa(w,a,b){
    var c=w.charCodeAt(w.length-1);
    return (c>=0xAC00&&c<=0xD7A3&&(c-0xAC00)%28)?w+a:w+b;
  }
  // 한 줄 판정 — 숫자에서 고정 문구로만 고른다(LLM 없음).
  function say(groups){
    var g=groups.filter(function(x){ return typeof x.now==='number'&&isFinite(x.now); });
    if(g.length<2) return '';
    g.sort(function(a,b){ return b.now-a.now; });
    var top=g[0], bot=g[g.length-1];
    if(top.now>=0.05&&bot.now<=-0.05)
      return josa(bot.name,'이','가')+' 가장 많이 내리고('+pc(bot.now)+') '+josa(top.name,'은','는')+' 가장 많이 올라요('+pc(top.now)+').';
    if(top.now<0.05) return '모든 영역이 내리거나 제자리예요. '+josa(bot.name,'이','가')+' 가장 많이 밀려요('+pc(bot.now)+').';
    return '모든 영역이 오르거나 제자리예요. '+josa(top.name,'이','가')+' 가장 많이 올라요('+pc(top.now)+').';
  }
  function dateLabel(ymd){
    var m=/^(\d{4})-(\d{2})-(\d{2})$/.exec(ymd||''); if(!m) return '';
    var d=new Date(Date.UTC(+m[1],+m[2]-1,+m[3]));
    return (+m[2])+'/'+(+m[3])+'('+'일월화수목금토'[d.getUTCDay()]+') 종가 대비';
  }
  // 지금 어느 시간대 체결인지 — 가장 최근 체결(latestAt)의 뉴욕 시각으로 정한다. 10분 안 체결이 없으면 빈 문자열(장이 쉬는 중).
  function sessionName(latestAt,nowMs){
    var at=Date.parse(latestAt||'');
    if(!isFinite(at)||nowMs-at>600e3) return '';
    var p=new Intl.DateTimeFormat('en-US',{timeZone:'America/New_York',hourCycle:'h23',hour:'2-digit',minute:'2-digit'}).formatToParts(new Date(at));
    var hm=Number(p.find(function(x){return x.type==='hour';}).value)*60+Number(p.find(function(x){return x.type==='minute';}).value);
    if(hm<240||hm>=1200) return '주간거래';
    if(hm<570) return '프리장';
    if(hm<960) return '정규장';
    return '애프터장';
  }
  // 칸 나누기(squarified treemap) — items: [[값, 데이터]], 큰 값부터. 결과 [x,y,w,h,데이터]
  function squarify(items,W,H){
    var out=[], x=0, y=0, w=W, h=H; items=items.slice();
    while(items.length){
      var horiz=w>=h, side=horiz?h:w, total=0, i;
      for(i=0;i<items.length;i++) total+=items[i][0];
      var row=[], best=null;
      for(i=0;i<items.length;i++){
        var tr=row.concat([items[i]]), s=0, j; for(j=0;j<tr.length;j++) s+=tr[j][0];
        var th=s/total*(horiz?w:h), worst=0;
        for(j=0;j<tr.length;j++){ var l=tr[j][0]/s*side; worst=Math.max(worst, Math.max(l/th, th/l)); }
        if(best!==null&&worst>best) break;
        row=tr; best=worst;
      }
      var rs=0; row.forEach(function(it){ rs+=it[0]; });
      var thick=rs/total*(horiz?w:h), off=0;
      row.forEach(function(it){
        var l=it[0]/rs*side;
        out.push(horiz?[x,y+off,thick,l,it[1]]:[x+off,y,l,thick,it[1]]);
        off+=l;
      });
      if(horiz){ x+=thick; w-=thick; } else { y+=thick; h-=thick; }
      items=items.slice(row.length);
    }
    return out;
  }
  // 작은 영역을 '그 밖' 하나로 — 묶을 영역이 하나뿐이면 그대로 둔다
  function groupsOf(groups){
    var big=[], small=[];
    groups.forEach(function(g){ (g.share>=SMALL?big:small).push(g); });
    if(small.length<2) return groups.slice();
    var s=0; small.forEach(function(g){ s+=g.share; });
    small.sort(function(a,b){ return b.share-a.share; });
    return big.concat([{key:'etc', name:'그 밖', share:s, etc:small}]);
  }
  function pos(x,y,w,h,W,H){
    return 'left:'+(x/W*100).toFixed(2)+'%;top:'+(y/H*100).toFixed(2)+'%;width:'+(w/W*100).toFixed(2)+'%;height:'+(h/H*100).toFixed(2)+'%';
  }
  function esc(s){ return String(s).replace(/[&<>"]/g,function(c){ return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]; }); }
  function mapHtml(groups,W,H){
    var cells=squarify(groupsOf(groups).filter(function(g){ return g.share>0; })
      .sort(function(a,b){ return b.share-a.share; }).map(function(g){ return [g.share,g]; }),W,H);
    var mob=W<=560;
    return cells.map(function(c){
      var x=c[0], y=c[1], w=c[2], h=c[3], g=c[4], st=pos(x,y,w,h,W,H);
      if(g.etc){
        var rows=g.etc.map(function(e){ return '<div class="usm-er"><span>'+esc(e.name)+'</span><b class="'+cls(e.now)+'">'+pc(e.now)+'</b></div>'; }).join('');
        return '<div class="usm-t usm-etc" style="'+st+'"><div class="usm-en">그 밖 '+g.etc.length+'개 영역</div>'+rows+'</div>';
      }
      // 칸 안 4종목(시총 상위 3 + 거래 급증 1)을 같은 크기로(B3안)
      var ih=Math.max(h-HDR,1), top=(g.top||[]).slice(0,4);
      var sub=squarify(top.map(function(t){ return [1,t]; }),w,ih);
      // 납작한 칸에 4종목이 한 줄로 서면 칸이 너무 좁아 티커가 잘린다 → 2×2로 놓는다
      if(top.length===4&&ih>=44&&sub.some(function(c){ return c[2]<40; }))
        sub=top.map(function(t,i){ return [(i%2)*w/2, Math.floor(i/2)*ih/2, w/2, ih/2, t]; });
      var inner=sub.map(function(s){
        var t=s[4], small=s[2]<(mob?46:40)||s[3]<(mob?34:30), xs=s[2]<40;
        // 넷째 칸이 '거래 급증' 종목이면(vr) 오른쪽 위에 주황 배지 '🔥 1.8배'(작은 칸은 🔥만, CSS) — 2026-12-07 B안
        var vr=(typeof t.vr==='number')?t.vr.toFixed(1)+'배':'', tight=small||s[2]<72||s[3]<70;   // 가운데 두 줄(약 32px)과 위쪽 배지가 겹치지 않으려면 높이 70px 이상 — 아니면 🔥만
        return '<div class="usm-s '+tone(t.now)+(small?' sm':'')+(xs?' xs':'')+(vr?' usm-surge'+(tight?' usm-tight':''):'')+'"'+(vr?' data-vr="'+vr+'"':'')+' data-s="'+esc(t.s)+'" style="'+pos(s[0],s[1],s[2],s[3],w,ih)+'"><b>'+esc(t.s)+'</b>'+(small?'':'<span>'+pc(t.now,1)+'</span>')+'</div>';
      }).join('');
      return '<div class="usm-t usm-g" style="'+st+'"><div class="usm-h"><span>'+esc(g.name)+'</span><b class="'+cls(g.now)+'">'+pc(g.now)+'</b></div><div class="usm-in">'+inner+'</div></div>';
    }).join('');
  }
  // ── 종목 툴팁 ── 숫자는 API가 준 그대로(받은 값이 없으면 그 줄을 뺀다)
  function nyMin(ms){
    var p=new Intl.DateTimeFormat('en-US',{timeZone:'America/New_York',hourCycle:'h23',hour:'2-digit',minute:'2-digit'}).formatToParts(new Date(ms));
    return Number(p.find(function(x){return x.type==='hour';}).value)*60+Number(p.find(function(x){return x.type==='minute';}).value);
  }
  function sesOf(ms){ var hm=nyMin(ms); return hm<240||hm>=1200?'주간거래':hm<570?'프리장':hm<960?'정규장':'애프터장'; }
  function kst(ms){ var d=new Date(ms+9*3600e3); return String(d.getUTCHours()).padStart(2,'0')+':'+String(d.getUTCMinutes()).padStart(2,'0'); }
  function md(ymd){ var m=/^\d{4}-(\d{2})-(\d{2})$/.exec(ymd||''); return m?(+m[1])+'/'+(+m[2]):''; }
  // 52주 최고·최저 날짜 — 올해가 아니면 연도를 붙인다('12/17'이 다가올 날처럼 읽히지 않게)
  function mdY(ymd,nowMs){ var y=/^(\d{4})-/.exec(ymd||''); return y&&+y[1]!==new Date(nowMs+9*3600e3).getUTCFullYear()?y[1]+'/'+md(ymd):md(ymd); }
  function usd(v){ return '$'+v.toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2}); }
  function shares(v){
    if(v>=1e8) return (v/1e8).toFixed(1).replace(/\.0$/,'')+'억 주';
    if(v>=1e4) return Math.round(v/1e4).toLocaleString('ko-KR')+'만 주';
    return Math.round(v).toLocaleString('ko-KR')+'주';
  }
  function where(p,lo,hi){
    if(p<lo) return '52주 최저보다 아래';
    if(p>hi) return '52주 최고보다 위';
    if(p<=lo*1.03) return '52주 최저 근처';
    if(p>=hi*0.97) return '52주 최고 근처';
    var r=(p-lo)/(hi-lo);
    return r<1/3?'52주 범위 아래쪽':r<2/3?'52주 범위 중간':'52주 범위 위쪽';
  }
  function tipHtml(it,sheet,nowMs){
    if(nowMs==null) nowMs=Date.now();
    var t=(it&&it.t)||{}, out=[], name=t.ko||t.en||'';
    out.push((sheet?'<button type="button" class="ut-x" aria-label="닫기">×</button>':'')+'<div class="ut-nm"><b>'+esc(it.s)+'</b>'+(name?'<span>'+esc(name)+'</span>':'')+'</div>'+(t.ko&&t.en?'<div class="ut-en">'+esc(t.en)+'</div>':''));
    var at=Date.parse(t.at||'');
    if(t.px&&typeof it.now==='number'&&isFinite(at)) out.push('<div class="ut-px"><b>'+usd(t.px)+'</b><span class="ut-pct '+cls(it.now)+'">'+pc(it.now)+'</span><span class="ut-when">· '+sesOf(at)+' '+kst(at)+'</span></div>');
    else if(t.cl) out.push('<div class="ut-px"><b>'+usd(t.cl)+'</b><span class="ut-when">'+(t.cd?md(t.cd)+' ':'')+'종가 · 그 뒤 체결 없음</span></div>');
    if(t.vol){
      var vr=t.avg?t.vol/t.avg:null;
      out.push('<div class="ut-row"><span class="ut-lbl">'+(t.md?md(t.md)+' ':'')+'정규장 거래</span> '+shares(t.vol)+(vr?' · '+(vr>=1.5?'<em>평소의 '+vr.toFixed(1)+'배</em>':'평소의 '+vr.toFixed(1)+'배'):'')+'</div>');
    }
    var p=t.px||t.cl;
    if(t.hi>t.lo&&p>0){
      var x=Math.max(0,Math.min(100,(p-t.lo)/(t.hi-t.lo)*100));
      out.push('<div class="ut-rng"><div class="ut-rt"><span>'+where(p,t.lo,t.hi)+'</span><span class="ut-lbl">최고보다 '+pc((p/t.hi-1)*100,1)+'</span></div><div class="ut-bar"><i style="left:'+x.toFixed(1)+'%"></i></div><div class="ut-ends"><span>최저 '+usd(t.lo)+(t.lod?' ('+mdY(t.lod,nowMs)+')':'')+'</span><span>최고 '+usd(t.hi)+(t.hid?' ('+mdY(t.hid,nowMs)+')':'')+'</span></div></div>');
    }
    return out.join('');
  }
  // 휴대폰(560px 이하)은 칸이 좁아 배지에 🔥만 남는다 — 지도 아래에 거래가 몰린 종목을 배수와 함께 한 줄로 모은다(2026-12-07 시안 E안)
  function surgeList(groups){
    var items=[];
    groups.forEach(function(g){ (g.top||[]).forEach(function(t){ if(typeof t.vr==='number') items.push({g:g.name, t:t}); }); });
    items.sort(function(a,b){ return b.t.vr-a.t.vr; });   // 배수 큰 순으로 4개만(2026-12-07 — 7줄이면 너무 길었다)
    items=items.slice(0,4).map(function(x){ return '<span class="usm-sv">'+esc(x.g)+' <b>'+esc(x.t.s)+'</b> <span class="'+cls(x.t.now,1)+'">'+pc(x.t.now,1)+'</span> · 거래 '+x.t.vr.toFixed(1)+'배</span>'; });
    return items.length?'<div class="usm-sl"><p>🔥 평소보다 거래가 몰린 종목</p>'+items.join('')+'</div>':'';
  }
  var LEGEND='<div class="usm-lg"><span>지금 등락</span><span class="lt">−1.5%</span><i class="d4"></i><i class="d3"></i><i class="d2"></i><i class="d1"></i><i class="t0"></i><i class="u1"></i><i class="u2"></i><i class="u3"></i><i class="u4"></i><span class="lt">+1.5%</span></div>';
  function html(data,W){
    if(!data||!Array.isArray(data.groups)||data.groups.length<4) return '';
    var H=W<=560?460:400, line=say(data.groups), dl=dateLabel(data.date), ses=sessionName(data.latestAt,Date.now());
    var lab=(ses?'<span class="upd-badge usm-ses"><span class="dot"></span>'+ses+'</span>':'')+(dl?'<span class="usm-dl">'+dl+'</span>':'');   // 지금 미국 배지와 같은 회색 태그
    return '<div class="ue-st"><h4>지금 돈은 어디로</h4>'+(lab?'<span class="usm-lab">'+lab+'</span>':'')+'</div>'
      +'<p class="ue-sd">S&amp;P 500을 영역으로 나눴어요. 칸 크기는 최근 정규장 거래대금 몫, 칸 안은 시가총액 상위 3종목과, 평소보다 거래가 가장 많이 늘어난 1종목이에요.</p>'
      +(line?'<p class="usm-say">'+line+'</p>':'')
      +'<div class="usm-map" style="height:'+H+'px">'+mapHtml(data.groups,W,H)+'</div>'+(W<=560?surgeList(data.groups):'')+LEGEND
      +'<p class="usm-ft">미국은 개인·기관·외국인 매매를 공개하지 않아 \'수급\'은 거래대금이 어디에 몰렸는지로 봐요. 영역 등락은 시가총액 가중 평균, 직전 종가 뒤 체결이 없는 종목은 빼요. 시세는 로빈후드 기준이에요.</p>';
  }

  var last=null, lastW=0, pollId=null, curPoll=0, openS=null;
  function item(s){
    var r=null;
    (last&&last.groups||[]).forEach(function(g){ (g.top||[]).forEach(function(t){ if(t.s===s) r=t; }); });
    return r;
  }
  function hideTip(){ var t=document.querySelector('#us-sector-map .usm-tip:not(.sheet)'); if(t) t.remove(); }
  // 휴대폰 카드 — 지도 바로 아래. 같은 칸을 다시 누르거나 ×로 닫는다. 2분마다 다시 그려도 열린 카드는 유지한다.
  function openSheet(el,s){
    var old=el.querySelector('.usm-tip.sheet'); if(old) old.remove();
    el.querySelectorAll('.usm-s.on').forEach(function(x){ x.classList.remove('on'); });
    var it=item(s), map=el.querySelector('.usm-map'), cell=el.querySelector('.usm-s[data-s="'+s+'"]');
    if(!it||!map||!cell){ openS=null; return; }
    openS=s; cell.classList.add('on');
    var c=document.createElement('div'); c.className='usm-tip sheet'; c.innerHTML=tipHtml(it,true);
    map.insertAdjacentElement('afterend',c);
  }
  function bindTip(el){
    if(el.__tipBound) return; el.__tipBound=true;
    el.addEventListener('mousemove',function(e){
      var map=el.querySelector('.usm-map'), cell=e.target.closest&&e.target.closest('.usm-s[data-s]');
      if(!map||lastW<=560||!cell){ hideTip(); return; }
      var tip=map.querySelector('.usm-tip');
      if(!tip){ tip=document.createElement('div'); tip.className='usm-tip'; map.appendChild(tip); }
      if(tip.getAttribute('data-s')!==cell.getAttribute('data-s')){ tip.innerHTML=tipHtml(item(cell.getAttribute('data-s'))||{s:cell.getAttribute('data-s')}); tip.setAttribute('data-s',cell.getAttribute('data-s')); }
      var r=map.getBoundingClientRect(), x=e.clientX-r.left+14, y=e.clientY-r.top+14;
      if(x+tip.offsetWidth>r.width) x=e.clientX-r.left-tip.offsetWidth-14;
      if(y+tip.offsetHeight>r.height) y=Math.max(0,e.clientY-r.top-tip.offsetHeight-14);
      tip.style.left=Math.max(0,x)+'px'; tip.style.top=y+'px';
    });
    el.addEventListener('mouseleave',hideTip);
    el.addEventListener('click',function(e){
      if(e.target.closest('.usm-tip.sheet .ut-x')){ openSheet(el,null); return; }
      if(lastW>560) return;
      var cell=e.target.closest('.usm-s[data-s]'); if(!cell) return;
      var s=cell.getAttribute('data-s');
      openSheet(el,openS===s?null:s);
    });
  }
  function root(){
    var el=document.getElementById('us-sector-map');
    if(el) return el;
    var box=document.getElementById('us-evening'); if(!box) return null;
    el=document.createElement('div'); el.className='ue-sec usm'; el.id='us-sector-map'; el.hidden=true;
    box.appendChild(el);
    return el;
  }
  function render(){
    var el=root(); if(!el) return;
    var W=el.clientWidth||(el.parentNode&&el.parentNode.clientWidth)||0;
    if(!W){ if(last) setTimeout(render,1000); return; }   // 박스가 아직 숨어 있으면(시간대 판정 전) 잠시 뒤 다시
    var h=html(last,W);
    el.hidden=!h;
    if(h){ el.innerHTML=h; lastW=W; bindTip(el); if(openS&&W<=560) openSheet(el,openS); else openS=null; }
  }
  function setPoll(ms){
    if(pollId&&curPoll===ms) return;
    if(pollId) clearInterval(pollId);
    curPoll=ms; pollId=setInterval(load,ms);
  }
  // 보이는 시간 — 한국 시각 08:00 ~ 다음 날 01:00(미국 정규장 시작 뒤 1시간 반까지). 01:00~08:00엔 영역을 빼고 부르지도 않는다(2026-12-07 사용자 결정).
  function shownAt(ms){ var h=new Date(ms+9*3600e3).getUTCHours(); return h>=8||h<1; }
  function off(){
    var el=document.getElementById('us-sector-map');
    if(el){ el.hidden=true; el.innerHTML=''; }
    last=null; lastW=0; openS=null;
    setPoll(POLL_IDLE);   // 5분마다 시각만 보고, 08:00이 되면 다시 부른다
  }
  function load(){
    if(!shownAt(Date.now())){ off(); return; }
    if(last&&document.hidden) return;
    fetch('/api/stocks-live?sectors=1',{cache:'no-store'}).then(function(r){ return r.ok?r.json():null; }).catch(function(){ return null; })
      .then(function(j){
        if(!shownAt(Date.now())){ off(); return; }
        var s=j&&j.sectors;
        if(s) last=s;
        render();
        var at=Date.parse((s&&s.latestAt)||'');
        setPoll(isFinite(at)&&Date.now()-at<600e3?POLL_LIVE:POLL_IDLE);
      });
  }
  var rt=null;
  window.__usm={cls:cls, tipHtml:tipHtml, where:where, shares:shares, surgeList:surgeList, shownAt:shownAt, sessionName:sessionName, say:say, tone:tone, pc:pc, squarify:squarify, groupsOf:groupsOf, html:html, dateLabel:dateLabel};
  if(typeof document!=='undefined'&&document.getElementById){
    document.addEventListener('visibilitychange',function(){ if(!document.hidden&&pollId) load(); });
    window.addEventListener('resize',function(){
      clearTimeout(rt); rt=setTimeout(function(){ var el=document.getElementById('us-sector-map'); if(el&&last&&el.clientWidth!==lastW&&shownAt(Date.now())) render(); },150);
    });
    if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',load); else load();
  }
})();
