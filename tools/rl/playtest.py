"""Mass playtest: every pilot played many times by the scripted bot and by the trained agents at each skill tier,
with the worker's telemetry on (pacing, danger, damage sources, card choices). Results go to
runs/playtest/<pilot>.json, one entry per player with every episode's end-of-run info.

    .venv/bin/python tools/rl/playtest.py                       # all pilots, default episode counts
    .venv/bin/python tools/rl/playtest.py ninja --scale 0.25    # one pilot, a quarter of the games
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from dwenv import PILOTS, NodeVecEnv, pick_device  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
RUNS = ROOT / "runs"
PLAYTEST_SEED = 50_000   # its own seed range: not training games, not evaluation games
# games per player; the expert and the bot get the most since they bracket what a real player does
PLAYERS = {"bot": 100, "novice": 40, "casual": 40, "skilled": 60, "expert": 100}


def play(pilot, n, seed, cfg, policy=None, bot=False):
    env = NodeVecEnv(pilot, n, seed=seed, cfg=cfg, bot=bot)
    try:
        obs = env.reset()
        out = [None] * n
        while any(r is None for r in out):
            if policy is not None:
                actions, _ = policy.predict(obs, deterministic=False)
            else:
                actions = np.zeros((n, len(env.action_space.nvec)), dtype=np.int64)
            obs, _, dones, infos = env.step(actions)
            for i, (d, info) in enumerate(zip(dones, infos)):
                if d and out[i] is None:
                    out[i] = {k: v for k, v in info.items() if k not in ("terminal_observation", "TimeLimit.truncated")}
        return out
    finally:
        env.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pilots", nargs="*", choices=PILOTS, default=PILOTS)
    ap.add_argument("--scale", type=float, default=1.0, help="multiply every player's game count")
    ap.add_argument("--batch", type=int, default=50, help="games played in parallel")
    ap.add_argument("--maxT", type=float, default=900)
    ap.add_argument("--players", nargs="*", default=list(PLAYERS), choices=list(PLAYERS), help="who plays (default: all)")
    args = ap.parse_args()
    from stable_baselines3 import PPO
    device = pick_device("auto")
    cfg = {"telemetry": True, "maxT": args.maxT}
    out_dir = RUNS / "playtest"
    out_dir.mkdir(parents=True, exist_ok=True)
    for pilot in args.pilots:
        tiers = json.loads((RUNS / pilot / "full" / "tiers.json").read_text())
        results = {}
        for player, count in PLAYERS.items():
            if player not in args.players:
                continue
            count = max(1, round(count * args.scale))
            policy = None
            if player != "bot":
                policy = PPO.load(RUNS / pilot / "full" / "checkpoints" / f"{tiers[player]['checkpoint']}.zip", device=device)
            eps, t0 = [], time.time()
            for b in range(0, count, args.batch):
                k = min(args.batch, count - b)
                eps += play(pilot, k, PLAYTEST_SEED + b, cfg, policy=policy, bot=player == "bot")
            results[player] = eps
            print(f"{pilot:6} {player:8} {count:4} games  median {np.median([e['t'] for e in eps]):6.1f}s  "
                  f"{time.time() - t0:6.0f}s wall", flush=True)
            (out_dir / f"{pilot}.json").write_text(json.dumps(results))


if __name__ == "__main__":
    main()
