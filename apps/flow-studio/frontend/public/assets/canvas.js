'use strict';
const $=id=>document.getElementById(id);
const spec={
 __start__:[16,122,tr('触发运行'),'START','▷','#a9b3c8'],
 research:[255,40,tr('样本筛选'),'RESEARCH','⌕','#a7dfa1'],
 policy:[255,220,tr('编辑策略'),'POLICY','≡','#8ccde0'],
 angles:[502,122,tr('选题编排'),'ANGLES','⑂','#a6b2ff'],
 review:[502,311,tr('人工选稿'),'INTERRUPT','◎','#cba8fa'],
 __end__:[751,311,tr('结束运行'),'END','▣','#91b8b3']
};
let topology,state,selected='angles',scale=1,offset={x:0,y:0},drag,choice;
const W=200,H=87;
function add(parent,tag,txt,cls){let n=document.createElement(tag);n.textContent=txt??'';if(cls)n.className=cls;parent.append(n);return n}
function svg(tag,attrs,parent,txt){let n=document.createElementNS('http://www.w3.org/2000/svg',tag);Object.entries(attrs).forEach(([k,v])=>n.setAttribute(k,v));if(txt)n.textContent=txt;parent.append(n);return n}
function anchor(parent,row){let a=add(parent,'a',row['作者']+' ↗');a.href=row['原帖'];a.target='_blank';a.rel='noopener'}
async function api(url,body){let r=await fetch('/api'+url,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{});if(!r.ok)throw Error((await r.json()).detail);return r.json()}
function status(id){if(!state)return tr('就绪');if(state.next.includes(id))return tr('等待输入');if(id==='__start__'||state.steps.includes(id)||(id==='__end__'&&!state.waiting))return tr('已执行');return tr('未经过')}
function draw(){
 $('edges').replaceChildren();$('nodes').replaceChildren();
 for(const e of topology.edges){
  const [x,y]=spec[e.source],[tx,ty]=spec[e.target];let sx=x+W,sy=y+H/2,ex=tx,ey=ty+H/2;
  let path='M'+sx+' '+sy+' C'+(sx+47)+' '+sy+' '+(ex-47)+' '+ey+' '+ex+' '+ey;
  if(tx===x)path='M'+(x+W/2)+' '+(y+H)+' V'+ty;
  if(e.source==='angles'&&e.target==='__end__')path='M'+sx+' '+sy+' Q'+(tx+W/2)+' '+sy+' '+(tx+W/2)+' '+(ty-12)+' V'+ty;
  const skip=e.source==='angles'&&e.target==='__end__'&&!!state?.options.length;
  const lit=state&&status(e.source)===tr('已执行')&&!skip&&status(e.target)!==tr('未经过');
  svg('path',{d:path,stroke:lit?'#809b86':'#454653',class:'wire'+(lit&&status(e.target)===tr('等待输入')?' live':''),'stroke-dasharray':e.conditional?'5 5':'none'},$('edges'));
 }
 for(const id of topology.nodes){
  const [x,y,name,type,icon,c]=spec[id],st=status(id),focus=id===selected;
  const g=svg('g',{transform:'translate('+x+' '+y+')',class:'node',tabindex:0,role:'button','aria-label':name+' '+st},$('nodes'));
  if(focus)svg('rect',{x:-4,y:-4,width:W+8,height:H+8,rx:14,fill:'none',stroke:c,opacity:.27},g);
  svg('rect',{width:W,height:H,rx:10,fill:focus?'#292839':'#22252e',stroke:focus?c:'#515762',class:'card'},g);
  svg('rect',{x:14,y:14,width:29,height:29,rx:7,fill:c,opacity:.13},g);
  svg('text',{x:28,y:35,'text-anchor':'middle',fill:c,'font-size':19},g,icon);
  svg('text',{x:52,y:34,fill:'#f3f3f7','font-weight':650,'font-size':17},g,name);
  svg('text',{x:15,y:67,fill:'#a4adbb','font-family':'monospace','font-size':10,'letter-spacing':1},g,type);
  svg('text',{x:W-13,y:67,fill:st===tr('已执行')?'#b3d89a':c,'text-anchor':'end','font-size':11},g,st);
  const inspect=()=>{selected=id;draw();panel()};g.onclick=inspect;g.onkeydown=e=>{if(['Enter',' '].includes(e.key)){e.preventDefault();inspect()}};
 }
}
function transform(){$('world').setAttribute('transform','translate('+offset.x+' '+offset.y+') scale('+scale+')');$('zoom').textContent=Math.round(scale*100)+'%'}
function fit(){const w=$('surface').clientWidth,h=$('surface').clientHeight;scale=Math.max(.25,Math.min((w-36)/973,(h-144)/428,1.42));offset={x:(w-970*scale)/2,y:88+(h-135-428*scale)/2};transform()}
function zoom(f,x=$('surface').clientWidth/2,y=$('surface').clientHeight/2){let n=Math.min(2.4,Math.max(.24,scale*f));offset={x:x-(x-offset.x)*n/scale,y:y-(y-offset.y)*n/scale};scale=n;transform()}
$('surface').onwheel=e=>{e.preventDefault();const r=$('surface').getBoundingClientRect();zoom(e.deltaY<0?1.1:1/1.1,e.clientX-r.left,e.clientY-r.top)};
$('surface').onpointerdown=e=>{if(e.target.closest('.node'))return;drag=[e.clientX-offset.x,e.clientY-offset.y];$('surface').setPointerCapture(e.pointerId)};
$('surface').onpointermove=e=>{if(drag){offset={x:e.clientX-drag[0],y:e.clientY-drag[1]};transform()}};
$('surface').onpointerup=$('surface').onpointercancel=()=>drag=null;
$('plus').onclick=()=>zoom(1.2);$('minus').onclick=()=>zoom(1/1.2);$('fit').onclick=fit;
function panel(){
 let p=$('panel');p.replaceChildren();const [,,name,type,icon,c]=spec[selected];$('nodeRef').textContent=type;
 let tile=add(p,'div',icon,'iconTile');tile.style.color=c;tile.style.background=c+'20';add(p,'h2',name);add(p,'small',status(selected),'status');
 if(!state){add(p,'p',tr('运行后可查看节点输出和检查点。'));return}
 if(selected==='research'){add(p,'div',state.samples.length+' / '+state.sample_count,'stat');add(p,'p',tr('入围 / 去重后的原帖'));state.samples.forEach(r=>{const d=add(p,'div',null,'item');anchor(d,r);add(d,'small',Number(r['浏览']).toLocaleString()+tr(' 浏览'))});return}
 if(selected==='policy'){add(p,'h3',tr('共享编辑手册 v')+state.policy_version);add(p,'p',status('policy')===tr('未经过')?tr('这次历史运行在研究节点内读取手册。'):tr('本轮研究记录了执行时读取的编辑手册版本。'));return}
 if(['angles','review'].includes(selected)){
  add(p,'p',selected==='angles'?tr('历史题材的三个编辑角度，来自已审阅写法卡。'):tr('选择一个角度，调整正文后恢复执行。'));
  if(!state.options.length)add(p,'p',tr('该区间没有匹配写法卡。'));
  let editor=add(p,'div');
  for(const o of state.options){let d=document.createElement('label');d.className='item';p.insertBefore(d,editor);let r=add(d,'input');r.type='radio';r.name='angle';r.checked=(choice||state.choice)===o.id;r.disabled=!state.waiting||selected!=='review';d.append(' '+o.label);add(d,'small',o.reason);anchor(d,o.evidence);r.onchange=()=>{choice=o.id;edit(o)}}
  function edit(o){editor.replaceChildren();let ta=add(editor,'textarea');ta.value=state.draft??o.text;ta.readOnly=!state.waiting;ta.setAttribute('aria-label',tr('草稿正文'));if(state.waiting){let b=add(editor,'button',tr('保存并继续 →'),'primary');b.onclick=()=>action(b,async()=>show(await api('/runs/'+state.id+'/draft',{id:o.id,text:ta.value}),'__end__'))}}
  if(selected==='review'){let o=state.options.find(v=>v.id===(choice||state.choice));if(o)edit(o)}
  if(selected==='angles'&&state.waiting){let b=add(p,'button',tr('进入人工选稿 →'));b.onclick=()=>{selected='review';draw();panel()}}return
 }
 if(selected==='__end__'){add(p,'p',state.draft|| (state.waiting?tr('等待人工选稿后完成。'):tr('区间内没有可用写法卡，本轮已结束。')));return}
 add(p,'h3',tr('运行输入'));add(p,'p',state.minimum.toLocaleString()+(state.maximum!=null?tr(' 至 ')+state.maximum.toLocaleString():tr(' 起，上不封顶'))+tr(' 浏览'));add(p,'blockquote',state.source)
}
function show(s,id){state=s;choice=null;selected=id||s.next[0]||'__end__';history.replaceState(null,'','#'+s.id);$('runid').textContent=s.id.slice(0,8);$('trace').replaceChildren();for(let h of s.timeline.filter(x=>x.step>=0)){let d=add($('trace'),'div',null,'tick');add(d,'small',new Date(h.time).toLocaleTimeString(displayLocale));add(d,'b',h.next.map(k=>spec[k]?.[2]||k).join(' + ')||tr('完成'))}draw();panel()}
async function action(b,fn){b.disabled=true;try{$('notice').textContent='';await fn()}catch(e){$('notice').textContent=String(e)}finally{b.disabled=false}}
$('config').onclick=()=>$('settings').showModal();
$('run').onclick=()=>action($('run'),async()=>show(await api('/runs',{minimum:Number($('lo').value)})));
(async()=>{topology=await api('/topology');draw();fit();panel();new ResizeObserver(fit).observe($('stage'));if(location.hash)show(await api('/runs/'+encodeURIComponent(location.hash.slice(1))))})().catch(e=>$('notice').textContent=String(e));
if(location.pathname==='/editor'){
 const a=document.createElement('a');a.textContent=tr('← 账号运营');a.href='/dashboard';document.querySelector('.crumb').replaceChildren(a);
 const detailPanel=document.getElementById('panel');
 new MutationObserver(()=>{if(!state?.draft||selected!=='__end__'||detailPanel.querySelector('.deliver'))return;
 const deliver=add(detailPanel,'a',tr('将此稿带回运营流程 →'),'deliver');deliver.href='/workflow?draft='+encodeURIComponent(state.id)+(new URLSearchParams(location.search).get('job')?'&job='+encodeURIComponent(new URLSearchParams(location.search).get('job')):'');
 }).observe(detailPanel,{childList:true});
}
