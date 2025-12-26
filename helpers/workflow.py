import json
import random
from typing import Any, Dict, Optional


# Ограничение ComfyUI для DistributedSeed
SEED_MAX = (1 << 50) - 1


def load_workflow(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError("Workflow JSON must be an object")
    return data


def set_clip_text(
    workflow: Dict[str, Any],
    *,
    positive: Optional[str] = None,
    negative: Optional[str] = None,
) -> None:
    """Update CLIPTextEncode text fields in a ComfyUI workflow.

    Tries to find nodes by their _meta.title containing 'Positive'/'Negative'.
    Falls back to first/second CLIPTextEncode nodes with a 'text' input.
    """

    candidates: list[tuple[str, Dict[str, Any], str]] = []
    for node_id, node in workflow.items():
        if not isinstance(node, dict):
            continue
        if node.get("class_type") != "CLIPTextEncode":
            continue
        inputs = node.get("inputs")
        if not isinstance(inputs, dict) or "text" not in inputs:
            continue
        title = ""
        meta = node.get("_meta")
        if isinstance(meta, dict) and isinstance(meta.get("title"), str):
            title = meta["title"]
        candidates.append((node_id, node, title))

    if not candidates:
        raise RuntimeError("No CLIPTextEncode nodes with a 'text' input found in workflow")

    def classify(title: str) -> str:
        t = title.lower()
        if "negative" in t:
            return "negative"
        if "positive" in t:
            return "positive"
        return "unknown"

    pos_nodes = [n for n in candidates if classify(n[2]) == "positive"]
    neg_nodes = [n for n in candidates if classify(n[2]) == "negative"]
    unknown_nodes = [n for n in candidates if classify(n[2]) == "unknown"]

    if positive is not None:
        target = pos_nodes[0] if pos_nodes else (unknown_nodes[0] if unknown_nodes else candidates[0])
        target[1]["inputs"]["text"] = positive

    if negative is not None:
        if neg_nodes:
            target = neg_nodes[0]
        else:
            remaining = [n for n in (unknown_nodes + candidates) if n not in pos_nodes]
            target = remaining[0] if remaining else candidates[-1]
        target[1]["inputs"]["text"] = negative


def set_node_input_string(workflow: Dict[str, Any], *, class_type: str, input_key: str, value: str) -> bool:
    for _node_id, node in workflow.items():
        if not isinstance(node, dict):
            continue
        if node.get("class_type") != class_type:
            continue
        inputs = node.get("inputs")
        if not isinstance(inputs, dict):
            continue
        if input_key not in inputs:
            continue
        inputs[input_key] = value
        return True
    return False


def ensure_node_input(workflow: Dict[str, Any], *, class_type: str, input_key: str, default_value: Any) -> int:
    """Ensure a node input exists; set it only when missing.

    Returns number of patched nodes.
    """
    patched = 0
    for _node_id, node in workflow.items():
        if not isinstance(node, dict):
            continue
        if node.get("class_type") != class_type:
            continue
        inputs = node.get("inputs")
        if not isinstance(inputs, dict):
            continue
        if input_key in inputs:
            continue
        inputs[input_key] = default_value
        patched += 1
    return patched


def get_node_by_id(workflow: Dict[str, Any], node_id: str) -> Dict[str, Any]:
    node = workflow.get(str(node_id))
    if not isinstance(node, dict):
        raise KeyError(f"Node id not found in workflow: {node_id}")
    return node


def set_node_input_by_id(
    workflow: Dict[str, Any],
    *,
    node_id: str,
    input_key: str,
    value: Any,
    expected_class_type: Optional[str] = None,
) -> None:
    node = get_node_by_id(workflow, str(node_id))
    if expected_class_type is not None:
        actual = node.get("class_type")
        if actual != expected_class_type:
            raise RuntimeError(
                f"Node {node_id} class_type mismatch: expected {expected_class_type}, got {actual}"
            )
    inputs = node.get("inputs")
    if not isinstance(inputs, dict):
        raise RuntimeError(f"Node {node_id} has no inputs dict")
    inputs[input_key] = value


def set_distributed_seed(workflow: Dict[str, Any], seed: int) -> None:
    for _node_id, node in workflow.items():
        if not isinstance(node, dict):
            continue
        if node.get("class_type") != "DistributedSeed":
            continue
        inputs = node.get("inputs")
        if isinstance(inputs, dict) and "seed" in inputs:
            inputs["seed"] = int(seed)


def new_seed() -> int:
    return random.randint(1, SEED_MAX)
