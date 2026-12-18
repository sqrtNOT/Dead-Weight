"""Batch txt2img through a running ComfyUI (http://127.0.0.1:8188).

    python3 tools/art/comfy_gen.py jobs.json out_dir

jobs.json is a list of {"name", "prompt", "neg"?, "ckpt"?, "w"?, "h"?, "seed"?, "steps"?, "cfg"?, "n"?}.
Each job writes out_dir/<name>_<k>.png for k in range(n); existing files are skipped, so a run can be resumed.
"""
import json, sys, time, urllib.request, pathlib, random

HOST = "http://127.0.0.1:8188"
DEFAULT_CKPT = "sd_xl_base_1.0.safetensors"
DEFAULT_NEG = "nsfw, text, watermark, signature, logo, blurry, jpeg artifacts, frame, border, ui"


def post(path, data):
    req = urllib.request.Request(HOST + path, json.dumps(data).encode(), {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req))


def get(path):
    return urllib.request.urlopen(HOST + path).read()


def workflow(job, seed):
    ckpt = job.get("ckpt", DEFAULT_CKPT)
    g = {
        "ckpt": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": ckpt}},
        "pos": {"class_type": "CLIPTextEncode", "inputs": {"text": job["prompt"], "clip": ["ckpt", 1]}},
        "neg": {"class_type": "CLIPTextEncode", "inputs": {"text": job.get("neg", DEFAULT_NEG), "clip": ["ckpt", 1]}},
        "lat": {"class_type": "EmptyLatentImage", "inputs": {"width": job.get("w", 1024), "height": job.get("h", 1024), "batch_size": 1}},
        "ks": {"class_type": "KSampler", "inputs": {"model": ["ckpt", 0], "positive": ["pos", 0], "negative": ["neg", 0],
               "latent_image": ["lat", 0], "seed": seed, "steps": job.get("steps", 28), "cfg": job.get("cfg", 6.5),
               "sampler_name": "dpmpp_2m", "scheduler": "karras", "denoise": 1.0}},
        "dec": {"class_type": "VAEDecode", "inputs": {"samples": ["ks", 0], "vae": ["ckpt", 2]}},
    }
    ctl = job.get("control")
    if ctl:
        # a guide image (depth map or edges) pins the pose and the top-down framing
        g["cimg"] = {"class_type": "LoadImage", "inputs": {"image": upload(ctl["image"])}}
        g["cnet"] = {"class_type": "ControlNetLoader", "inputs": {"control_net_name": ctl.get("model", "xinsir_depth_sdxl.safetensors")}}
        g["capply"] = {"class_type": "ControlNetApplyAdvanced", "inputs": {"positive": ["pos", 0], "negative": ["neg", 0],
                       "control_net": ["cnet", 0], "image": ["cimg", 0], "strength": ctl.get("strength", .7),
                       "start_percent": 0.0, "end_percent": ctl.get("end", .6)}}
        g["ks"]["inputs"]["positive"] = ["capply", 0]
        g["ks"]["inputs"]["negative"] = ["capply", 1]
    g.update({
        "save": {"class_type": "SaveImage", "inputs": {"images": ["dec", 0], "filename_prefix": "deadweight/" + job["name"]}},
    })
    return g


_uploaded = {}


def upload(path):
    """Send a local image to ComfyUI's input folder (once per run) and return the name LoadImage wants."""
    if path in _uploaded:
        return _uploaded[path]
    p = pathlib.Path(path)
    boundary = "----dwart" + str(random.randrange(1 << 30))
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"{p.name}\"\r\n"
            f"Content-Type: image/png\r\n\r\n").encode() + p.read_bytes() + \
           (f"\r\n--{boundary}\r\nContent-Disposition: form-data; name=\"overwrite\"\r\n\r\ntrue\r\n--{boundary}--\r\n").encode()
    req = urllib.request.Request(HOST + "/upload/image", body, {"Content-Type": f"multipart/form-data; boundary={boundary}"})
    _uploaded[path] = json.load(urllib.request.urlopen(req))["name"]
    return _uploaded[path]


def run(jobs, out):
    out = pathlib.Path(out)
    out.mkdir(parents=True, exist_ok=True)
    pending = []
    for job in jobs:
        for k in range(job.get("n", 1)):
            dest = out / f"{job['name']}_{k}.png"
            if dest.exists():
                continue
            seed = job.get("seed", random.randrange(2**31)) + k
            pid = post("/prompt", {"prompt": workflow(job, seed)})["prompt_id"]
            pending.append((pid, dest, seed))
    while pending:
        time.sleep(2)
        still = []
        for pid, dest, seed in pending:
            h = json.loads(get(f"/history/{pid}"))
            if pid not in h:
                still.append((pid, dest, seed))
                continue
            st = h[pid].get("status", {})
            if st.get("status_str") == "error":
                print("FAILED", dest.name, json.dumps(st)[:400], flush=True)
                continue
            for node in h[pid]["outputs"].values():
                for im in node.get("images", []):
                    q = f"/view?filename={im['filename']}&subfolder={im['subfolder']}&type={im['type']}"
                    dest.write_bytes(get(q))
                    print("saved", dest, "seed", seed, flush=True)
        pending = still


if __name__ == "__main__":
    run(json.load(open(sys.argv[1])), sys.argv[2])
