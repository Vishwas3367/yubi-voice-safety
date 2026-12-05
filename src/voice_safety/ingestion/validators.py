from __future__ import annotations

import hashlib
import json

from voice_safety.api.schemas import CallIngest


def payload_hash(payload: CallIngest) -> str:
    canonical = payload.model_dump(mode="json")
    blob = json.dumps(canonical, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()
