// Standard 4:00 Conductor fight. The pilot gets `level` levels of random picks from their normal pool,
// the arena is seeded like a 4-minute run, spawns run at the 4:00 rate, and the Conductor arrives as boss #2.
window.__conductorSetup=function(level){
  return function(G,cls){
    const D=__DW,st=G.st,p=G.p;
    // random upgrades, same eligibility as the real level-up screen
    for(let l=1;l<level;l++){
      const pool=Object.keys(D.UPG).filter(k=>{const u=D.UPG[k];return !u.rep&&(!u.cls||u.cls===cls)&&(G.picks[k]||0)<u.max;});
      const reps=Object.keys(D.UPG).filter(k=>D.UPG[k].rep);
      const k=pool.length?pool[(Math.random()*pool.length)|0]:reps[(Math.random()*reps.length)|0];
      D.UPG[k].f(st,p);G.picks[k]=(G.picks[k]||0)+1;
    }
    p.hp=p.maxHp;G.level=level;G.xpNext=Math.floor(8+level*7);G.xp=0;
    // a 4-minute arena: clumps of corpses everywhere
    for(let c=0;c<60;c++){const cx=100+Math.random()*1800,cy=100+Math.random()*1800,n=40+Math.random()*120;
      for(let k=0;k<n;k++)D.pile[(((cy+(Math.random()-.5)*160)/20)|0)*100+(((cx+(Math.random()-.5)*160)/20)|0)]+=1;}
    // 4:00 conditions; Conductor arrives as the second boss after 3s to let the horde fill in
    G.t=237;G.bossIdx=1;G.nextBoss=240;G.nextHorde=265;
  };
};
window.__runConductor=function(classes,levels,trials){
  const list=[],meta=[];
  for(const c of classes)for(const L of levels)for(let t=0;t<trials;t++){list.push(c);meta.push(L);}
  let i=0;window.__setup=(G,cls)=>{__conductorSetup(meta[i++])(G,cls);};
  window.__stopOnBossKill=true;window.__condMeta=meta;
  window.__stepHook=G=>{const b=G.bosses.find(o=>o.type==='con');if(b&&!G.__hp)G.__hp=Math.round(b.maxHp);if(b&&!G.__born)G.__born=G.t;};
  __runBatch(list,330);
};
window.__condResults=function(){
  return __results.map((r,i)=>({cls:r.cls,lvl:__condMeta[i],result:r.cause==='won'?'won':r.cause==='died'?'died':'timeout',t:+(r.t-240).toFixed(1)}));
};
