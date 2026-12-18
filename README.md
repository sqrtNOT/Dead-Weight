# Dead Weight

A browser bullet heaven where every zombie you kill stays on the field. Corpses pile up into terrain that slows
movement, blocks enemy shots, and gets carved into lanes, craters and perches by your abilities. Four pilots
each treat the piles differently, and all three bosses are built around them.

The whole game is one self-contained file, `dead-weight.html`: no build step and no dependencies beyond two
Google Fonts.

## Run it

Open `dead-weight.html` in a browser. To serve it instead (useful for the browser pane or other devices):

```bash
python3 -m http.server 8765
```

then visit <http://localhost:8765/dead-weight.html>.

**▶ [Play it in your browser](https://sqrtnot.github.io/Dead-Weight/)** (deployed from `main` by
`.github/workflows/pages.yml`).

## Controls

| Input | Action |
|---|---|
| WASD / arrows | Move |
| Mouse | Aim (shots and abilities fire at the cursor; no mouse = auto-aim) |
| Space / left click | Ability A |
| Shift / right click | Ability B |
| P / Esc | Pause (in a boss trial, also shows your build) |
| 1 / 2 / 3 / 4 | Summon a Juggernaut / Grave Conductor / Juggernaut stampede / The Wake |
| R / C | On the end screen: retry / change pilot |

Touch screens get a virtual joystick and A/B buttons.

## Pilots

| Pilot | Relationship to piles | A | B |
|---|---|---|---|
| Kaiden (mecha) | Bogged down by piles; clears ground | Shockwave cannon: hurls bodies out of a cone, shrapnel damage | Boost ram: plows a channel |
| Stella Nox (witch) | Makes craters | Magic missile: called down on the cursor, it blasts zombies, erases shots and throws every body out to a rim; cooldown shrinks with level | Comet blink (2 charges): blink away, bursting the spot she leaves |
| Kagero (ninja) | Wants high ground: bonus damage to anything lower | Shadow leap: lands like a missile, heaping a ring of perches | Smoke bomb |
| Dr. Hoshino (scientist) | Drones fly over everything; no gun, the drones fire at the cursor and take all gun upgrades. Arc rounds ricochet a shot on to more zombies | Drone strike: every drone fires a missile at the cursor; Warheads widen the blasts | Overclock |

## Bosses

A boss arrives every 2 minutes: the Juggernaut (2:00), the Grave Conductor (4:00), a two-Juggernaut stampede
(6:00), the Conductor again (8:00), and The Wake, the final boss (10:00). Killing The Wake wins the run; if she
lives, stampedes and Conductors keep coming. Boss health follows one curve over the run, the same for every pilot, so how fast you
kill a boss depends on your pilot and build. Every ability does the same damage to bosses as to zombies.

- **Juggernaut** plows through piles and the horde, throwing bodies aside, and charges every couple of seconds.
  It has a lot of health: a few seconds of focused fire is not enough. Walls and Juggernaut-on-Juggernaut clashes
  stun it, and it takes double damage while stunned.
- **Grave Conductor** walks to big piles and roots himself to drain one into a growing golem while firing
  bullet rings. Kill the golem as it forms to break the ritual.
- **The Wake** rings a bell, and the corpse piles across the whole map stand up as zombies (biggest piles first,
  hundreds per toll). She is rooted while ringing. The more dead on the field, the worse each toll.

## Waves

The run is cut into 2-minute stages, each ending in a boss. Every stage plays its own crafted waves, and each wave
checks a different part of your kit:

| Wave | What comes | What it checks |
|---|---|---|
| Horde | a wall of the dead from one side | frontal area damage |
| Pincer | walls from two opposite sides | turning, splitting your damage |
| Surrounded | a ring closing in from every direction | breaking out, damage all around you |
| Runner rush | runners from two sides | reacting fast |
| Spitter line | spitters that hold back and shoot | reaching enemies at range, dodging |
| Elite pack | elites with escorts | single-target damage |
| Brute line | a slow wall of brutes | sustained damage |
| Burrowers | burrowers from every side | your pile walls won't hold |
| Bloaters | bloaters inside a crowd | where you pop them |

Later stages stack waves (a ring with a spitter line, a wall led by a Horde Lord). After the written stages the late
ones repeat, a third bigger each time round. The HUD shows the next wave 15 seconds out. Elites:

- **Howler**: every zombie near it runs 40% faster.
- **Burrower**: ignores piles and digs a trench through them.
- **Bloater**: bursts when it dies, hurting everything nearby (you included) and spraying its bodies in a ring.
- **Horde Lord**: leads a wave; a horde-sized boss whose war cry makes every zombie around it run faster.

A steady trickle of zombies keeps coming between waves. There is no cap on how many zombies can be on the field. Zombies get tougher on a curve over the run, hit harder
in a straight line, and move faster the longer the run goes (twice as fast at 15:00). ## Levels

Levels are few (about 5 by 1:00, 14 by 5:00, 20 by 10:00; each costs 30% more XP than the last) and each one is a
big step: the level itself adds 6% base damage and 5 max HP, and the card on top is large (+50% damage, +35% fire
rate, +60 HP...). Repeatable upgrades (Grit and the like) add to your base stats instead of compounding.

Pilot skills run to 6/6, and the sixth level evolves the skill:

| Pilot | Skill → evolution |
|---|---|
| Kaiden | Wide bore → **Full circle** (the shockwave fires all round) · Thermobaric → **Aftershock** (a second shockwave follows) · Climber legs → **Pile driver** (on a pile, stomps throw zombies back and drive the pile out into a ring wall) |
| Stella | Big payload → **Supernova** (thrown bodies hurt zombies where they land) · Hot load → **Burning crater** (the crater burns for 4s) · Star eater → **Starfeed** (missile kills cut its cooldown) |
| Kagero | High ground → **Vantage** (perched kunai pierce two more) · Crane step → **Crane dance** (two leap charges) · Thick smoke → **Infighting** (zombies in smoke maul each other) |
| Hoshino | Drone bay → **Mothership** (a heavy drone shells the thickest crowd) · Warheads → **Cluster munitions** (strike missiles scatter bomblets) · Arc rounds → **Storm rounds** (ricochets can fork) |

Corpse piles are drawn as terrain: the taller the pile, the higher its surface rises, lit from the north-west.

The start screen also has a **Boss trial** mode: the standard 4:00 Conductor fight at a chosen pilot level
with a random build.

## Project layout

```
dead-weight.html          the game
tools/playtest/           scripted playtest bot and scenario harnesses, run in the browser (see its README)
tools/sim/                runs the game in Node without a browser
tools/rl/                 reinforcement-learning agents per pilot and skill-tier reports (see its README)
```

## Playtesting

`tools/playtest/` holds the bot used for balance passes: full runs per pilot, boss time-to-kill, the 4:00
Conductor level sweep, and damage-source logging. See [tools/playtest/README.md](tools/playtest/README.md).

`tools/rl/` trains a PPO agent for each pilot against the real game and turns its checkpoints into skill tiers
(novice to expert), with a report of where each tier's runs end and how each boss fight goes. See
[tools/rl/README.md](tools/rl/README.md).
