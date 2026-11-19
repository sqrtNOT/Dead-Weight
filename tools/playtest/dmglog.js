// Per-run damage log: totals by source, what the pilot was doing, and the last 5 seconds before death.
window.__dmgRuns=[];let cur=null;
window.__dmgLog=(tag,v,G)=>{
  if(!cur||cur.G!==G){cur={G,cls:G.cls,lvl:G.level,events:[],bySrc:{},byState:{},total:0};__dmgRuns.push(cur);}
  const p=G.p,st=G.cls==='witch'?(G.beam?'firing beam':p.charging?'charging':'free'):'free';
  const blink=G.cls==='witch'?(p.blinks>0?'blink ready':'no blink'):'';
  cur.events.push({t:G.t,tag,v,st,blink,hp:p.hp});cur.total+=v;
  cur.bySrc[tag]=(cur.bySrc[tag]||0)+v;cur.byState[st]=(cur.byState[st]||0)+v;
};
window.__dmgSummary=function(){
  return __dmgRuns.map(r=>{
    const end=r.events.length?r.events[r.events.length-1]:null,died=end&&end.hp<=0;
    const last={};let lastBlink={};if(died)for(const e of r.events)if(e.t>end.t-5){last[e.tag]=(last[e.tag]||0)+e.v;lastBlink[e.blink]=(lastBlink[e.blink]||0)+e.v;}
    const pct=o=>Object.fromEntries(Object.entries(o).sort((a,b)=>b[1]-a[1]).map(([k,v])=>[k,Math.round(100*v/Object.values(o).reduce((x,y)=>x+y,0))+'%']));
    const z=r.G.zombies,p=r.G.p;
    return {cls:r.cls,lvl:r.lvl,died,fightTime:end?+(end.t-240).toFixed(1):0,dmgBySource:pct(r.bySrc),dmgByState:pct(r.byState),
      last5s:died?pct(last):null,last5sBlink:died&&r.cls==='witch'?pct(lastBlink):null,
      zombiesWithin80AtEnd:z.filter(o=>!o.dead&&Math.hypot(o.x-p.x,o.y-p.y)<80).length,risenAlive:z.filter(o=>o.type==='risen').length};
  });
};
