import argparse
import json
import os
import random
import time
from typing import Any, Dict, Optional

from helpers import (
    http_json,
    load_workflow,
    new_seed,
    normalize_base_url,
    select_png_file,
    set_node_input_by_id,
    sync_image_to_workers,
    upload_image_to_comfy,
    wait_history_and_maybe_download,
)


# Strict mapping for qwen_image_edit_api.json
LOAD_IMAGE_NODE_ID = "78"  # LoadImage
SCALE_NODE_ID = "115:93"  # ImageScaleToTotalPixels
PROMPT_POS_NODE_ID = "115:111"  # TextEncodeQwenImageEditPlus (positive)
PROMPT_NEG_NODE_ID = "115:110"  # TextEncodeQwenImageEditPlus (negative)
SEED_NODE_ID = "125"  # DistributedSeed
SAVE_NODE_ID = "60"  # SaveImage


def main() -> int:
    parser = argparse.ArgumentParser(description="Standalone: Qwen image edit (distributed/queue)")
    parser.add_argument("--server", default="http://127.0.0.1:8188", help="ComfyUI base URL")
    parser.add_argument(
        "--workflow",
        default="qwen_image_edit_api.json",
        help="Workflow path (API prompt JSON)",
    )
    parser.add_argument(
        "--prompt-text",
        default=None,
        help="Edit prompt text. If omitted, asks interactively.",
    )
    parser.add_argument("--negative", default=None, help="Optional negative prompt")
    parser.add_argument("--output-prefix", default="edit_test", help="SaveImage filename_prefix")
    parser.add_argument("--output-dir", default="output", help="Local folder to download results")
    parser.add_argument("--no-download", action="store_true", help="Don't download result")
    parser.add_argument(
        "--delegate-master",
        action="store_true",
        help="Request delegate-only master execution (distributed mode).",
    )
    parser.add_argument(
        "--enabled-worker-ids",
        default="",
        help="Comma-separated worker IDs to participate.",
    )
    parser.add_argument(
        "--no-sync-workers",
        action="store_true",
        help="Do not upload input image to workers.",
    )
    parser.add_argument(
        "--wait",
        type=float,
        default=0.0,
        help="Max seconds to wait. Default 0 = wait until done.",
    )
    parser.add_argument("--no-wait", action="store_true", help="Queue and exit without waiting")

    args = parser.parse_args()
    base_url = normalize_base_url(args.server)

    workflow = load_workflow(args.workflow)

    # Some ComfyUI/worker versions require this input for ImageScaleToTotalPixels.
    # Strict mapping by node id.
    set_node_input_by_id(
        workflow,
        node_id=SCALE_NODE_ID,
        input_key="resolution_steps",
        value=8,
        expected_class_type="ImageScaleToTotalPixels",
    )

    if args.prompt_text is None:
        try:
            entered = input("Enter edit prompt: ").strip()
        except EOFError:
            entered = ""
        if not entered:
            raise RuntimeError("Prompt is required")
        prompt_text = entered
    else:
        prompt_text = args.prompt_text

    local_image_path = select_png_file(initial_dir=args.output_dir)
    if not local_image_path:
        print("Cancelled.")
        return 1
    if not local_image_path.lower().endswith(".png"):
        raise RuntimeError("Please select a .png file")
    if not os.path.exists(local_image_path):
        raise FileNotFoundError(local_image_path)

    input_filename = upload_image_to_comfy(base_url, local_image_path)
    print(f"[OK] Uploaded image as: {input_filename}")

    # Strict mapping
    set_node_input_by_id(
        workflow,
        node_id=LOAD_IMAGE_NODE_ID,
        input_key="image",
        value=input_filename,
        expected_class_type="LoadImage",
    )

    set_node_input_by_id(
        workflow,
        node_id=PROMPT_POS_NODE_ID,
        input_key="prompt",
        value=prompt_text,
        expected_class_type="TextEncodeQwenImageEditPlus",
    )

    if args.negative is not None:
        set_node_input_by_id(
            workflow,
            node_id=PROMPT_NEG_NODE_ID,
            input_key="prompt",
            value=args.negative,
            expected_class_type="TextEncodeQwenImageEditPlus",
        )

    out_prefix = f"{args.output_prefix}_{int(time.time())}"
    set_node_input_by_id(
        workflow,
        node_id=SAVE_NODE_ID,
        input_key="filename_prefix",
        value=out_prefix,
        expected_class_type="SaveImage",
    )

    set_node_input_by_id(
        workflow,
        node_id=SEED_NODE_ID,
        input_key="seed",
        value=new_seed(),
        expected_class_type="DistributedSeed",
    )

    enabled_ids = [x.strip() for x in args.enabled_worker_ids.split(",") if x.strip()]
    enabled_ids_or_none = enabled_ids if enabled_ids else None

    if not args.no_sync_workers:
        sync_image_to_workers(
            base_url,
            local_path=local_image_path,
            comfy_input_filename=input_filename,
            enabled_worker_ids=enabled_ids_or_none,
        )

    client_id = "standalone-qwen-edit"

    url = f"{base_url}/distributed/queue"
    payload: Dict[str, Any] = {"prompt": workflow, "client_id": client_id}
    if enabled_ids_or_none is not None:
        payload["enabled_worker_ids"] = enabled_ids_or_none
    if args.delegate_master:
        payload["delegate_master"] = True
    status, resp = http_json("POST", url, payload=payload, timeout_s=90.0)

    print(f"HTTP {status}: {json.dumps(resp, ensure_ascii=False)}")
    prompt_id = resp.get("prompt_id") or resp.get("prompt")
    if not prompt_id:
        raise RuntimeError(f"No prompt_id in response: {resp}")
    print(f"prompt_id={prompt_id}")

    if args.no_wait:
        print("Done. Job queued; not waiting.")
        return 0

    max_wait_s = args.wait if args.wait and args.wait > 0 else None

    wait_history_and_maybe_download(
        base_url,
        client_id,
        str(prompt_id),
        max_wait_s=max_wait_s,
        output_dir=args.output_dir,
        download=(not args.no_download),
    )

    if args.no_download:
        print("Done. Completed, download disabled.")
    else:
        print(f"Done. Images (if any) downloaded to: {args.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
