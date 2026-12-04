'use strict';
// Preserve links created when the workflow canvas occupied the root route.
if(location.hash.startsWith('#ops-') || /^#[0-9a-f-]{36}$/i.test(location.hash) || new URLSearchParams(location.search).has('draft')){
 location.replace('/workflow'+location.search+location.hash);
}
const canvas=document.querySelector('#sculpture'),ctx=canvas.getContext('2d');
const reduce=matchMedia('(prefers-reduced-motion: reduce)');
const sides=24,steps=148,tau=Math.PI*2;
function center(t){return [Math.sin(t)+1.75*Math.sin(2*t),Math.cos(t)-1.75*Math.cos(2*t),-1.35*Math.sin(3*t)]}
const mesh=[];
for(let i=0;i<steps;i++){
 const t=tau*i/steps,p=center(t),q=center(t+.002),len=Math.hypot(...q.map((v,j)=>v-p[j]));
 const [x,y,z]=q.map((v,j)=>(v-p[j])/len),r=Math.hypot(x,y),u=[y/r,-x/r,0],v=[z*x/r,z*y/r,-r];
 for(let j=0;j<sides;j++){const a=tau*j/sides,n=u.map((e,k)=>e*Math.cos(a)+v[k]*Math.sin(a));mesh.push({p:p.map((e,k)=>e+.46*n[k]),n})}
}
let last=0,frame=0,phase=0,aim=0;
function paint(){
 const {width:w,height:h}=canvas.getBoundingClientRect(),d=Math.min(devicePixelRatio||1,1.6);
 if(!w||!h)return;
 if(canvas.width!==Math.round(w*d)||canvas.height!==Math.round(h*d)){canvas.width=Math.round(w*d);canvas.height=Math.round(h*d)}
 ctx.setTransform(d,0,0,d,0,0);ctx.clearRect(0,0,w,h);
 const a=.27+.32*Math.sin(phase)+aim,b=-.49,ca=Math.cos(a),sa=Math.sin(a),cb=Math.cos(b),sb=Math.sin(b);
 function rotate([x,y,z]){const xx=x*ca+z*sa,zz=z*ca-x*sa;return [xx,y*cb-zz*sb,y*sb+zz*cb]}
 const size=Math.min(w/6.65,h/6.25),cx=w*.53,cy=h*.51;
 const pts=mesh.map(({p,n})=>{const [x,y,z]=rotate(p);return [cx+size*x,cy+size*y,z,rotate(n)]});
 const faces=[];
 for(let i=0;i<steps;i++)for(let j=0;j<sides;j++){
 const ids=[i*sides+j,((i+1)%steps)*sides+j,((i+1)%steps)*sides+(j+1)%sides,i*sides+(j+1)%sides];const vs=ids.map(k=>pts[k]);
 const nz=vs.reduce((s,p)=>s+p[3][2],0)/4;if(nz<-.08)continue;
 const nx=vs.reduce((s,p)=>s+p[3][0],0)/4,ny=vs.reduce((s,p)=>s+p[3][1],0)/4;
 const light=Math.max(0,-.42*nx-.74*ny+.45*nz),shine=Math.pow(Math.max(0,-.28*nx-.53*ny+.80*nz),15);
 const band=Math.exp(-Math.pow((ny-.34)*7,2)),ridge=j%3===0?4:0;
 const hue=260+95*(.5+.5*Math.sin(tau*i/steps+.3))+20*nx;
 faces.push([vs.reduce((s,p)=>s+p[2],0),vs,'hsl('+hue+' '+(40+25*light)+'% '+Math.min(96,17+41*light+34*shine+21*band+ridge)+'%)']);
 }
 faces.sort((a,b)=>a[0]-b[0]);ctx.lineWidth=.7;
 for(const [,vs,color] of faces){ctx.beginPath();ctx.moveTo(vs[0][0],vs[0][1]);for(let k=1;k<4;k++)ctx.lineTo(vs[k][0],vs[k][1]);ctx.closePath();ctx.fillStyle=ctx.strokeStyle=color;ctx.fill();ctx.stroke()}
}
function animate(t){if(!document.hidden&&t-last>90){phase+=.012;paint();last=t}if(!reduce.matches&&!document.hidden)frame=requestAnimationFrame(animate)}
function resume(){cancelAnimationFrame(frame);paint();if(!document.hidden&&!reduce.matches)frame=requestAnimationFrame(animate)}
canvas.addEventListener('pointermove',e=>{if(!reduce.matches)aim=.12*(e.offsetX/canvas.clientWidth-.5)});
canvas.addEventListener('pointerleave',()=>aim=0);new ResizeObserver(paint).observe(canvas);
document.addEventListener('visibilitychange',resume);reduce.addEventListener('change',resume);resume();
