'use strict';
const localText=(zh,en,ja,th)=>({en,ja,th}[uiLocale]||zh);
function loginUrl(){return '/login?next='+encodeURIComponent(location.pathname+location.search+location.hash)}
function returnPath(){
 const next=new URLSearchParams(location.search).get('next')||'/dashboard';
 try{const u=new URL(next,location.origin);if(u.origin===location.origin&&['/dashboard','/workflow','/editor','/'].includes(u.pathname))return u.pathname+u.search+(u.hash||location.hash)}catch{}
 return '/dashboard';
}
async function workspaceHeader(){
 if(location.pathname==='/login')return;
 const s=await (await fetch('/api/auth/session')).json();
 if(!s.authenticated && location.pathname!=='/'){location.replace(loginUrl());return}
 const h=document.querySelector('header');const box=document.createElement('div');box.className='identity';h.append(box);
 if(!s.authenticated){
 const a=document.createElement('a');a.href='/login';a.textContent=localText('登录','Sign in','ログイン','เข้าสู่ระบบ');box.append(a);return}
 const name=document.createElement('span');name.textContent=s.name;box.append(name);
 const b=document.createElement('button');b.textContent=localText('退出','Sign out','ログアウト','ออกจากระบบ');box.append(b);
 b.onclick=async()=>{b.disabled=true;try{const r=await fetch('/api/auth/logout',{method:'POST'});if(!r.ok)throw Error();localStorage.setItem('flow.signedOut',String(Date.now()));location.replace('/login')}catch{b.disabled=false}};
}
window.addEventListener('pageshow',e=>{if(e.persisted)location.reload()});
workspaceHeader().catch(()=>{});

window.addEventListener('storage',event=>{
 if(event.key==='flow.signedOut' && location.pathname!=='/login'){
   if(location.pathname==='/')location.reload();else location.replace(loginUrl());
 }
});
