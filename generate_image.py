import argparse
import json
from typing import Any, Dict, Optional

from helpers import (
    http_json,
    load_workflow,
    new_seed,
    normalize_base_url,
    set_node_input_by_id,
    wait_history_and_maybe_download,
)


# Strict mapping for qwen_distr.json
POS_PROMPT_NODE_ID = "75:6"  # CLIPTextEncode (Positive Prompt)
NEG_PROMPT_NODE_ID = "75:7"  # CLIPTextEncode (Negative Prompt)
SEED_NODE_ID = "83"  # DistributedSeed


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Standalone test script: queue qwen_distr.json to ComfyUI (distributed or regular)."
    )
    parser.add_argument(
        "--server",
        default="http://127.0.0.1:8188",
        help="ComfyUI base URL, e.g. http://127.0.0.1:8188",
    )
    parser.add_argument(
        "--workflow",
        default="qwen_distr.json",
        help="Path to qwen_distr.json (prompt dict).",
    )
    parser.add_argument(
        "--delegate-master",
        action="store_true",
        help="If set (distributed mode), request delegate-only master execution.",
    )
    
    # Invoke-RestMethod http://127.0.0.1:8188/distributed/config | ConvertTo-Json -Depth 20
    parser.add_argument(
        "--enabled-worker-ids",
        default="",
        help="Comma-separated worker IDs to participate (distributed mode). Empty means use config-enabled workers.",
    )

    parser.add_argument(
        "--wait",
        type=float,
        default=0.0,
        help="Max seconds to wait for completion. Default 0 = wait until done (no timeout).",
    )
    parser.add_argument(
        "--no-wait",
        action="store_true",
        help="Do not wait for completion; just queue the job and exit.",
    )
    parser.add_argument(
        "--output-dir",
        default="output",
        help="Where to save downloaded images (requires --wait and /history support).",
    )
    parser.add_argument(
        "--no-download",
        action="store_true",
        help="Do not download images to --output-dir (even if --wait is used).",
    )
    parser.add_argument(
        "--prompt-text",
        default=None,
        help="Override positive prompt text. If omitted, the script will ask interactively.",
    )

    args = parser.parse_args()
    base_url = normalize_base_url(args.server)

    prompt = load_workflow(args.workflow)

    # Always set a fresh seed per run (ComfyUI DistributedSeed has a max value).
    set_node_input_by_id(
        prompt,
        node_id=SEED_NODE_ID,
        input_key="seed",
        value=new_seed(),
        expected_class_type="DistributedSeed",
    )

    if args.prompt_text is None:
        try:
            entered = input("Enter prompt (leave blank to keep workflow default): ").strip()
        except EOFError:
            entered = ""
        if entered:
            set_node_input_by_id(
                prompt,
                node_id=POS_PROMPT_NODE_ID,
                input_key="text",
                value=entered,
                expected_class_type="CLIPTextEncode",
            )
    else:
        set_node_input_by_id(
            prompt,
            node_id=POS_PROMPT_NODE_ID,
            input_key="text",
            value=args.prompt_text,
            expected_class_type="CLIPTextEncode",
        )

    url = f"{base_url}/distributed/queue"
    client_id = "standalone-qwen-test"
    payload: Dict[str, Any] = {
        "prompt": prompt,
        "client_id": client_id,
    }
    if args.delegate_master:
        payload["delegate_master"] = True

    enabled = [x.strip() for x in args.enabled_worker_ids.split(",") if x.strip()]
    if enabled:
        payload["enabled_worker_ids"] = enabled

    status, resp = http_json("POST", url, payload=payload, timeout_s=60.0)
    print(f"HTTP {status}: {json.dumps(resp, ensure_ascii=False)}")

    prompt_id = resp.get("prompt_id")
    if prompt_id:
        print(f"prompt_id={prompt_id}")

    if prompt_id and not args.no_wait:
        max_wait_s: Optional[float] = args.wait if args.wait and args.wait > 0 else None
        wait_history_and_maybe_download(
            base_url,
            client_id,
            prompt_id,
            max_wait_s=max_wait_s,
            output_dir=args.output_dir,
            download=(not args.no_download),
        )

    if args.no_wait:
        print("Done. Job queued; not waiting for completion.")
    elif args.no_download:
        print("Done. Completed, but download disabled.")
    else:
        print(f"Done. Images (if any) downloaded to: {args.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
