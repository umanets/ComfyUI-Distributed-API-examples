import os
import time
import urllib.parse
import urllib.request
from typing import Any, Dict, Optional

from .http import http_json
from .ws import wait_for_completion_ws


def _extract_history_outputs(history_payload: Dict[str, Any], prompt_id: str) -> Dict[str, Any]:
    """Normalize ComfyUI /history response to the inner prompt_id object."""
    if prompt_id in history_payload and isinstance(history_payload[prompt_id], dict):
        return history_payload[prompt_id]
    return history_payload


def _iter_images_from_history(history_payload: Dict[str, Any], prompt_id: str) -> list[Dict[str, str]]:
    inner = _extract_history_outputs(history_payload, prompt_id)
    outputs = inner.get("outputs") if isinstance(inner, dict) else None
    if not isinstance(outputs, dict):
        return []

    found: list[Dict[str, str]] = []
    for _node_id, node_out in outputs.items():
        if not isinstance(node_out, dict):
            continue
        images = node_out.get("images")
        if not isinstance(images, list):
            continue
        for img in images:
            if not isinstance(img, dict):
                continue
            filename = img.get("filename")
            if not isinstance(filename, str) or not filename:
                continue
            subfolder = img.get("subfolder")
            img_type = img.get("type")
            found.append(
                {
                    "filename": filename,
                    "subfolder": subfolder if isinstance(subfolder, str) else "",
                    "type": img_type if isinstance(img_type, str) else "output",
                }
            )
    return found


def download_history_images(
    base_url: str,
    prompt_id: str,
    history_payload: Dict[str, Any],
    output_dir: str,
) -> list[str]:
    images = _iter_images_from_history(history_payload, prompt_id)
    if not images:
        return []

    os.makedirs(output_dir, exist_ok=True)

    saved: list[str] = []
    for img in images:
        query = urllib.parse.urlencode(
            {
                "filename": img["filename"],
                "subfolder": img.get("subfolder", ""),
                "type": img.get("type", "output"),
            }
        )
        view_url = f"{base_url}/view?{query}"

        base_name = os.path.basename(img["filename"]) or "image"
        local_name = f"{prompt_id}_{base_name}"
        local_path = os.path.join(output_dir, local_name)

        if os.path.exists(local_path):
            root, ext = os.path.splitext(local_name)
            i = 1
            while True:
                candidate = os.path.join(output_dir, f"{root}_{i}{ext}")
                if not os.path.exists(candidate):
                    local_path = candidate
                    break
                i += 1

        urllib.request.urlretrieve(view_url, local_path)
        saved.append(local_path)

    return saved


def try_poll_history(base_url: str, prompt_id: str, timeout_s: float) -> Optional[Dict[str, Any]]:
    """Best-effort polling of ComfyUI history API.

    ComfyUI обычно имеет GET /history/{prompt_id}. Если эндпойнт отсутствует,
    вернём None без ошибки.
    """
    history_url = f"{base_url}/history/{prompt_id}"
    deadline = time.time() + timeout_s

    last_error: Optional[str] = None
    while time.time() < deadline:
        try:
            status, payload = http_json("GET", history_url, payload=None, timeout_s=10.0)
            if status == 200 and isinstance(payload, dict) and payload:
                return payload
        except Exception as e:
            last_error = str(e)
            if "HTTP 404" in last_error:
                return None

        time.sleep(2.0)

    if last_error:
        print(f"[warn] History polling ended: {last_error}")
    return None


def wait_for_history_ready(
    base_url: str,
    prompt_id: str,
    *,
    max_wait_s: Optional[float],
) -> Optional[Dict[str, Any]]:
    """Fallback wait: poll /history until the prompt appears with outputs."""
    history_url = f"{base_url}/history/{prompt_id}"
    start = time.time()
    while True:
        if max_wait_s is not None and max_wait_s > 0 and (time.time() - start) > max_wait_s:
            print(f"[warn] Max wait exceeded ({max_wait_s}s) while polling history.")
            return None

        try:
            status, payload = http_json("GET", history_url, payload=None, timeout_s=10.0)
            if status == 200 and isinstance(payload, dict) and payload:
                images = _iter_images_from_history(payload, prompt_id)
                if images:
                    return payload

                inner = _extract_history_outputs(payload, prompt_id)
                if isinstance(inner, dict) and inner:
                    return payload
        except Exception:
            pass

        time.sleep(1.5)


def wait_history_and_maybe_download(
    base_url: str,
    client_id: str,
    prompt_id: str,
    *,
    max_wait_s: Optional[float],
    output_dir: str,
    download: bool,
) -> Optional[list[str]]:
    """Wait for job completion and optionally download images.

    Keeps the same console behavior as the inline script:
    - prefers WebSocket completion
    - falls back to /history polling
    - prints warnings and download summary
    """

    ws_ok = False
    try:
        ws_ok = wait_for_completion_ws(base_url, client_id, prompt_id, max_wait_s=max_wait_s)
    except Exception as e:
        print(f"[warn] WebSocket wait failed, falling back to /history polling: {e}")

    history = (
        wait_for_history_ready(base_url, prompt_id, max_wait_s=max_wait_s)
        if (not ws_ok)
        else try_poll_history(base_url, prompt_id, timeout_s=max_wait_s or 10.0)
    )

    if history is None:
        print("No /history/{prompt_id} available (or no data). Watch ComfyUI UI/logs for completion.")
        return None

    if not download:
        return []

    saved = download_history_images(base_url, prompt_id, history, output_dir)
    if saved:
        print(f"Saved {len(saved)} image(s) to: {output_dir}")
    return saved
