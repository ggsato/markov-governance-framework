from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class Violation:
    code: str
    severity: int = 2
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class MissingField:
    path: str
    prompt: str
    type: str
    required: bool = True
    enum: Optional[list[str]] = None
    validator: Optional[str] = None


@dataclass
class EvidenceRefs:
    context_snapshot_ref: Optional[str] = None
    execution_record_refs: list[str] = field(default_factory=list)


@dataclass
class NodeState:
    # Core
    state_id: str
    task_type: Optional[str] = None
    input_text: str = ""

    # Sufficient statistics
    working_memory: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)

    # Governance signals
    violations: list[Violation] = field(default_factory=list)
    missing_fields: list[MissingField] = field(default_factory=list)
    return_to: Optional[str] = None
    counters: dict[str, int] = field(default_factory=lambda: {"clarify_attempts": 0, "node_visits": 0})

    # Evidence
    evidence_refs: EvidenceRefs = field(default_factory=EvidenceRefs)

    # Extension
    ext: dict[str, Any] = field(default_factory=dict)


VIOLATION_CODES = {
    "V_MISSING_FIELDS",
    "V_TASK_UNCLASSIFIED",
    "V_AMBIGUOUS_OPERATION",
    "V_CLASSIFICATION_UNCERTAIN",
    "V_AWAITING_USER",
    "V_METADATA_INVALID",
    "V_POLICY_BLOCK",
    "V_SPEC_CHANGE_REQUIRED",
    "V_CONTRACT_MISMATCH",
    "V_CONTRACT_GROUNDING_MISSING",
    "V_EXECUTION_ERROR",
    "V_LLM_RUNTIME_UNAVAILABLE",
    "V_USER_EXIT",
    "V_UNRECOVERABLE",
}
