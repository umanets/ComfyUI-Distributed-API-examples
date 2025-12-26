from __future__ import annotations

import os
from typing import Any, Dict, Optional

try:
    import requests
except Exception:  # pragma: no cover
    requests = None

from .http import http_json


def upload_image_to_comfy(base_url: str, local_path: str) -> str:
    if requests is None:
        raise RuntimeError("requests is not available; cannot upload images")
    if not os.path.exists(local_path):
        raise FileNotFoundError(local_path)

    filename = os.path.basename(local_path)
    upload_url = f"{base_url}/upload/image"

    with open(local_path, "rb") as f:
        files = {"image": (filename, f, "application/octet-stream")}
        data = {"type": "input", "subfolder": "", "overwrite": "true"}
        resp = requests.post(upload_url, files=files, data=data, timeout=60)
        resp.raise_for_status()
        result = resp.json()

    uploaded_name = result.get("name") or result.get("filename") or filename
    if not isinstance(uploaded_name, str) or not uploaded_name:
        uploaded_name = filename
    return uploaded_name


def get_distributed_config(base_url: str) -> Dict[str, Any]:
    _status, cfg = http_json("GET", f"{base_url}/distributed/config", payload=None, timeout_s=15.0)
    return cfg


def build_worker_base_url(worker: Dict[str, Any]) -> str:
    host = str(worker.get("host") or "").strip()
    port = int(worker.get("port") or 8188)
    wtype = str(worker.get("type") or "")

    if host.startswith("http://") or host.startswith("https://"):
        return host.rstrip("/")

    is_cloud = wtype.lower() == "cloud" or host.endswith(".proxy.runpod.net") or port == 443
    scheme = "https" if is_cloud else "http"
    default_port = 443 if scheme == "https" else 80
    port_part = "" if port == default_port else f":{port}"
    return f"{scheme}://{host}{port_part}".rstrip("/")


def sync_image_to_workers(
    base_url: str,
    *,
    local_path: str,
    comfy_input_filename: str,
    enabled_worker_ids: Optional[list[str]],
) -> None:
    if requests is None:
        print("[warn] requests not available; cannot sync images to workers")
        return

    try:
        cfg = get_distributed_config(base_url)
    except Exception as e:
        print(f"[warn] Could not fetch /distributed/config; skipping worker sync: {e}")
        return

    workers_cfg = cfg.get("workers")
    if not isinstance(workers_cfg, list):
        return

    targets: list[Dict[str, Any]] = []
    for w in workers_cfg:
        if not isinstance(w, dict):
            continue
        wid = str(w.get("id") or "").strip()
        if not wid:
            continue

        if enabled_worker_ids is not None:
            if wid not in enabled_worker_ids:
                continue
        else:
            if not w.get("enabled", False):
                continue

        targets.append(
            {
                "id": wid,
                "name": w.get("name", wid),
                "host": w.get("host"),
                "port": int(w.get("port", w.get("listen_port", 8188)) or 8188),
                "type": w.get("type", "local"),
            }
        )

    if not targets:
        return

    for w in targets:
        url = build_worker_base_url(w)
        try:
            with open(local_path, "rb") as f:
                files = {"image": (comfy_input_filename, f, "application/octet-stream")}
                data = {"type": "input", "subfolder": "", "overwrite": "true"}
                resp = requests.post(f"{url}/upload/image", files=files, data=data, timeout=60)
                resp.raise_for_status()
            print(f"  [OK] Synced input image to worker {w['name']} ({w['id']})")
        except Exception as e:
            print(f"  [WARN] Failed to sync to worker {w['name']} ({w['id']}): {e}")
