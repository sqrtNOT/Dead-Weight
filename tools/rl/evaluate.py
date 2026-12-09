"""Evaluate a run's checkpoints (and baselines) on a fixed set of seeds.

    .venv/bin/python tools/rl/evaluate.py witch                  # latest run, up to 12 checkpoints + baselines
    .venv/bin/python tools/rl/evaluate.py witch --run smoke --episodes 32 --max-ckpts 20

Every policy plays the same seeded games, so results are comparable across checkpoints. Results are merged
into runs/<pilot>/<run>/eval.json (already-evaluated checkpoints are skipped unless --force). Baselines:
"random" (uniformly random buttons) and "bot" (the scripted playtest bot in tools/playtest/bot.js).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dwenv import PILOTS, NodeVecEnv, checkpoint_steps, checkpoints, pick_device  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
RUNS = ROOT / "runs"
EVAL_SEED = 10_000   # evaluation games use seeds EVAL_SEED+1 ... EVAL_SEED+episodes; training never does


def find_run(pilot: str, name: str | None) -> Path:
    if name:
        return RUNS / pilot / name
    runs = sorted((RUNS / pilot).glob("*/checkpoints"), key=lambda p: p.stat().st_mtime)
    if not runs:
        raise SystemExit(f"no runs for {pilot} in {RUNS / pilot}")
    return runs[-1].parent


def play(pilot: str, episodes: int, cfg: dict, policy=None, bot=False, deterministic=False) -> list[dict]:
    """Play `episodes` seeded games in parallel and return each game's end-of-run info."""
    env = NodeVecEnv(pilot, episodes, seed=EVAL_SEED, cfg=cfg, bot=bot)
    try:
        obs = env.reset()
        results: list[dict | None] = [None] * episodes
        rng = np.random.default_rng(0)
        while any(r is None for r in results):
            if policy is not None:
                actions, _ = policy.predict(obs, deterministic=deterministic)
            else:
                actions = np.stack([rng.integers(0, n, size=episodes) for n in env.action_space.nvec], axis=1)
            obs, _, dones, infos = env.step(actions)
            for i, (d, info) in enumerate(zip(dones, infos)):
                if d and results[i] is None:
                    results[i] = {k: v for k, v in info.items() if k not in ("terminal_observation", "TimeLimit.truncated")}
        return results
    finally:
        env.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pilot", choices=PILOTS)
    ap.add_argument("--run", default=None)
    ap.add_argument("--episodes", type=int, default=16)
    ap.add_argument("--max-ckpts", type=int, default=12, help="evaluate at most this many, evenly spaced (always the last)")
    ap.add_argument("--maxT", type=float, default=900, help="game-time cap per episode, in seconds")
    ap.add_argument("--deterministic", action="store_true", help="always take the most likely action (default: sample, more human-like)")
    ap.add_argument("--no-baselines", action="store_true")
    ap.add_argument("--force", action="store_true", help="re-evaluate entries that already exist")
    ap.add_argument("--device", default="auto", help="where the network runs: auto (GPU if available), cuda or cpu")
    args = ap.parse_args()
    device = pick_device(args.device)

    torch.set_num_threads(max(1, min(8, (os.cpu_count() or 4) // 4)))
    run_dir = find_run(args.pilot, args.run)
    out_path = run_dir / "eval.json"
    data = json.loads(out_path.read_text()) if out_path.exists() else {"pilot": args.pilot, "entries": {}}
    cfg = {"maxT": args.maxT}
    key_suffix = f"@{args.episodes}x{int(args.maxT)}" + ("-det" if args.deterministic else "")

    todo = []
    if not args.no_baselines:
        todo += [("random", None), ("bot", None)]
    ckpts = checkpoints(run_dir)
    if len(ckpts) > args.max_ckpts:
        idx = np.unique(np.linspace(0, len(ckpts) - 1, args.max_ckpts).round().astype(int))
        ckpts = [ckpts[i] for i in idx]
    todo += [(p.stem, p) for p in ckpts]

    from stable_baselines3 import PPO
    for name, path in todo:
        key = name + key_suffix
        if key in data["entries"] and not args.force:
            continue
        t0 = time.time()
        if name == "random":
            eps = play(args.pilot, args.episodes, cfg)
        elif name == "bot":
            eps = play(args.pilot, args.episodes, cfg, bot=True)
        else:
            eps = play(args.pilot, args.episodes, cfg, policy=PPO.load(path, device=device), deterministic=args.deterministic)
        surv = [e["t"] for e in eps]
        data["entries"][key] = {"name": name, "steps": checkpoint_steps(path) if path else None,
                                "episodes": eps, "maxT": args.maxT, "deterministic": args.deterministic}
        out_path.write_text(json.dumps(data, indent=1))
        print(f"{name:>22}: median survival {np.median(surv):6.1f}s  "
              f"bosses beaten {np.mean([e['bossKills'] for e in eps]):.1f}  ({time.time() - t0:.0f}s)", flush=True)
    print("wrote", out_path)


if __name__ == "__main__":
    main()
