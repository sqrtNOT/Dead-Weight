// Dead Weight as a reinforcement-learning environment: one game per process, driven over stdin/stdout.
//
// Protocol: one JSON object per line in, one per line out.
//   {"cmd":"spec","cls":"witch"}                       -> {grid:[C,S,S], vec:N, actions:[...], vecNames:[...]}
//   {"cmd":"reset","cls":"witch","seed":7,"cfg":{...}}  -> {obs}
//   {"cmd":"step","action":[move,aim,dist,A,B,card]}    -> {obs, reward, terminated, truncated, info}
//   {"cmd":"step","bot":true}                          -> same, but the scripted playtest bot chooses the input
// obs = {grid: base64 float32 [C*S*S], vec: base64 float32 [N]}
//
// The agent acts every `frameSkip` frames of 1/60 s (15 decisions a second by default). Upgrade cards are part
// of the action: when a level-up is waiting, the observation shows the three offered cards and the next
// action's `card` entry picks one (no game time passes on that decision).
'use strict';
const path = require('path');
const readline = require('readline');
const {loadGame} = require('../sim/headless');

const TAU = Math.PI * 2;
const S = 24, CELLPX = 50;                      // egocentric grid: 24x24 cells of 50 px (1200 px across)
const MAP = 10;                                  // coarse whole-arena map: 10x10
const MOVE_DIRS = 9, AIM_DIRS = 16, AIM_DIST = [100, 260, 480], CARDS = 3;
const BOSS_SLOTS = 4;
const BOSS_STATES = ['walk', 'wind', 'charge', 'recover', 'stun', 'roam', 'ritual', 'toll'];
const GRID_CH = ['zombies', 'zombie hp', 'spitters', 'pile', 'shots', 'shots +0.25s', 'bosses', 'xp gems', 'outside arena'];

const DEFAULT_CFG = {
  maxT: 900,          // episode cap in game seconds (the final boss arrives at 600)
  frameSkip: 4,
  telemetry: false,   // playtesting: add a `fun` block of pacing, danger and build stats to each episode's end info
  reward: {survive: 1.0, levelUp: 0.5, bossDamage: 4.0, bossKill: 4.0, hurt: 1.0, death: -5.0},
};

const D = loadGame({seed: 1});
// the scripted playtest bot, as a baseline (same code as the browser harness)
D.runScript(path.join(__dirname, '..', 'playtest', 'bot.js'));

const UPG_KEYS = Object.keys(D.UPG).sort();
const STAT_KEYS = ['dmg', 'rate', 'proj', 'speedMul', 'pickup', 'regen', 'cdMul', 'coneW', 'blast', 'mslR', 'mslDmg',
  'mslCd', 'perch', 'leap', 'smoke', 'droneCount', 'arc', 'strike'];
let STAT_BASE = null;

let cfg = DEFAULT_CFG, cls = 'mecha', prev = null, brain = null;
// boss encounters: finished ones (bossLog), ones with a boss still alive (bossOpen), and every boss already counted
let bossLog = [], bossOpen = [], bossSeen = new Set();
// last seen health fraction of each boss, for the boss-damage reward
let bossFrac = new Map();

const grid = new Float32Array(GRID_CH.length * S * S);
let vecNames = null, vec = null;

function cellIndex(ch, gx, gy) { return (ch * S + gy) * S + gx; }
function toCell(x, y, p) {
  const gx = Math.floor((x - p.x) / CELLPX + S / 2), gy = Math.floor((y - p.y) / CELLPX + S / 2);
  return gx >= 0 && gy >= 0 && gx < S && gy < S ? [gx, gy] : null;
}

