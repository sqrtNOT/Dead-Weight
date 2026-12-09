"""Summarise runs/playtest/<pilot>.json (from playtest.py) into runs/playtest/summary.md."""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
PT = ROOT / "runs" / "playtest"
PLAYERS = ["bot", "novice", "casual", "skilled", "expert"]


def pct(x):
    return f"{100 * x:.0f}%"


def boss_name(b):
    t = b["t"]
    if b["type"] == "lord":
        return "Horde Lord"
    m = int(round(t / 60))
    return {"jug": f"{m}:00 Juggernaut" + (f" x{b['n']}" if b.get("n", 1) > 1 else ""), "con": f"{m}:00 Conductor",
            "wake": f"{m}:00 The Wake"}.get(b["type"], b["type"])


def summarise(pilot, data):
    L = [f"## {pilot}\n"]
    L.append("| player | games | survival median | dead by 2:00 | dead by 5:00 | reached 10:00 | won | levels by 1:00 / 2:00 / 5:00 | "
             "level-ups <1 s apart | calm | swarmed | <30% HP | bogged | A / B per min | peak zombies |")
    L.append("|" + "---|" * 15)
    for pl in PLAYERS:
        eps = data.get(pl)
        if not eps:
            continue
        t = np.array([e["t"] for e in eps])
        f = [e["fun"] for e in eps]
        lv_at = lambda s: np.median([sum(1 for x in fe["levelT"] if x <= s) + 1 for fe, te in zip(f, t) if te >= s] or [np.nan])
        quick = np.mean([sum(1 for a, b in zip(fe["levelT"], fe["levelT"][1:]) if b - a < 1) / max(1, len(fe["levelT"])) for fe in f])
        share = lambda k: np.mean([fe[k] / max(1, te) for fe, te in zip(f, t)])
        per_min = lambda k: np.median([fe[k] / max(1, te) * 60 for fe, te in zip(f, t)])
        L.append(f"| {pl} | {len(eps)} | {np.median(t):.0f}s | {pct(np.mean(t < 120))} | {pct(np.mean(t < 300))} | "
                 f"{pct(np.mean(t >= 600))} | {pct(np.mean([e['won'] for e in eps]))} | "
                 f"{lv_at(60):.0f} / {lv_at(120):.0f} / {lv_at(300):.0f} | {pct(quick)} | {pct(share('calmT'))} | "
                 f"{pct(share('swarmT'))} | {pct(share('lowHpT'))} | {pct(share('boggedT'))} | "
                 f"{per_min('usesA'):.1f} / {per_min('usesB'):.1f} | {np.median([fe['peakZ'] for fe in f]):.0f} |")
    for pl in ["bot", "expert"]:
        eps = data.get(pl)
        if not eps:
            continue
        L.append(f"\n**{pl}: what lands the killing blow** (deaths only): " + ", ".join(
            f"{k} {pct(v / max(1, sum(e['died'] for e in eps)))}" for k, v in Counter(e["fun"]["killer"] for e in eps if e["died"]).most_common(8)))
        hurt = defaultdict(float)
        for e in eps:
            for k, v in e["fun"]["hurt"].items():
                hurt[k] += v
        tot = sum(hurt.values()) or 1
        L.append(f"\n**{pl}: damage taken by source**: " + ", ".join(f"{k} {pct(v / tot)}" for k, v in sorted(hurt.items(), key=lambda kv: -kv[1])[:10]))
        enc = defaultdict(lambda: [0, 0, []])
        for e in eps:
            for b in e["bosses"]:
                k = boss_name(b)
                enc[k][0] += 1
                if b["result"] == "won":
                    enc[k][1] += 1
                    enc[k][2].append(b["ttk"])
        L.append(f"\n**{pl}: boss encounters** (seen in games / won / median kill time): " + "; ".join(
            f"{k} {v[0]} / {pct(v[1] / v[0])} / {np.median(v[2]):.0f}s" if v[2] else f"{k} {v[0]} / 0%"
            for k, v in sorted(enc.items(), key=lambda kv: (kv[0] == 'Horde Lord', kv[0]))))
        mins = defaultdict(list)
        for e in eps:
            for m in e["fun"]["minutes"]:
                mins[m["t"]].append(m)
        L.append(f"\n**{pl}: the field by minute** (median of games still alive: zombies / kills per min / level / bodies / tallest pile): " + "; ".join(
            f"{t // 60}:00 {np.median([m['z'] for m in ms]):.0f} / {np.median([m['kills'] for m in ms]) / (t / 60):.0f} / "
            f"{np.median([m['level'] for m in ms]):.0f} / {np.median([m['bodies'] for m in ms]):.0f} / {np.median([m['maxPile'] for m in ms]):.0f}"
            f" (n={len(ms)})" for t, ms in sorted(mins.items()) if t in (60, 120, 180, 300, 420, 600, 780, 900)))
    # what the good players take when it is offered
    offered, taken = Counter(), Counter()
    for pl in ["skilled", "expert"]:
        for e in data.get(pl, []):
            for c in e["fun"]["cards"]:
                for k in c["offered"]:
                    offered[k] += 1
                taken[c["took"]] += 1
    if offered:
        rows = sorted(offered, key=lambda k: -taken[k] / offered[k])
        L.append("\n**skilled + expert: taken when offered**: " + ", ".join(f"{k} {pct(taken[k] / offered[k])} (of {offered[k]})" for k in rows))
    return "\n".join(L) + "\n"


def main():
    out = ["# Playtest summary\n"]
    for f in sorted(PT.glob("*.json")):
        out.append(summarise(f.stem, json.loads(f.read_text())))
    (PT / "summary.md").write_text("\n".join(out))
    print("\n".join(out))


if __name__ == "__main__":
    main()
