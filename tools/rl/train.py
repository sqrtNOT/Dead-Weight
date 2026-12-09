"""Train a PPO agent for one pilot, saving checkpoints along the way.

    .venv/bin/python tools/rl/train.py witch --steps 20_000_000
    .venv/bin/python tools/rl/train.py witch --resume            # continue the latest run for this pilot

Each run lives in runs/<pilot>/<run>/: checkpoints/ (one every --ckpt-every decisions), tb/ (TensorBoard),
and run.json (the settings used). The checkpoints are the raw material for skill tiers: early ones play like
beginners, late ones like experts (see evaluate.py and tiers.py).
"""
from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

import numpy as np
import torch
from stable_baselines3 import PPO
from stable_baselines3.common.callbacks import BaseCallback, CheckpointCallback
from stable_baselines3.common.vec_env import VecMonitor, VecNormalize

from dwenv import PILOTS, DWFeatures, NodeVecEnv, checkpoints, pick_device

ROOT = Path(__file__).resolve().parents[2]
RUNS = ROOT / "runs"


class GameStats(BaseCallback):
    """Logs game-level results (survival time, level, bosses beaten) at the end of every episode."""

    def _on_step(self) -> bool:
        for info, done in zip(self.locals["infos"], self.locals["dones"]):
            if done and "t" in info:
                self.logger.record_mean("game/survived_s", info["t"])
                self.logger.record_mean("game/level", info["level"])
                self.logger.record_mean("game/boss_kills", info["bossKills"])
                self.logger.record_mean("game/died", float(info["died"]))
        return True


def latest_run(pilot: str) -> Path | None:
    runs = sorted((RUNS / pilot).glob("*/checkpoints"), key=lambda p: p.stat().st_mtime)
    return runs[-1].parent if runs else None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pilot", choices=PILOTS)
    ap.add_argument("--steps", type=int, default=20_000_000, help="decisions to train for (15 per game second)")
    ap.add_argument("--envs", type=int, default=None,
                    help="parallel games (default: cores - 4 on the CPU; about 2x cores on the GPU, which leaves the cores free)")
    ap.add_argument("--ckpt-every", type=int, default=500_000, help="decisions between checkpoints")
    ap.add_argument("--run", default=None, help="run name (default: a timestamp)")
    ap.add_argument("--resume", action="store_true", help="continue the latest run's newest checkpoint")
    ap.add_argument("--cfg", default="{}", help='JSON overrides for the environment, e.g. \'{"maxT":420}\'')
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--device", default="auto", help="where the network runs: auto (GPU if available), cuda or cpu")
    args = ap.parse_args()

    device = pick_device(args.device)
    # on the CPU the network needs many threads; on the GPU those cores are better left to the games
    torch.set_num_threads(4 if device != "cpu" else max(1, min(16, (os.cpu_count() or 4) // 2)))
    cores = os.cpu_count() or 4
    if args.envs is None:
        args.envs = max(1, cores - 4) if device == "cpu" else max(1, 2 * cores - 8)
    print(f"network on {device}" + (f" ({torch.cuda.get_device_name(0)})" if device != "cpu" else "") + f", {args.envs} games")
    cfg = json.loads(args.cfg)

    if args.resume:
        run_dir = latest_run(args.pilot)
        if run_dir is None:
            raise SystemExit(f"no run to resume for {args.pilot}")
    else:
        run_dir = RUNS / args.pilot / (args.run or time.strftime("%Y%m%d-%H%M%S"))
    ckpt_dir = run_dir / "checkpoints"
    ckpt_dir.mkdir(parents=True, exist_ok=True)

    env = NodeVecEnv(args.pilot, args.envs, seed=args.seed * 1_000_000, cfg=cfg)
    env = VecMonitor(env)
    # rewards are normalized for learning; observations are already scaled by the worker
    env = VecNormalize(env, norm_obs=False, norm_reward=True, gamma=0.995)

    ckpts = checkpoints(run_dir)
    if args.resume and ckpts:
        model = PPO.load(ckpts[-1], env=env, device=device)
        done_steps = model.num_timesteps
        print(f"resuming {ckpts[-1].name} at {done_steps:,} decisions")
    else:
        model = PPO(
            "MultiInputPolicy", env, device=device, seed=args.seed, verbose=1,
            n_steps=256, batch_size=2048, n_epochs=4, gamma=0.995, gae_lambda=0.95,
            learning_rate=2.5e-4, clip_range=0.2, ent_coef=0.01, vf_coef=0.5, max_grad_norm=0.5,
            policy_kwargs=dict(features_extractor_class=DWFeatures, net_arch=dict(pi=[256], vf=[256])),
            tensorboard_log=str(run_dir / "tb"),
        )
        done_steps = 0
        (run_dir / "run.json").write_text(json.dumps({
            "pilot": args.pilot, "envs": args.envs, "device": device, "cfg": cfg, "seed": args.seed,
            "spec": {k: env.venv.venv.game_spec[k] for k in ("grid", "vec", "actions", "cfg")},
            "started": time.strftime("%Y-%m-%d %H:%M:%S"),
        }, indent=2))

    save = CheckpointCallback(save_freq=max(1, args.ckpt_every // args.envs), save_path=str(ckpt_dir),
                              name_prefix="step", save_vecnormalize=False)
    try:
        model.learn(total_timesteps=args.steps, callback=[save, GameStats()],
                    reset_num_timesteps=not args.resume, tb_log_name="ppo")
    finally:
        model.save(ckpt_dir / f"step_{model.num_timesteps}_steps")
        env.close()
    print("saved", ckpt_dir)


if __name__ == "__main__":
    main()