function buildObs() {
  const G = D.G, p = G.p;
  grid.fill(0);
  for (const z of G.zombies) {
    if (z.dead) continue;
    const c = toCell(z.x, z.y, p); if (!c) continue;
    grid[cellIndex(0, c[0], c[1])] += 1 / 3;
    grid[cellIndex(1, c[0], c[1])] += z.hp / 100;
    if (z.type === 'spitter') grid[cellIndex(2, c[0], c[1])] += 1;
  }
  for (const e of G.eb) {
    let c = toCell(e.x, e.y, p); if (c) grid[cellIndex(4, c[0], c[1])] += 1;
    c = toCell(e.x + e.vx * .25, e.y + e.vy * .25, p); if (c) grid[cellIndex(5, c[0], c[1])] += 1;
  }
  for (const b of G.bosses) {
    if (b.dead) continue;
    const r = Math.ceil(b.r / CELLPX);
    const c = toCell(b.x, b.y, p); if (!c) continue;
    for (let dy = -r; dy <= r; dy++) for (let dx = -r; dx <= r; dx++) {
      const gx = c[0] + dx, gy = c[1] + dy; if (gx >= 0 && gy >= 0 && gx < S && gy < S) grid[cellIndex(6, gx, gy)] = 1;
    }
  }
  for (const g of G.gems) { const c = toCell(g.x, g.y, p); if (c) grid[cellIndex(7, c[0], c[1])] += g.v / 5; }
  for (let gy = 0; gy < S; gy++) for (let gx = 0; gx < S; gx++) {
    const x = p.x + (gx - S / 2 + .5) * CELLPX, y = p.y + (gy - S / 2 + .5) * CELLPX;
    if (x < 0 || y < 0 || x > D.W || y > D.H) { grid[cellIndex(8, gx, gy)] = 1; continue; }
    const h = D.pileAt(x, y); grid[cellIndex(3, gx, gy)] = h / (h + 4);
  }
  for (let i = 0; i < grid.length; i++) if (grid[i] > 4) grid[i] = 4;

  const v = [], names = vecNames ? null : [];
  const put = (name, x) => { v.push(Number.isFinite(x) ? x : 0); if (names) names.push(name); };
  const cdA = D.cdAFor ? D.cdAFor() : G.c.cdA, cdB = G.c.cdB * G.st.cdMul;
  put('time', G.t / 600); put('to boss', (G.nextBoss - G.t) / 120); put('to horde', (G.nextWave - G.t) / 40);
  put('level', G.level / 60); put('xp', G.xp / G.xpNext);
  put('hp', p.hp / p.maxHp); put('max hp', p.maxHp / 200); put('x', p.x / D.W); put('y', p.y / D.H);
  put('speed mult', p.lastMult); put('pile here', D.pileAt(p.x, p.y) / 10); put('perched', p.perched ? 1 : 0);
  put('cd A', p.cdA / Math.max(.1, cdA)); put('cd B', p.cdB / Math.max(.1, cdB)); put('cd A len', cdA / 10);
  put('blinks', (p.blinks || 0) / 2);
  put('missile', G.spells.length ? 1 - G.spells[0].t / G.spells[0].max : 0); put('in the air', Math.min(1, G.fly.length / 300)); put('leaping', p.leap > 0 ? 1 : 0); put('dashing', p.dash > 0 ? 1 : 0);
  put('invulnerable', p.inv > 0 ? 1 : 0); put('overclock', (G.overT || 0) > 0 ? 1 : 0);
  put('drones', (G.drones ? G.drones.length : 0) / 5); put('smoke', G.smokes.length ? 1 : 0);
  put('zombies', G.zombies.length / 700); put('golems', D.golemCount ? D.golemCount() / 3 : 0);
  for (const k of STAT_KEYS) put('stat ' + k, Math.min(5, (G.st[k] || 0) / (STAT_BASE[k] || 1)));
  // bosses, nearest first
  const bs = G.bosses.filter(b => !b.dead).sort((a, b) => Math.hypot(a.x - p.x, a.y - p.y) - Math.hypot(b.x - p.x, b.y - p.y));
  for (let i = 0; i < BOSS_SLOTS; i++) {
    const b = bs[i], on = b ? 1 : 0, dx = b ? b.x - p.x : 0, dy = b ? b.y - p.y : 0;
    put(`boss${i}`, on); put(`boss${i} dx`, dx / 1000); put(`boss${i} dy`, dy / 1000); put(`boss${i} dist`, Math.hypot(dx, dy) / 1000);
    put(`boss${i} hp`, b ? b.hp / b.maxHp : 0); put(`boss${i} enraged`, b && b.enraged ? 1 : 0);
    put(`boss${i} jug`, b && b.type === 'jug' ? 1 : 0); put(`boss${i} con`, b && b.type === 'con' ? 1 : 0);
    put(`boss${i} wake`, b && b.type === 'wake' ? 1 : 0);
    for (const s of BOSS_STATES) put(`boss${i} ${s}`, b && b.state === s ? 1 : 0);
    put(`boss${i} cos`, b ? Math.cos(b.ang || 0) : 0); put(`boss${i} sin`, b ? Math.sin(b.ang || 0) : 0);
  }
  // coarse arena map: pile, zombies, you
  const m = new Float32Array(3 * MAP * MAP), cw = D.W / MAP;
  for (let gy = 0; gy < MAP; gy++) for (let gx = 0; gx < MAP; gx++) {
    let s = 0; for (let k = 0; k < 4; k++) s += D.pileAt((gx + .25 + .5 * (k & 1)) * cw, (gy + .25 + .5 * (k >> 1)) * cw);
    m[gy * MAP + gx] = Math.min(4, s / 4 / 5);
  }
  for (const z of G.zombies) { const gx = Math.min(MAP - 1, (z.x / cw) | 0), gy = Math.min(MAP - 1, (z.y / cw) | 0); m[MAP * MAP + gy * MAP + gx] += 1 / 30; }
  m[2 * MAP * MAP + Math.min(MAP - 1, (p.y / cw) | 0) * MAP + Math.min(MAP - 1, (p.x / cw) | 0)] = 1;
  for (let i = 0; i < m.length; i++) put(`map ${i}`, Math.min(4, m[i]));
  // upgrades: what you own, and the three cards on offer during a level-up
  for (const k of UPG_KEYS) put('own ' + k, (G.picks[k] || 0) / (D.UPG[k].max || 5));
  const offer = D.state === 'level' ? D.luChoices : [];
  put('choosing', offer.length ? 1 : 0);
  for (let c = 0; c < CARDS; c++) for (const k of UPG_KEYS) put(`card${c} ${k}`, offer[c] === k ? 1 : 0);

  if (names) vecNames = names;
  vec = Float32Array.from(v);
  return {grid: Buffer.from(grid.buffer).toString('base64'), vec: Buffer.from(vec.buffer).toString('base64')};
}

