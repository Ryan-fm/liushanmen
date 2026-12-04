'use strict';
if(location.hash||new URLSearchParams(location.search).has('draft'))location.replace('/workflow'+location.search+location.hash);
const $=id=>document.getElementById(id);
const labels={short:tr('常规短帖'),life:tr('生活日常'),article:tr('Agent 长文')};
const states={preview:tr('示例'),planned:tr('已排期'),starting:tr('备稿中'),editing:tr('待编排 / 审核'),ready:tr('已审稿'),published:tr('已登记发布'),missed:tr('已错过'),skipped:tr('已跳过'),closed:tr('已结束')};
let view,day,busy=false;
function element(p,tag,text){const n=document.createElement(tag);n.textContent=text??'';p.append(n);return n}
async function api(path,body){const r=await fetch('/api/account'+path,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});const v=await r.json();if(!r.ok)throw Error(Array.isArray(v.detail)?v.detail.map(e=>e.msg).join('；'):v.detail);return v}
function moment(ts){return new Date(ts*1000).toLocaleTimeString(displayLocale,{hour:'2-digit',minute:'2-digit',timeZone:view.policy.timezone,hour12:false})}
function action(parent,name,fn){const b=element(parent,'button',name);b.type='button';b.onclick=async()=>{busy=true;b.disabled=true;try{await fn();$('msg').textContent=''}catch(e){$('msg').textContent=e.message}finally{busy=false;b.disabled=false}};return b}
function redraw(data){
 view=data;day=day&&day>=view.today?day:view.today;
 $('status').textContent=view.policy.timezone+'　·　'+(!view.enabled?tr('示例排期，保存设置后生效'):view.policy.paused?tr('排期已暂停'):tr('排期已启用'))+tr('　·　X 由你发布');
 const today=view.slots.filter(s=>s.day===view.today&&!['skipped','closed'].includes(s.status));const due=today.filter(s=>s.status==='ready'&&s.due<=view.now);
 const upcoming=view.slots.filter(s=>['planned','preview','editing','ready'].includes(s.status)).flatMap(s=>[
 {at:s.prep,label:tr('准备'),slot:s,show:['planned','preview'].includes(s.status)},
 {at:s.due,label:tr('计划发布'),slot:s,show:true}]).filter(e=>e.show&&e.at>view.now).sort((a,b)=>a.at-b.at)[0];
 $('upcoming').textContent=view.policy.paused?tr('执行已暂停'):upcoming?(view.enabled?tr('下一项'):tr('预览下一项'))+'　'+upcoming.slot.day+' '+moment(upcoming.at)+'　'+upcoming.label+' · '+labels[upcoming.slot.kind]:tr('七天内暂无后续时段');
 const stats=$('stats');stats.replaceChildren();for(const [k,v] of [[tr('今日计划'),today.length],[tr('已审稿'),today.filter(s=>s.status==='ready').length],[tr('到点待发布'),due.length],[tr('已登记发布'),today.filter(s=>s.status==='published').length]]){let d=element(stats,'div');element(d,'small',k);element(d,'strong',String(v))}
 const days=$('days');days.replaceChildren();for(let i=0;i<7;i++){const date=new Date(Date.parse(view.today+'T12:00:00Z')+i*86400000).toISOString().slice(0,10);let b=action(days,(i===0?tr('今天 '):date.slice(5)+' ')+view.slots.filter(s=>s.day===date&&s.status!=='skipped').length+tr(' 条'),()=>{day=date;redraw(view)});if(day===date)b.className='on'}
 const rows=$('slots');rows.replaceChildren();for(const s of view.slots.filter(s=>s.day===day)){
 let r=element(rows,'div');r.className='row';element(r,'time',moment(s.due));let info=element(r,'div');element(info,'strong',labels[s.kind]+(s.topic?' · '+s.topic:''));element(info,'small',(states[s.status]||s.status)+'　·　'+moment(s.prep)+tr(' 备稿')+(s.actual?tr('　·　实际 ')+moment(s.actual):'')+(s.status==='ready'&&view.now>=s.due?tr('　·　已到发布时间'):''));
 if(s.thread){let a=element(r,'a',tr('工作流 ↗'));a.href='/workflow#ops-'+s.thread}
 if(s.post){let a=element(r,'a',tr('公开帖 ↗'));a.href=s.post;a.target='_blank'}
 if(!view.enabled||['published','closed','skipped'].includes(s.status))continue;
 let tools=element(r,'details');element(tools,'summary',tr('调整'));
 const edit=async(action,value='')=>redraw(await api('/slots/'+encodeURIComponent(s.id),{action,value}));
 if(['planned','missed'].includes(s.status))action(tools,tr('提前备稿'),async()=>{const v=await api('/slots/'+encodeURIComponent(s.id)+'/prepare',{});location.assign('/workflow#ops-'+v.thread)});
 if(!s.thread)action(tools,tr('换选题'),async()=>{const t=prompt(tr('这个时段要写什么？'),s.topic);if(t!==null)await edit('topic',t)});
 let dt=element(tools,'input');dt.type='datetime-local';dt.title=tr('账号时区的新时间');action(tools,tr('改期'),()=>edit('move',dt.value));
 action(tools,tr('登记本人已发帖'),async()=>{let u=prompt(tr('请填已公开的本人 X 帖子链接'));if(u)await edit('link',u)});
 action(tools,tr('跳过这一条'),()=>edit('skip'))}
 if(!rows.children.length)element(rows,'p',tr('当天没有安排。'));
}
function patterns(key,name,p){
 let panel=element($('patterns'),'fieldset');element(panel,'legend',name);const mode=element(panel,'select');mode.id=key+'Mode';for(let [v,n] of [['fixed',tr('固定时刻')],['spread',tr('时间段内按条数均匀安排')]]){let o=element(mode,'option',n);o.value=v}mode.value=p.mode;
 let fixed=element(panel,'div'),win=element(panel,'div');function input(parent,id,label,type,val){let l=element(parent,'label',label+' ');let i=element(l,'input');i.id=id;i.type=type;i.value=val;return i}
 input(fixed,key+'Times',tr('时刻（逗号分隔）'),'text',p.times.join(', '));input(win,key+'Start',tr('从'),'time',p.start);input(win,key+'End',tr('到'),'time',p.end);input(win,key+'Count',tr('每天条数'),'number',p.count);mode.onchange=()=>{fixed.hidden=mode.value!=='fixed';win.hidden=mode.value!=='spread'};mode.onchange()
}
async function loadConnection(){
 const box=$('xConnection');box.replaceChildren();
 try{
 const response=await fetch('/api/interaction-access');
 if(!response.ok)throw Error(response.status);
 const x=await response.json();element(box,'p',x.connected?'X · @'+x.account:localText('X 尚未连接','X disconnected','X 未接続','ยังไม่ได้เชื่อมต่อ X'));
 action(box,x.connected?localText('断开本工作台的 X 连接','Disconnect X here','このワークスペースで X を切断','ยกเลิกการเชื่อมต่อ X ที่นี่'):localText('连接 X','Connect X','X を接続','เชื่อมต่อ X'),async()=>{
 const r=await fetch('/api/'+(x.connected?'interaction-disconnect':'interaction-authorization'),{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
 if(!r.ok)throw Error(String(r.status));const result=await r.json();
 if(result.url)location.assign(result.url);else await loadConnection()});
 }catch{element(box,'p',tr('数据暂不可用'))}
}
function settings(){
 loadConnection();
 let p=view.policy;$('zone').value=p.timezone;$('life').value=p.life;$('article').value=p.article;$('lead').value=p.lead;$('gap').value=p.gap;$('pause').checked=p.paused;
 $('weekdays').replaceChildren();Array.from({length:7},(_,i)=>new Intl.DateTimeFormat(displayLocale,{weekday:'short',timeZone:'UTC'}).format(new Date(Date.UTC(2024,0,1+i)))).forEach((c,i)=>{let l=element($('weekdays'),'label');let ch=element(l,'input');ch.type='checkbox';ch.value=i;ch.checked=p.days.includes(i);l.append(c)});
 $('patterns').replaceChildren();patterns('weekday',tr('工作日短帖'),p.weekday);patterns('weekend',tr('周末短帖'),p.weekend);$('preview').textContent='';$('dlg').showModal()
}
function values(){const pat=k=>({mode:$(k+'Mode').value,times:$(k+'Times').value.split(/[,，\s]+/).filter(Boolean),start:$(k+'Start').value,end:$(k+'End').value,count:Number($(k+'Count').value)||1});
 return {timezone:$('zone').value,days:[...$('weekdays').querySelectorAll(':checked')].map(n=>Number(n.value)),weekday:pat('weekday'),weekend:pat('weekend'),life:$('life').value,article:$('article').value,lead:Number($('lead').value),gap:Number($('gap').value),paused:$('pause').checked}}
$('settings').onclick=settings;$('cancel').onclick=()=>$('dlg').close();
$('previewBtn').onclick=async()=>{try{const p=values(),items=await api('/preview',p);$('preview').replaceChildren();for(let d of [...new Set(items.map(s=>s.day))])element($('preview'),'p',d+'　'+items.filter(s=>s.day===d).map(s=>new Date(s.due*1000).toLocaleTimeString(displayLocale,{timeZone:p.timezone,hour:'2-digit',minute:'2-digit'})+' '+labels[s.kind]).join(' · '));if(!items.length)$('preview').textContent=tr('本周没有时段。')}catch(e){$('preview').textContent=e.message}};
$('form').onsubmit=async e=>{e.preventDefault();try{redraw(await api('/settings',values()));$('dlg').close()}catch(err){$('preview').textContent=err.message}};
async function refresh(){if($('dlg').open||busy||document.querySelector('#slots details[open]'))return;try{redraw(await api(''))}catch(e){$('msg').textContent=e.message}}
refresh();setInterval(refresh,15000);

let analytics;
const displayValue=(n,suffix='')=>n==null?'—':n.toLocaleString(displayLocale)+suffix;
function renderDay(){
 const d=analytics.days.find(x=>x.date===$('metricDate').value);
 const k=$('kpis');k.replaceChildren();
 for(const [field,label,extra] of [['views',tr('曝光'),''],['rate',tr('互动率'),'%'],['visits',tr('主页访问'),''],['net',tr('净增关注'),'']]){
   const tile=element(k,'div');element(tile,'small',label);element(tile,'strong',displayValue(d?.[field],extra));
   const spark=element(tile,'canvas');spark.setAttribute('aria-hidden','true');spark.className='spark';
   spark.width=180;spark.height=58;const ctx=spark.getContext('2d'),vals=analytics.days.map(day=>day[field]);
   const valid=vals.filter(Number.isFinite),low=Math.min(0,...valid),high=Math.max(low+1,...valid);
   ctx.strokeStyle=field==='views'?'#ffae75':'#9f9dff';ctx.lineWidth=3;ctx.beginPath();let connected=false;
   vals.forEach((v,i)=>{if(v==null){connected=false;return}const x=3+i*174/Math.max(1,vals.length-1),y=53-47*(v-low)/(high-low);
     if(connected)ctx.lineTo(x,y);else ctx.moveTo(x,y);connected=true});ctx.stroke();
 }
 $('chartValue').textContent=d?displayValue(d.views)+tr(' 次'):'—';
 const b=$('bars');b.replaceChildren();
 const max=Math.max(1,...analytics.days.map(x=>x.views||0));
 for(const x of analytics.days){
   const col=element(b,'button');col.type='button';col.className='barDay'+(d?.date===x.date?' sel':'');
   col.setAttribute('aria-label',x.date+tr(' 曝光 ')+displayValue(x.views));col.setAttribute('aria-pressed',String(d?.date===x.date));
   col.onclick=()=>{$('metricDate').value=x.date;renderDay();$('bars').querySelector('.sel')?.focus()};
   element(col,'strong',displayValue(x.views));const bar=element(col,'i');bar.style.height=x.views==null?'0':Math.max(1,x.views*78/max)+'%';element(col,'small',x.date.slice(5))}

 renderAdvice(analytics.adviceByDay?.[d?.date],d);
}
const requestedAdvice=new Set();
function renderAdvice(a,d){
 const box=$('advice');box.replaceChildren();$('aiTime').textContent='';
 if(!d){element(box,'p',tr('暂无可点评的账号数据'));return}
 if(d.coach){const card=element(box,'article');element(card,'small',d.date+' · '+d.coach.tone);element(card,'h3',d.coach.line);element(card,'p',d.coach.action).className='test'}
 if(!a){
  $('aiTime').textContent=tr('按当日曝光点评 · 点「重新分析」获取更多模型建议');
  if(!requestedAdvice.has(d.date)){
   requestedAdvice.add(d.date);$('aiTime').textContent=tr('分析中…');
   api('/advice?cached=1&day='+encodeURIComponent(d.date)+'&lang='+displayLocale,{}).then(result=>{
     analytics.adviceByDay[d.date]=result;if($('metricDate').value===d.date)renderAdvice(result,d);
   }).catch(()=>{if($('metricDate').value===d.date)$('aiTime').textContent=tr('按当日曝光点评 · 点「重新分析」获取更多模型建议')});
  }
  return
 }
 for(const item of a.items){const card=element(box,'article');element(card,'h3',item.title);element(card,'p',item.basis);element(card,'p',item.test).className='test'}
 $('aiTime').textContent=tr('模型分析 · 数据截至 ')+a.through+tr(' · 生成于 ')+new Date(a.time).toLocaleString(displayLocale,{timeZone:'Asia/Shanghai'})+tr(' 北京时间');
}
async function loadMetrics(){
 const select=$('metricDate'),previous=select.value||new URLSearchParams(location.search).get('day');analytics=await api('/analytics?lang='+displayLocale);select.replaceChildren();
 for(const d of [...analytics.days].reverse()){const opt=element(select,'option',d.date);opt.value=d.date}
 $('rangeNote').textContent=analytics.days.length?tr('导出数据　')+analytics.days[0].date+' — '+analytics.days.at(-1).date:tr('暂无 X Analytics 导出数据');
 if(analytics.days.some(d=>d.date===previous))select.value=previous;
 renderDay();
 const list=$('postStats');list.replaceChildren();element(list,'p',tr('单帖指标为导出时累计值，观察时长不同。'));
 for(const row of analytics.posts){const line=element(list,'p');const a=element(line,'a',row.title+' ↗');a.href=row.url;a.target='_blank';a.rel='noopener';line.append(displayValue(row.views)+tr(' 曝光 · ')+displayValue(row.saves)+tr(' 收藏 · ')+displayValue(row.replies)+tr(' 回复'))}
}
$('metricDate').onchange=renderDay;
$('renew').onclick=async e=>{const button=e.currentTarget;button.disabled=true;button.textContent=tr('分析中…');try{await api('/advice?day='+encodeURIComponent($('metricDate').value)+'&lang='+displayLocale,{});await loadMetrics()}catch(err){$('aiTime').textContent=err.message}finally{button.disabled=false;button.textContent=tr('重新分析')}};
loadMetrics().catch(err=>{$('rangeNote').textContent=tr('数据暂不可用');$('advice').textContent=err.message});

// Project a corrugated torus onto the header. It is decorative and independent of the data.
function paintOrbit(t){
 const canvas=$('orbit'),w=canvas.clientWidth,h=canvas.clientHeight,dpr=Math.min(devicePixelRatio||1,2);
 if(canvas.width!==Math.round(w*dpr)||canvas.height!==Math.round(h*dpr)){canvas.width=Math.round(w*dpr);canvas.height=Math.round(h*dpr)}
 const c=canvas.getContext('2d');c.setTransform(dpr,0,0,dpr,0,0);c.clearRect(0,0,w,h);
 const size=Math.min(w*.29,215),cx=w*.73,cy=h*.50;
 for(let j=0;j<65;j++){
   const a=j*Math.PI*2/65;c.beginPath();
   for(let i=0;i<=120;i++){
     const b=i*Math.PI*2/120,r=1+.36*Math.cos(a)+.10*Math.sin(3*b+a+t);
     const x=r*Math.cos(b),y=r*Math.sin(b),z=.39*Math.sin(a)+.19*Math.sin(2*b+t);
     const sy=y*.47+z*.91,px=x*.88-sy*.47,py=x*.47+sy*.88;
     if(!i)c.moveTo(cx+size*px,cy+size*py);else c.lineTo(cx+size*px,cy+size*py)
   }
   c.strokeStyle='hsla('+(245+135*j/65)+',95%,72%,'+(.25+.23*(1+Math.sin(a))/2)+')';c.lineWidth=.85;c.stroke();
 }
}
let lastOrbit=0;
function animateOrbit(time){if(!document.hidden&&time-lastOrbit>95){paintOrbit(time*.00010);lastOrbit=time}if(!matchMedia('(prefers-reduced-motion: reduce)').matches)requestAnimationFrame(animateOrbit)}
new ResizeObserver(()=>paintOrbit(0)).observe($('orbit'));requestAnimationFrame(animateOrbit);
