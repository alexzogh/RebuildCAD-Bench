// Static sampled surface comparison. No user files are transmitted.
const state={yaw:-.55,pitch:.6,zoom:1},view=el('surface'),ctx=view.getContext('2d');
function paint(){
 const sides=surfaces[el('part').value];if(!sides)return;
 const raw=sides[el('direction').selectedIndex],center=[0,1,2].map(i=>{
 let c=raw.map(p=>p[i]);return (Math.min(...c)+Math.max(...c))/2});
 const span=Math.max(...raw.map(p=>Math.hypot(...center.map((n,i)=>p[i]-n))));
 const w=view.width,h=view.height,s=.42*Math.min(w,h)/span*state.zoom;
 const {sin,cos}=Math,a=state.yaw,b=state.pitch;
 const points=raw.map(([x,y,z,d])=>{
 x-=center[0];y-=center[1];z-=center[2];
 const u=x*cos(a)-y*sin(a),v=x*sin(a)+y*cos(a);
 return [w/2+s*u,h/2-s*(z*cos(b)+v*sin(b)),v*cos(b)-z*sin(b),d]});
 const max=Math.max(...raw.map(p=>p[3])),limit=el('scale').checked?Math.max(max,1e-7):.1;
 ctx.clearRect(0,0,w,h);
 for(let [x,y,,d] of points.sort((a,b)=>b[2]-a[2])){
 let t=Math.min(1,d/limit);
 ctx.fillStyle='hsl('+(176-165*t)+' 80% '+(64-t*5)+'%)';
 ctx.beginPath();ctx.arc(x,y,4.2,0,Math.PI*2);ctx.fill()}
 el('surfaceNote').textContent='Sample maximum '+max.toFixed(6)+' mm · Color range 0 to '+limit.toFixed(6)+' mm';
}
let drag;
view.onpointerdown=e=>{view.setPointerCapture(e.pointerId);drag=[e.clientX,e.clientY]};
view.onpointermove=e=>{if(drag){state.yaw+=(e.clientX-drag[0])*.01;state.pitch+=(e.clientY-drag[1])*.01;drag=[e.clientX,e.clientY];paint()}};
view.onlostpointercapture=()=>drag=null;
view.onkeydown=e=>{if(e.key.startsWith('Arrow')){e.preventDefault();state.yaw+=({'ArrowRight':.1,'ArrowLeft':-.1}[e.key]||0);state.pitch+=({'ArrowUp':.1,'ArrowDown':-.1}[e.key]||0);paint()}};
el('zoom').oninput=e=>{state.zoom=+e.target.value;paint()};
el('reset').onclick=()=>{Object.assign(state,{yaw:-.55,pitch:.6,zoom:1});el('zoom').value=1;paint()};
for(let id of ['part','direction','scale'])el(id).onchange=paint;
for(let name of Object.keys(surfaces))el('part').add(new Option(name,name));
paint();
function historyChart(){
 const candidates=data.filter(x=>x.format==el('track').value&&x.settings.mode=='run');
 const groups=new Map();
 for(let d of candidates){
  let key=JSON.stringify(d.settings);
  if(!groups.has(key))groups.set(key,[]);
  groups.get(key).push(d)}
 el('history').replaceChildren();
 for(let group of groups.values()){
 const label=document.createElement('h3');label.textContent=group[0].suite+' · '+group[0].settings.jobs+' workers';el('history').append(label);
 let metric=el('metric').selectedIndex;
 const sequence=['StepSculpt d1617a0','StepSculpt 8023559','StepSculpt EA-EJ','StepSculpt EK-ET corrected','StepSculpt EK-ET'];
 const chronological=el('chronology').selectedIndex===1;
 for(let d of group.sort((x,y)=>{if(chronological)return sequence.indexOf(x.tool)-sequence.indexOf(y.tool);let score=o=>{let [n,k]=stats(o)[metric];return k?n/k:-1};return score(y)-score(x)})){
 let [n,k]=stats(d)[metric],line=document.createElement('div'),bar=document.createElement('progress');
 line.textContent=d.tool+' · '+ratio([n,k]);line.style.marginBottom='.8rem';
 if(k){bar.max=k;bar.value=n;bar.setAttribute('aria-label',line.textContent);line.append(bar)}
 el('history').append(line)}}
}
el('chronology').onchange=el('metric').onchange=el('track').onchange=historyChart;historyChart();
el('download').onclick=()=>{let link=document.createElement('a'),d=data[el('tool').selectedIndex];link.href=URL.createObjectURL(new Blob([JSON.stringify(d,null,2)],{type:'application/json'}));link.download='case-summary.json';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000)};

for(let [level,passes] of Object.entries(/*LEVELS*/{})){
 const line=document.createElement('div'),bar=document.createElement('progress');
 line.textContent=level+' · '+passes+' / 8';
 bar.max=8;bar.value=passes;bar.setAttribute('aria-label',line.textContent);
 line.append(bar);el('quality').append(line)
}