function snapshot() {
  const G = D.G;
  return {t: G.t, level: G.level, hp: G.p.hp, maxHp: G.p.maxHp, bossKills: G.bossKills, kills: G.kills,
};
}

// Track each boss encounter: when it arrived, how long it took, and whether the pilot lived. Every arrival is its
// own encounter, even while an earlier boss is still alive; bosses that appear on the same frame (a stampede) share
// one. `alongside` is how many earlier bosses were still alive when it arrived.
function trackBosses() {
  const G = D.G, alive = b => !b.dead && G.bosses.includes(b);
  let fresh = null;
  for (const b of G.bosses) {
    if (b.dead || bossSeen.has(b)) continue;
    if (!fresh) {
      const alongside = bossOpen.reduce((n, e) => n + e.members.filter(alive).length, 0);
      fresh = {type: b.type, n: 0, t: +G.t.toFixed(1), level: G.level, alongside, members: []};
      bossOpen.push(fresh);
    }
    fresh.n++; fresh.members.push(b); bossSeen.add(b);
  }
  bossOpen = bossOpen.filter(e => {
    if (e.members.some(alive)) return true;
    bossLog.push(closeEncounter(e, 'won', G.t));
    return false;
  });
}

// Playtest telemetry (cfg.telemetry): what a run felt like, sampled once per decision.
let tel = null;
function telReset() {
  tel = {levelT: [], lowHpT: 0, calmT: 0, swarmT: 0, boggedT: 0, usesA: 0, usesB: 0, cards: [], minutes: [], peakZ: 0,
    lastCdA: 0, lastCdB: 0, nextMin: 60, level: 1};
}
function telStep(dt) {
  const G = D.G, p = G.p;
  if (G.level > tel.level) { for (let l = tel.level + 1; l <= G.level; l++) tel.levelT.push(+G.t.toFixed(1)); tel.level = G.level; }
  if (p.hp < p.maxHp * .3) tel.lowHpT += dt;
  if (p.lastMult < .5) tel.boggedT += dt;
  // ability presses show up as a cooldown that jumps back up
  if (p.cdA > tel.lastCdA + .5) tel.usesA++; if (p.cdB > tel.lastCdB + .5) tel.usesB++;
  tel.lastCdA = p.cdA; tel.lastCdB = p.cdB;
  let nearest = 1e9, swarm = 0;
  for (const z of G.zombies) { if (z.dead) continue; const d = (z.x - p.x) ** 2 + (z.y - p.y) ** 2; if (d < nearest) nearest = d; if (d < 150 * 150) swarm++; }
  let bossNear = false; for (const b of G.bosses) if ((b.x - p.x) ** 2 + (b.y - p.y) ** 2 < 600 * 600) bossNear = true;
  if (nearest > 350 * 350 && !bossNear) tel.calmT += dt;
  if (swarm >= 20) tel.swarmT += dt;
  tel.peakZ = Math.max(tel.peakZ, G.zombies.length);
  if (G.t >= tel.nextMin) {
    let bodies = 0, maxPile = 0; for (const h of D.pile) { bodies += h; if (h > maxPile) maxPile = h; }
    tel.minutes.push({t: tel.nextMin, z: G.zombies.length, kills: G.kills, level: G.level, hp: +(p.hp / p.maxHp).toFixed(2),
      bodies: Math.round(bodies), maxPile: +maxPile.toFixed(1), bosses: G.bosses.length});
    tel.nextMin += 60;
  }
}
function telEnd() {
  const G = D.G, {lastCdA, lastCdB, nextMin, level, ...rest} = tel;
  const hurt = {}; for (const k in G.hurtBy || {}) hurt[k] = Math.round(G.hurtBy[k]);
  return {...rest, lowHpT: +rest.lowHpT.toFixed(1), calmT: +rest.calmT.toFixed(1), swarmT: +rest.swarmT.toFixed(1),
    boggedT: +rest.boggedT.toFixed(1), hurt, killer: G.lastHurt || null};
}

