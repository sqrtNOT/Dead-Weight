// Runs the real game script from dead-weight.html inside Node, with no browser.
//
// The game's own script is evaluated in a vm context whose DOM, canvas and animation frame are inert stubs,
// so there is exactly one copy of the rules: whatever dead-weight.html does, this does. Rendering never runs
// (requestAnimationFrame never fires), and the caller advances the game with update(dt).
//
//   const {loadGame} = require('./headless');
//   const D = loadGame({seed: 1});        // D.newGame('witch'); D.update(1/60); D.G, D.state, D.input, ...
//
// Math.random is replaced by a seeded generator (D.reseed(n)), so a run is reproducible from its seed.
'use strict';
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const GAME = path.join(__dirname, '..', '..', 'dead-weight.html');
// The fixed "screen" the headless game believes it has: spawn distance and cursor math depend on it.
const VIEW_W = 1280, VIEW_H = 720;

// Internals exposed to callers (names missing from the current game are skipped).
const EXPOSE = ['update', 'newGame', 'pickUpgrade', 'applyUpgrade', 'spawnWave', 'stageWaves', 'spawnBoss', 'pileAt', 'cdAFor', 'makeZ', 'addCorpse',
  'pushPile', 'plowPile', 'settlePiles', 'gainXp', 'golemCount', 'releaseAll'];
const GETTERS = {G: 'G', state: 'state', pile: 'pile', luChoices: 'luChoices'};
const PLAIN = ['input', 'CLASSES', 'UPG', 'W', 'H', 'CELL', 'GW', 'GH'];

// An object that absorbs any use: property reads, calls, `new`, assignment, iteration, arithmetic.
// Assigned properties are remembered, so code that writes and reads back (el.hidden, el.value) still works.
function inert() {
  const store = new Map();
  const target = function () {};
  const proxy = new Proxy(target, {
    get(t, k) {
      if (store.has(k)) return store.get(k);
      if (k === Symbol.iterator) return function* () {};
      if (k === Symbol.toPrimitive) return () => 0;
      if (k === 'then') return undefined;           // never look like a Promise
      if (k === 'length') return 0;
      if (k === 'value' || k === 'textContent' || k === 'innerHTML') return '';
      const child = inert();
      store.set(k, child);
      return child;
    },
    set(t, k, v) { store.set(k, v); return true; },
    apply() { return inert(); },
    construct() { return inert(); },
    has() { return true; },
  });
  return proxy;
}

// Small fast seeded PRNG (sfc32).
function makeRandom(seed) {
  let a = 0x9e3779b9, b = 0x243f6a88, c = 0xb7e15162, d = (seed >>> 0) ^ 0xdeadbeef;
  function next() {
    a >>>= 0; b >>>= 0; c >>>= 0; d >>>= 0;
    const t = (a + b | 0) + d | 0; d = d + 1 | 0; a = b ^ b >>> 9; b = c + (c << 3) | 0;
    c = c << 21 | c >>> 11; c = c + t | 0; return (t >>> 0) / 4294967296;
  }
  for (let i = 0; i < 12; i++) next();
  return next;
}

function extractScript(html) {
  const blocks = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m => m[1]);
  if (!blocks.length) throw new Error('headless: no inline <script> in dead-weight.html');
  return blocks.reduce((a, b) => (b.length > a.length ? b : a));  // the game is the big one
}

function exists(src, name) {
  return new RegExp(`(function\\s+${name}\\s*\\(|(const|let)\\s+${name}\\s*=)`).test(src);
}

function loadGame(opts = {}) {
  let src = extractScript(fs.readFileSync(opts.gamePath || GAME, 'utf8'));
  const tail = 'requestAnimationFrame(frame);\n})();';
  if (src.split(tail).length !== 2) throw new Error("headless: couldn't find the end of the game script");
  const parts = EXPOSE.filter(n => exists(src, n))
    .concat(Object.entries(GETTERS).map(([k, v]) => `get ${k}(){return ${v}}`))
    .concat(PLAIN.filter(n => exists(src, n)));
  src = src.replace(tail, `window.__DW={${parts.join(',')}};\n${tail}`);

  const document = inert();
  document.querySelectorAll = () => [];
  const timers = [];
  const ctx = {
    document, console,
    innerWidth: VIEW_W, innerHeight: VIEW_H, devicePixelRatio: 1,
    requestAnimationFrame: () => 0, cancelAnimationFrame: () => {},
    addEventListener: () => {}, removeEventListener: () => {},
    // game timers (end-of-trial screens, etc.) run on game steps, not wall time: see tick() below
    setTimeout: (f, ms) => { timers.push({f, at: ms || 0}); return timers.length; }, clearTimeout: () => {},
    performance: {now: () => 0}, matchMedia: () => ({matches: false, addEventListener() {}}),
    navigator: {maxTouchPoints: 0, userAgent: 'headless'}, location: {hash: '', search: ''},
    localStorage: {getItem: () => null, setItem() {}, removeItem() {}},
    Image: function () { return inert(); }, OffscreenCanvas: function () { return inert(); },
  };
  ctx.window = ctx; ctx.self = ctx; ctx.globalThis = ctx;
  vm.createContext(ctx);
  let rand = makeRandom(opts.seed ?? 1);
  vm.runInContext('Math.random=()=>__rand();', Object.assign(ctx, {__rand: () => rand()}));
  vm.runInContext(src, ctx, {filename: 'dead-weight.html'});
  const D = ctx.__DW;
  D.view = {w: VIEW_W, h: VIEW_H};
  D.window = ctx;
  D.reseed = s => { rand = makeRandom(s); };
  // evaluate another script (e.g. the playtest bot) in the game's context, where window.__DW is defined
  D.runScript = file => vm.runInContext(fs.readFileSync(file, 'utf8'), ctx, {filename: file});
  // advance the game by dt (s); timers fire after their delay in game time
  D.tick = dt => {
    D.update(dt);
    for (let i = timers.length - 1; i >= 0; i--) { timers[i].at -= dt * 1000; if (timers[i].at <= 0) { const t = timers.splice(i, 1)[0]; t.f(); } }
  };
  return D;
}

module.exports = {loadGame, VIEW_W, VIEW_H};
