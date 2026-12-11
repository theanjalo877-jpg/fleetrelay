const fs=require('fs'),vm=require('vm'),assert=require('node:assert/strict');
const html=fs.readFileSync(__dirname+'/fleetrelay.html','utf8');
const src=html.split('/* ENGINE_START */')[1].split('/* ENGINE_END */')[0];
const E=vm.runInNewContext(src+'; FleetEngine');
let tests=0;function check(fn){fn();tests++;}
check(()=>{const s=E.initial();assert.equal(E.recommend(s).id,'B07');assert.equal(E.act(s,'send'),false);});
check(()=>{const s=E.initial();assert.equal(E.eligible(E.candidates[2],s),false);assert.equal(E.eligible(E.candidates[3],s),false);});
check(()=>{const s=E.initial();E.act(s,'start');s.selected='B03';assert.equal(E.act(s,'send'),false);});
check(()=>{const s=E.initial();E.act(s,'start');E.act(s,'send');assert.equal(E.act(s,'send'),false);assert.equal(E.act(s,'transfer'),false);E.act(s,'acceptBus');E.tick(s,27);assert.equal(s.bus,'enroute');E.tick(s,2);assert.equal(s.bus,'arrived');assert.equal(E.act(s,'transfer'),true);});
check(()=>{const s=E.initial();E.act(s,'start');E.act(s,'send');E.act(s,'declineBus');assert.equal(s.selected,'B09');E.act(s,'send');E.act(s,'declineBus');assert.equal(E.recommend(s),null);assert.equal(E.act(s,'send'),false);});
check(()=>{const s=E.initial();E.act(s,'start');E.act(s,'sendTow');E.act(s,'acceptTow');E.tick(s,39);assert.equal(s.tow,'arrived');assert.equal(E.act(s,'recover'),false);E.act(s,'send');E.act(s,'acceptBus');E.tick(s,29);E.act(s,'transfer');assert.equal(E.act(s,'recover'),true);assert.equal(E.act(s,'recover'),false);});
check(()=>{const s=E.initial();E.act(s,'start');E.act(s,'sendTow');E.act(s,'declineTow');assert.equal(s.tow,'unavailable');assert.equal(E.act(s,'retryTow'),true);assert.equal(s.tow,'offered');});
check(()=>{const s=E.initial();E.act(s,'start');E.act(s,'send');E.tick(s,100);assert.equal(s.bus,'offered');assert.equal(s.busProgress,0);});
check(()=>{
 const s=E.initial('full');
 E.act(s,'start');
 assert.equal(s.incidentId,'B09');
 const near=E.candidatesFor(s).find(c=>c.id==='B07');
 assert.equal(E.freeSeats(near),0);
 assert.equal(E.eligible(near,s),false);
 s.selected='B07';
 assert.equal(E.act(s,'send'),false);
 assert.equal(E.recommend(s).id,'B12');
 assert.equal(E.freeSeats(E.recommend(s))-s.passengers,7);
});
check(()=>{
 const s=E.initial('full');
 const bus={id:'B22',seats:35,passengers:8,available:true,eta:4,next:100};
 assert.equal(E.eligible(bus,s),false);
 assert.equal(E.eligible({...bus,passengers:7},s),true);
 assert.equal(E.eligible({...bus,passengers:7,next:38},s),false);
 assert.equal(E.eligible({...bus,passengers:7,available:false},s),false);
});
check(()=>{
 const s=E.initial();
 for(const action of ['start','send','acceptBus','sendTow','acceptTow'])assert.equal(E.act(s,action),true);
 E.tick(s,39);
 assert.equal(E.act(s,'recover'),false);
 assert.equal(E.act(s,'transfer'),true);
 assert.equal(s.bus,'delivering');
 assert.equal(s.homeLeft,28);
 assert.equal(E.act(s,'recover'),true);
 assert.equal(s.tow,'towing');
 assert.equal(E.act(s,'garageHandover'),false);
 assert.equal(E.act(s,'homeHandover'),false);
 E.tick(s,25);
 assert.equal(s.tow,'garage');
 assert.equal(s.bus,'dropoff');
 assert.equal(E.act(s,'garageHandover'),true);
 for(const remaining of [18,9,0]){
  assert.equal(E.act(s,'homeHandover'),true);
  assert.equal(s.homeLeft,remaining);
  if(remaining)E.tick(s,15);
 }
 assert.equal(s.bus,'complete');
 assert.equal(s.tow,'complete');
 assert.equal(E.act(s,'homeHandover'),false);
});
// ---------- Differentiator 2: transparent eligibility + stale GPS ----------
check(()=>{
 const s=E.initial();E.act(s,'start');
 const stale=E.candidatesFor(s).find(c=>c.id==='B18');
 assert.ok(stale.fixAge>E.STALE_AFTER);
 assert.equal(E.gpsFresh(stale,s),false);
 const gps=E.explain(stale,s).find(x=>x.key==='gps');
 assert.equal(gps.ok,false);assert.match(gps.detail,/STALE \(>45s\)/);
 for(const key of ['seats','distance','nextRun','gps','available','declined'])assert.ok(E.explain(stale,s).some(x=>x.key===key),key);
 assert.match(E.explain(stale,s).find(x=>x.key==='distance').detail,/km/);
});
check(()=>{
 // a stale but otherwise suitable bus is excluded until a manual check-in, never before
 const s=E.initial();
 s.added.push({id:'B30',driver:'Test',type:'bus',seats:52,passengers:0,eta:5,next:200,available:true,fixAge:90});
 E.act(s,'start');
 const c=E.candidatesFor(s).find(x=>x.id==='B30');
 assert.equal(E.eligible(c,s),false);
 assert.equal(E.recommend(s).id,'B07');
 assert.equal(E.act(s,'checkIn','B30'),true);
 assert.equal(E.eligible(c,s),true);
 assert.equal(E.recommend(s).id,'B30');
 assert.equal(E.act(s,'checkIn','B30'),false);
 assert.equal(E.act(s,'checkIn','B07'),false); // fresh fixes need no check-in
 assert.match(s.events.at(-1).text,/not live/);
});
check(()=>{
 const s=E.initial();
 s.added.push({id:'B31',driver:'Edge',type:'bus',seats:52,passengers:0,eta:5,next:200,available:true,fixAge:45});
 assert.equal(E.gpsFresh(E.candidatesFor(s).find(x=>x.id==='B31'),s),true);
 s.added[0].fixAge=46;
 assert.equal(E.gpsFresh(E.candidatesFor(s).find(x=>x.id==='B31'),s),false);
});
// ---------- Differentiator 1: chain of custody + seat rule ----------
check(()=>{
 const s=E.initial();
 assert.equal(E.chain(s).length,5);
 for(const action of ['start','send','acceptBus','sendTow','acceptTow'])E.act(s,action);
 const steps=()=>Object.fromEntries(E.chain(s).map(x=>[x.key,x]));
 assert.equal(steps().count.done,true);assert.equal(steps().capacity.done,true);assert.equal(steps().pickup.done,false);
 assert.match(steps().count.detail,/no names or addresses/);
 E.tick(s,39);E.act(s,'transfer');assert.equal(steps().pickup.done,true);assert.ok(steps().pickup.time);
 E.act(s,'recover');E.tick(s,25);E.act(s,'garageHandover');
 for(let k=0;k<3;k++){E.act(s,'homeHandover');E.tick(s,15);}
 const done=steps();
 assert.ok(['count','capacity','pickup','destination','recovery'].every(k=>done[k].done&&done[k].time),JSON.stringify(done));
 const text=JSON.stringify(E.chain(s));
 assert.doesNotMatch(text,/home address|student name/i);
});
check(()=>{
 // transfer is refused if the assigned vehicle cannot seat every passenger
 const s=E.initial();for(const a of ['start','send','acceptBus'])E.act(s,a);E.tick(s,29);
 assert.equal(s.bus,'arrived');
 const c=E.candidatesFor(s).find(x=>x.id===s.selected);
 const seats=c.seats;c.seats=s.passengers-1;
 try{assert.equal(E.act(s,'transfer'),false);assert.equal(s.transferred,false);}
 finally{c.seats=seats;}
 assert.equal(E.act(s,'transfer'),true);
});
// ---------- Differentiator 3: dispatch freeze + escalation ----------
check(()=>{
 const s=E.initial();E.act(s,'start');
 assert.equal(E.act(s,'freeze'),true);assert.equal(s.frozen,true);
 assert.equal(E.act(s,'send'),false);assert.equal(E.act(s,'sendTow'),false);
 assert.equal(E.act(s,'freeze'),false);
 assert.equal(E.act(s,'unfreeze'),true);assert.equal(E.act(s,'send'),true);
 assert.ok(s.events.some(e=>/FROZEN/.test(e.text)));
});
check(()=>{
 const s=E.initial();E.act(s,'start');
 assert.ok(E.escalations(s).some(e=>e.key==='stale'));
 E.act(s,'send');E.act(s,'declineBus');
 const keys=E.escalations(s).map(e=>e.key);
 assert.ok(keys.includes('declined'));
 E.act(s,'send');E.act(s,'declineBus');
 assert.ok(E.escalations(s).some(e=>e.key==='none'));
});
// ---------- PDF: SIMULATION badge and assurance sections on every page ----------
check(()=>{
 const rep=html.split('/* REPORT_START */')[1].split('/* REPORT_END */')[0];
 const ctx={FleetEngine:E};vm.createContext(ctx);vm.runInContext(rep+';this.managementPdf=managementPdf;',ctx);
 const s=E.initial();for(const a of ['start','send','acceptBus'])E.act(s,a);
 const pdf=ctx.managementPdf(s);
 const pages=(pdf.match(/\/Type \/Page /g)||[]).length;
 assert.ok(pages>=2);
 assert.equal((pdf.match(/\(SIMULATION\) Tj/g)||[]).length,pages);
 assert.match(pdf,/CHAIN OF CUSTODY/);assert.match(pdf,/CANDIDATE ELIGIBILITY/);assert.match(pdf,/human dispatcher/);
});
// ---------- 3D map playback: road-snapped routes, roundabouts, speed ----------
check(()=>{
 const page=fs.readFileSync(__dirname+'/fleet3d.html','utf8');
 const P=vm.runInNewContext(page.split('/* PLAYER_START */')[1].split('/* PLAYER_END */')[0]+';Player');
 const data=JSON.parse(fs.readFileSync(__dirname+'/data/uae_routes.json','utf8'));
 const metres=(a,b)=>{const k=Math.cos(a.lat*Math.PI/180);return Math.hypot((b.lat-a.lat)*110540,(b.lng-a.lng)*111320*k);};
 let passes=0;
 for(const r of data.routes){
  for(let i=1;i<r.t.length;i++)assert.ok(r.t[i]>=r.t[i-1],r.id+' time must not go backwards');
  let prev=P.sample(r,0);
  for(let t=0.5;t<=r.t.at(-1);t+=0.5){
   const cur=P.sample(r,t);
   // continuity: never jump further than the top speed allows in half a second (+ slack)
   assert.ok(metres(prev,cur)<=17*0.5+1.5,`${r.id} jump at ${t}s`);
   prev=cur;
  }
  for(const ring of r.roundabouts){
   if(!ring.arc)continue;passes++;
   // inside the arc: on the ring radius, sweeping counter-clockwise, at roundabout speed
   const [a,b]=ring.arc,c={lat:ring.center[0],lng:ring.center[1]};
   let last=null;
   for(let i=a;i<=b;i++){
    const p={lat:r.points[i][0],lng:r.points[i][1]};
    assert.ok(Math.abs(metres(c,p)-ring.radius)<1.0,`${r.id} off ring`);
    const ang=Math.atan2((p.lat-c.lat)*110540,(p.lng-c.lng)*111320*Math.cos(c.lat*Math.PI/180));
    if(last!==null){let d=ang-last;while(d>Math.PI)d-=2*Math.PI;while(d<-Math.PI)d+=2*Math.PI;assert.ok(d>=-1e-3,`${r.id} clockwise step`);}
    last=ang;
    assert.ok(r.v[i]<=Math.sqrt(data.params.a_lat*ring.radius)+0.6,`${r.id} too fast on ring`);
   }
  }
 }
 assert.ok(passes>=20,'expected many roundabout passes, got '+passes);
});

