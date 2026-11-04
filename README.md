# ComfyUI Distributed — API Examples

Minimal, dependency-light Python scripts showing how to drive [ComfyUI](https://github.com/comfyanonymous/ComfyUI) with the [ComfyUI-Distributed](https://github.com/robertvoy/ComfyUI-Distributed) extension **programmatically** — queue jobs over HTTP (`/distributed/queue`), target specific workers, wait for completion and download results. Both scripts also work against a regular (non-distributed) ComfyUI instance.

## What's inside

| File | What it does |
|---|---|
| `generete_image.py` | Text-to-image: queues `qwen_distr.json` (Qwen image workflow), injects your prompt and a fresh seed, waits and downloads the outputs |
| `edit_image.py` | Image editing: uploads a local PNG, syncs it to distributed workers, queues `qwen_image_edit_api.json` (Qwen Image Edit) with your edit prompt |
| `helpers/` | Small reusable client: HTTP/JSON calls, workflow patching by node id, image upload & worker sync, `/history` polling, WebSocket progress |
| `qwen_distr.json`, `qwen_image_edit_api.json` | Example API-format workflows the scripts patch at runtime |

## Install

```bash
pip install -r requirements.txt   # just `requests`-level basics
```

Requirements: a running ComfyUI (default `http://127.0.0.1:8188`), optionally with ComfyUI-Distributed workers configured.

## Usage

Text-to-image:

```bash
python generete_image.py --server http://127.0.0.1:8188 --prompt-text "a red fox in the snow"
# distributed extras:
python generete_image.py --delegate-master --enabled-worker-ids 1,2
```

Edit an image:

```bash
python edit_image.py --prompt-text "make it night time"   # asks to pick a PNG interactively
```

Useful flags (both scripts): `--no-wait` (fire-and-forget), `--wait N` (timeout), `--output-dir`, `--no-download`.

To inspect your distributed config:

```powershell
Invoke-RestMethod http://127.0.0.1:8188/distributed/config | ConvertTo-Json -Depth 20
```

## How it works

The scripts load an API-format workflow JSON, patch node inputs **by node id** (prompt text, seed, image, scale) with class-type validation, POST it to `/distributed/queue`, then poll `/history/{prompt_id}` and download the resulting images.

## Stack

Python 3, ComfyUI HTTP API, ComfyUI-Distributed, Qwen Image / Qwen Image Edit workflows.
