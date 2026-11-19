# Dead Weight

A browser bullet heaven where every zombie you kill stays on the field. Corpses pile up into terrain that slows
movement, blocks enemy shots, and gets carved into lanes, craters and perches by your abilities. Four pilots
each treat the piles differently, and two bosses are built around them.

The whole game is one self-contained file, `dead-weight.html`: no build step and no dependencies beyond two
Google Fonts.

## Run it

Open `dead-weight.html` in a browser. To serve it instead (useful for the browser pane or other devices):

```bash
python3 -m http.server 8765
```

then visit <http://localhost:8765/dead-weight.html>.

The current build is also published as a private Claude artifact:
<https://claude.ai/code/artifact/29aafb8a-71e0-4b65-9993-6a9a3a145b7d>.

## Controls

| Input | Action |
|---|---|
| WASD / arrows | Move |
| Mouse | Aim (shots and abilities fire at the cursor; no mouse = auto-aim) |
| Space / left click | Ability A |
| Shift / right click | Ability B |
| P / Esc | Pause (in a boss trial, also shows your build) |
| 1 / 2 / 3 | Summon a Juggernaut / Grave Conductor / Juggernaut stampede |
| R / C | On the end screen: retry / change pilot |

Touch screens get a virtual joystick and A/B buttons.

## Pilots

| Pilot | Relationship to piles | A | B |
|---|---|---|---|
| Kaiden (mecha) | Bogged down by piles; clears ground | Shockwave cannon: hurls bodies out of a cone, shrapnel damage | Boost ram: plows a channel |
| Stella Nox (witch) | Carves lanes | Starfall beam (hold): shoves bodies aside, erases shots; cooldown shrinks with level | Comet blink (2 charges): blink mid-beam to cut a second channel |
| Kagero (ninja) | Wants high ground: bonus damage to anything lower | Shadow leap: lands like a missile, heaping a ring of perches | Smoke bomb |
| Dr. Hoshino (scientist) | Drones fly over everything | Drone strike: every drone fires a missile at the cursor | Overclock |

## Bosses

A boss arrives every 2 minutes: Juggernaut, Grave Conductor, then Juggernaut stampedes (2, 3, up to 4)
alternating with Conductors. Boss health scales to roughly 20 seconds of your build's damage.

- **Juggernaut** plows through piles and the horde, throwing bodies aside. Walls and Juggernaut-on-Juggernaut
  clashes stun it.
- **Grave Conductor** walks to big piles and roots himself to drain one into a growing golem while firing
  bullet rings. Kill the golem as it forms to break the ritual.

The start screen also has a **Boss trial** mode: the standard 4:00 Conductor fight at a chosen pilot level
with a random build.

## Project layout

```
dead-weight.html          the game
tools/playtest/           headless playtest bot and scenario harnesses (see its README)
```

## Playtesting

`tools/playtest/` holds the bot used for balance passes: full runs per pilot, boss time-to-kill, the 4:00
Conductor level sweep, and damage-source logging. See [tools/playtest/README.md](tools/playtest/README.md).