// ---------- UAE Live Map: arc-length kinematics (Kine) ----------
check(()=>{
 const page=fs.readFileSync(__dirname+'/fleet3d.html','utf8');
 const K=vm.runInNewContext(page.split('/* KINE_START */')[1].split('/* KINE_END */')[0]+';Kine');
 const d=JSON.parse(fs.readFileSync(__dirname+'/data/uae_routes.json','utf8'));
 const R=Object.fromEntries(d.routes.map(r=>[r.id,r]));
 const rings=d.roundabouts.map(r=>{const [x,y]=K.proj(...r.center);return {x,y,r:r.radius};});
 const cases=[['AJ-S1','AJ-S2','AJ-S3','AJ-H1','AJ-H2','AJ-H3'],['RESP-R01','GARAGE'],['RESP-B07','ONWARD-1','ONWARD-2','ONWARD-3'],['IS-F4']];
 let ringSamples=0;
 for(const ids of cases){
  if(!ids.every(i=>R[i]))continue;
  const p=K.build(ids.map(i=>({points:R[i].points,tag:i})),{rings});
  // densified road centreline: every step <= 8 m, including the wrap back to the start (closed circuit, no teleport)
  for(let i=0;i<p.N;i++){const j=(i+1)%p.N;assert.ok(Math.hypot(p.x[j]-p.x[i],p.y[j]-p.y[i])<=8,ids[0]+' step > 8 m');}
  const st=K.start(p,.3);let prev=K.pose(p,st.s);
  for(let t=0;t<3000;t+=1/15){
   K.step(p,st,4/15); // 4x sim speed at 15 fps
   const cur=K.pose(p,st.s);
   assert.ok(Math.hypot(cur.x-prev.x,cur.y-prev.y)<=16.7*4/15+0.5,ids[0]+' frame jump');
   for(const r of rings)if(Math.hypot(cur.x-r.x,cur.y-r.y)<r.r){ringSamples++;assert.ok(st.v<=.35*16.7+0.05,ids[0]+' too fast in roundabout');}
   prev=cur;
  }
  assert.ok(st.odo>p.total,ids[0]+' should complete a lap');
 }
 assert.ok(ringSamples>0,'expected roundabout samples');
 assert.ok(Math.abs(K.lerpAngle(3.1,-3.1,.5))>3,'lerpAngle must take the short way round');
});
check(()=>{
 // UI labels never say "3D"
 for(const f of ['fleet3d.html','fleetrelay.html','app.py']){
  const t=fs.readFileSync(__dirname+'/'+f,'utf8').replace(/<script[\s\S]*?<\/script>/g,'').replace(/<style[\s\S]*?<\/style>/g,'');
  const visible=f.endsWith('.py')?t.match(/"[^"\n]*"/g).join(' '):t.replace(/<[^>]+>/g,' ')+' '+(t.match(/(?:aria-label|title)="[^"]*"/g)||[]).join(' ');
  assert.ok(!/\b3D\b/.test(visible),f+' shows "3D" in UI text');
 }
});
check(()=>{
 // The breakdown simulation is reachable from the map in one click, and the desk auto-starts it
 const map=fs.readFileSync(__dirname+'/fleet3d.html','utf8'),desk=fs.readFileSync(__dirname+'/fleetrelay.html','utf8');
 assert.ok(map.includes('id="drillBtn"')&&map.includes("goView('dispatch',true)"));
 assert.ok(desk.includes("localStorage.getItem('fr_drill')")&&desk.includes("doAction('start')"));
});
console.log(`${tests} workflow checks passed`);
