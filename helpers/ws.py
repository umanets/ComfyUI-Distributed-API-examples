import json
import urllib.parse
from typing import Optional

try:
    import websocket  # websocket-client
except Exception:  # pragma: no cover
    websocket = None


def _build_ws_url(base_url: str, client_id: str) -> str:
    parsed = urllib.parse.urlparse(base_url)
    if not parsed.scheme or not parsed.netloc:
        raise ValueError(f"Invalid base_url: {base_url}")

    scheme = "wss" if parsed.scheme == "https" else "ws"
    query = urllib.parse.urlencode({"clientId": client_id})
    return f"{scheme}://{parsed.netloc}/ws?{query}"


def wait_for_completion_ws(
    base_url: str,
    client_id: str,
    prompt_id: str,
    *,
    max_wait_s: Optional[float],
) -> bool:
    """Wait for completion using ComfyUI WebSocket events.

    Completion is detected when we receive:
      {"type":"executing","data":{"node":null,"prompt_id":<prompt_id>}}
    """
    if websocket is None:
        raise RuntimeError("websocket-client is not available")

    ws_url = _build_ws_url(base_url, client_id)
    print(f"WebSocket: {ws_url}")

    ws = websocket.WebSocket()
    ws.connect(ws_url)
    print("  [OK] Connected. Waiting for completion...")

    import time

    start = time.time()
    try:
        while True:
            if max_wait_s is not None and max_wait_s > 0 and (time.time() - start) > max_wait_s:
                print(f"\n[warn] Max wait exceeded ({max_wait_s}s).")
                return False

            out = ws.recv()
            if not isinstance(out, str):
                continue
            try:
                msg = json.loads(out)
            except Exception:
                continue

            if msg.get("type") != "executing":
                continue

            data = msg.get("data")
            if not isinstance(data, dict):
                continue

            if data.get("prompt_id") != prompt_id:
                continue

            node = data.get("node")
            if node is None:
                print(f"\n  [OK] Job {prompt_id} completed")
                return True
            print(f"\r  Executing node: {node}...", end="")
    finally:
        try:
            ws.close()
        except Exception:
            pass
        print("\n  [OK] WebSocket closed")
