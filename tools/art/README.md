# Art pipeline

The game's sprites and ground tile are painted by a local image model (SDXL checkpoints in ComfyUI), cut out with
BiRefNet, packed into one atlas, and embedded in `dead-weight.html` as WebP data URIs, so the game stays a single
file. Until the images load (and in the headless sim, which has no images) the game draws its old flat shapes.

```
guides.py ──► depth guides ──┐
                             ├──► comfy_gen.py ──► work/raw/*.png ──► (pick) ──► picks.json ──► build_atlas.py ──► dead-weight.html
jobs / pass JSON (prompts) ──┘                                                                                  (ART-MAP, ART-SRC, GROUND-SRC)
```

## Steps

1. **Guides.** `python3 tools/art/guides.py tools/art/work/guides` draws a top-down depth map per sprite (white is
   nearest the camera). Every guide faces right (+x), the game's angle 0, so sprites can be turned to any heading.
2. **Generate.** Start ComfyUI (`/mnt/14TBD/ComfyUI/start_comfyui.sh --extra-model-paths-config tools/art/extra_paths.yaml`,
   which points it at the SDXL checkpoints and ControlNets in the reForge models folder), then
   `python3 tools/art/comfy_gen.py <jobs.json> tools/art/work/raw`. Each job is a prompt, an optional depth guide
   (xinsir depth ControlNet) and a candidate count; files that already exist are skipped, so a run resumes.
3. **Pick.** Look over the candidates and list the chosen file per sprite in `picks.json`, with its size in the
   atlas (`px`, longest side; about twice the size it is drawn at) and an optional `rotate` (degrees, counter-
   clockwise) for any that came out facing the wrong way.
4. **Build.** `TMPDIR=tools/art/work/tmp PYTHONPATH=tools/art/work/pylib /mnt/14TBD/ComfyUI/.venv/bin/python tools/art/build_atlas.py tools/art/picks.json`
   removes backgrounds, trims, sizes, packs and embeds. `work/pylib` holds the few packages BiRefNet needs on top of
   ComfyUI's environment (`uv pip install --target tools/art/work/pylib --no-deps timm kornia kornia_rs einops`).
   Run it on the CPU (`HIP_VISIBLE_DEVICES=`) while ComfyUI is busy: two models on the GPU at once crashed ComfyUI.

## What worked

- **Model:** `waiIllustriousSDXL_v150` for characters (clean outlines, follows "from above" far better than base
  SDXL, which draws characters from the front); base `sd_xl_base_1.0` for the ground and the loose gibs.
- **Depth guides at strength ~0.45, ending at 40% of the steps** for anything organic. At 0.75+ the model copies the
  guide's ellipsoids literally: corpses came out as grey mannequins and the Juggernaut as a plastic blob. Hard-surface
  sprites (the mech) are fine at 0.8. Loose guides sometimes turn the subject; fix that with `rotate` in `picks.json`.
- **Gibs** need "isolated single object, game item icon" or the model paints a whole body.
- The magic missile is cut from the user's own rocket artwork (`work/missile_src.webp`), turned nose-down.

`tools/art/work/` (raw generations, guides, logs) is ignored by git.
