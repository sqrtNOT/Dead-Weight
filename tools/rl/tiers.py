"""Pick skill-tier checkpoints from evaluation results and write a frustration report.

    .venv/bin/python tools/rl/tiers.py                 # every pilot with an eval.json (latest run each)
    .venv/bin/python tools/rl/tiers.py witch --run smoke

Tiers are chosen by how well checkpoints actually play, not by how long they trained: the expert is the
checkpoint with the best median survival, and each lower tier is the checkpoint whose median survival is
closest to a point between random play (0) and the expert (1) (see TIERS). For every tier the report shows where runs end and how
each boss encounter goes, which is the "how frustrating is this for a player like that" view.

Writes runs/<pilot>/<run>/tiers.json and runs/report.md.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dwenv import PILOTS  # noqa: E402
from evaluate import RUNS, find_run  # noqa: E402

# tier name -> target median survival, from random play (0) to the expert (1)
TIERS = {"novice": 0.25, "casual": 0.5, "skilled": 0.75, "expert": 1.0}
NAMES = {"mecha": "Kaiden (mecha)", "witch": "Stella Nox (witch)", "ninja": "Kagero (ninja)", "eng": "Dr. Hoshino (scientist)"}


def boss_label(b: dict) -> str:
    """'2:00 Juggernaut', '4:00 Conductor', '6:00 stampede x2' ... from an encounter record."""
    m = int(round(b["t"] / 60))
    if b["type"] == "con":
        return f"{m}:00 Conductor"
    if b["type"] == "wake":
        return f"{m}:00 The Wake"
    if b["type"] == "lord":
        return f"{int(b['t'] // 60)}:{int(b['t'] % 60):02d} Horde Lord"
    return f"{m}:00 Juggernaut" if b.get("n", 1) == 1 else f"{m}:00 stampede x{b['n']}"


def summarize(eps: list[dict]) -> dict:
    surv = [e["t"] for e in eps]
    deaths: dict[str, int] = {}
    encounters: dict[str, dict] = {}
    for e in eps:
        for b in e["bosses"]:
            s = encounters.setdefault(boss_label(b), {"reached": 0, "won": 0, "died": 0, "ttk": []})
            s["reached"] += 1
            if b["result"] == "won":
                s["won"] += 1
                s["ttk"].append(b["ttk"])
            elif b["result"] == "died":
                s["died"] += 1
        where = None
        if e["died"]:
            # bosses alive at death, newest last: the run ends "at" the newest one
            up = [b for b in e["bosses"] if b["result"] == "died"]
            if up:
                where = "at the " + boss_label(up[-1]) + (" with older bosses still up" if len(up) > 1 else "")
            else:
                nxt = 120 * (int(e["t"] // 120) + 1)
                where = f"before {nxt // 60}:00"
        elif not e.get("won"):
            up = any(b["result"] == "alive" for b in e["bosses"])
            where = f"outlasted the {int(e['t'] // 60)}:00 cap" + (" with bosses still up" if up else "")
        if where:
            deaths[where] = deaths.get(where, 0) + 1
    n = len(eps)
    return {
        "episodes": n,
        "survival_median": median(surv), "survival_min": min(surv), "survival_max": max(surv),
        "level_median": median(e["level"] for e in eps),
        "died": sum(e["died"] for e in eps) / n,
        "won": sum(bool(e.get("won")) for e in eps) / n,
        "deaths": {k: v / n for k, v in sorted(deaths.items(), key=lambda kv: -kv[1])},
        "bosses": {k: {"reached": v["reached"] / n, "won_of_reached": v["won"] / max(1, v["reached"]),
                       "ttk_median": median(v["ttk"]) if v["ttk"] else None}
                   for k, v in sorted(encounters.items(), key=lambda kv: int(kv[0].split(":")[0]))},
    }


def pick_tiers(entries: dict) -> dict:
    ckpts = {k: v for k, v in entries.items() if v["name"].startswith("step_")}
    if not ckpts:
        return {}
    summ = {k: summarize(v["episodes"]) for k, v in ckpts.items()}
    best = max(summ, key=lambda k: summ[k]["survival_median"])
    top = summ[best]["survival_median"]
    rnd = next((v for v in entries.values() if v["name"] == "random"), None)
    floor = summarize(rnd["episodes"])["survival_median"] if rnd else 0.0
    out = {}
    for tier, frac in TIERS.items():
        target = floor + frac * (top - floor)
        k = best if frac >= 1 else min(summ, key=lambda k: abs(summ[k]["survival_median"] - target))
        out[tier] = {"entry": k, "checkpoint": ckpts[k]["name"], "steps": ckpts[k]["steps"], **summ[k]}
    return out


def fmt_row(name: str, s: dict, steps=None) -> str:
    ends = list(s["deaths"].items())[:3] + ([("beat The Wake", s["won"])] if s.get("won") else [])
    deaths = ", ".join(f"{int(round(v * 100))}% {k}" for k, v in ends) or "none"
    trained = f"{steps / 1e6:.1f}M" if steps else "-"
    return (f"| {name} | {trained} | {s['survival_median']:.0f}s ({s['survival_min']:.0f}-{s['survival_max']:.0f}) "
            f"| {s['level_median']:.0f} | {deaths} |")


def report_section(pilot: str, run_dir: Path, entries: dict, tiers: dict) -> str:
    lines = [f"## {NAMES[pilot]}", "", f"Run `{run_dir.relative_to(RUNS.parent)}`.", "",
             "| Player | Trained | Survival (median, range) | Level | Where runs end |", "|---|---|---|---|---|"]
    for base in ("random", "bot"):
        k = next((k for k in entries if entries[k]["name"] == base), None)
        if k:
            lines.append(fmt_row(base + " (baseline)", summarize(entries[k]["episodes"])))
    for tier, s in tiers.items():
        lines.append(fmt_row(tier, s, s["steps"]))
    labels = []
    for s in tiers.values():
        for b in s["bosses"]:
            if b not in labels:
                labels.append(b)
    labels.sort(key=lambda b: int(b.split(":")[0]))
    if labels:
        lines += ["", "Boss encounters (reached / won when reached / median kill time):", "",
                  "| Player | " + " | ".join(labels) + " |", "|---|" + "---|" * len(labels)]
        for tier, s in tiers.items():
            cells = []
            for b in labels:
                v = s["bosses"].get(b)
                cells.append("-" if not v else f"{v['reached'] * 100:.0f}% / {v['won_of_reached'] * 100:.0f}% / "
                             + (f"{v['ttk_median']:.0f}s" if v["ttk_median"] is not None else "-"))
            lines.append(f"| {tier} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pilots", nargs="*", default=[], help="pilots to report (default: all with results)")
    ap.add_argument("--run", default=None, help="run name (only with a single pilot)")
    args = ap.parse_args()
    bad = [p for p in args.pilots if p not in PILOTS]
    if bad:
        raise SystemExit(f"unknown pilot {bad[0]}; choose from {', '.join(PILOTS)}")
    pilots = args.pilots or [p for p in PILOTS if any((RUNS / p).glob("*/eval.json"))]
    sections = []
    for pilot in pilots:
        run_dir = find_run(pilot, args.run)
        path = run_dir / "eval.json"
        if not path.exists():
            print(f"{pilot}: no eval.json in {run_dir}; run evaluate.py first")
            continue
        entries = json.loads(path.read_text())["entries"]
        tiers = pick_tiers(entries)
        (run_dir / "tiers.json").write_text(json.dumps(tiers, indent=1))
        sections.append(report_section(pilot, run_dir, entries, tiers))
        for tier, s in tiers.items():
            print(f"{pilot:>6} {tier:>8}: {s['checkpoint']:<24} median survival {s['survival_median']:.0f}s")
    if sections:
        head = ("# Dead Weight skill tiers\n\nEach tier is a training checkpoint chosen by how it plays: the expert has "
                "the best median survival, and novice, casual and skilled are the checkpoints closest to 25%, 50% and "
                "75% of the way from random play to the expert. All rows play the same seeded games.\n\n")
        (RUNS / "report.md").write_text(head + "\n".join(sections))
        print("wrote", RUNS / "report.md")


if __name__ == "__main__":
    main()
