// Record the portfolio cover: a staged, frame-stepped shot of bodies being thrown, rendered by the real game.
//
//   node tools/art/capture_cover.mjs <scene> <out_dir>      scene: missile | cone
//
// Needs the game served at http://localhost:8767 (see .claude/launch.json "deadweight") and the instrumented
// build (python3 tools/playtest/build_test.py). Each frame advances the game by exactly 1/60 s and is screenshotted,
// so the clip is smooth and repeatable whatever the machine. Frames land in <out_dir>/f0000.png ...; make_cover.sh
// turns them into the video, poster and thumbnail.
import { createRequire } from 'module';
import fs from 'fs';
import os from 'os';
import path from 'path';

const require = createRequire(path.join(os.homedir(), 'MENACE', 'package.json'));
const { chromium } = require('playwright-core');

const scene = process.argv[2] || 'missile', out = process.argv[3] || 'tools/art/work/frames';
fs.mkdirSync(out, { recursive: true });
const exe = fs.readdirSync(path.join(os.homedir(), '.cache/ms-playwright')).filter(d => d.startsWith('chromium-')).map(d =>
  path.join(os.homedir(), '.cache/ms-playwright', d, 'chrome-linux64', 'chrome')).find(p => fs.existsSync(p));

const browser = await chromium.launch({ executablePath: exe, args: ['--disable-gpu-vsync'] });
const page = await browser.newPage({ viewport: { width: 640, height: 400 }, deviceScaleFactor: 2 });
await page.goto('http://localhost:8767/tools/playtest/dw-test.html');
await page.waitForFunction(() => window.__DW);
await page.waitForTimeout(600);
// only the playfield: no HUD, banner or menus
await page.addStyleTag({ content: 'body>*:not(canvas){display:none!important}' });

const N = await page.evaluate(({ scene }) => {
  window.__manual = true;
  const D = window.__DW, cls = scene === 'cone' ? 'mecha' : 'witch';
  D.newGame(cls);
  const G = D.G, p = G.p;
  p.hp = p.maxHp = 1e6;
  // a battlefield already heaped with the dead ahead of the pilot, and the horde wading in
  let s = 7; const rnd = () => (s = (s * 16807) % 2147483647) / 2147483647;
  const cx = p.x + 190, cy = p.y;
  for (let i = 0; i < 2200; i++) { const a = rnd() * 6.283, r = Math.sqrt(rnd()) * 300; D.addCorpse(cx + Math.cos(a) * r * 1.3, cy + Math.sin(a) * r * .9, 1); }
  for (let k = 0; k < 10; k++) D.settlePiles();
  const types = ['walker', 'walker', 'walker', 'runner', 'brute', 'spitter'];
  for (let i = 0; i < 90; i++) { const a = rnd() * 6.283, r = 70 + rnd() * 300; G.zombies.push(D.makeZ(types[i % 6], cx + Math.cos(a) * r, cy + Math.sin(a) * r * .8)); }
  D.invalidatePiles();
  // let the camera settle on the pilot (left of the frame), facing the heap
  D.input.mouseT = G.t; D.input.mx = innerWidth / 2 + 200; D.input.my = innerHeight / 2;
  for (let k = 0; k < 90; k++) D.update(1 / 60);
  // the script: [frame, action]
  window.__cue = scene === 'cone'
    ? { 10: 'A', 95: 'A2', 180: 'A3' }
    : { 6: 'M', 70: 'M2', 140: 'M3' };
  window.__f = 0;
  return 230;
}, { scene });

for (let f = 0; f < N; f++) {
  await page.evaluate(() => {
    const D = window.__DW, G = D.G, p = G.p, cue = window.__cue[window.__f++];
    if (cue) {
      // aim each shot at a different part of the heap
      const off = { A: [220, 0], A2: [200, -90], A3: [200, 95], M: [190, 0], M2: [230, -105], M3: [220, 110] }[cue];
      D.input.mouseT = G.t; D.input.mx = innerWidth / 2 + (p.x - G.cam.x) + off[0]; D.input.my = innerHeight / 2 + (p.y - G.cam.y) + off[1];
      p.cdA = 0; if (cue[0] === 'A') D.input.pA = true; else D.castMissile();
    }
    D.update(1 / 60);
    G.cam.x = p.x + 170; G.cam.y = p.y;   // hold the frame on the action, pilot near the left edge
  });
  await page.waitForTimeout(20);   // one animation frame so the canvas shows this step
  await page.locator('#c').screenshot({ path: path.join(out, `f${String(f).padStart(4, '0')}.png`) });
}
await browser.close();
console.log('frames', N, out);
