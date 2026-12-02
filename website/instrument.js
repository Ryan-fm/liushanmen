// Project the extruded aperture, etched rings and orbiting signals through one camera.
const canvas = document.querySelector('.instrument canvas');
const ctx = canvas.getContext('2d');
if (ctx) renderInstrument();

function renderInstrument() {
  const tau = 2 * Math.PI;
  const motion = matchMedia('(prefers-reduced-motion: reduce)');
  let width, height, scale, pitch, roll;
  let frame = 0, visible = true, elapsed = 0, last = 0;
  let mx = 0, my = 0, targetX = 0, targetY = 0;
  const point = (r, a, z) => [r * Math.cos(a), r * Math.sin(a), z];
  function project([x,y,z]) {
    const v = y*Math.cos(pitch)-z*Math.sin(pitch);
    const depth = y*Math.sin(pitch)+z*Math.cos(pitch);
    const k = scale*840/(840-depth);
    return [width*.5+k*(x*Math.cos(roll)-v*Math.sin(roll)),
            height*.52+k*(x*Math.sin(roll)+v*Math.cos(roll))];
  }
  function path(vertices, fill, stroke, line=1) {
    ctx.beginPath();
    vertices.forEach((v,i) => {const [x,y]=project(v); if(i) ctx.lineTo(x,y); else ctx.moveTo(x,y);});
    if(fill){ctx.closePath();ctx.fillStyle=fill;ctx.fill();}
    if(stroke){ctx.strokeStyle=stroke;ctx.lineWidth=line;ctx.stroke();}
  }
  function arc(radius,z,start,end,color,line=1) {
    const count=Math.max(2,Math.ceil((end-start)*radius/7));
    path(Array.from({length:count+1},(_,i)=>point(radius,start+(end-start)*i/count,z)),null,color,line);
  }
  function glow(radius,z) {
    const [x,y]=project([0,0,z]), r=radius*scale;
    const gradient=ctx.createRadialGradient(x,y,0,x,y,r);
    gradient.addColorStop(0,'#a5fff2');gradient.addColorStop(.08,'#61f5e6');
    gradient.addColorStop(.25,'#25dec988');gradient.addColorStop(1,'#13a79600');
    ctx.fillStyle=gradient;ctx.fillRect(x-r,y-r,2*r,2*r);
  }
  function draw() {
    ctx.clearRect(0,0,width,height);
    pitch=.92+my*.19;roll=-.27+mx*.17;
    const spin=elapsed*.12;
    for(const [r,z,color] of [[209,-55,'#536e9977'],[198,-53,'#486b92'],[168,-45,'#52eadcb3'],[148,-40,'#4b8197']])
      arc(r,z,0,tau,color);
    for(let i=0;i<120;i++){
      const a=i*tau/120;
      path([point(202,a,-55),point(i%5?205:212,a,-55)],null,i%5?'#506880':'#8be8e2');
    }
    for(let i=0;i<6;i++){
      const a=i*tau/6;
      path([point(148,a,-43),point(148,a,25)],null,'#8cb6ca46');
    }
    // Sort each opaque face by camera depth so the near bevels occlude the far ones.
    const faces=[];
    function face(vertices,fill,edge){
      const depth=vertices.reduce((n,v)=>n+v[1]*Math.sin(pitch)+v[2]*Math.cos(pitch),0)/vertices.length;
      faces.push({vertices,fill,edge,depth});
    }
    for(let i=0;i<6;i++){
      const a=i*tau/6+spin;
      const outline=[[152,-.51],[152,.33],[99,.63],[51,.51],[51,-.15],[103,-.41]];
      const top=outline.map(([r,s])=>point(r,a+s,30));
      const base=top.map(([x,y])=>[x,y,3]);
      const [x,y]=project(top[0]),[u,v]=project(top[3]);
      const gradient=ctx.createLinearGradient(x,y,u,v);
      gradient.addColorStop(0,'#d1eeff');gradient.addColorStop(.12,'#759ebf');
      gradient.addColorStop(.39,'#425778');gradient.addColorStop(.66,'#243a57');
      gradient.addColorStop(.93,'#517e91');gradient.addColorStop(1,'#a8fff2');
      for(let j=0;j<top.length;j++){
        const n=(j+1)%top.length;
        face([top[j],top[n],base[n],base[j]],j%2?'#293c58':'#172d42','#80c8e96b');
      }
      face(top,gradient,'#b5f7ffca');
    }
    faces.sort((a,b)=>a.depth-b.depth).forEach(f=>path(f.vertices,f.fill,f.edge));
    glow(53,28);
    for(let i=0;i<3;i++){
      const a=spin+i*tau/3;
      arc(175,62,a,a+1.57,'#7cefe4',1.5);arc(181,62,a+.16,a+1.04,'#93adf378');
      const [x,y]=project(point(175,a,62));
      ctx.beginPath();ctx.arc(x,y,2.3*scale,0,tau);ctx.fillStyle='#d4fff7';ctx.fill();
    }
    arc(218,5,0,tau,'#8585db50');
  }
  function tick(time){
    frame=0;
    if(!visible||document.hidden)return;
    elapsed+=last?Math.min((time-last)/1000,.08):0;last=time;
    mx+=(targetX-mx)*.08;my+=(targetY-my)*.08;
    draw();
    if(!motion.matches)frame=requestAnimationFrame(tick);
  }
  function refresh(){
    cancelAnimationFrame(frame);last=0;
    if(visible&&!document.hidden)frame=requestAnimationFrame(tick);
  }
  function resize(){
    const box=canvas.getBoundingClientRect();width=box.width;height=box.height;
    if(!width||!height)return;
    const dpi=Math.min(devicePixelRatio||1,2);
    canvas.width=Math.round(width*dpi);canvas.height=Math.round(height*dpi);
    ctx.setTransform(dpi,0,0,dpi,0,0);
    scale=Math.min(width/505,height/340);draw();
    canvas.parentElement.classList.add('rendered');
  }
  const hero=canvas.closest('.hero');
  hero.addEventListener('pointermove',e=>{
    if(motion.matches||e.pointerType==='touch')return;
    const b=hero.getBoundingClientRect();
    targetX=2*(e.clientX-b.left)/b.width-1;targetY=2*(e.clientY-b.top)/b.height-1;
  });
  hero.addEventListener('pointerleave',()=>{targetX=0;targetY=0;});
  new ResizeObserver(resize).observe(canvas);
  new IntersectionObserver(([entry])=>{visible=entry.isIntersecting;refresh();}).observe(canvas);
  document.addEventListener('visibilitychange',refresh);
  motion.addEventListener('change',()=>{mx=my=targetX=targetY=0;refresh();});
  resize();
}
