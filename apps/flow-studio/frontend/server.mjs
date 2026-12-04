// Static UI and same-origin gateway. Only the Python service owns credentials.
import http from 'node:http';
import { readFile } from 'node:fs/promises';

const port = Number(process.env.PORT || 8767);
const bind = process.env.HOST || '127.0.0.1';
const upstream = new URL(process.env.FLOW_API_URL || 'http://127.0.0.1:8768');
const origin = new URL(process.env.FLOW_PUBLIC_ORIGIN || 'http://127.0.0.1:'+port);
const hosts = new Set([origin.host, 'localhost:'+port, '127.0.0.1:'+port]);
const pages = new Map([['/','home.html'], ['/login','login.html'], ['/dashboard','account.html'], ['/workflow','index.html'], ['/editor','editor.html']]);
for (const file of ['canvas.css','canvas.js','operations.js','account.js','account.css','home.css','home.js','commander.svg','i18n.js','language.css','session.js','login.js']) pages.set('/assets/'+file,'assets/'+file);

http.createServer(async (req,res)=>{
  if (!hosts.has(req.headers.host)) { res.writeHead(403).end(); return; }
  const path = req.url.split('?')[0];
  // Keep previous API clients functional while the UI uses /api.
  const legacy = /^\/(runs|ops|topology|monitor|interaction-access|interaction-authorization)(\/|$)/.test(path);
  if (path.startsWith('/api/') || legacy) {
    if (!['GET','POST'].includes(req.method)) {res.writeHead(405).end();return}
    const headers = {host:upstream.host};
    for (const name of ['content-type','origin','content-length','cookie']) {
      if (req.headers[name]) headers[name]=req.headers[name];
    }
    const remote=http.request({hostname:upstream.hostname,port:upstream.port,method:req.method,
      path:legacy?req.url:req.url.slice(4),headers}, response=>{
      if(response.headers['set-cookie'])res.setHeader('set-cookie',response.headers['set-cookie']);
      res.writeHead(response.statusCode,{'content-type':response.headers['content-type']||'application/json','cache-control':'no-store'});
      response.pipe(res);
    });
    remote.on('error',()=>{if(!res.headersSent)res.writeHead(502,{'content-type':'application/json'});res.end('{"detail":"Python API unavailable"}')});
    req.pipe(remote);return;
  }
  if(['/dashboard','/workflow','/editor'].includes(path)){
    try{
      const check=await fetch(new URL('/auth/session',upstream),{headers:{cookie:req.headers.cookie||''}});
      if(!check.ok)throw Error();
      if(!(await check.json()).authenticated){
        res.writeHead(302,{location:'/login?next='+encodeURIComponent(req.url),'cache-control':'no-store'}).end();return;
      }
    }catch{res.writeHead(503).end('Workspace service unavailable');return}
  }
  const file=pages.get(path);
  if(!file||!['HEAD','GET'].includes(req.method)){res.writeHead(404).end();return}
  try {
    const data=await readFile(new URL('./public/'+file, import.meta.url));
    const type=file.endsWith('.svg')?'image/svg+xml':file.endsWith('js')?'text/javascript':file.endsWith('css')?'text/css':'text/html';
    res.writeHead(200,{'content-type':type+'; charset=utf-8','cache-control':'no-store','x-content-type-options':'nosniff'});
    res.end(req.method==='HEAD'?undefined:data);
  } catch {res.writeHead(500).end()}
}).listen(port,bind,()=>console.log('Flow UI listening on '+bind+':'+port));
