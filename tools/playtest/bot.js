// Headless playtest bot for Dead Weight. Drives the real update() at a fixed 60 Hz step.
(function(){
const D=window.__DW,TAU=Math.PI*2;
function cellH(x,y){return D.pileAt(x,y);}

// The bot's input for one frame: kite the threat field, aim at the nearest enemy (or a boss within 550 px),
// and use the pilot's abilities. `m` collects a few counters. Also used by the RL environment as a baseline.
function makeBrain(cls,m){
  return function think(dt){
    const G=D.G,p=G.p,inp=D.input;
    // threat field
    let fx=0,fy=0,near=0,close=0,best=null,bd=1e9;
    for(const z of G.zombies){const dx=p.x-z.x,dy=p.y-z.y,d=Math.hypot(dx,dy)||1;
      if(d<bd){bd=d;best=z;}
      if(d<300){const w=1/Math.max(30,d);fx+=dx/d*w;fy+=dy/d*w;near++;if(d<90)close++;}}
    for(const b of G.bosses){const dx=p.x-b.x,dy=p.y-b.y,d=Math.hypot(dx,dy)||1;fx+=dx/d*(4/Math.max(40,d));fy+=dy/d*(4/Math.max(40,d));
      if(b.type==='jug'&&(b.state==='wind'||b.state==='charge')){const px=-Math.sin(b.ang),py=Math.cos(b.ang);const side=(p.x-b.x)*px+(p.y-b.y)*py>=0?1:-1;fx+=px*side*.2;fy+=py*side*.2;}}
    for(const e of G.eb){const dx=p.x-e.x,dy=p.y-e.y,d=Math.hypot(dx,dy);if(d<140){const vl=Math.hypot(e.vx,e.vy);const px=-e.vy/vl,py=e.vx/vl;const s=dx*px+dy*py>=0?1:-1;fx+=px*s*.04;fy+=py*s*.04;}}
    // walls
    const W=2000,H=2000,mg=220;
    if(p.x<mg)fx+=(mg-p.x)/mg*.05;if(p.x>W-mg)fx-=(p.x-(W-mg))/mg*.05;
    if(p.y<mg)fy+=(mg-p.y)/mg*.05;if(p.y>H-mg)fy-=(p.y-(H-mg))/mg*.05;
    let l=Math.hypot(fx,fy),mx=0,my=0;
    if(l>1e-4){mx=fx/l;my=fy/l;const s=.55;const tx=-my,ty=mx;mx=mx+tx*s;my=my+ty*s;}
    else{mx=(W/2-p.x);my=(H/2-p.y);}
    // ninja: seek and hold perches
    if(cls==='ninja'){
      if(p.perched&&close<6&&p.hp>p.maxHp*.35){mx=0;my=0;}
      else if(!p.perched&&close<4){let bx=0,by=0,bh=0;for(let k=0;k<40;k++){const a=Math.random()*TAU,r=Math.random()*220;const x=p.x+Math.cos(a)*r,y=p.y+Math.sin(a)*r;const h=cellH(x,y);if(h>=3&&h>bh){bh=h;bx=x;by=y;}}
        if(bh>0){mx=bx-p.x;my=by-p.y;}}
    }
    // engineer: stay near miners a bit (don't run away from income)
    if(window.__hold&&close<6&&p.hp>p.maxHp*.3){mx=0;my=0;}
    const ml=Math.hypot(mx,my);inp.x=ml>1e-4?mx/ml:0;inp.y=ml>1e-4?my/ml:0;
    // aim: boss if close, else nearest zombie
    let tg=best;for(const b of G.bosses)if(Math.hypot(b.x-p.x,b.y-p.y)<550)tg=b;
    if(tg){inp.mx=innerWidth/2+(tg.x-p.x);inp.my=innerHeight/2+(tg.y-p.y);inp.mouseT=G.t;}
    // abilities
    inp.pA=inp.pB=false;
    if(cls==='mecha'){
      if(p.cdA<=0&&near>8)inp.pA=true;
      if(p.cdB<=0&&(close>10||p.wading||p.blockedT>0)){inp.pB=true;}
    } else if(cls==='witch'){
      // Magic missile onto the target (the nearest enemy, or a boss in range) once a crowd has gathered
      if(p.cdA<=0&&(near>8||G.bosses.length)&&tg){inp.pA=true;m.casts++;}
      if(!window.__noBlink&&(p.blinks===undefined?p.cdB<=0:p.blinks>0)&&close>8){inp.pB=true;m.blinks++;inp.mx=innerWidth/2+inp.x*200;inp.my=innerHeight/2+inp.y*200;}
    } else if(cls==='ninja'){
      if(p.cdA<=0&&(close>6||(p.hp<p.maxHp*.5&&close>2))){inp.pA=true;
        let bx=p.x+inp.x*180,by=p.y+inp.y*180,bh=-1;
        for(let k=0;k<30;k++){const a=Math.random()*TAU,r=60+Math.random()*130;const x=p.x+Math.cos(a)*r,y=p.y+Math.sin(a)*r;const h=cellH(x,y);
          let danger=0;for(const z of G.zombies)if(Math.abs(z.x-x)<70&&Math.abs(z.y-y)<70)danger++;const sc=h-danger*.8;if(sc>bh){bh=sc;bx=x;by=y;}}
        inp.mx=innerWidth/2+(bx-p.x);inp.my=innerHeight/2+(by-p.y);}
      if(p.cdB<=0&&close>12)inp.pB=true;
    } else if(cls==='eng'){
      // Drone strike at the densest nearby target, Overclock when crowded
      if(p.cdA<=0&&near>6&&tg){inp.pA=true;}
      if(p.cdB<=0&&close>5)inp.pB=true;
    }
  };
}
window.__makeBrain=makeBrain;

function runOne(cls,maxT,onDone){
  window.__manual=true;
  D.newGame(cls);
  if(window.__setup)window.__setup(D.G,cls);
  const inp=D.input,dt=1/60;
  const m={cls,t:0,kills:0,level:1,bossKills:0,cause:'timeout',minHp:1e9,
    contactDmg:0,bulletDmg:0,bossDmg:0,maxZ:0,stepsStuck:0,wadeT:0,perchT:0,
    pileSamples:0,pileSum:0,maxPileNear:0,drones:0,dronesLost:0,firstBossT:null,bossAliveT:0,
    levelTimes:[],picks:{}, slowSum:0, slowN:0, castT:0, castDmg:0, castKills:0, casts:0, blinks:0, dmgTotal:0, lvlAtDeath:0, cdAtDeath:0, hpPicks:0};
  const think=makeBrain(cls,m);
  let lastHp=D.G.p.hp,prevDrones=0,lastPos=null,stillT=0;
  function step(){
    const G=D.G;if(!G)return;
    const p=G.p;
    // level-up: pick a random card
    if(D.state==='level'){const c=document.querySelectorAll('#luCards .card');const i=(Math.random()*c.length)|0;D.pickUpgrade(i);m.levelTimes.push(+G.t.toFixed(1));}
    if(D.state!=='play')return;
    G.cam.x=p.x;G.cam.y=p.y;
    think(dt);
    const casting=!!(G.spells&&G.spells.length),k0=G.kills,hp0=p.hp,sp0=G.spells?G.spells.length:0;
    D.update(dt);
    if(window.__stepHook)window.__stepHook(D.G);
    if(cls==='eng')prevDrones=G.drones.length;
    {const G3=D.G;const lost=Math.max(0,hp0-G3.p.hp);m.dmgTotal+=lost;if(casting){m.castT+=dt;m.castDmg+=lost;}if(G3.spells&&G3.spells.length<sp0)m.castKills+=G3.kills-k0;m.lvlAtDeath=G3.level;if(D.cdAFor)m.cdAtDeath=+D.cdAFor().toFixed(2);}
    // metrics
    const G2=D.G;if(!G2)return;
    const hpNow=G2.p.hp;if(hpNow<lastHp-0.001){const dmg=lastHp-hpNow;
      let byBullet=false;
      if(G2.p.inv>.2)byBullet=true;
      if(byBullet)m.bulletDmg+=dmg;else m.contactDmg+=dmg;}
    lastHp=hpNow;
    m.minHp=Math.min(m.minHp,hpNow/G2.p.maxHp);
    m.maxZ=Math.max(m.maxZ,G2.zombies.length);
    if(G2.p.wading)m.wadeT+=dt;if(G2.p.perched)m.perchT+=dt;
    const h=cellH(G2.p.x,G2.p.y);m.slowSum+=1/(1+G2.p.slow*Math.min(h,10));m.slowN++;
    if(G2.bosses.length){m.bossAliveT+=dt;if(m.firstBossT===null)m.firstBossT=+G2.t.toFixed(1);}
    if(((G2.t*60)|0)%60===0){let s=0,n=0;const r=8;const cx=(G2.p.x/20)|0,cy=(G2.p.y/20)|0;for(let y=cy-r;y<=cy+r;y++)for(let x=cx-r;x<=cx+r;x++){if(x<0||y<0||x>=100||y>=100)continue;const v=D.pile[y*100+x];s+=v;n++;m.maxPileNear=Math.max(m.maxPileNear,v);}m.pileSum+=s/n;m.pileSamples++;}
    m.t=G2.t;m.kills=G2.kills;m.level=G2.level;m.bossKills=G2.bossKills;
    if(D.state==='over')m.cause='died';
  }
  function chunk(){
    const t0=performance.now();
    while(performance.now()-t0<40){
      step();
      if(window.__stopOnBossKill&&D.G.bossKills>0){m.cause='won';finish();return;}
      if(window.__stopWhen&&window.__stopWhen(D.G)){m.cause='won';finish();return;}
      if(D.state==='over'||D.G.t>=maxT){finish();return;}
    }
    setTimeout(chunk,0);
  }
  function finish(){
    m.avgPileNear=+(m.pileSum/Math.max(1,m.pileSamples)).toFixed(2);m.avgSpeedMult=+(m.slowSum/Math.max(1,m.slowN)).toFixed(2);
    delete m.pileSum;delete m.pileSamples;delete m.slowSum;delete m.slowN;
    m.t=+m.t.toFixed(1);m.contactDmg=Math.round(m.contactDmg);m.bulletDmg=Math.round(m.bulletDmg);m.minHp=+m.minHp.toFixed(2);m.wadeT=+m.wadeT.toFixed(1);m.perchT=+m.perchT.toFixed(1);m.bossAliveT=+m.bossAliveT.toFixed(1);
    m.picks=Object.assign({},D.G.picks);
    if(window.__resultHook)window.__resultHook(m,D.G);
    onDone(m);
  }
  chunk();
}
window.__runBatch=function(list,maxT){
  window.__results=[];window.__batchDone=false;let i=0;
  const next=()=>{if(i>=list.length){window.__batchDone=true;window.__manual=false;return;}
    runOne(list[i++],maxT,r=>{window.__results.push(r);next();});};
  next();
};
})();
