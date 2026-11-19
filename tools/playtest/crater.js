// Crater persistence test: build a dense field, blast it like a missile, track bodies inside the crater.
window.__craterTest=function(){
  const D=__DW;window.__manual=true;D.newGame('mecha');const G=D.G;G.p.hp=G.p.maxHp=1e9;G.nextBoss=1e9;G.nextHorde=1e9;G.spawnAcc=-1e9;G.p.x=200;G.p.y=200;
  for(let k=0;k<6000;k++)D.addCorpse(1000+(Math.random()-.5)*600,1000+(Math.random()-.5)*600,1);
  for(let i=0;i<60*20;i++)D.update(1/60); // let the field settle first
  const inside=()=>{let s=0;for(let cy=0;cy<100;cy++)for(let cx=0;cx<100;cx++){if(Math.hypot(cx*20+10-1000,cy*20+10-1000)<=60)s+=D.pile[cy*100+cx];}return s;};
  const pre=inside();D.pushPile(1000,1000,72,7);D.pushPile(1000,1000,72,7);
  const out={beforeBlast:+pre.toFixed(0),afterBlast:+inside().toFixed(0)};
  for(const t of [5,10,20,40]){while(G.t<20+t)D.update(1/60);out['after'+t+'s']=+inside().toFixed(0);}
  let pk=0;for(const v of D.pile)pk=Math.max(pk,v);out.fieldPeak=+pk.toFixed(1);
  window.__manual=false;return out;
};