function closeEncounter(e, result, t) {
  const {members, ...rest} = e;
  return {...rest, result, ttk: +(t - e.t).toFixed(1)};
}

function reset(msg) {
  cls = msg.cls || cls;
  cfg = {...DEFAULT_CFG, ...(msg.cfg || {}), reward: {...DEFAULT_CFG.reward, ...((msg.cfg || {}).reward || {})}};
  D.reseed(msg.seed ?? (Math.random() * 2 ** 31) | 0);
  D.newGame(cls);
  if (!STAT_BASE) STAT_BASE = {...D.G.st};
  bossLog = []; bossOpen = []; bossSeen = new Set(); bossFrac = new Map();
  if (cfg.telemetry) telReset();
  brain = D.window.__makeBrain(cls, {});
  D.G.cam.x = D.G.p.x; D.G.cam.y = D.G.p.y;
  prev = snapshot();
  return {obs: buildObs()};
}

function applyAction(a, frame) {
  const G = D.G, p = G.p, inp = D.input;
  const [move, aim, dist, A, B] = a;
  if (move > 0) { const ang = (move - 1) / 8 * TAU; inp.x = Math.cos(ang); inp.y = Math.sin(ang); } else { inp.x = 0; inp.y = 0; }
  // the cursor sits at a point relative to the pilot; the game reads it through the camera
  const ang = aim / AIM_DIRS * TAU, d = AIM_DIST[dist];
  inp.mx = D.view.w / 2 + (p.x + Math.cos(ang) * d - G.cam.x); inp.my = D.view.h / 2 + (p.y + Math.sin(ang) * d - G.cam.y);
  inp.mouseT = G.t;
  inp.A = !!A; inp.B = !!B;
  if (frame === 0) { inp.pA = !!A; inp.pB = !!B; }
}

