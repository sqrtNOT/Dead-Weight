"""Dead Weight environments for Stable-Baselines3.

NodeVecEnv runs one game per Node process (tools/rl/env_worker.js), steps them all in parallel and resets
finished games itself, the way SB3's vectorized environments expect. Observations are a dict:

    grid: float32 [C, 24, 24]   egocentric map around the pilot (zombies, piles, shots, bosses, gems, walls)
    vec:  float32 [N]           pilot state, cooldowns, bosses, a coarse arena map, owned upgrades, offered cards

Actions are MultiDiscrete [move 9, aim angle 16, aim distance 3, A, B, card 3].
"""
from __future__ import annotations

import base64
import json
import subprocess
from pathlib import Path

import gymnasium as gym
import numpy as np
import torch
from torch import nn
from stable_baselines3.common.torch_layers import BaseFeaturesExtractor
from stable_baselines3.common.vec_env import VecEnv

HERE = Path(__file__).resolve().parent
WORKER = HERE / "env_worker.js"
PILOTS = ["mecha", "witch", "ninja", "eng"]


def checkpoints(run_dir: Path) -> list[Path]:
    """A run's checkpoints, oldest first (files are named step_<decisions>_steps.zip)."""
    def steps(p: Path) -> int:
        return int(p.stem.split("_")[1])
    return sorted((Path(run_dir) / "checkpoints").glob("step_*_steps.zip"), key=steps)


def checkpoint_steps(path: Path) -> int:
    return int(Path(path).stem.split("_")[1])


def pick_device(choice: str = "auto") -> str:
    """'auto' -> the GPU when PyTorch can see one (AMD cards show up as 'cuda' under ROCm), else the CPU."""
    if choice != "auto":
        return choice
    return "cuda" if torch.cuda.is_available() else "cpu"


