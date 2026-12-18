# Learning agents

Reinforcement-learning agents for each pilot, trained with PPO against the real game. Checkpoints saved along
the way become skill tiers (novice to expert), and a report shows where each tier's runs end and how each boss
fight goes. That tells you how frustrating the game is for weak and strong players.

```
dead-weight.html ──► tools/sim/headless.js ──► tools/rl/env_worker.js ──► dwenv.py ──► train.py
   (the game)        (runs it in Node,          (observations, actions,     (parallel     (PPO, checkpoints)
                      no browser)                rewards, boss log)          games)            │
                                                                                               ▼
                                         runs/report.md ◄── tiers.py ◄── evaluate.py ◄── checkpoints
```

The agent plays the game file itself: `headless.js` evaluates the script from `dead-weight.html` with an inert
DOM and canvas, so a rule change in the game is a rule change for the agents, with nothing to keep in sync.
Re-train (or at least re-evaluate) after balance changes.

## Setup

```bash
uv venv .venv --python 3.14
uv pip install --python .venv/bin/python -r tools/rl/requirements.txt
# PyTorch for an AMD GPU (this machine: RX 7900 XTX = gfx1100). torch is installed without its dependencies
# because it asks for rocm[device-all], the GPU libraries for every AMD family (11 copies, tens of GB);
# rocm[device-gfx1100] is the one this card needs. Change the gfx target for another card.
IDX="--index-url https://download.pytorch.org/whl/rocm7.14 --extra-index-url https://pypi.org/simple --index-strategy unsafe-best-match"
uv pip install --python .venv/bin/python --no-deps "torch==2.15.0+rocm7.14" $IDX
uv pip install --python .venv/bin/python "rocm[libraries,device-gfx1100]==7.14.*" "triton-rocm~=3.9.0" $IDX
```

Without a GPU, install the CPU build instead (`torch --index-url https://download.pytorch.org/whl/cpu`); everything
works the same, about 1.5x slower. Node 22 is also needed. `.venv/` and `runs/` are ignored by git.

## The loop

Train one pilot. The network runs on the GPU when PyTorch can see one (`--device cpu` forces the CPU). On this
32-core machine that is about 2,800 decisions a second with 56 parallel games, so roughly 2 hours for 20M decisions
(CPU only: about 1,900 a second with 28 games). 15 decisions = 1 second of game time.

```bash
.venv/bin/python tools/rl/train.py witch --steps 20000000
```

Watch it learn (`game/survived_s`, `game/boss_kills`, `game/level`):

```bash
.venv/bin/tensorboard --logdir runs
```

Continue a run later; `--steps` is then the number of extra decisions:

```bash
.venv/bin/python tools/rl/train.py witch --resume --steps 10000000
```

Evaluate checkpoints. Every checkpoint plays the same seeded games, next to two baselines: `random` and `bot`,
the scripted playtest bot.

```bash
.venv/bin/python tools/rl/evaluate.py witch --episodes 32
```

Checkpoints already in `eval.json` are skipped. After a change to the game or to `env_worker.js`, add `--force`
to play them again.

Pick tiers and write the report:

```bash
.venv/bin/python tools/rl/tiers.py
```

`runs/report.md` then has, per pilot and tier: survival, level reached, where runs end ("40% at the 2:00
Juggernaut"), and for each boss encounter how often it is reached, won, and how long the kill takes.

To train all four pilots at once, split the games (e.g. `--envs 14` each, four commands in parallel); total
throughput is about the same as one at a time. The first GPU run is slow for a minute while kernels compile.

## Files

| File | What it does |
|---|---|
| `../sim/headless.js` | Loads the game into a Node `vm` context with stubbed DOM/canvas and a seeded `Math.random`. |
| `env_worker.js` | One game per process over JSON lines: builds observations, applies actions, computes rewards, logs boss encounters. Defaults (episode cap, reward weights) live here. |
| `dwenv.py` | `NodeVecEnv` (parallel workers as an SB3 vectorized environment) and the network's feature extractor. |
| `train.py` | PPO training per pilot with periodic checkpoints and TensorBoard logs. |
| `evaluate.py` | Plays checkpoints and baselines on fixed seeds; results in `runs/<pilot>/<run>/eval.json`. |
| `tiers.py` | Chooses tier checkpoints and writes `tiers.json` and `runs/report.md`. |

## What the agent sees and does

It decides 15 times a second (every 4 frames).

**Observation**
- An egocentric 24×24 grid of 50 px cells around the pilot, with channels for zombies, zombie health, spitters,
  pile height, enemy shots now and 0.25 s ahead, bosses, XP gems, and outside the arena.
- A vector with the pilot's state: health, cooldowns, charges, missile, bodies in the air, leap, dash, overclock, drones, and every
  upgrade stat.
- Up to four bosses: position, health, rage, type and state.
- A coarse 10×10 map of the whole arena, the upgrades owned, and the three cards on offer during a level-up.

**Action**
- Move in one of 8 directions or stand still.
- Aim at one of 16 angles × 3 distances (100, 260 and 480 px). Shots, magic missiles, leap target and drone strikes all
  use the cursor.
- Hold or press A.
- Press B.
- Pick one of the 3 upgrade cards. This is only used while a level-up is waiting, and no game time passes on
  that decision.

**Reward** (`DEFAULT_CFG.reward` in `env_worker.js`)

| Event | Reward |
|---|---|
| Each second survived | +1 |
| Each level-up | +0.5 |
| Boss damage | +4 per full boss health bar removed |
| Boss kill | +4 |
| Health lost | −1 per full health bar |
| Death | −5 |

Episodes end at death, at a win (killing The Wake, the 10:00 final boss, which also pays the survival reward for
the time left), or at 15 minutes of game time (`--cfg '{"maxT":420}'` changes it). Override any reward
weight with `--cfg '{"reward":{"bossKill":8}}'`.

## How tiers are chosen

The expert is the checkpoint with the best median survival on the evaluation seeds. Novice, casual and skilled
are the checkpoints whose median survival is closest to 25%, 50% and 75% of the way from random play to the
expert (`TIERS` in `tiers.py`). Tiers are picked by results, not by training time, because learning is uneven. They are relative
to the best agent trained so far, so train long enough that the expert is actually good. Compare it with the
`bot` row: an expert should clearly beat the scripted bot.

Evaluation samples from the policy by default, which gives slightly erratic, more human-like play. Add
`--deterministic` to see each checkpoint's best behaviour.