function step(msg) {
  const G0 = D.G, r = cfg.reward;
  // a waiting level-up is answered by this action's card choice, without advancing time
  if (D.state === 'level') {
    const card = msg.bot ? 0 : Math.min(D.luChoices.length - 1, msg.action[5] | 0);
    if (cfg.telemetry) tel.cards.push({t: +G0.t.toFixed(1), offered: [...D.luChoices], took: D.luChoices[card]});
    D.pickUpgrade(card);
    return {obs: buildObs(), reward: 0, terminated: false, truncated: false, info: {}};
  }
  const dt = 1 / 60;
  for (let f = 0; f < cfg.frameSkip; f++) {
    if (msg.bot) { G0.cam.x = G0.p.x; G0.cam.y = G0.p.y; brain(dt); } else applyAction(msg.action, f);
    D.tick(dt);
    trackBosses();
    if (D.state !== 'play') break;
  }
  if (cfg.telemetry && D.state === 'play') telStep(cfg.frameSkip / 60);
  const now = snapshot();
  let reward = r.survive * (now.t - prev.t) + r.levelUp * (now.level - prev.level)
    + r.bossKill * (now.bossKills - prev.bossKills) - r.hurt * Math.max(0, prev.hp - now.hp) / now.maxHp;
  // boss damage: the fraction of each boss's health removed since the last decision
  for (const b of D.G.bosses) {
    const f = Math.max(0, b.hp) / b.maxHp, was = bossFrac.has(b) ? bossFrac.get(b) : f;
    reward += r.bossDamage * Math.max(0, was - f); bossFrac.set(b, f);
  }
  // killing the final boss ends the run as a win, which counts as surviving the rest of the episode
  const won = !!D.G.won && D.state === 'over';
  const died = !won && (D.state === 'over' || now.hp <= 0);
  if (died) reward += r.death;
  if (won) reward += r.survive * Math.max(0, cfg.maxT - now.t);
  const truncated = !died && !won && now.t >= cfg.maxT;
  prev = now;
  let info = {};
  if (died || won || truncated) {
    // bosses still standing at the end: they killed the pilot, or were still alive at a win or the time cap
    for (const e of bossOpen) bossLog.push(closeEncounter(e, died ? 'died' : 'alive', now.t));
    bossOpen = [];
    bossLog.sort((a, b) => a.t - b.t);
    info = {t: +now.t.toFixed(1), level: now.level, kills: now.kills, bossKills: now.bossKills, died, won, bosses: bossLog,
      picks: {...D.G.picks}};
    if (cfg.telemetry) info.fun = telEnd();
  }
  return {obs: buildObs(), reward, terminated: died || won, truncated, info};
}

function spec(msg) {
  reset({cls: msg.cls || 'mecha', seed: 1});
  return {grid: [GRID_CH.length, S, S], gridNames: GRID_CH, vec: vec.length, vecNames,
    actions: [MOVE_DIRS, AIM_DIRS, AIM_DIST.length, 2, 2, CARDS], cfg: DEFAULT_CFG, upgrades: UPG_KEYS};
}

const rl = readline.createInterface({input: process.stdin, terminal: false});
rl.on('line', line => {
  if (!line.trim()) return;
  let out;
  try {
    const msg = JSON.parse(line);
    out = msg.cmd === 'step' ? step(msg) : msg.cmd === 'reset' ? reset(msg) : msg.cmd === 'spec' ? spec(msg) : {error: 'unknown cmd'};
  } catch (e) { out = {error: String(e && e.stack || e)}; }
  process.stdout.write(JSON.stringify(out) + '\n');
});
