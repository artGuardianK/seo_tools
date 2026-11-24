(function(){
var D=document,ID='rank-host',old=D.getElementById(ID);
if(old){if(old.__close)old.__close();else old.remove();return}
if(location.hostname!=='www.google.com'){alert('Зараз відкриваю www.google.com. Натисни закладку ще раз.');location.href='https://www.google.com/ncr';return}
var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms)})};
function h(t,c,x){var e=D.createElement(t);if(c)e.className=c;if(x!=null)e.textContent=x;return e}

var CSS='*{box-sizing:border-box}'
+'.p{--bg:#fff;--bg2:#f5f6fa;--bg3:#eceef5;--bd:#dde1ea;--tx:#1a1f2e;--mu:#5d6580;--ac:#5558e8;--gn:#0c9a68;--gnb:#d9f6e8;--rd:#dc2646;--rdb:#fde8ec;--am:#b3590a;--amb:#fdf0cf;--gy:#64708a;--gyb:#e8ebf3;--bl:#4a4de0;--blb:#e9eaff;width:580px;max-width:96vw;max-height:94vh;display:flex;flex-direction:column;background:var(--bg);color:var(--tx);border:1px solid var(--bd);border-radius:14px;box-shadow:0 16px 48px rgba(20,28,60,.25);font:14px/1.5 system-ui,-apple-system,Segoe UI,Roboto,Arial,sans-serif;overflow:hidden}'
+'@media(prefers-color-scheme:dark){.p{--bg:#12151c;--bg2:#1a1e28;--bg3:#232837;--bd:#2b3142;--tx:#e7eaf3;--mu:#8e96ac;--ac:#7479ff;--gn:#3fd9a0;--gnb:#12342a;--rd:#f27a92;--rdb:#341a24;--am:#f3b45a;--amb:#392a12;--gy:#9aa3b8;--gyb:#262b3a;--bl:#9a9dff;--blb:#23264a}}'
+'.hd{display:flex;align-items:center;gap:10px;padding:12px 14px;border-bottom:1px solid var(--bd);background:var(--bg2);cursor:grab;user-select:none}'
+'.tt{font-weight:700;font-size:15px}.sb{font-size:12px;color:var(--mu)}.grow{flex:1}'
+'.ic{width:30px;height:30px;border:0;border-radius:8px;background:transparent;color:var(--mu);cursor:pointer;font-size:16px}.ic:hover{background:var(--bg3)}'
+'.bd{padding:14px;display:flex;flex-direction:column;gap:10px;overflow:hidden;min-height:0}'
+'.p.cp .bd{overflow-y:auto}.p.cp .bd>*{flex-shrink:0}.p.cp .ta,.p.cp .list{display:none}'
+'.ta{height:110px;resize:none;background:var(--bg2);border:1px solid var(--bd);border-radius:10px;color:var(--tx);padding:9px 11px;font:13px/1.5 ui-monospace,Menlo,Consolas,monospace;outline:none}'
+'.row{display:flex;gap:8px;align-items:center;flex-wrap:wrap}.lb{font-size:13px;color:var(--mu)}'
+'.in{width:62px;background:var(--bg2);color:var(--tx);border:1px solid var(--bd);border-radius:8px;padding:6px 8px;font:13px system-ui,sans-serif;outline:none}'
+'.btn{border:1px solid var(--bd);border-radius:9px;padding:9px 14px;font:600 13px system-ui,sans-serif;cursor:pointer;color:var(--tx);background:var(--bg2)}.btn:disabled{opacity:.45;cursor:default}.btn.fx{flex:1}'
+'.btn.pri{background:var(--ac);color:#fff;border-color:transparent}.btn.dng{color:var(--rd);background:var(--rdb);border-color:transparent}.btn.gh{background:transparent;font-size:12px;padding:6px 10px;color:var(--mu)}'
+'.seg{display:flex;gap:3px;background:var(--bg3);border-radius:10px;padding:3px}.seg button{flex:1;border:0;background:transparent;color:var(--mu);font:600 13px system-ui,sans-serif;padding:7px 8px;border-radius:8px;cursor:pointer}.seg button.on{background:var(--bg);color:var(--tx);box-shadow:0 1px 3px rgba(0,0,0,.18)}.seg button:disabled{opacity:.55;cursor:default}'
+'.bar{position:relative;height:7px;border-radius:7px;background:var(--bg3);overflow:hidden}.fill{position:absolute;inset:0;background:var(--ac);transform-origin:left;transform:scaleX(0);transition:transform .25s}'
+'.pt{display:flex;justify-content:space-between;gap:10px;font-size:12px;color:var(--mu)}.pt span:first-child{font-weight:700;color:var(--tx);font-size:14px}'
+'.chip{border:1px solid var(--bd);border-radius:999px;padding:4px 11px;font:600 12px system-ui,sans-serif;background:transparent;color:var(--mu);cursor:pointer}.chip.on{border-color:var(--ac);color:var(--ac);background:var(--blb)}'
+'.list{overflow-y:auto;border:1px solid var(--bd);border-radius:12px;min-height:60px;max-height:34vh}.em{padding:18px;text-align:center;color:var(--mu);font-size:13px}'
+'.it{display:flex;align-items:center;gap:10px;padding:8px 12px;border-bottom:1px solid var(--bd)}.it:last-child{border-bottom:0}.it:hover{background:var(--bg2)}'
+'.it a{flex:1;min-width:0;color:var(--tx);text-decoration:none;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font:13px ui-monospace,Menlo,Consolas,monospace}.it a:hover{color:var(--ac);text-decoration:underline}'
+'.b{font-size:12px;font-weight:700;padding:3px 10px;border-radius:999px;white-space:nowrap}'
+'.q{color:var(--gy);background:var(--gyb)}.w{color:var(--bl);background:var(--blb)}.f{color:var(--gn);background:var(--gnb)}.pp{color:var(--am);background:var(--amb)}.n{color:var(--rd);background:var(--rdb)}.e{color:var(--gy);background:var(--gyb)}'
+'.cap{display:none;background:var(--amb);border:1px solid var(--am);border-radius:12px;padding:10px}.cap.show{display:block}.cap b{color:var(--am)}'
+'.cf{display:block;width:100%;height:min(520px,70vh);border:1px solid var(--bd);border-radius:8px;background:#fff;margin-top:8px}'
+'.st{padding:10px 12px;border-radius:10px;font-weight:700;font-size:13px;text-align:center}.st.id{background:var(--gyb);color:var(--gy)}.st.run{background:var(--blb);color:var(--bl)}.st.wa{background:var(--amb);color:var(--am)}.st.ok{background:var(--gnb);color:var(--gn)}'
+'.mt{font-size:12px;color:var(--mu);white-space:nowrap}';

