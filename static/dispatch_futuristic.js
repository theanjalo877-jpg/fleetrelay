/* Dispatch Desk front-end layer: UAE corridor jumps, cursor reticle + telemetry, unit hover beams,
   a tilted (pitched) view, the slide-away Operations Desk drawer and fullscreen.
   Runs after the desk script and only uses its public map objects; no storage or session logic. */
(function boot(tries=0){
 // The desk builds its map during start-up; wait for it rather than assume the order.
 let ready=false;try{ready=!!(window.L&&streetMap&&document.querySelector('.workspace>.side'));}catch{}
 if(!ready){if(tries<200)setTimeout(()=>boot(tries+1),50);return;}
 if(window.fxDesk)return;
 const $=id=>document.getElementById(id);
 const stage=document.querySelector('.map-stage'),workspace=document.querySelector('.workspace'),side=document.querySelector('.workspace>.side');
 const store={get:k=>{try{return localStorage.getItem(k);}catch{return null;}},set:(k,v)=>{try{localStorage.setItem(k,v);}catch{}}};
 const desktop=()=>innerWidth>760;
 const el=(tag,props={},html='')=>Object.assign(document.createElement(tag),props,html?{innerHTML:html}:{});

 /* ---------- UAE corridor jump bar ---------- */
 const CORRIDORS=[
  ['alain','Al Ain',[[24.10,55.55],[24.33,55.86]]],
  ['abudhabi','Abu Dhabi',[[24.22,54.25],[24.56,54.72]]],
  ['dubai','Dubai',[[24.95,55.02],[25.33,55.46]]],
  ['uae','Whole UAE',[[22.62,51.55],[26.10,56.40]]]
 ];
 const bar=el('div',{className:'fx-hud fx-corridors',role:'group'});bar.setAttribute('aria-label','Jump to a UAE corridor');
 bar.innerHTML=CORRIDORS.map(([id,label])=>`<button type="button" data-corridor="${id}" aria-pressed="false">${label}</button>`).join('');
 stage.append(bar);
 function jump(id){
  const c=CORRIDORS.find(x=>x[0]===id);if(!c)return;
  for(const b of bar.querySelectorAll('button'))b.setAttribute('aria-pressed',String(b.dataset.corridor===id));
  const right=desktop()&&!workspace.classList.contains('fx-desk-closed')?parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--drawer-w'))+24:24;
  streetMap.flyToBounds(c[2],{paddingTopLeft:[40,70],paddingBottomRight:[right,40],duration:matchMedia('(prefers-reduced-motion:reduce)').matches?0:1.4,maxZoom:id==='uae'?8:13});
 }
 bar.addEventListener('click',e=>{const b=e.target.closest('[data-corridor]');if(b)jump(b.dataset.corridor);});

 /* ---------- view controls: 2D | 3D (tilted perspective), Fullscreen ---------- */
 const view=el('div',{className:'fx-hud fx-view',role:'group'});view.setAttribute('aria-label','Map view');
 view.innerHTML='<button type="button" data-pitch="flat" aria-pressed="true">2D</button><button type="button" data-pitch="tilt" aria-pressed="false" title="Tilted perspective view">3D</button>'+
  '<button type="button" id="fxFullscreen" aria-pressed="false" title="Fullscreen map">⛶<span class="fx-fs-label"> Fullscreen</span></button>';
 stage.append(view);

 /* ---------- telemetry + reticle ---------- */
 const tele=el('div',{className:'fx-telemetry',hidden:true});tele.setAttribute('aria-hidden','true');
 const reticle=el('div',{className:'fx-reticle'}),glow=el('div',{className:'fx-glow'});
 stage.append(glow,reticle,tele);
 // Nearest emirate centre (approximate, for orientation only).
 const PLACES=[[24.4539,54.3773,'Abu Dhabi','Abu Dhabi'],[24.2075,55.7447,'Abu Dhabi','Al Ain'],[23.68,53.70,'Abu Dhabi','Al Dhafra'],
  [24.11,52.73,'Abu Dhabi','Al Dhafra'],[25.2048,55.2708,'Dubai','Dubai'],[24.80,56.12,'Dubai','Hatta'],[25.3463,55.4209,'Sharjah','Sharjah'],
  [25.4052,55.5136,'Ajman','Ajman'],[25.5647,55.5552,'Umm Al Quwain','Umm Al Quwain'],[25.8007,55.9762,'Ras Al Khaimah','Ras Al Khaimah'],
  [25.1288,56.3265,'Fujairah','Fujairah']];
 function placeOf(lat,lng){
  if(lat<22.5||lat>26.2||lng<51.4||lng>56.5)return 'Outside UAE';
  let best=PLACES[0],d=Infinity;for(const p of PLACES){const k=(p[0]-lat)**2+((p[1]-lng)*Math.cos(lat*Math.PI/180))**2;if(k<d){d=k;best=p;}}
  return `≈ ${best[2]} emirate · ${best[3]} corridor`;
 }
 const fmt=(v,pos,neg)=>`${Math.abs(v).toFixed(4)}° ${v>=0?pos:neg}`;

 /* ---------- tilted view: keep Leaflet's pointer maths right under the CSS pitch ---------- */
 let tilted=false,H=null;
 const probes=['0,0','1,0','1,1','0,1'].map(k=>{const [x,y]=k.split(',');const p=el('i');p.style.cssText=`position:absolute;width:0;height:0;left:${x*100}%;top:${y*100}%;pointer-events:none`;map.append(p);return p;});
 function solve(src,dst){ // homography mapping src -> dst (4 point pairs)
  const A=[],b=[];
  for(let i=0;i<4;i++){const [x,y]=src[i],[u,v]=dst[i];A.push([x,y,1,0,0,0,-u*x,-u*y]);b.push(u);A.push([0,0,0,x,y,1,-v*x,-v*y]);b.push(v);}
  for(let c=0;c<8;c++){let r=c;for(let k=c+1;k<8;k++)if(Math.abs(A[k][c])>Math.abs(A[r][c]))r=k;[A[c],A[r]]=[A[r],A[c]];[b[c],b[r]]=[b[r],b[c]];
   for(let k=0;k<8;k++){if(k===c)continue;const f=A[k][c]/A[c][c];for(let j=c;j<8;j++)A[k][j]-=f*A[c][j];b[k]-=f*b[c];}}
  const h=b.map((v,i)=>v/A[i][i]);return [...h,1];
 }
 function calibrate(){
  if(!tilted){H=null;return;}
  const w=map.clientWidth,h=map.clientHeight;
  const screen=probes.map(p=>{const r=p.getBoundingClientRect();return [r.left,r.top];});
  H=solve(screen,[[0,0],[w,0],[w,h],[0,h]]);
 }
 const toLocal=(x,y)=>{const d=H[6]*x+H[7]*y+H[8];return [(H[0]*x+H[1]*y+H[2])/d,(H[3]*x+H[4]*y+H[5])/d];};
 const baseMouse=L.Map.prototype.mouseEventToContainerPoint;
 L.Map.prototype.mouseEventToContainerPoint=function(e){
  if(this===streetMap&&tilted&&H){const [x,y]=toLocal(e.clientX,e.clientY);return L.point(x,y);}
  return baseMouse.call(this,e);
 };
 function setPitch(kind,save=true){
  // keep whatever sits in the middle of the visible stage in the middle after the pitch change
  const sr=stage.getBoundingClientRect(),mid={clientX:sr.left+sr.width/2,clientY:sr.top+sr.height/2};
  const focus=streetMap.containerPointToLatLng(streetMap.mouseEventToContainerPoint(mid));
  tilted=kind==='tilt';stage.classList.toggle('fx-tilted',tilted);
  for(const b of view.querySelectorAll('[data-pitch]'))b.setAttribute('aria-pressed',String(b.dataset.pitch===kind));
  if(save)store.set('fr_desk_pitch',kind);
  const settle=()=>{streetMap.invalidateSize({pan:false});calibrate();
   const now=streetMap.latLngToContainerPoint(focus),want=streetMap.mouseEventToContainerPoint(mid);
   streetMap.panBy([now.x-want.x,now.y-want.y],{animate:false});};
  requestAnimationFrame(settle);setTimeout(settle,700);
 }
 view.addEventListener('click',e=>{const b=e.target.closest('[data-pitch]');if(b)setPitch(b.dataset.pitch);});
 addEventListener('resize',()=>setTimeout(calibrate,50));

 /* ---------- cursor reaction ---------- */
 let raf=0,last=null;
 stage.addEventListener('pointermove',e=>{
  if(e.pointerType!=='mouse')return;
  last=e;if(raf)return;
  raf=requestAnimationFrame(()=>{raf=0;const r=stage.getBoundingClientRect(),x=last.clientX-r.left,y=last.clientY-r.top;
   reticle.style.transform=glow.style.transform=`translate(${x}px,${y}px)`;
   const onHud=last.target.closest('.fx-hud,.topstrip,.map-tools,.legend,.basemap-toggle,.leaflet-control-container,.map-status');
   stage.classList.toggle('fx-pointer',!onHud);
   if(!onHud&&map.contains(last.target)){
    const ll=streetMap.containerPointToLatLng(streetMap.mouseEventToContainerPoint(last));
    tele.hidden=false;tele.innerHTML=`LAT <b>${fmt(ll.lat,'N','S')}</b> · LNG <b>${fmt(ll.lng,'E','W')}</b> · ${placeOf(ll.lat,ll.lng)}`;
   }
  });
 });
 stage.addEventListener('pointerleave',()=>{stage.classList.remove('fx-pointer','fx-on-unit');tele.hidden=true;});

 /* ---------- unit hover: lift + route beam ---------- */
 let beam=null,liftedEl=null;
 function unitFor(icon){for(const [id,s] of markerStates)if(s.marker.getElement?.()===icon)return id;return null;}
 function clearBeam(){beam?.forEach(l=>l.remove());beam=null;liftedEl?.classList.remove('fx-lifted');liftedEl=null;stage.classList.remove('fx-on-unit');}
 map.addEventListener('mouseover',e=>{
  const icon=e.target.closest?.('.leaflet-marker-icon');if(!icon||icon===liftedEl)return;
  clearBeam();liftedEl=icon;icon.classList.add('fx-lifted');stage.classList.add('fx-on-unit');
  const id=unitFor(icon);if(!id)return;
  const v=allVehicles().find(x=>x.id===id);
  const path=v?.allocation?.path||routeLayers.get(id)?.layer?.getLatLngs?.();
  if(!path||!path.length)return;
  beam=[L.polyline(path,{color:'#22d3ee',weight:9,opacity:.22,interactive:false,className:'fx-beam'}).addTo(streetMap),
   L.polyline(path,{color:'#a5f3fc',weight:3,opacity:.95,interactive:false,className:'fx-beam fx-beam-core'}).addTo(streetMap)];
 });
 map.addEventListener('mouseout',e=>{const icon=e.target.closest?.('.leaflet-marker-icon');if(icon&&icon===liftedEl&&!icon.contains(e.relatedTarget))clearBeam();});

 /* ---------- slide-away Operations Desk ---------- */
 const tab=el('button',{type:'button',className:'fx-drawer-tab',id:'fxDeskTab'});
 tab.setAttribute('aria-controls','panel');side.before(tab);
 function setDesk(open,save=true){
  workspace.classList.toggle('fx-desk-closed',!open);
  tab.textContent=open?'Hide desk':'Operations desk';tab.setAttribute('aria-expanded',String(open));
  side.setAttribute('aria-hidden',String(!open));side.inert=!open;
  if(save)store.set('fr_desk_drawer',open?'open':'closed');
  setTimeout(()=>{streetMap.invalidateSize({pan:false});calibrate();},480);
 }
 tab.addEventListener('click',()=>setDesk(workspace.classList.contains('fx-desk-closed')));

 // Frame the fleet in the part of the map the open drawer leaves visible.
 const baseFit=fitFleet;
 fitFleet=function(){baseFit();if(desktop()&&!workspace.classList.contains('fx-desk-closed')){
  const w=parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--drawer-w'))||0;streetMap.panBy([w/2,0],{animate:false});}};
 $('resetMap').onclick=()=>fitFleet();

 /* ---------- fullscreen (Fullscreen API, expanded-viewport fallback) ---------- */
 const fsBtn=$('fxFullscreen');let native=false;
 function setFull(on){
  workspace.classList.toggle('fx-full',on);fsBtn.setAttribute('aria-pressed',String(on));fsBtn.title=on?'Exit fullscreen (Esc)':'Fullscreen map';
  fsBtn.querySelector('.fx-fs-label').textContent=on?' Exit':' Fullscreen';
  requestAnimationFrame(()=>{streetMap.invalidateSize({pan:false});calibrate();});
 }
 fsBtn.addEventListener('click',async()=>{
  const on=!workspace.classList.contains('fx-full');
  if(on){
   setFull(true);
   if(document.fullscreenEnabled&&workspace.requestFullscreen){try{await workspace.requestFullscreen({navigationUI:'hide'});native=true;}catch{native=false;}}
  }else{
   if(document.fullscreenElement){try{await document.exitFullscreen();}catch{}}
   native=false;setFull(false);
  }
 });
 document.addEventListener('fullscreenchange',()=>{if(!document.fullscreenElement&&native){native=false;setFull(false);}});
 addEventListener('keydown',e=>{if(e.key==='Escape'&&workspace.classList.contains('fx-full')&&!document.fullscreenElement)setFull(false);});

 /* ---------- start ---------- */
 setDesk(store.get('fr_desk_drawer')!=='closed',false);
 setPitch(store.get('fr_desk_pitch')==='tilt'?'tilt':'flat',false);
 fitFleet();
 window.fxDesk={jump,setPitch,setDesk,setFull,placeOf,get tilted(){return tilted;}};
})();
