from __future__ import annotations

import hashlib
import json
from pathlib import Path

from schemas import Artifact

STATE_DIR = Path(__file__).parent / "state" / "artifacts"
STATE_DIR.mkdir(parents=True, exist_ok=True)


class ArtifactStore:
    def put(self, blob: bytes, *, content_type: str, source: str, descriptor: str) -> str:
        hex16 = hashlib.sha256(blob).hexdigest()[:16]
        art_id = f"art:{hex16}"
        bin_path = STATE_DIR / f"{hex16}.bin"
        if bin_path.exists():
            return art_id
        bin_path.write_bytes(blob)
        meta = Artifact(
            art_id=art_id,
            content_type=content_type,
            size_bytes=len(blob),
            source=source,
            descriptor=descriptor,
        )
        (STATE_DIR / f"{hex16}.json").write_text(
            meta.model_dump_json(indent=2), encoding="utf-8"
        )
        return art_id

    def get_bytes(self, artifact_id: str) -> bytes:
        hex16 = artifact_id.removeprefix("art:")
        return (STATE_DIR / f"{hex16}.bin").read_bytes()

    def get_meta(self, artifact_id: str) -> Artifact:
        hex16 = artifact_id.removeprefix("art:")
        data = json.loads((STATE_DIR / f"{hex16}.json").read_text(encoding="utf-8"))
        return Artifact(**data)

    def exists(self, artifact_id: str) -> bool:
        hex16 = artifact_id.removeprefix("art:")
        return (STATE_DIR / f"{hex16}.bin").exists()


# Module-level singleton used by action.py and agent6.py
artifacts = ArtifactStore()