function fmtEta(ms){var m=Math.ceil(ms/60000);if(m<1)return '<1 хв';if(m<60)return '~'+m+' хв';var g=Math.floor(m/60);return '~'+g+' г '+(m-g*60)+' хв'}

var host=D.createElement('div');host.id=ID;host.style.cssText='all:initial;position:fixed;top:14px;right:14px;z-index:2147483647';
var sh=host.attachShadow({mode:'open'});var stEl=D.createElement('style');stEl.textContent=CSS;sh.appendChild(stEl);
var p=h('div','p');sh.appendChild(p);

var hd=h('div','hd');var ht=h('div','');ht.appendChild(h('div','tt','Rank Checker'));ht.appendChild(h('div','sb','індексація та позиції підпапок у Google'));
hd.appendChild(ht);hd.appendChild(h('div','grow'));var bX=h('button','ic','✕');hd.appendChild(bX);p.appendChild(hd);
hd.onmousedown=function(e){if(e.target.closest&&e.target.closest('button'))return;var r=host.getBoundingClientRect(),dx=e.clientX-r.left,dy=e.clientY-r.top;host.style.right='auto';host.style.left=r.left+'px';host.style.top=r.top+'px';
function mv(ev){host.style.left=Math.max(0,Math.min(innerWidth-80,ev.clientX-dx))+'px';host.style.top=Math.max(0,Math.min(innerHeight-40,ev.clientY-dy))+'px'}
function up(){D.removeEventListener('mousemove',mv);D.removeEventListener('mouseup',up)}D.addEventListener('mousemove',mv);D.addEventListener('mouseup',up);e.preventDefault()};

var bd=h('div','bd');p.appendChild(bd);
var seg=h('div','seg'),bmI=h('button','on','Індекс (site:)'),bmP=h('button','','Позиція за запитом');
bmI.title='Запит site:домен/підпапка — чи є підпапка в індексі Google';
bmP.title='Рядок: домен/підпапка;ключове слово. Шукаємо URL підпапки у видачі за цим запитом';
seg.appendChild(bmI);seg.appendChild(bmP);bd.appendChild(seg);
var ta=h('textarea','ta');bd.appendChild(ta);

