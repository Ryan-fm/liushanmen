'use strict';
const $=id=>document.getElementById(id);
const meta={
 intake:[50,180,tr('运营入口'),'INTAKE','#96b4c9'], content:[265,60,tr('内容编排'),'EDITORIAL','#b3b0ee'],
 revision:[480,0,tr('稿件版本'),'REVISION','#9bb9dd'],prepare:[695,-65,tr('发布准备'),'PREPARE','#dfc486'],audit:[695,62,tr('独立审稿'),'AUDIT','#e8acbd'],publish:[915,0,tr('人工发布'),'PUBLISH','#d6bf7b'], monitor:[925,145,tr('发布后监测'),'TIMER · 30 MIN','#e6b875'],comment:[735,360,tr('评论'),'AGENT · COMMENT','#93cfe6'],
 follow:[945,360,tr('关注 / 互关'),'AGENT · FOLLOW','#a9d698'],route:[735,230,tr('后续互动'),'AGENT · ROUTE','#b5a8e2'],
 archive:[1085,232,tr('归档'),'ARCHIVE','#97b8a9']};
let state,graph,selected='intake',draft='',existing='',scale=1,offset=[0,0],drag;
const add=(p,tag,t)=>{const e=document.createElement(tag);e.textContent=t||'';p.append(e);return e};
function svg(p,tag,attrs,t){const n=document.createElementNS('http://www.w3.org/2000/svg',tag);for(const [k,v] of Object.entries(attrs))n.setAttribute(k,v);p.append(n);if(t)n.textContent=t;return n}
async function api(path,body){const r=await fetch('/api'+path,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{});const d=await r.json();if(!r.ok)throw Error(typeof d.detail==='string'?d.detail:d.detail?.[0]?.msg||tr('请求失败'));return d}
function btn(p,t,fn,primary){const b=add(p,'button',t);if(primary)b.className='primary';b.onclick=async()=>{b.disabled=true;$('error').textContent='';try{await fn()}catch(e){$('error').textContent=e.message}finally{b.disabled=false}};return b}
function link(p,t,u){const a=add(p,'a',t);a.href=u;a.className='jump';a.target='_blank';a.rel='noopener';return a}
function field(p,label,type,value=''){const l=add(p,'label',label);const n=add(l,type);n.value=value;return n}
function transform(){ $('world').setAttribute('transform','translate('+offset.join(' ')+') scale('+scale+')');$('zoom').textContent=Math.round(scale*100)+'%'}
function fit(){const r=$('map').getBoundingClientRect();scale=Math.min((r.width-20)/1240,(r.height-145)/550,1.4);offset=[(r.width-scale*1240)/2,100+(r.height-150-scale*550)/2+scale*75];transform()}
function zoom(f){const r=$('map').getBoundingClientRect(),n=Math.max(.23,Math.min(2.5,scale*f)),k=n/scale;offset=[r.width/2+(offset[0]-r.width/2)*k,r.height/2+(offset[1]-r.height/2)*k];scale=n;transform()}
$('plus').onclick=()=>zoom(1.2);$('minus').onclick=()=>zoom(1/1.2);$('fit').onclick=fit;
$('map').onwheel=e=>{e.preventDefault();zoom(e.deltaY<0?1.12:1/1.12)};
$('map').onpointerdown=e=>{if(e.target.closest('.node'))return;drag=[e.clientX-offset[0],e.clientY-offset[1]];$('map').setPointerCapture(e.pointerId)};
$('map').onpointermove=e=>{if(drag){offset=[e.clientX-drag[0],e.clientY-drag[1]];transform()}};$('map').onpointerup=$('map').onpointercancel=()=>drag=null;
function draw(){const edges=$('edges'),nodes=$('nodes');edges.replaceChildren();nodes.replaceChildren();
 for(const e of graph.edges){if(!meta[e.source]||!meta[e.target])continue;const [x,y]=meta[e.source],[u,v]=meta[e.target];
 const back=u<x;let d=back?'M'+x+' '+(y+48)+' C'+(x-57)+' '+(y+95)+' '+(u+240)+' '+(v+94)+' '+(u+167)+' '+(v+50):'M'+(x+167)+' '+(y+33)+' C'+(x+220)+' '+(y+33)+' '+(u-48)+' '+(v+33)+' '+u+' '+(v+33);
 if(e.target==='archive'&&e.source!=='route'){d='M'+(x+83)+' '+(y+66)+' C'+(x+83)+' 460 1130 485 1140 276'}
 if(e.source==='intake'&&e.target==='revision')d='M133 180 C133 -28 465 -28 480 28';
 svg(edges,'path',{d,fill:'none',stroke:e.target==='archive'?'#454955':'#60757a','stroke-width':1.7,'stroke-dasharray':e.conditional?'6 4':'','marker-end':'url(#arrow)'})}
 for(const id of graph.nodes.map(n=>n.id).filter(n=>meta[n])){const [x,y,label,code,c]=meta[id],active=state?.next.includes(id),g=svg(nodes,'g',{class:'node',role:'button',tabindex:0,'aria-label':label,transform:'translate('+x+' '+y+')'});svg(g,'rect',{width:167,height:66,rx:9,fill:active?'#343043':'#242832',stroke:selected===id||active?c:'#515a65','stroke-width':selected===id?2:1});svg(g,'circle',{cx:14,cy:21,r:3.5,fill:c});svg(g,'text',{x:26,y:26,fill:'#eff2ef','font-size':17},label);svg(g,'text',{x:14,y:51,fill:c,'font-family':'monospace','font-size':10},active?(id==='monitor'?tr('◷ 等待定时检查'):tr('◉ 等待操作')):code);g.onclick=()=>{selected=id;render()};g.onkeydown=e=>{if(e.key==='Enter')g.onclick()}}
}
async function resume(body){show(await api('/ops/'+state.id,{...body,checkpoint:state.checkpoint}))}
function show(s){state=s;selected=s.next[0]||'archive';history.replaceState(null,'','/workflow#ops-'+s.id);render()}
let permissions={},clock={};
function accessPanel(p){
 const d=add(p,'div');d.className='item';add(d,'small',permissions.follow?tr('关注权限已授权'):tr('关注需授权 follows.read / follows.write'));
 if(!permissions.follow)btn(d,tr('前往 X 授权'),async()=>{const r=await api('/interaction-authorization',{});location.assign(r.url)});
 add(d,'small',permissions.approval?tr('AI 回复批准已登记'):tr('自动回复需 X 书面批准'));
}
function jobForm(p,unused,initial='content'){
 const sel=field(p,tr('入口'),'select');
 for(const k of ['content','publish']){const o=add(sel,'option',k==='route'?tr('Agent 自主互动'):meta[k][2]);o.value=k}
 sel.value=initial;const form=add(p,'div');
 const update=()=>{form.replaceChildren();let k=sel.value,t=k==='publish'?field(form,tr('待发布正文'),'textarea',draft):null;
 let fmt;if(['publish','content'].includes(k)){fmt=field(form,tr('发文格式'),'select');for(const [value,label] of [['short',tr('X 短帖')],['article',tr('X Articles 长文')]]){const o=add(fmt,'option',label);o.value=value}}
 if(['route','comment','follow'].includes(k))add(form,'p',tr('Agent 读取近期提及，判断是否回复、关注或结束。'));
 btn(form,tr('启动任务'),async()=>{add(form,'small',tr('正在运行…'));show(await api('/ops',{entry:k,text:t?.value||'',format:fmt?.value||'short'}))},true)};
 sel.onchange=update;update();accessPanel(p)
}
function report(p){
 const a=state.assessment;
 if(!a){add(p,'p',tr('此历史版本尚无审核报告。'));return}
 add(p,'small',tr('第 ')+state.revision+tr(' 版 · 手册 ')+(a.version||tr('未知')));
 if(a.status!=='scored'){add(p,'p',a.message);return}
 add(p,'h2',a.total+' / 100');
 for(const d of a.dimensions){const row=add(p,'details');add(row,'summary',d.name+'　'+d.score+' / '+d.maximum);add(row,'p',d.reason);add(row,'p',d.suggestion)}
 if(a.market){
 const m=a.market;add(p,'h3',tr('市场传播匹配 · ')+(m.score==null?tr('样本不足'):m.score+' / 100'));
 add(p,'small',tr('文本编辑分与市场判断分别展示 · 目标：')+m.metric);add(p,'p',m.reason);add(p,'p',m.suggestion);
 const d=add(p,'details');add(d,'summary',tr('查看市场依据（')+m.refs.length+tr(' 条）'));
 for(const r of m.refs){const row=add(d,'div');row.className='item';link(row,r.summary,r.url);add(row,'small',r.group+' · '+r.date+tr(' 观察 · ')+r.views.toLocaleString()+tr(' 浏览'));add(row,'p',r.counts[m.metric]+' '+m.metric+tr(' · 每千次浏览 ')+r.per1000[m.metric])}
 }
 if(a.pending.length){add(p,'h3',tr('待核项'));for(const v of a.pending)add(p,'p',v)}
}
function render(){draw();const p=$('panel');p.replaceChildren();$('error').textContent='';add(p,'h2',meta[selected][2]);$('rid').textContent=state?.id.slice(0,8)||'';const log=$('trace');log.replaceChildren();
 for(const r of state?.receipts||[]){let d=add(log,'div');d.className='tick';add(d,'small',new Date(r.confirmed_at).toLocaleString(displayLocale));add(d,'b',meta[r.action][2]+' · '+(r.status||tr('用户确认')));if(r.url||r.target)link(d,tr('查看'),r.url||r.target)}
 if(selected==='monitor'){
 add(p,'small',tr('工作流内置计时器 · ')+Math.round((clock.interval_seconds||1800)/60)+tr(' 分钟'));
 if(clock.running)add(p,'p',tr('本轮检查中'));
 if(clock.last_check)add(p,'p',tr('最近触发 ')+new Date(clock.last_check).toLocaleString(displayLocale));
 if(clock.next_check)add(p,'p',tr('下次触发 ')+new Date(clock.next_check).toLocaleString(displayLocale));
 if(clock.error)add(p,'p',clock.error);
 add(p,'p',tr('每 30 分钟检查最近 24 小时的新帖。只有该帖新增的直接回复会进入互动判断。'));
 if(state?.monitored_post){link(p,tr('查看已发布原帖'),'https://x.com/Ryan11233883/status/'+state.monitored_post);const w=state.watch_status||{};add(p,'p',w.error|| (w.checked?tr('最近检查 ')+new Date(w.checked).toLocaleString():tr('等待首次检查')));for(const [k,v] of Object.entries(w.metrics||{}))add(p,'small',k+' '+v+'　');if(state.next.includes('monitor'))btn(p,tr('结束监测'),()=>resume({skip:true}))}return}
 if(!state&&['route','comment','follow'].includes(selected)){add(p,'p',tr('已发布帖子出现新的读者回复后，定时任务会自动进入这一环。'));return}
 if(!state){jobForm(p,false,['content','publish'].includes(selected)?selected:'content');return}
 if(['archive','route','comment','follow'].includes(selected)&&!state.next.includes(selected)){
 for(const r of state.decisions||[]){if(['archive','route',r.action].includes(selected))add(p,'p',r.reason)}
 for(const r of state.receipts||[]){if(r.source==='Agent'&&['archive','route',r.action].includes(selected)){const d=add(p,'div');d.className='item';add(d,'b',r.status);add(d,'p',r.detail||r.reason);if(r.text)add(d,'blockquote',r.text);link(d,tr('目标'),r.target)}}
 accessPanel(p);return}
 if(selected==='audit'){report(p);return}
 if(selected==='prepare'||selected==='revision'){add(p,'p',tr('稿件版本 ')+(state.revision||'—'));add(p,'blockquote',state.text);return}
 if(selected==='publish'&&state.next.includes('publish')){
 report(p);const t=field(p,tr('修改后重新审核'),'textarea',state.text);
 btn(p,tr('审核这版正文'),()=>resume({revise:true,text:t.value}));
 if(state.assessment?.status==='scored'&&state.prepared?.revision===state.assessment.revision){
 add(p,'h3',tr('已审正文'));add(p,'blockquote',state.text);link(p,tr('打开 X 发布已审版本'),state.prepared.url);
 const u=field(p,tr('发布后粘贴帖子链接'),'input');btn(p,tr('记录已发布'),()=>resume({url:u.value}),true)}
 btn(p,tr('结束本轮'),()=>resume({skip:true}));return}
 if(selected!==state.next[0]){if(selected==='archive'&&!state.next.length){add(p,'p',tr('本轮已归档，共 ')+state.receipts.length+tr(' 条经你确认的操作记录。'));return}add(p,'p',({content:tr('选题、证据、写稿与人工编辑。'),comment:tr('对指定帖子撰写并发送回复。'),follow:tr('检查目标账号的关注关系，记录关注或互关。'),publish:tr('将已定稿的正文交给当前登录的 X 账号发布。')})[selected]||tr('此节点属于账号运营流程。'));if(state.next.length)btn(p,tr('回到当前操作'),()=>{selected=state.next[0];render()});return}
 if(selected==='route'){jobForm(p,true);btn(p,tr('完成本轮'),()=>resume({skip:true}));return}
 if(selected==='content'){if(state.slot_brief)add(p,'p',tr('本时段选题：')+state.slot_brief);const a=add(p,'a',tr('打开内容编排工作台 ↗'));a.href='/editor?job='+state.id+(existing?'#'+existing:'');a.className='jump';const t=field(p,tr('已定稿正文'),'textarea',draft);btn(p,tr('使用这份稿件进入发文'),()=>resume({text:t.value}),true)}
 if(selected==='publish'||selected==='comment'){add(p,'blockquote',state.text);if(state.target)link(p,tr('查看目标帖子'),state.target);const query=new URLSearchParams({text:state.text});if(selected==='comment')query.set('in_reply_to',state.target.split('/').pop());link(p,tr('打开 X ')+(selected==='publish'?tr('发文'):tr('回复'))+tr('窗口'),'https://x.com/intent/tweet?'+query);const u=field(p,tr('完成后粘贴本人发出的')+(selected==='publish'?tr('帖子'):tr('回复'))+tr('链接'),'input');btn(p,tr('确认已发送并记录'),()=>resume({url:u.value}),true)}
 if(selected==='follow'){link(p,tr('打开对方主页'),state.target);add(p,'p',tr('在 X 查看双方关系并操作。对方已关注你且你也已关注对方时，可记录为互关。'));btn(p,tr('确认已关注'),()=>resume({relationship:'following'}));btn(p,tr('确认已互关'),()=>resume({relationship:'mutual'}),true)}
 btn(p,tr('结束本轮'),()=>resume({skip:true}))}
$('new').onclick=()=>{state=null;draft='';selected='intake';history.replaceState(null,'','/workflow');render()};
(async()=>{[graph,permissions,clock]=await Promise.all([api('/ops/topology'),api('/interaction-access'),api('/monitor/clock')]);const q=new URLSearchParams(location.search),hash=location.hash.slice(1);if(q.has('draft')){const s=await api('/runs/'+encodeURIComponent(q.get('draft')));draft=s.draft||''}if(q.has('job')||hash.startsWith('ops-'))show(await api('/ops/'+encodeURIComponent(q.get('job')||hash.slice(4))));else{existing=hash;if(draft)selected='publish';render();if(existing){const a=link($('panel'),tr('继续此前的编排运行'),'/editor#'+encodeURIComponent(existing))}}new ResizeObserver(fit).observe($('map'));fit()})().catch(e=>$('error').textContent=e.message);

setInterval(async()=>{
 if(selected!=='monitor'||document.hidden)return;
 try{clock=await api('/monitor/clock');if(state?.id)state=await api('/ops/'+state.id);if(selected==='monitor')render()}catch(e){$('error').textContent=e.message}
},15000);