class Worker:
    """One game in one Node process, spoken to in JSON lines."""

    def __init__(self):
        self.proc = subprocess.Popen(["node", str(WORKER)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     text=True, bufsize=1)

    def send(self, msg: dict):
        self.proc.stdin.write(json.dumps(msg) + "\n")
        self.proc.stdin.flush()

    def recv(self) -> dict:
        line = self.proc.stdout.readline()
        if not line:
            raise RuntimeError("env worker exited")
        out = json.loads(line)
        if "error" in out:
            raise RuntimeError("env worker: " + out["error"])
        return out

    def call(self, msg: dict) -> dict:
        self.send(msg)
        return self.recv()

    def close(self):
        try:
            self.proc.stdin.close()
            self.proc.wait(timeout=5)
        except Exception:
            self.proc.kill()


def decode(obs: dict, spec: dict) -> dict:
    grid = np.frombuffer(base64.b64decode(obs["grid"]), dtype=np.float32).reshape(spec["grid"])
    vec = np.frombuffer(base64.b64decode(obs["vec"]), dtype=np.float32)
    return {"grid": grid, "vec": vec}


def get_spec(pilot: str) -> dict:
    w = Worker()
    try:
        return w.call({"cmd": "spec", "cls": pilot})
    finally:
        w.close()


def spaces(spec: dict):
    obs = gym.spaces.Dict({
        "grid": gym.spaces.Box(0.0, 4.0, shape=tuple(spec["grid"]), dtype=np.float32),
        "vec": gym.spaces.Box(-10.0, 10.0, shape=(spec["vec"],), dtype=np.float32),
    })
    return obs, gym.spaces.MultiDiscrete(spec["actions"])


class NodeVecEnv(VecEnv):
    """`n` parallel games of one pilot. `cfg` overrides the worker's defaults (episode cap, reward weights).

    With bot=True the scripted playtest bot plays and the actions passed to step() are ignored."""

    render_mode = None

    def __init__(self, pilot: str, n: int, seed: int = 0, cfg: dict | None = None, bot: bool = False):
        self.pilot, self.cfg, self.bot = pilot, cfg or {}, bot
        self.workers = [Worker() for _ in range(n)]
        self.game_spec = self.workers[0].call({"cmd": "spec", "cls": pilot})
        obs_space, act_space = spaces(self.game_spec)
        super().__init__(n, obs_space, act_space)
        self._next_seed = seed
        self._actions = None

    def _seed(self) -> int:
        self._next_seed += 1
        return self._next_seed

    def _reset_msg(self, seed: int) -> dict:
        return {"cmd": "reset", "cls": self.pilot, "seed": seed, "cfg": self.cfg}

    def _stack(self, obs_list):
        return {k: np.stack([o[k] for o in obs_list]) for k in ("grid", "vec")}

    def reset(self):
        seeds = [s if s is not None else self._seed() for s in self._seeds]
        for w, s in zip(self.workers, seeds):
            w.send(self._reset_msg(s))
        obs = [decode(w.recv()["obs"], self.game_spec) for w in self.workers]
        self._reset_seeds()
        return self._stack(obs)

    def step_async(self, actions):
        self._actions = actions
        for i, w in enumerate(self.workers):
            w.send({"cmd": "step", "bot": True} if self.bot else
                   {"cmd": "step", "action": [int(a) for a in actions[i]]})

    def step_wait(self):
        outs = [w.recv() for w in self.workers]
        obs, rews, dones, infos = [], np.zeros(self.num_envs, np.float32), np.zeros(self.num_envs, bool), []
        finished = []
        for i, out in enumerate(outs):
            o = decode(out["obs"], self.game_spec)
            info = dict(out["info"])
            rews[i] = out["reward"]
            if out["terminated"] or out["truncated"]:
                dones[i] = True
                info["terminal_observation"] = o
                info["TimeLimit.truncated"] = bool(out["truncated"] and not out["terminated"])
                finished.append(i)
            obs.append(o)
            infos.append(info)
        for i in finished:
            self.workers[i].send(self._reset_msg(self._seed()))
        for i in finished:
            obs[i] = decode(self.workers[i].recv()["obs"], self.game_spec)
        return self._stack(obs), rews, dones, infos

    def close(self):
        for w in self.workers:
            w.close()

    # SB3 plumbing this environment doesn't need
    def get_attr(self, attr_name, indices=None):
        return [getattr(self, attr_name)] * len(self._get_indices(indices))

    def set_attr(self, attr_name, value, indices=None):
        setattr(self, attr_name, value)

    def env_method(self, method_name, *args, indices=None, **kwargs):
        raise NotImplementedError

    def env_is_wrapped(self, wrapper_class, indices=None):
        return [False] * len(self._get_indices(indices))


class DWFeatures(BaseFeaturesExtractor):
    """A small CNN over the egocentric grid plus an MLP over the state vector."""

    def __init__(self, observation_space: gym.spaces.Dict, grid_dim: int = 256, vec_dim: int = 256):
        super().__init__(observation_space, features_dim=grid_dim + vec_dim)
        c, h, w = observation_space["grid"].shape
        self.cnn = nn.Sequential(
            nn.Conv2d(c, 32, 4, stride=2, padding=1), nn.ReLU(),     # 24 -> 12
            nn.Conv2d(32, 64, 3, stride=2, padding=1), nn.ReLU(),    # 12 -> 6
            nn.Conv2d(64, 64, 3, padding=1), nn.ReLU(),
            nn.Flatten(),
        )
        with torch.no_grad():
            n = self.cnn(torch.zeros(1, c, h, w)).shape[1]
        self.grid_head = nn.Sequential(nn.Linear(n, grid_dim), nn.ReLU())
        self.vec_head = nn.Sequential(nn.Linear(observation_space["vec"].shape[0], vec_dim), nn.ReLU())

    def forward(self, obs):
        return torch.cat([self.grid_head(self.cnn(obs["grid"])), self.vec_head(obs["vec"])], dim=1)