function num(v,mn,mx,st){var i=h('input','in');i.type='number';i.value=v;i.min=mn;if(mx)i.max=mx;if(st)i.step=st;return i}
function txt(v,w,t){var i=h('input','in');i.type='text';i.value=v;i.style.width=w+'px';i.title=t;return i}
var cI=num(4,1,15),dI=num(800,200,0,100),gI=num(3,1,10),glI=txt('',46,'Країна видачі (gl): gr, hr, gb, us... Порожньо = авто: з підпапки (en-gb → gb), інакше з домену (.gr, -hr)'),hlI=txt('',46,'Мова Google (hl): el, hr, es... Порожньо = авто: мова країни видачі (gr → el, es → es, gb → en)');
glI.placeholder=hlI.placeholder='авто';
var r1=h('div','row');
r1.appendChild(h('span','lb','Потоків'));r1.appendChild(cI);r1.appendChild(h('span','lb','Пауза, мс'));r1.appendChild(dI);
var lbG=h('span','lb','Стор.');lbG.title='Скільки сторінок видачі (по 10) гортати у режимі позиції';r1.appendChild(lbG);r1.appendChild(gI);
r1.appendChild(h('span','lb','Країна'));r1.appendChild(glI);r1.appendChild(h('span','lb','Мова'));r1.appendChild(hlI);
r1.appendChild(h('div','grow'));var cntL=h('span','lb','рядків: 0');r1.appendChild(cntL);bd.appendChild(r1);
var rB=h('label','row lb');rB.style.cursor='pointer';var cbBrand=D.createElement('input');cbBrand.type='checkbox';cbBrand.checked=true;
rB.appendChild(cbBrand);rB.appendChild(D.createTextNode('Додатково перевіряти по самому бренду (без casino)'));
rB.title='Для рядків без ключового слова: два запити — «бренд casino» і «бренд». Рядки з ; не зачіпає';bd.appendChild(rB);
cbBrand.onchange=function(){ta.oninput()};

var r2=h('div','row');var bStart=h('button','btn pri fx','▶ Старт'),bStop=h('button','btn dng fx','■ Стоп');bStop.disabled=true;r2.appendChild(bStart);r2.appendChild(bStop);bd.appendChild(r2);
var st=h('div','st id','Готовий до запуску');bd.appendChild(st);
var bar=h('div','bar'),fill=h('div','fill');bar.appendChild(fill);var pt=h('div','pt');var ptL=h('span','','Оброблено: 0 з 0'),ptR=h('span','','');pt.appendChild(ptL);pt.appendChild(ptR);bd.appendChild(bar);bd.appendChild(pt);
var chipRow=h('div','row');var chips={},flt='all';
[['all','Всі'],['f','Є'],['p','Лише домен'],['n','Немає'],['e','Помилки']].forEach(function(x){var c=h('button','chip'+(x[0]==='all'?' on':''),x[1]);c.onclick=function(){flt=x[0];Object.keys(chips).forEach(function(k){chips[k].className='chip'+(k===flt?' on':'')});applyFilter()};chips[x[0]]=c;chipRow.appendChild(c)});
bd.appendChild(chipRow);
var r3=h('div','row');var bCsv=h('button','btn gh','↓ CSV'),bCopy=h('button','btn gh','Копіювати таблицю'),bRetry=h('button','btn gh','↻ Помилки');bRetry.style.display='none';[bCsv,bCopy,bRetry].forEach(function(b){r3.appendChild(b)});bd.appendChild(r3);
var capBox=h('div','cap');capBox.appendChild(h('b','','⚠ Google просить капчу. Пройди її нижче, скрипт продовжить сам.'));bd.appendChild(capBox);
var wrap=h('div','list');wrap.appendChild(h('div','em','Результати з’являться тут'));bd.appendChild(wrap);

var mode='i',list=[],rows=[],res=[],queue=[],tries=[],pg0=[],cnt0=[],dp0=[],done=0,paused=false,stopped=false,stopping=false,running=false,
active=4,maxActive=4,mul=1,streak=0,baseDelay=800,maxPages=3,gl='us',hl='en',capFrame=null,reqs=0,autoRound=0,stamps=[],ticker=null,origTitle=D.title,ac=null,alerting=false,blinkT=null;

