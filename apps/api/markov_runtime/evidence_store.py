from __future__ import annotations

import json
import os
from dataclasses import asdict
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from typing import Any


def _now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _sha256_file(path: Path) -> str:
    h = sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 128), b""):
            h.update(chunk)
    return "sha256:" + h.hexdigest()


class EvidenceStore:
    def __init__(self, base_dir: str = "evidence") -> None:
        self.base_dir = Path(base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _state_dir(self, state_id: str) -> Path:
        d = self.base_dir / state_id
        d.mkdir(parents=True, exist_ok=True)
        return d

    def put_context_snapshot(self, state_id: str, obj: dict[str, Any]) -> str:
        d = self._state_dir(state_id)
        p = d / "context_snapshot.json"
        with p.open("w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=2)
        return f"file:{p.as_posix()}"

    def put_execution_record(self, state_id: str, idx: int, obj: dict[str, Any]) -> str:
        d = self._state_dir(state_id)
        p = d / f"execution_{idx:03d}.json"
        with p.open("w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=2)
        return f"file:{p.as_posix()}"

    def get(self, ref: str) -> dict[str, Any]:
        if not ref.startswith("file:"):
            raise ValueError("unsupported ref")
        path = Path(ref.removeprefix("file:"))
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)

    def list_by_state(self, state_id: str) -> list[str]:
        d = self._state_dir(state_id)
        refs: list[str] = []
        for p in sorted(d.glob("*.json")):
            refs.append(f"file:{p.as_posix()}")
        return refs

    def build_context_snapshot(
        self,
        project_root: Path,
        project_name: str,
        llm_runtime: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        # Minimal snapshot per audit_schema.md
        specs_dir = project_root / "specs"
        def fp(rel: str) -> str:
            p = project_root / rel
            return _sha256_file(p) if p.exists() else "sha256:missing"

        llm = llm_runtime or {
            "provider": "openai_compatible",
            "model": os.getenv("AI_MODEL", "gpt-4.1-mini"),
            "base_url": "https://api.openai.com/v1",
            "external": True,
        }

        return {
            "schema_version": "1.0",
            "snapshot_id": f"cs_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
            "created_at": _now_iso(),
            "project": {"name": project_name, "stage": os.getenv("STAGE", "dev")},
            "llm": {
                "provider": llm.get("provider", "openai_compatible"),
                "model": llm.get("model", "gpt-4.1-mini"),
                "base_url": llm.get("base_url", "https://api.openai.com/v1"),
                "external": bool(llm.get("external", True)),
            },
            "ai": {
                "model": os.getenv("AI_MODEL", "stub"),
                "temperature": None,
            },
            "governance": {
                "law": {"law": "LAW.md", "law_fingerprint": fp("LAW.md")},
                "spec_commit": "unknown",
                "delta_fingerprint": fp("specs/delta_pack/delta.md"),
                "policy_fingerprint": fp("specs/ops_pack/policy.md"),
                "packs": {
                    "diagram_pack": {"path": "specs/diagram_pack/diagram_pack.md", "fingerprint": fp("specs/diagram_pack/diagram_pack.md")},
                    "contract_pack": {"path": "specs/contract_pack/contract_pack.md", "fingerprint": fp("specs/contract_pack/contract_pack.md")},
                    "spec_pack": {"path": "specs/spec_pack/spec_pack.md", "fingerprint": fp("specs/spec_pack/spec_pack.md")},
                    "ops_pack": {"path": "specs/ops_pack/ops_pack.md", "fingerprint": fp("specs/ops_pack/ops_pack.md")},
                    "delta_pack": {"path": "specs/delta_pack/delta.md", "fingerprint": fp("specs/delta_pack/delta.md")},
                },
                "policy": {"policy_ref": "specs/ops_pack/policy.md", "policy_fingerprint": fp("specs/ops_pack/policy.md")},
            },
            "environment": {
                "app_base_url": None,
                "runtime": "api",
                "toolchain": ["fastapi"],
            },
        }


def as_jsonable(obj: Any) -> Any:
    # Dataclasses to dict
    if hasattr(obj, "__dataclass_fields__"):
        return asdict(obj)
    return obj
