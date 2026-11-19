# Playtest tools

A scripted bot that plays Dead Weight in fast-forward, plus scenario harnesses built on it. Results are rough:
the bot is a mediocre player, so compare pilots against each other rather than trusting absolute times.

## Setup

The bot runs against an instrumented copy of the game. Rebuild it after every change to `dead-weight.html`:

```bash
python3 tools/playtest/build_test.py
```

Add `--tag-damage` to also record where every point of player damage comes from (needed for `dmglog.js`).
The output, `tools/playtest/dw-test.html`, is generated and ignored by git.

Serve this folder and open the test page:

```bash
cd tools/playtest && python3 -m http.server 8766
```

Then visit <http://localhost:8766/dw-test.html> and run the commands below in the browser console. All of
them run asynchronously; poll `__batchDone` until it is `true`.

## Scripts

| File | What it does |
|---|---|
| `bot.js` | The bot: kites the horde, aims at the nearest enemy (or a boss within 550 px), uses each pilot's abilities, picks random upgrades. |
| `conductor.js` | The standard 4:00 Grave Conductor fight at a chosen pilot level, as in the in-game Boss trial. |
| `dmglog.js` | Per-run damage breakdown by source and by what the pilot was doing (needs `--tag-damage`). |
| `crater.js` | Measures how fast a missile-style crater refills. |

## Common runs

Full runs, 4 per pilot, capped at 7 minutes of game time:

```js
__runBatch(['mecha','witch','ninja','eng','mecha','witch','ninja','eng'], 420)
// when __batchDone: __results  (t, cause, level, kills, bossKills, contactDmg, bulletDmg, ...)
```

The 4:00 Conductor level sweep, 3 trials per level:

```js
__runConductor(['witch'], [10,20,30,40,50], 3)
// when __batchDone: __condResults()  ->  [{cls, lvl, result: 'won'|'died'|'timeout', t}]
```

Damage sources in that fight (build with `--tag-damage` first):

```js
__runConductor(['witch'], [30], 8)
// when __batchDone: __dmgSummary()
```

Crater refill:

```js
__craterTest()
```

Useful knobs: `window.__noBlink = true` (witch never blinks), `window.__hold = true` (the bot stands its ground
instead of kiting), and `window.__stepHook = G => {...}`, which is called after every simulated frame.

Bot pilot names: `mecha`, `witch`, `ninja`, `eng` (the scientist).
