// Standard boss fights at a chosen run time and pilot level, for measuring time-to-kill.
// A fight is {t, lvl}: the boss due at time t (2:00 Juggernaut, 4:00 Conductor, 6:00 stampede of 2, ...)
// arrives on schedule 3s in, with `lvl` levels of random picks and an arena seeded for that time.
// The run ends when every boss is dead, the pilot dies, or 90s after the boss arrives.
window.__runBossFights=function(classes,fights,trials){
  const list=[],meta=[];
  for(const c of classes)for(const f of fights)for(let i=0;i<trials;i++){list.push(c);meta.push(f);}
  let i=0;
  window.__setup=(G,cls)=>{const f=meta[i++];__conductorSetup(f.lvl)(G,cls);
    // the conductor setup seeds a 4:00 arena; scale it to this fight's time
    const k=Math.min(1.5,f.t/240);for(let c=0;c<__DW.pile.length;c++)__DW.pile[c]*=k;
    G.t=f.t-3;G.bossIdx=Math.round(f.t/120)-1;G.nextBoss=f.t;G.nextWave=f.t+20;};
  window.__stopOnBossKill=false;window.__bossMeta=meta;
  window.__stepHook=G=>{if(G.bosses.length&&!G.__hp){G.__hp=Math.round(G.bosses.reduce((s,b)=>s+b.maxHp,0));G.__born=G.t;}};
  window.__stopWhen=G=>G.__hp&&(G.bosses.every(b=>b.dead)||G.t-G.__born>=90);
  window.__resultHook=(m,G)=>{m.bossHp=G.__hp;m.ttk=G.__born!=null?+(G.t-G.__born).toFixed(1):null;
    if(m.cause==='won'&&!G.bosses.every(b=>b.dead))m.cause='timeout';};
  __runBatch(list,fights.reduce((m,f)=>Math.max(m,f.t),0)+90);
};
// [{cls, t, lvl, hp, result: 'won'|'died'|'timeout', ttk}]
window.__bossResults=()=>__results.map((r,i)=>({cls:r.cls,t:__bossMeta[i].t,lvl:__bossMeta[i].lvl,hp:r.bossHp,
  result:r.cause==='won'?'won':r.cause==='died'?'died':'timeout',ttk:r.ttk}));
