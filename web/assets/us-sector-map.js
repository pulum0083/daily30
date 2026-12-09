// '지금 미국' 박스 맨 아래 '지금 돈은 어디로' — S&P 500 테마·영역 지도(칸 크기 = 거래대금 몫, 색·숫자 = 묶음 평균 등락, 점 = 소속 종목 등락)
// 2026-12-07 사용자 결정 4안(docs/prototypes/2026-12-07-sector-map-themes-v3.html). 숫자는 /api/stocks-live?sectors=1 그대로.
// 위 '지금 쏠린 묶음' 단추와 칸을 누르면 그 묶음 종목이 지도 아래 펼쳐진다. 종목 줄을 누르면 그 줄 아래에 상세 카드(PC·휴대폰 같음).
(function(){
  var SMALL=3;          // 거래대금 몫 3% 미만 영역은 '그 밖' 칸 하나로 묶는다(작은 칸이 찌그러지지 않게)
  var SMALL_MOB=5;      // 휴대폰은 지도가 좁아 5% 미만까지 아래 띠로 옮긴다(2026-12-07)
  var HOT_MIN=7;        // 쏠린 묶음은 거래대금 몫이 작아도 칸을 이만큼(%)은 키워 보인다(보안 2.7%가 '그 밖'에 묻히던 문제)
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
  function groupsOf(groups,lim){
    var big=[], small=[]; lim=lim||SMALL;
    groups.forEach(function(g){ (g.share>=lim||g.hot?big:small).push(g); });   // 쏠린 묶음은 접지 않는다
    if(small.length<2) return groups.slice();
    var s=0; small.forEach(function(g){ s+=g.share; });
    small.sort(function(a,b){ return b.share-a.share; });
    return big.concat([{key:'etc', name:'그 밖', share:s, etc:small}]);
  }
  function pos(x,y,w,h,W,H){
    return 'left:'+(x/W*100).toFixed(2)+'%;top:'+(y/H*100).toFixed(2)+'%;width:'+(w/W*100).toFixed(2)+'%;height:'+(h/H*100).toFixed(2)+'%';
  }
  function esc(s){ return String(s).replace(/[&<>"]/g,function(c){ return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]; }); }
  // 칸 안 점 분포(2026-12-07 A안, docs/prototypes/2026-12-07-sector-band-variants.html) — 소속 종목마다 점 하나를 −6%~+6% 축에 찍는다.
  // 같이 움직였는지와 얼마나 움직였는지를 함께 보여준다. 축 밖 종목은 끝에 붙이고 ‹ › 표시, 검은 막대는 묶음 평균.
  var DOT_MAX=6;
  function dotX(v){ return ((Math.max(-DOT_MAX,Math.min(DOT_MAX,v))+DOT_MAX)/(2*DOT_MAX)*100).toFixed(1); }
  // full=false면 점만(눈금·종목 수 줄 없이) — 높이가 낮은 칸에서 이름이 위아래로 잘리지 않게(2026-12-07 휴대폰 AI 인프라 칸)
  function band(g,full){
    var b=g.band||[]; if(!b.length) return '';
    var lo=b.some(function(v){ return v<-DOT_MAX; }), hi=b.some(function(v){ return v>DOT_MAX; });
    return '<div class="usm-dots"><span class="z"></span>'
      +b.map(function(v){ return '<i class="'+(Math.abs(v)<0.25?'fl':v>0?'up':'dn')+'" style="left:'+dotX(v)+'%"></i>'; }).join('')
      +(typeof g.now==='number'?'<b style="left:'+dotX(g.now)+'%"></b>':'')
      +(lo?'<span class="o l">‹</span>':'')+(hi?'<span class="o r">›</span>':'')+'</div>'
      +(full===false?'':'<div class="usm-ax"><span>−6%</span><span>0</span><span>+6%</span></div>'
      +'<div class="usm-bk">'+b.length+'종목'+(g.up2?' · ▲2%↑ '+g.up2:'')+(g.dn2?' · ▼2%↓ '+g.dn2:'')+'</div>');
  }
  // '거래 적은 영역' 줄들 — 지도 칸 안(PC)과 지도 아래 넓은 띠(휴대폰)가 같이 쓴다
  function etcRows(g){ return g.etc.map(function(e){ return '<div class="usm-er" data-g="'+esc(e.key)+'"><span>'+esc(e.name)+'</span><b class="'+cls(e.now)+'">'+pc(e.now)+'</b></div>'; }).join(''); }
  function etcHead(lim){ return '<div class="usm-en">거래 적은 영역<small>몫 '+(lim||SMALL)+'%↓</small></div>'; }
  // 휴대폰(560px 이하)은 '거래 적은 영역'을 지도 칸에서 빼 지도 아래 전체 폭 띠로 둔다 — 칸 안에선 이름이 'IT 하…'로 잘렸다(2026-12-07)
  function etcWide(groups){
    var g=groupsOf(groups,SMALL_MOB).filter(function(x){ return x.etc&&x.share>0; })[0];
    return g?'<div class="usm-etcw">'+etcHead(SMALL_MOB)+'<div class="usm-etcg">'+etcRows(g)+'</div></div>':'';
  }
  function mapHtml(groups,W,H,noEtc){
    var cells=squarify(groupsOf(groups,noEtc?SMALL_MOB:SMALL).filter(function(g){ return g.share>0&&!(noEtc&&g.etc); })
      .map(function(g){ return [g.hot?Math.max(g.share,HOT_MIN):g.share,g]; }).sort(function(a,b){ return b[0]-a[0]; }),W,H);
    return cells.map(function(c){
      var w=c[2], h=c[3], g=c[4], st=pos(c[0],c[1],w,h,W,H), small=w<84||h<62;
      if(g.etc){
        return '<div class="usm-t usm-etc" style="'+st+'">'+etcHead()+etcRows(g)+'</div>';
      }
      return '<div class="usm-t usm-g '+tone(g.now)+(g.hot?' usm-hot':'')+(small?' sm':'')+'" data-g="'+esc(g.key)+'" style="'+st+'"><div class="usm-n">'+esc(g.name)+'</div><div class="usm-v">'+pc(g.now)+'</div>'+(w>=96&&h>=130?band(g):w>=96&&h>=86?band(g,false):'')+'</div>';
    }).join('');
  }
  // '지금 쏠린 묶음' — 서버가 정한 hot(같은 방향 2% 넘게 움직인 종목 수)이 있는 묶음, 크게 움직인 순
  function hotPills(groups){
    var hs=groups.filter(function(g){ return g.hot; }).sort(function(a,b){ return Math.abs(b.now)-Math.abs(a.now); });
    if(!hs.length) return '';
    return '<div class="usm-hot2"><p>지금 쏠린 묶음</p>'+hs.map(function(g){ return '<button type="button" class="usm-pill" data-g="'+esc(g.key)+'">'+esc(g.name)+' <b class="'+cls(g.now)+'">'+pc(g.now)+'</b><small>'+g.hot+'/'+g.n+'종목 '+(g.now>0?'+2%↑':'−2%↓')+'</small></button>'; }).join('')+'</div>';
  }
  // 펼친 종목 목록 — 서버가 묶음 방향으로 크게 움직인 순 12개를 준다. 종목 줄을 누르면 그 줄 아래 상세 카드
  // 머리 — 평균·대표 ETF 숫자를 이름 바로 옆에 둔다(2026-12-07 사용자 결정: PC는 한 줄로 합친 B, 폰은 이름 옆에 붙인 A).
  // 묶음 평균은 시가총액 가중이라 ETF와 다를 수 있어 차이를 함께 적는다.
  function etfCmp(etf,avg){
    if(typeof avg!=='number') return '';
    var d=Math.round((etf-avg)*10)/10;
    if(d===0) return '평균과 같음';
    var a=Math.abs(d).toFixed(1)+'%p ';
    return '평균보다 '+a+(avg<0?(d>0?'덜 빠짐':'더 빠짐'):(d>0?'더 오름':'덜 오름'));
  }
  function headHtml(g){
    var e=g.etf&&typeof g.etf.now==='number'?g.etf:null, c=e?etfCmp(e.now,g.now):'';
    var nm=esc(g.name)+' '+(g.members||g.n)+'종목', avg='<span class="ue-mu">평균</span><b class="ue-v '+cls(g.now)+'">'+pc(g.now)+'</b>';
    var pcB='<div class="usm-lh usm-pc"><span class="ue-t">'+nm+'</span>'+avg
      +(e?'<span class="ue-sep"></span><span class="ue-k">대표 ETF</span><span class="ue-s" title="'+esc(e.name||'')+'"><b>'+esc(e.s)+'</b></span><b class="ue-v '+cls(e.now)+'">'+pc(e.now)+'</b>'+(c?'<span class="ue-cmp">'+c+'</span>':''):'')+'</div>';
    var moA='<div class="usm-lh usm-mo"><span class="ue-t">'+nm+'</span>'+avg+'</div>'
      +(e?'<div class="usm-etf usm-mo"><span class="ue-k">대표 ETF</span><span class="ue-nm"><b>'+esc(e.s)+'</b> '+esc(e.name||'')+'</span><b class="ue-v '+cls(e.now)+'">'+pc(e.now)+'</b>'+(c?'<span class="ue-cmp">'+c+'</span>':'')+'</div>':'');
    return pcB+moA;
  }
  // 누른 칸 옆 말풍선(2026-12-08 사용자 결정 B안, docs/prototypes/2026-12-08-sector-map-drilldown.html) — 자리는 그린 뒤 placePop이 정한다
  function popHtml(g,all){
    var l=listHtml(g,all); if(!l) return '';
    return '<div class="usm-pop" role="dialog" aria-label="'+esc(g.name)+' 종목"><button type="button" class="usm-px" aria-label="닫기">×</button>'+l+'</div>';
  }
  // 0선 기준 막대(P2안, 2026-12-08) — 가운데가 0, 오른쪽 빨강·왼쪽 파랑. 값이 없으면 빈 막대
  function bar(v,mx){
    var ok=typeof v==='number'&&isFinite(v), w=ok?Math.min(50,Math.abs(v)/mx*50):0;
    return '<span class="usm-bw"><i class="'+cls(v,1)+'" style="'+(ok&&v<0?'right':'left')+':50%;width:'+w.toFixed(1)+'%"></i></span>';
  }
  // 처음엔 앞 LIST_N개만, '외 N종목'을 누르면 나머지를 펼친다(2026-12-08 사용자 결정 — 브로드컴·엔비디아가 12위 밖이라 안 보였다)
  var LIST_N=12;
  function listHtml(g,all){
    if(!g||!(g.list||[]).length) return '';
    var rows=all?g.list:g.list.slice(0,LIST_N), rest=g.list.length-rows.length;
    var more=(g.n||0)-rows.length;
    var mx=Math.max.apply(null,g.list.map(function(x){ return typeof x.now==='number'&&isFinite(x.now)?Math.abs(x.now):0; }).concat([0.5]));   // 막대 끝 = 묶음에서 가장 크게 움직인 종목(최소 0.5%) — 펼쳐도 눈금이 바뀌지 않게 전부로 잰다
    var tail='';
    if(rest>0) tail='<button type="button" class="usm-li more usm-more" data-ga="더 보기 · '+esc(g.name)+'"><span>외 '+more+'종목 더 보기 ›</span></button>';
    else if(all&&g.list.length>LIST_N) tail='<button type="button" class="usm-li more usm-more" data-ga="접기 · '+esc(g.name)+'"><span>접기 ‹</span></button>';
    else if(more>0) tail='<div class="usm-li more"><span>외 '+more+'종목</span></div>';   // 옛 응답(앞 12개만 온 것) — 펼칠 종목이 없다
    return '<div class="usm-lst" data-g="'+esc(g.key)+'">'+headHtml(g)+'<div class="usm-lgr'+(all&&g.list.length>LIST_N?' all':'')+'">'
      +rows.map(function(x){ var nm=(x.t&&(x.t.ko||x.t.en))||''; return '<div class="usm-li" data-s="'+esc(x.s)+'"><span><b>'+esc(x.s)+'</b> '+esc(nm)+(typeof x.vr==='number'?' <em>🔥 '+(x.t&&x.t.md?md(x.t.md)+' ':'')+'거래 '+x.vr.toFixed(1)+'배</em>':'')+'</span>'+bar(x.now,mx)+'<b class="'+cls(x.now,1)+'">'+pc(x.now,1)+'</b></div>'; }).join('')
      +tail+'</div></div>';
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
  // 종목 상세(툴팁·휴대폰 카드) — 다듬은 T2+T3안(2026-12-08 사용자 결정, docs/prototypes/2026-12-08-sector-map-stock-card.html).
  // 가격·등락 배지를 크게 → 무엇 대비인지 한 줄 → 칸 셋(거래 배수 · 52주 최고보다 · 최저보다) → 52주 막대. 받은 값이 없으면 그 칸·줄을 뺀다.
  function tipHtml(it,sheet,nowMs){
    if(nowMs==null) nowMs=Date.now();
    var t=(it&&it.t)||{}, out=[], name=t.ko||t.en||'';
    out.push((sheet?'<button type="button" class="ut-x" aria-label="닫기">×</button>':'')+'<div class="ut-nm"><b>'+esc(it.s)+'</b>'+(name?'<span>'+esc(name)+'</span>':'')+'</div>'+(t.ko&&t.en?'<div class="ut-en">'+esc(t.en)+'</div>':''));
    var at=Date.parse(t.at||''), cl=t.cl?(t.cd?md(t.cd)+' ':'')+'종가 '+usd(t.cl):'';
    if(t.px&&typeof it.now==='number'&&isFinite(at))
      out.push('<div class="ut-px"><b>'+usd(t.px)+'</b><span class="ut-pill '+cls(it.now)+'">'+pc(it.now)+'</span></div><div class="ut-when">'+sesOf(at)+' '+kst(at)+' 체결'+(cl?' · '+cl+' 대비':'')+'</div>');
    else if(t.cl) out.push('<div class="ut-px"><b>'+usd(t.cl)+'</b></div><div class="ut-when">'+(t.cd?md(t.cd)+' ':'')+'종가 · 그 뒤 체결 없음</div>');
    var p=t.px||t.cl, rng=t.hi>t.lo&&p>0, tiles=[];
    if(t.vol){
      var vr=t.avg?t.vol/t.avg:null;
      tiles.push('<div class="ut-tl'+(vr>=1.5?' ut-hot':'')+'"><span>'+(t.md?md(t.md)+' ':'')+'거래</span><b>'+(vr?vr.toFixed(1)+'배':shares(t.vol))+'</b>'+(vr?'<small>'+shares(t.vol)+'</small>':'')+'</div>');
    }
    if(rng){
      tiles.push('<div class="ut-tl"><span>최고보다</span><b>'+pc((p/t.hi-1)*100,1)+'</b><small>'+usd(t.hi)+'</small></div>');
      tiles.push('<div class="ut-tl"><span>최저보다</span><b>'+pc((p/t.lo-1)*100,1)+'</b><small>'+usd(t.lo)+'</small></div>');
    }
    if(tiles.length) out.push('<div class="ut-tiles">'+tiles.join('')+'</div>');
    if(rng){
      var x=Math.max(0,Math.min(100,(p-t.lo)/(t.hi-t.lo)*100));
      out.push('<div class="ut-rng"><div class="ut-rt"><span>52주 범위</span><b>'+where(p,t.lo,t.hi).replace('52주 ','').replace('범위 ','')+'</b></div><div class="ut-bar"><i style="left:'+x.toFixed(1)+'%"></i></div><div class="ut-ends"><span><em>최저</em>'+usd(t.lo)+(t.lod?' ('+mdY(t.lod,nowMs)+')':'')+'</span><span><em>최고</em>'+usd(t.hi)+(t.hid?' ('+mdY(t.hid,nowMs)+')':'')+'</span></div></div>');
    }
    return out.join('');
  }
  var LEGEND='<div class="usm-lg"><span>지금 등락</span><span class="lt">−1.5%</span><i class="d4"></i><i class="d3"></i><i class="d2"></i><i class="d1"></i><i class="t0"></i><i class="u1"></i><i class="u2"></i><i class="u3"></i><i class="u4"></i><span class="lt">+1.5%</span></div>';
  function html(data,W,sel,all){
    if(!data||!Array.isArray(data.groups)||data.groups.length<4) return '';
    var mob=W<=560, H=mob?400:380, dl=dateLabel(data.date), ses=sessionName(data.latestAt,Date.now()), pills=hotPills(data.groups), line=pills?'':say(data.groups);
    var g=sel&&data.groups.filter(function(x){ return x.key===sel; })[0];
    var lab=(ses?'<span class="upd-badge usm-ses"><span class="dot"></span>'+ses+'</span>':'')+(dl?'<span class="usm-dl">'+dl+'</span>':'');   // 지금 미국 배지와 같은 회색 태그
    return '<div class="ue-st"><h4>지금 돈은 어디로<a class="help-q" href="/glossary/#us-sector-map" data-tip-title="지금 돈은 어디로 읽는 법" data-tip="칸 하나가 S&amp;P 500의 한 묶음(테마나 영역)이에요.&lt;br&gt;&lt;br&gt;· &lt;b&gt;칸 크기&lt;/b&gt; — 최근 정규장 거래대금 몫. 클수록 돈이 많이 오간 곳이에요.&lt;br&gt;· &lt;b&gt;색·큰 숫자&lt;/b&gt; — 묶음 평균 등락(시가총액 가중). 빨강은 오름, 파랑은 내림.&lt;br&gt;· &lt;b&gt;칸 아래 점&lt;/b&gt; — 소속 종목 하나하나. 가운데 선이 0%, 왼쪽 끝 −6%·오른쪽 끝 +6%예요. 점이 한쪽에 몰려 있으면 다 같이 움직인 거고, 흩어져 있으면 종목마다 갈린 거예요. 검은 막대는 묶음 평균.&lt;br&gt;· &lt;b&gt;주황 &#39;쏠림&#39; 딱지&lt;/b&gt; — 여러 종목이 같은 방향으로 2% 넘게 움직인 묶음이에요.&lt;br&gt;&lt;br&gt;칸을 누르면 그 묶음 종목과 대표 ETF가 펼쳐져요.">?</a></h4>'+(lab?'<span class="usm-lab">'+lab+'</span>':'')+'</div>'
      +'<p class="ue-sd">칸 크기는 거래대금, 색은 등락. 누르면 종목이 보여요.</p>'
      +pills+(line?'<p class="usm-say">'+line+'</p>':'')
      +'<div class="usm-stage"><div class="usm-map'+(g?' dim':'')+'" style="height:'+H+'px">'+mapHtml(data.groups,W,H,mob)+'</div>'+(mob?etcWide(data.groups):'')+popHtml(g,all)+'</div>'+LEGEND
      +'<details class="usm-ftd"'+(ftOpen?' open':'')+'><summary>이 지도는 이렇게 만들었어요</summary><p class="usm-ft">S&amp;P 500을 테마와 영역으로 나눴어요. 칸 크기는 최근 정규장 거래대금 몫, 칸 아래 점은 소속 종목 하나하나로, −6%~+6% 축 위 위치가 그 종목 등락이고 검은 막대는 묶음 평균이에요(축 밖 종목은 끝에 ‹ ›). 테마(반도체·빅테크·소프트웨어·보안·AI 인프라)는 종목을 골라 묶었고, 나머지는 원래 영역에 남겼어요. 주황 \'쏠림\' 딱지는 여러 종목이 함께 2% 넘게 움직인 묶음이고, 작아도 보이게 칸을 키웠어요. 미국은 개인·기관·외국인 매매를 공개하지 않아 \'수급\'은 거래대금이 어디에 몰렸는지로 봐요. 묶음 등락은 시가총액 가중 평균, 직전 종가 뒤 체결이 없는 종목은 빼요. 시세는 로빈후드 기준이에요.</p></details>';
  }

  var ftOpen=false;   // 맨 아래 설명은 기본 접힘(2026-12-07) — 펼쳐 두면 2분마다 다시 그려도 펼친 채로 둔다
  var last=null, lastW=0, pollId=null, curPoll=0, openS=null, sel=null, allOpen=false;   // allOpen — 고른 묶음 종목을 전부 펼쳤는지(2분마다 다시 그려도 유지, 다른 묶음을 고르면 접는다)
  function item(s){
    var r=null;
    (last&&last.groups||[]).forEach(function(g){ (g.list||[]).forEach(function(t){ if(t.s===s) r=t; }); });
    return r;
  }
  // 종목 상세 카드 — 휴대폰은 누른 종목 줄 바로 아래(2026-12-08 — 목록 맨 아래에 뜨면 긴 목록에서 열린 줄 몰랐다).
  // PC는 종목 창 오른쪽(자리가 없으면 왼쪽)에 누른 줄 높이로 띄우고 화살표가 그 줄을 가리킨다(같은 날 S1안,
  // docs/prototypes/2026-12-08-sector-map-side-card.html — 마우스 오버 툴팁은 창을 가리고 옆 줄로 어긋났다).
  // 같은 줄을 다시 누르거나 ×로 닫는다. 2분마다 다시 그려도 열린 카드는 유지한다.
  var SIDE_W=300, SIDE_GAP=12;
  function placeSide(el,c,row){
    var st=el.querySelector('.usm-stage'), p=el.querySelector('.usm-pop'); if(!st||!p) return false;
    var sr=st.getBoundingClientRect(), pr=p.getBoundingClientRect(), rr=row.getBoundingClientRect();
    var at=pr.right+SIDE_GAP+SIDE_W<=window.innerWidth-12?'r':pr.left-SIDE_GAP-SIDE_W>=12?'l':'';
    if(!at) return false;   // 양옆 다 자리가 없으면 줄 아래로
    c.className='usm-tip side at-'+at; st.appendChild(c);
    c.style.left=(at==='r'?pr.right-sr.left+SIDE_GAP:pr.left-sr.left-SIDE_GAP-SIDE_W)+'px';
    // 누른 줄 높이에 두되, 카드 아래가 종목 창·화면 아래를 넘으면 위로 끌어올린다(아래 줄을 눌러도 페이지가 내려가지 않게). 화살표만 그 줄을 가리킨다.
    var ry=rr.top-sr.top+rr.height/2, ch=c.offsetHeight;
    var lo=Math.max(pr.top,12)-sr.top, hi=Math.min(pr.bottom,window.innerHeight-12)-sr.top-ch;
    var top=Math.max(lo,Math.min(ry-40,hi));
    c.style.top=top+'px'; c.style.setProperty('--ay',Math.max(18,Math.min(ch-18,ry-top))+'px');
    return true;
  }
  function openSheet(el,s){
    var old=el.querySelector('.usm-tip.sheet, .usm-tip.side'); if(old) old.remove();
    el.querySelectorAll('.usm-li.on').forEach(function(x){ x.classList.remove('on'); });
    var it=item(s), lst=el.querySelector('.usm-lst'), row=el.querySelector('.usm-li[data-s="'+s+'"]');
    if(!it||!lst||!row){ openS=null; return; }
    openS=s; row.classList.add('on');
    var c=document.createElement('div'); c.className='usm-tip sheet'; c.innerHTML=tipHtml(it,true);
    var side=lastW>560&&placeSide(el,c,row);
    if(!side) row.insertAdjacentElement('afterend',c);
    var b=c.getBoundingClientRect();
    if(!side&&b.bottom>window.innerHeight&&c.scrollIntoView) c.scrollIntoView({block:'nearest',behavior:'smooth'});
  }
  function bindTip(el){
    if(el.__tipBound) return; el.__tipBound=true;
    // 말풍선 밖을 누르면 닫는다(다른 칸·쏠림 단추·거래 적은 영역 줄은 그 묶음으로 바꾼다 — 아래 click에서). Esc도 닫는다.
    document.addEventListener('click',function(e){
      if(!sel) return;
      var t=e.target; if(!t||!t.closest||!document.contains(t)) return;   // 칸을 누르면 그 자리에서 다시 그려 원래 칸이 사라진다 — 그건 밖 클릭이 아니다
      if(t.closest('#us-sector-map .usm-pop, #us-sector-map [data-g], #us-sector-map .usm-tip')) return;
      closePop();
    });
    document.addEventListener('keydown',function(e){ if(sel&&e.key==='Escape') closePop(); });
    el.addEventListener('toggle',function(e){ if(e.target.classList&&e.target.classList.contains('usm-ftd')) ftOpen=e.target.open; },true);
    el.addEventListener('click',function(e){
      if(e.target.closest('.usm-tip .ut-x')){ openSheet(el,null); return; }
      if(e.target.closest('.usm-px')){ closePop(); return; }
      if(e.target.closest('.usm-more')){ allOpen=!allOpen; openS=null; render(); return; }
      // 칸·쏠림 단추·'그 밖' 줄 — 그 묶음 종목을 펼친다(같은 것을 다시 누르면 닫는다)
      var gEl=e.target.closest('.usm-g[data-g], .usm-pill[data-g], .usm-er[data-g]');
      if(gEl){
        var k=gEl.getAttribute('data-g'); sel=sel===k?null:k; openS=null; allOpen=false; render();
        return;
      }
      var row=e.target.closest('.usm-li[data-s]'); if(!row) return;
      var s=row.getAttribute('data-s');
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
  // '거래 적은 영역' 칸(PC) — 영역이 많아 칸을 넘치면 스크롤바 없이 칸 안에서 스크롤하고, 아래 더 있으면 끝을 흐리게 한다(2026-12-07)
  function etcFade(el){
    var c=el.querySelector('.usm-etc'); if(!c) return;
    function upd(){ c.classList.toggle('more', c.scrollTop+c.clientHeight<c.scrollHeight-2); }
    upd(); c.addEventListener('scroll',upd,{passive:true});
  }
  function closePop(){ sel=null; openS=null; allOpen=false; render(); }
  // 말풍선 자리 — PC는 누른 칸 오른쪽(자리가 없으면 왼쪽, 그래도 없으면 칸 아래), 휴대폰은 누른 칸 바로 아래 전체 폭. 화살표가 누른 칸을 가리킨다.
  function placePop(el){
    var p=el.querySelector('.usm-pop'), st=el.querySelector('.usm-stage'); if(!p||!st) return;
    var t=st.querySelector('.usm-g.on')||st.querySelector('.usm-er.on');
    if(!t){ p.remove(); return; }
    var s=st.getBoundingClientRect(), r=t.getBoundingClientRect(), pw=Math.min(440,s.width), gap=10;
    var tl=r.left-s.left, tt=r.top-s.top, tr=tl+r.width, tb=tt+r.height;
    p.style.width=pw+'px';
    var side=s.width>560&&tr+gap+pw<=s.width?'r':s.width>560&&tl-gap-pw>=0?'l':'b';
    p.className='usm-pop at-'+side;
    if(side==='b'){
      var left=Math.max(0,Math.min(s.width-pw,tl+r.width/2-pw/2));
      p.style.left=left+'px'; p.style.top=(Math.min(tb,tt+140)+gap)+'px';
      p.style.setProperty('--ax',Math.max(14,Math.min(pw-14,tl+r.width/2-left))+'px');
    }else{
      p.style.left=(side==='r'?tr+gap:tl-gap-pw)+'px';
      var top=Math.max(0,Math.min(tt,s.height-p.offsetHeight));
      p.style.top=top+'px';
      p.style.setProperty('--ay',Math.max(14,Math.min(p.offsetHeight-14,tt+Math.min(r.height,80)/2-top))+'px');
    }
    var pr=p.getBoundingClientRect();
    if(pr.bottom>window.innerHeight&&p.scrollIntoView) p.scrollIntoView({block:'nearest',behavior:'smooth'});
  }
  function render(){
    var el=root(); if(!el) return;
    var W=el.clientWidth||(el.parentNode&&el.parentNode.clientWidth)||0;
    if(!W){ if(last) setTimeout(render,1000); return; }   // 박스가 아직 숨어 있으면(시간대 판정 전) 잠시 뒤 다시
    if(sel&&!(last&&last.groups.some(function(g){ return g.key===sel; }))) sel=null;
    var h=html(last,W,sel,allOpen);
    el.hidden=!h;
    if(h){
      el.innerHTML=h; lastW=W; bindTip(el);
      if(typeof window.__bindHelpQ==='function') window.__bindHelpQ(el);
      etcFade(el);   // 제목 옆 ?(다시 그릴 때마다 새로 붙인다)
      if(sel){ el.querySelectorAll('.usm-g[data-g="'+sel+'"], .usm-er[data-g="'+sel+'"]').forEach(function(on){ on.classList.add('on'); }); }
      placePop(el);
      // 펼친 목록(PC)은 말풍선 안에서 스크롤한다 — 옆 카드는 누른 줄 높이에 붙어 있어 스크롤하면 닫는다
      var lg=el.querySelector('.usm-pop .usm-lgr.all');
      if(lg) lg.addEventListener('scroll',function(){ if(openS&&el.querySelector('.usm-tip.side')) openSheet(el,null); },{passive:true});
      if(openS) openSheet(el,openS);
    }
  }
  function setPoll(ms){
    if(pollId&&curPoll===ms) return;
    if(pollId) clearInterval(pollId);
    curPoll=ms; pollId=setInterval(load,ms);
  }
  // 보이는 시간 — 한국 시각 05:30 ~ 다음 날 01:30. 01:30~05:30엔 영역을 빼고 부르지도 않는다(2026-12-09 사용자 결정, API sectorWindowOpen과 같은 규칙).
  function shownAt(ms){ var d=new Date(ms+9*3600e3), m=d.getUTCHours()*60+d.getUTCMinutes(); return m>=330||m<90; }
  function off(){
    var el=document.getElementById('us-sector-map');
    if(el){ el.hidden=true; el.innerHTML=''; }
    last=null; lastW=0; openS=null; sel=null; allOpen=false;
    setPoll(POLL_IDLE);   // 5분마다 시각만 보고, 05:30이 되면 다시 부른다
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
  window.__usm={cls:cls, tipHtml:tipHtml, where:where, shares:shares, hotPills:hotPills, listHtml:listHtml, popHtml:popHtml, etfCmp:etfCmp, band:band, shownAt:shownAt, sessionName:sessionName, say:say, tone:tone, pc:pc, squarify:squarify, groupsOf:groupsOf, etcWide:etcWide, mapHtml:mapHtml, etcFade:etcFade, html:html, dateLabel:dateLabel};
  if(typeof document!=='undefined'&&document.getElementById){
    document.addEventListener('visibilitychange',function(){ if(!document.hidden&&pollId) load(); });
    window.addEventListener('resize',function(){
      clearTimeout(rt); rt=setTimeout(function(){ var el=document.getElementById('us-sector-map'); if(el&&last&&el.clientWidth!==lastW&&shownAt(Date.now())) render(); },150);
    });
    if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',load); else load();
  }
})();
