import hashlib
import json
import uuid
from datetime import datetime


def new_run_id() -> str:
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    return f"{ts}-{uuid.uuid4().hex[:6]}"


def segment_id(index: int) -> str:
    return f"seg_{index:05d}"


def speaker_id(index: int) -> str:
    return f"spk_{index:03d}"


def utterance_id(index: int) -> str:
    return f"utt_{index:06d}"


def canonical_json(data) -> str:
    if hasattr(data, "model_dump"):
        data = data.model_dump(mode="json")
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def content_hash(data) -> str:
    return hashlib.sha256(canonical_json(data).encode("utf-8")).hexdigest()
