const translations = {
  inbox:['把同一件事的报道放在一起','查看今天的进展、优先事项和信源读取状态，点开报道即可回到原文。','One event, all its coverage','See what changed today, which reports deserve attention, and which sources failed. Open any report to read the original.'],
  chat:['带着证据继续追问','围绕一个监测任务提问，从回答中的引用回到报道或知识库段落。','Ask a follow-up with the evidence in view','Ask about a monitoring task and follow citations back to the report or the relevant passage in your knowledge base.'],
  predictions:['记录判断，跟踪持仓','用模拟点建仓，保存判断理由，让 Agent 跟踪行情和相关新闻。也可用公开钱包地址同步持仓。','Track what happens after a prediction','Open a paper position, save your reasoning, and monitor prices and related evidence. Import holdings from a public wallet address.']
};
let tab='inbox', en=new URLSearchParams(location.search).get('lang')==='en';
const labels=[...document.querySelectorAll('[data-en]')];
labels.forEach(el=>el.dataset.zh=el.textContent);
function render(){
  document.documentElement.lang=en?'en':'zh-CN';
  document.title=en?'Liushanmen · Personal intelligence workspace':'六扇门 Liushanmen · 个人情报工作台';
  labels.forEach(el=>el.textContent=en?el.dataset.en:el.dataset.zh);
  const toggle=document.querySelector('#lang');
  toggle.textContent=en?'中文':'EN';toggle.setAttribute('aria-label',en?'切换为中文':'Switch to English');
  document.querySelector('#guide').href=en?'https://github.com/Ryan-fm/liushanmen/blob/main/README.en.md#run-locally':'https://github.com/Ryan-fm/liushanmen#本地运行';
  const [title,body]=translations[tab].slice(en?2:0);
  document.querySelector('#ptitle').textContent=title;document.querySelector('#pbody').textContent=body;
  const src='assets/'+(en?'en':'zh')+'-'+tab+'.webp';
  const img=document.querySelector('#screen');img.src=src;img.alt=title;
  document.querySelector('#full').href=src;
  document.querySelectorAll('[data-tab]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.tab===tab)));
}
document.querySelector('#lang').onclick=()=>{en=!en;const url=new URL(location.href);url.searchParams.set('lang',en?'en':'zh');history.replaceState(null,'',url);render();};
document.querySelectorAll('[data-tab]').forEach(b=>b.onclick=()=>{tab=b.dataset.tab;render();});
render();