function setState(k,t){st.className='st '+k;st.textContent=t}
function beep(){try{ac=ac||new (window.AudioContext||window.webkitAudioContext)();[660,880].forEach(function(f,j){var o=ac.createOscillator(),g=ac.createGain(),t=ac.currentTime+j*.16;o.type='sine';o.frequency.value=f;g.gain.setValueAtTime(0,t);g.gain.linearRampToValueAtTime(.035,t+.03);g.gain.exponentialRampToValueAtTime(.0001,t+.22);o.connect(g);g.connect(ac.destination);o.start(t);o.stop(t+.25)})}catch(e){}}
function startAlert(){if(alerting)return;alerting=true;var on=false;function tick(){on=!on;D.title=on?'⚠ Введи капчу':origTitle}tick();blinkT=setInterval(tick,700);beep()}
function stopAlert(){if(!alerting)return;alerting=false;clearInterval(blinkT);D.title=origTitle}
function close(){stopped=true;clearInterval(ticker);stopAlert();D.title=origTitle;host.remove()}
host.__close=close;bX.onclick=close;

/* ---- розбір введення ---- */
function normT(t){var m=t.trim().replace(/^[a-z][a-z0-9+.-]*:\/\//i,'').replace(/^www\./i,'').split('#')[0].split('?')[0].replace(/\/+$/,'');if(!m)return null;var sl=m.indexOf('/');var hs=(sl<0?m:m.slice(0,sl)).toLowerCase();return{host:hs,pref:(hs+(sl<0?'':m.slice(sl))).toLowerCase()}}
function parseLines(){var seen={},out=[];ta.value.split(/\n/).forEach(function(line){line=line.trim();if(!line)return;var parts=line.split(/[;\t]/),t=parts[0],kw=mode==='p'?(parts[1]||'').trim():'',loc=(parts[2]||'').trim().toLowerCase().replace('_','-');
var n=normT(t);if(!n)return;var kws=kw?kw.split('|').map(function(w){return w.trim()}).filter(Boolean):[''],auto=false;if(!kws.length)kws=[''];if(mode==='p'&&!kw){kws=autoKws(n.host);auto=true}
kws.forEach(function(w){var key=n.pref+'|'+w;if(seen[key])return;seen[key]=1;out.push({pref:n.pref,host:n.host,kw:w,auto:auto,raw:t.trim(),loc:loc})})});return out}
var CW={germany:'de',deutschland:'de',deutsch:'de',deu:'de',austria:'at',osterreich:'at',switzerland:'ch',swiss:'ch',schweiz:'ch',italy:'it',italia:'it',ita:'it',spain:'es',espana:'es',esp:'es',portugal:'pt',prt:'pt',greece:'gr',ellada:'gr',hellas:'gr',grc:'gr',hungary:'hu',magyar:'hu',hun:'hu',croatia:'hr',hrvatska:'hr',hrv:'hr',poland:'pl',polska:'pl',pol:'pl',romania:'ro',rou:'ro',serbia:'rs',srb:'rs',czech:'cz',czechia:'cz',cesko:'cz',cze:'cz',slovakia:'sk',svk:'sk',bulgaria:'bg',bgr:'bg',france:'fr',fra:'fr',belgium:'be',belgie:'be',netherlands:'nl',nederland:'nl',nld:'nl',sweden:'se',sverige:'se',swe:'se',norway:'no',norge:'no',finland:'fi',suomi:'fi',denmark:'dk',danmark:'dk',dnk:'dk',turkey:'tr',uk:'gb',england:'gb',britain:'gb',british:'gb',gbr:'gb',ireland:'ie',eire:'ie',irish:'ie',canada:'ca',australia:'au',aussie:'au',aussies:'au',aus:'au',newzealand:'nz',kiwi:'nz',nzl:'nz',brazil:'br',brasil:'br',mexico:'mx',chile:'cl',peru:'pe',argentina:'ar',india:'in',usa:'us',kaszino:'hu'};
function autoBrand(hs){var s=hs.replace(/\.(co|com|org|net)\.[a-z]{2}$/,'').replace(/\.[a-z0-9-]+$/,'');var t=s.split(/[-_.]+/).filter(Boolean);
while(t.length>1&&(/^[a-z]{2}$/.test(t[t.length-1])||CW[t[t.length-1]]))t.pop();
while(t.length>1&&(/^(es|de|gr|el|it|pt|uk|gb|au|ca|nz|ie|at|ch|hu|hr|pl|cz|ro|fr|nl|se|no|fi|dk|tr|mx|br)$/.test(t[0])||CW[t[0]]))t.shift();
t=t.map(function(w){return w.replace(/(casino|kaszino|kasino)/g,'')}).filter(Boolean);
while(t.length>1&&/^(play|online|official|site|app|login|web|win|real|money|top|best|new|the|get|go|my|vip|bonus|review)$/.test(t[t.length-1])&&t.slice(0,-1).join('').length>=4)t.pop();
if(t.length)t[t.length-1]=t[t.length-1].replace(/([a-z]{3})\d{1,2}$/,'$1');
return t.join('')||s.replace(/[-_.]+/g,'')}
function autoKws(hs){var b=autoBrand(hs),o=[b+' casino'];if(cbBrand.checked)o.push(b);return o}
function pa(href){try{var u=new URL(href,location.href);var hs=u.hostname.replace(/^www\./,'').toLowerCase();return{host:hs,pref:(hs+u.pathname).replace(/\/+$/,'').toLowerCase()}}catch(e){return null}}
function inSub(x,it){return x.pref===it.pref||x.pref.indexOf(it.pref+'/')===0}
function setPh(){ta.placeholder=mode==='i'?'домен/підпапка, по одному на рядок\nнапр. betmatch.gr/en':'домен/підпапка, по одному на рядок\nключове слово додавай через ; (необов’язково), кілька — через |:\nbetmatch.gr/en;betmatch casino|betmatch\nбез нього два запити: «бренд casino» і «бренд»'}
ta.oninput=function(){cntL.textContent='запитів: '+parseLines().length};
function setMode(m){if(running||m===mode)return;mode=m;bmI.className=m==='i'?'on':'';bmP.className=m==='p'?'on':'';setPh();ta.oninput()}
bmI.onclick=function(){setMode('i')};bmP.onclick=function(){setMode('p')};setPh();

/* ---- розбір видачі Google ---- */
var NORES=/did not match any documents|No results found for/i;
function isCap(f){try{if(f.contentWindow.location.pathname.indexOf('/sorry')>-1)return true;return !!f.contentDocument.getElementById('captcha-form')}catch(e){return false}}
function info(d){var T=d.body?d.body.textContent:'';var hs=d.querySelectorAll('#search h3,#rso h3'),urls=[],sig='';
for(var j=0;j<hs.length;j++){var an=hs[j].closest('a');if(!an)continue;var hr=an.getAttribute('href')||'';if(/^https?:/i.test(hr)&&!/^https?:\/\/(www\.)?google\.[a-z.]+\/(search|url\?)/i.test(hr)){urls.push(hr);if(urls.length<=3)sig+=hr+'|'}}
var nx=!!d.querySelector('#pnnext,a[aria-label="Next page"],a[aria-label="Next"]');
if(urls.length)return{n:urls.length,urls:urls,next:nx,sig:sig};
if(NORES.test(T))return{n:0,urls:[]};
if(/404\. That.s an error/i.test(T))return{e:'Google 404'};
if(d.getElementById('search')||d.getElementById('rso')||d.getElementById('result-stats')||d.getElementById('botstuff'))return{n:0,urls:[]};
return{e:'Невідома сторінка'}}
function domGeo(hs){var s=hs.split('.'),tld=s[s.length-1];if(tld.length===2&&!/^(co|io|ai|me|tv|cc|ly|to|fm|gg)$/.test(tld))return tld==='uk'?'gb':tld;
var st=hs.replace(/\.[a-z0-9-]+$/,'').split(/[-_.]+/),l=st[st.length-1];if(/^[a-z]{2}$/.test(l))return l==='uk'?'gb':l;
for(var i=0;i<st.length;i++)if(CW[st[i]])return CW[st[i]];return ''}
var CL={gr:'el',cy:'el',hr:'hr',hu:'hu',pl:'pl',ro:'ro',md:'ro',rs:'sr',ba:'bs',me:'sr',si:'sl',cz:'cs',sk:'sk',bg:'bg',de:'de',at:'de',ch:'de',it:'it',es:'es',mx:'es',ar:'es',cl:'es',co:'es',pe:'es',pt:'pt',br:'pt',fr:'fr',be:'nl',nl:'nl',se:'sv',no:'no',dk:'da',fi:'fi',ee:'et',lv:'lv',lt:'lt',ua:'uk',tr:'tr',jp:'ja',kr:'ko',gb:'en',us:'en',ie:'en',au:'en',nz:'en',ca:'en',za:'en',in:'en'};
var LC={el:'gr',cs:'cz',da:'dk',sv:'se',sr:'rs',sl:'si',et:'ee',ja:'jp',ko:'kr',uk:'gb'};
function segGeo(seg){var m=seg.match(/^([a-z]{2})(?:[-_]([a-z]{2})|\d{1,2})?$/);if(!m)return '';var g=m[2]||m[1];if(g==='uk')return 'gb';if(CL[g])return g;return LC[g]||''}
var LG={el:'gr',cs:'cz',da:'dk',sv:'se',sr:'rs',sl:'si',et:'ee',ja:'jp',ko:'kr',uk:'ua',nb:'no',nn:'no'};
function geoFor(it){var seg=it.pref.split('/')[1]||'',m=(it.loc||'').match(/^([a-z]{2,3})(?:-([a-z]{2}))?$/),ll='',lc='';
if(m){ll=m[1];lc=m[2]||LG[ll]||(CL[ll]?ll:'')}                  /* мова сайту з «Аудиту підпапок»: de-de, el-gr, pt */
var g=glI.value.trim().toLowerCase()||lc||segGeo(seg)||domGeo(it.host)||'us';
return{gl:g,hl:hlI.value.trim().toLowerCase()||ll||CL[g]||'en'}}
function loadPage(q,start,geo){return new Promise(function(resolve){var f=D.createElement('iframe');f.style.cssText='position:fixed;left:-9999px;top:0;width:1000px;height:800px;border:0';var fin=false;
var to=setTimeout(function(){end({e:'Таймаут'})},25000);
function end(v){if(fin)return;fin=true;clearTimeout(to);f.remove();resolve(v)}
f.onload=async function(){if(fin)return;try{var w=f.contentWindow,t0=Date.now();
while(!fin){if(isCap(f))return end({captcha:true,url:w.location.href});if(/consent\./.test(w.location.hostname))return end({e:'Consent'});
var dd=f.contentDocument,T=dd.body?dd.body.textContent:'';var ready=dd.getElementById('search')||dd.getElementById('rso')||NORES.test(T);
if(ready&&(dd.getElementById('foot')||dd.getElementById('botstuff')||Date.now()-t0>3000)){await sleep(200);if(fin)return;if(isCap(f))return end({captcha:true,url:w.location.href});return end(info(f.contentDocument))}
if(Date.now()-t0>9000)return end(info(dd));await sleep(200)}}catch(e){end({e:'Немає доступу (cookies?)'})}};
f.src='/search?q='+encodeURIComponent(q)+'&hl='+encodeURIComponent(geo.hl)+'&gl='+encodeURIComponent(geo.gl)+'&pws=0&nfpr=1'+(start?'&start='+start:'');D.body.appendChild(f)})}

/* ---- перевірка одного рядка ---- */
function setBadge(i,cls,txt){var b=rows[i].lastChild;b.className='b '+cls;b.textContent=txt}
async function check(i){var it=list[i],pg=pg0[i]||0,cnt=cnt0[i]||0,dpos=dp0[i]||0,sig='';
var q=mode==='i'?'site:'+it.pref:it.kw,lim=mode==='i'?1:maxPages;
function keep(){pg0[i]=pg;cnt0[i]=cnt;dp0[i]=dpos}
while(pg<lim){while(paused&&!stopped)await sleep(400);if(stopped){keep();return{aborted:true}}
setBadge(i,'w','стор. '+(pg+1)+'/'+lim);
var r=await loadPage(q,pg*10,it.geo);reqs++;
if(r.captcha){keep();return{captcha:true,url:r.url}}
if(r.e){keep();return{s:'e',t:r.e+(pg?' (стор. '+(pg+1)+')':'')}}
if(!r.n)break;if(sig&&r.sig===sig)break;sig=r.sig;
for(var j=0;j<r.urls.length;j++){cnt++;var x=pa(r.urls[j]);if(!x)continue;
if(inSub(x,it))return{s:'f',pos:cnt,pg:pg+1,url:r.urls[j]};
if(!dpos&&x.host===it.host)dpos=cnt}
if(!r.next&&r.n<9)break;pg++;await sleep(Math.max(150,baseDelay*mul*.5))}
return(mode==='p'&&dpos)?{s:'p',pos:dpos}:{s:'n'}}
function lbl(r){if(r.s==='e')return r.t||'Помилка';if(mode==='i')return r.s==='f'?'В індексі':'Немає';
if(r.s==='f')return '#'+r.pos;if(r.s==='p')return 'лише домен #'+r.pos;return 'Немає в топ-'+(maxPages*10)}
function show(i,r){res[i]=r;setBadge(i,r.s==='p'?'pp':r.s,lbl(r));var m=rows[i].children[1];m.textContent=(r.s==='f'&&r.url)?'стор. '+r.pg:'';applyRow(i)}
function applyRow(i){var r=res[i],s=r?r.s:'q';rows[i].style.display=(flt==='all'||flt===s)?'':'none'}
function applyFilter(){rows.forEach(function(tr,i){applyRow(i)})}
function stats(){var c={f:0,p:0,n:0,e:0};res.forEach(function(r){if(r)c[r.s]++});
chips.all.textContent='Всі '+list.length;chips.f.textContent='Є '+c.f;chips.p.textContent='Лише домен '+c.p;chips.n.textContent='Немає '+c.n;chips.e.textContent='Помилки '+c.e;
fill.style.transform='scaleX('+(list.length?done/list.length:0)+')';
ptL.textContent='Оброблено: '+done+' з '+list.length;
var tx='';if(running){tx='потоків '+active;if(paused)tx='пауза · '+tx;else if(stamps.length>=6){var iv=(stamps[stamps.length-1]-stamps[0])/(stamps.length-1),left=list.length-done;if(iv>0&&left>0)tx=fmtEta(iv*left)+' залишилось · потоків '+active}}
if(reqs)tx=(tx?tx+' · ':'')+'запитів Google: '+reqs;bmI.disabled=bmP.disabled=running;ptR.textContent=tx;return c}

function showCap(u){hideCap();capFrame=h('iframe','cf');capFrame.src=u;capBox.appendChild(capFrame);capBox.classList.add('show');p.classList.add('cp')}
function hideCap(){if(capFrame){capFrame.remove();capFrame=null}capBox.classList.remove('show');p.classList.remove('cp')}
async function waitSolved(){while(!stopped){await sleep(1500);try{if(capFrame&&capFrame.contentWindow.location.pathname==='/search'&&!isCap(capFrame))break}catch(e){}}hideCap();stopAlert();await sleep(2000);paused=false}

async function worker(k){while(!stopped){if(!queue.length)break;if(paused||k>=active){await sleep(400);continue}
var i=queue.shift();if(i===undefined)break;setBadge(i,'w','перевірка...');var r=await check(i);
if(r.aborted){queue.unshift(i);setBadge(i,'q','в черзі');break}
if(r.captcha){queue.unshift(i);setBadge(i,'q','в черзі');
if(!paused){paused=true;streak=0;active=Math.max(1,active-1);mul*=1.5;stats();setState('wa','⚠ Капча: пройди її нижче, далі піде саме');showCap(r.url);startAlert();await waitSolved();if(!stopped)setState('run','⏳ Іде перевірка...')}else{await sleep(400)}continue}
if(r.s==='e'&&tries[i]<2){tries[i]++;queue.push(i);setBadge(i,'q','повтор...');await sleep(1200);continue}
show(i,r);done++;stamps.push(Date.now());if(stamps.length>40)stamps.shift();
streak++;if(streak>=20){streak=0;mul=Math.max(1,mul/1.25);if(active<maxActive)active++}
stats();await sleep(baseDelay*mul*(.8+Math.random()*.4))}}
async function runWorkers(){var ws=[];for(var k=0;k<maxActive;k++){ws.push(worker(k));await sleep(150)}await Promise.all(ws)}
function resetErr(idx){idx.forEach(function(i){res[i]=null;done--;tries[i]=0;pg0[i]=cnt0[i]=dp0[i]=0;setBadge(i,'q','в черзі');rows[i].children[1].textContent=''})}
function finishUI(){running=false;stopping=false;bStart.disabled=false;bStart.textContent='▶ Старт';hideCap();stopAlert();var c=stats();
if(done>=list.length){bStop.disabled=true;bStop.textContent='■ Стоп';bStop.className='btn dng fx';setState('ok','✅ Готово: '+done+' з '+list.length+' · є: '+c.f+(mode==='p'?' · лише домен: '+c.p:'')+' · немає: '+c.n+(c.e?' · помилок: '+c.e:''))}
else{bStop.disabled=false;bStop.textContent='▶ Відновити';bStop.className='btn pri fx';setState('wa','⏸ Зупинено: '+done+' з '+list.length+'. Натисни "Відновити"')}
if(c.e>0)bRetry.style.display=''}
async function runQueue(){running=true;stopped=false;stopping=false;paused=false;bStart.disabled=true;bStart.textContent='⏳ Йде...';bStop.disabled=false;bStop.textContent='■ Стоп';bStop.className='btn dng fx';bRetry.style.display='none';
setState('run','⏳ Іде перевірка...');stamps=[];clearInterval(ticker);ticker=setInterval(stats,2000);stats();await runWorkers();
while(!stopped&&autoRound<2){var idx=[];res.forEach(function(r,i){if(r&&r.s==='e')idx.push(i)});if(!idx.length)break;autoRound++;
setState('run','↻ Авто-повтор помилок ('+autoRound+'/2): '+idx.length+' шт.');await sleep(3000);if(stopped)break;resetErr(idx);queue=idx;stats();await runWorkers()}
clearInterval(ticker);finishUI()}
function readCfg(){baseDelay=Math.max(200,+dI.value||800);maxActive=Math.min(15,Math.max(1,+cI.value||4));active=maxActive;maxPages=Math.min(10,Math.max(1,+gI.value||3))}
function buildRows(){wrap.textContent='';rows=[];list.forEach(function(it){var tr=h('div','it');it.geo=geoFor(it);
var a=h('a','',it.raw+(it.kw?'  ›  '+it.kw+(it.auto?' (авто)':''):'')+'  ['+it.geo.gl+'/'+it.geo.hl+']');a.href='https://www.google.com/search?q='+encodeURIComponent(mode==='i'?'site:'+it.pref:it.kw)+'&gl='+encodeURIComponent(it.geo.gl)+'&hl='+encodeURIComponent(it.geo.hl);a.target='_blank';a.rel='noopener';a.title='Відкрити в Google';
tr.appendChild(a);tr.appendChild(h('span','mt',''));tr.appendChild(h('span','b q','в черзі'));wrap.appendChild(tr);rows.push(tr)})}
bStart.onclick=function(){if(running)return;list=parseLines();if(!list.length){setState('wa',mode==='i'?'Введи хоча б один рядок: домен/підпапка':'Введи хоча б один рядок: домен/підпапка або домен/підпапка;слово');return}
done=0;mul=1;streak=0;res=[];autoRound=0;reqs=0;pg0=[];cnt0=[];dp0=[];flt='all';Object.keys(chips).forEach(function(k){chips[k].className='chip'+(k==='all'?' on':'')});
tries=list.map(function(){return 0});readCfg();buildRows();queue=list.map(function(_,i){return i});runQueue()};
bStop.onclick=function(){if(running){if(stopping)return;stopped=true;stopping=true;bStop.disabled=true;bStop.textContent='Зупиняю...';setState('wa','⏸ Зупиняю... чекаю активних запитів ('+done+' з '+list.length+')');return}if(queue.length&&done<list.length)runQueue()};
bRetry.onclick=function(){if(running)return;var idx=[];res.forEach(function(r,i){if(r&&r.s==='e')idx.push(i)});if(!idx.length)return;resetErr(idx);autoRound=0;queue=idx.concat(queue);applyFilter();runQueue()};

/* ---- експорт ---- */
function stText(r){if(!r)return '';if(r.s==='e')return 'помилка';if(mode==='i')return r.s==='f'?'в індексі':'немає';return r.s==='f'?'є':r.s==='p'?'лише домен':'немає'}
function table(sep){var out=['target'+sep+'keyword'+sep+'status'+sep+'position'+sep+'note'];
list.forEach(function(it,i){var r=res[i];out.push([it.raw,it.kw,stText(r),r&&r.pos?r.pos:'',r?(r.s==='e'?(r.t||''):(r.s==='f'&&r.url?r.url:'')):''].map(function(v){v=String(v);return sep===','&&/[",\n]/.test(v)?'"'+v.replace(/"/g,'""')+'"':v}).join(sep))});return out.join('\n')}
function flash(b,t){var o=b.textContent;b.textContent=t;setTimeout(function(){b.textContent=o},1400)}
bCsv.onclick=function(){if(!list.length)return;var a=D.createElement('a');a.href=URL.createObjectURL(new Blob(['﻿'+table(',')],{type:'text/csv'}));a.download='rank-check.csv';a.click()};
bCopy.onclick=function(){if(!list.length)return;navigator.clipboard.writeText(table('\t')).then(function(){flash(bCopy,'Скопійовано')})};

host.__t={cbBrand:cbBrand,normT:normT,pa:pa,inSub:inSub,info:info,geoFor:geoFor,glI:glI,hlI:hlI,parse:function(m,v){mode=m;ta.value=v;return parseLines()}};
D.body.appendChild(host);stats();
})();
