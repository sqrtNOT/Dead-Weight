#!/usr/bin/env python3
"""Build tools/playtest/dw-test.html: an instrumented copy of dead-weight.html for the playtest bot.

The copy differs from the real game in three ways:
  * setting window.__manual = true stops the game's own loop from advancing, so a script can step it
    (and fast-forward) by calling __DW.update(dt) directly;
  * window.__DW exposes the game's internals (state, update, newGame, spawnBoss, ...);
  * the playtest scripts in this folder are loaded after the game.

With --tag-damage it also tags every source of player damage for dmglog.js.

Usage (from anywhere):
    python3 tools/playtest/build_test.py [--tag-damage]
then serve this folder and open dw-test.html (see tools/playtest/README.md).
"""
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
GAME = HERE.parent.parent / "dead-weight.html"
OUT = HERE / "dw-test.html"

# Internals the playtest scripts use. Names missing from the current game are skipped, so the
# build keeps working as the game changes.
EXPOSE = [
    "update", "newGame", "pickUpgrade", "spawnBoss", "pileAt", "cdAFor", "makeZ", "addCorpse",
    "pushPile", "plowPile", "settlePiles", "scanPiles", "flushPiles", "invalidatePiles",
    "shockCone", "golemCount", "releaseAll", "castMissile", "throwBody", "gibs",
]
GETTERS = {"G": "G", "state": "state", "pile": "pile", "keys": "[...keys]"}
PLAIN = ["input", "CLASSES", "UPG"]

DAMAGE_TAGS = [
    ("if(dist<b.r+p.r)damageP(20*dt);",
     "if(dist<b.r+p.r){window.__tag='Conductor (touch)';damageP(20*dt);}"),
    ("function damageP(v){const p=G.p;if(p.inv>0||p.dash>0||p.leap>0)return;p.hp-=v;",
     "function damageP(v){const p=G.p;if(p.inv>0||p.dash>0||p.leap>0)return;p.hp-=v;"
     "if(window.__dmgLog)window.__dmgLog(window.__tag||'other',v,G);window.__tag=null;"),
    ("      damageP(z.dps*dt);", "      window.__tag='zombie: '+z.type;damageP(z.dps*dt);"),
    ("{damageP(e.dmg||12);p.inv=.25;e.life=0;}",
     "{window.__tag=e.c?'spitter acid':'Conductor shot';damageP(e.dmg||12);p.inv=.25;e.life=0;}"),
]


def exists(src, name):
    return re.search(r"(function\s+%s\s*\(|(const|let)\s+%s\s*=)" % (name, name), src) is not None


def main():
    src = GAME.read_text(encoding="utf-8")

    loop = "if(G&&state==='play')update(dt);"
    if src.count(loop) != 1:
        sys.exit("build_test: couldn't find the game loop line; update build_test.py")
    src = src.replace(loop, "if(G&&state==='play'&&!window.__manual)update(dt);")

    parts = [n for n in EXPOSE if exists(src, n)]
    parts += ["get %s(){return %s}" % (k, v) for k, v in GETTERS.items()]
    parts += [n for n in PLAIN if exists(src, n)]
    parts.append("droneCost:()=>1e9")  # legacy hook the bot still references
    tail = "requestAnimationFrame(frame);\n})();"
    if src.count(tail) != 1:
        sys.exit("build_test: couldn't find the end of the game script; update build_test.py")
    src = src.replace(tail, "window.__DW={%s};\n%s" % (",".join(parts), tail))

    if "--tag-damage" in sys.argv:
        for old, new in DAMAGE_TAGS:
            if src.count(old) != 1:
                sys.exit("build_test: damage call site changed, update DAMAGE_TAGS: " + old[:60])
            src = src.replace(old, new)

    # cache-busting query so the browser always loads the current playtest scripts
    scripts = "".join('<script src="%s?v=%d"></script>' % (f, int(time.time()))
                      for f in ("bot.js", "conductor.js", "bossfight.js", "dmglog.js", "crater.js"))
    src = src.rstrip() + "\n" + scripts + "\n"  # after the game's own script, so __DW exists
    OUT.write_text(src, encoding="utf-8")
    print("wrote", OUT.relative_to(HERE.parent.parent), "exposing:", ", ".join(p.split("(")[0] for p in parts))


if __name__ == "__main__":
    main()
