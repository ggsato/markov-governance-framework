from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Literal, Optional

from .evidence_store import EvidenceStore, _now_iso, as_jsonable
from .models import MissingField, NodeState, Violation


NodeType = Literal[
    "Intake",
    "Classify",
    "Clarify",
    "PolicyGate",
    "Execute",
    "Verify",
    "Audit",
    "Fail",
    "Done",
]


def _has(state: NodeState, code: str) -> bool:
    return any(v.code == code for v in state.violations)


class BaseNode:
    node_type: NodeType

    def run(self, state: NodeState) -> NodeState:
        raise NotImplementedError


class IntakeNode(BaseNode):
    node_type = "Intake"

    def run(self, state: NodeState) -> NodeState:
        state.counters["node_visits"] += 1
        # normalize
        state.input_text = (state.input_text or "").strip()
        if not state.input_text:
            state.violations.append(Violation(code="V_UNRECOVERABLE", severity=3, details={"reason": "empty_input"}))
        return state


class ClassifyNode(BaseNode):
    node_type = "Classify"

    def run(self, state: NodeState) -> NodeState:
        state.counters["node_visits"] += 1
        text = state.input_text
        # Very small taxonomy for demo
        if any(k in text for k in ["障害", "バグ", "落ちる", "エラー"]):
            state.task_type = "Incident"
        elif any(k in text for k in ["やって", "実行", "作って", "変更", "追加"]):
            state.task_type = "Request"
        else:
            state.task_type = "Query"
        # clear classification violation
        state.violations = [v for v in state.violations if v.code != "V_TASK_UNCLASSIFIED"]
        if state.task_type is None:
            state.violations.append(Violation(code="V_TASK_UNCLASSIFIED", severity=2, details={}))
        return state


class PolicyGateNode(BaseNode):
    node_type = "PolicyGate"

    def run(self, state: NodeState) -> NodeState:
        state.counters["node_visits"] += 1
        text = state.input_text
        # Demo policy: any mention of delete or prod write is blocked
        if any(k in text for k in ["削除", "消して", "本番", "prod"]):
            state.violations.append(Violation(code="V_POLICY_BLOCK", severity=3, details={"rule": "prohibited_keywords"}))
        return state


class ExecuteNode(BaseNode):
    node_type = "Execute"

    def run(self, state: NodeState) -> NodeState:
        state.counters["node_visits"] += 1
        # If request-like, require a target field for demo
        if state.task_type == "Request" and "target" not in state.working_memory:
            state.missing_fields = [
                MissingField(
                    path="/operation/target",
                    prompt="対象は何ですか",
                    type="string",
                    required=True,
                )
            ]
            state.return_to = "Execute"
            state.violations.append(Violation(code="V_MISSING_FIELDS", severity=2, details={"count": 1}))
            return state

        # Produce a simple answer/result
        if state.task_type == "Query":
            state.working_memory["result"] = "Markov Governance は、答えの再現ではなく統治された状態遷移と証跡の再現性で制御する枠組みです。"
        elif state.task_type == "Incident":
            state.working_memory["result"] = "まず再現手順と影響範囲を揃えます。ログとエラーメッセージが必要です。"
        else:
            state.working_memory["result"] = f"依頼を受領しました。target={state.working_memory.get('target')} を前提に次のステップを提案します。"

        state.metadata["result_type"] = "text"
        return state


class VerifyNode(BaseNode):
    node_type = "Verify"

    def run(self, state: NodeState) -> NodeState:
        state.counters["node_visits"] += 1
        # Demo verify: require result field
        if "result" not in state.working_memory:
            state.violations.append(Violation(code="V_METADATA_INVALID", severity=2, details={"missing": "result"}))
        return state


class ClarifyNode(BaseNode):
    node_type = "Clarify"

    def __init__(self, answer_provider: Callable[[NodeState], dict[str, Any]]):
        self.answer_provider = answer_provider

    def run(self, state: NodeState) -> NodeState:
        state.counters["node_visits"] += 1
        state.counters["clarify_attempts"] = state.counters.get("clarify_attempts", 0) + 1
        answers = self.answer_provider(state)
        # Merge answers into working_memory
        for k, v in answers.items():
            state.working_memory[k] = v
        # Clear missing_fields violations
        state.missing_fields = []
        state.violations = [v for v in state.violations if v.code != "V_MISSING_FIELDS"]
        return state


class AuditNode(BaseNode):
    node_type = "Audit"

    def __init__(self, store: EvidenceStore, project_root: Path):
        self.store = store
        self.project_root = project_root

    def run(self, state: NodeState) -> NodeState:
        state.counters["node_visits"] += 1
        # Context snapshot once
        if not state.evidence_refs.context_snapshot_ref:
            cs = self.store.build_context_snapshot(self.project_root, project_name="markov_governance_demo")
            ref = self.store.put_context_snapshot(state.state_id, cs)
            state.evidence_refs.context_snapshot_ref = ref

        # Execution record for this step
        idx = len(state.evidence_refs.execution_record_refs) + 1
        er = {
            "schema_version": "1.0",
            "execution_id": f"ex_{idx:03d}",
            "created_at": _now_iso(),
            "context_snapshot_id": self.store.get(state.evidence_refs.context_snapshot_ref)["snapshot_id"],
            "node": "Audit",
            "input": {"raw_text": state.input_text},
            "classification": {"intent_type": state.task_type or "Unknown"},
            "plan": [
                "Classify intent",
                "Apply policy gate",
                "Execute node",
                "Verify",
                "Write evidence",
            ],
            "refs": {
                "spec_refs": ["specs/spec_pack/spec_pack.md#1-goal"],
                "contract_refs": ["specs/contract_pack/contract_pack.md#2-runs"],
                "runbook_refs": ["specs/ops_pack/runbooks.md#1-question-runbook"],
            },
            "gate": {
                "status": "ok" if not state.violations else "warn",
                "checks": {
                    "vC": {"missing_fields": len(state.missing_fields)},
                    "vK": {"has_contract": True},
                    "vO": {"evidence_written": True},
                },
            },
            "result": {
                "status": "done" if not state.violations else "warn",
                "summary": state.working_memory.get("result"),
                "violations": [asdict(v) for v in state.violations],
            },
        }
        ref = self.store.put_execution_record(state.state_id, idx, er)
        state.evidence_refs.execution_record_refs.append(ref)
        return state


class Router:
    """Priority-based routing. Matches the v0 priorities from the framework draft."""

    def choose_next(self, state: NodeState, current: NodeType) -> NodeType:
        # Terminal conditions
        if _has(state, "V_UNRECOVERABLE"):
            return "Fail"
        if _has(state, "V_POLICY_BLOCK"):
            return "Fail"
        if _has(state, "V_EXECUTION_ERROR"):
            return "Fail"

        # Clarify has precedence
        if _has(state, "V_MISSING_FIELDS"):
            return "Clarify"

        # Core flow
        if current == "Intake":
            return "Classify"
        if current == "Classify":
            return "PolicyGate"
        if current == "PolicyGate":
            return "Execute"
        if current == "Execute":
            return "Verify"
        if current == "Verify":
            return "Audit"
        if current == "Audit":
            return "Done"

        # Clarify returns
        if current == "Clarify":
            return state.return_to or "Classify"

        return "Done"


class GovernanceRuntime:
    def __init__(
        self,
        store: EvidenceStore,
        project_root: Path,
        clarify_answer_provider: Callable[[NodeState], dict[str, Any]],
    ) -> None:
        self.store = store
        self.project_root = project_root
        self.router = Router()
        self.nodes: dict[NodeType, BaseNode] = {
            "Intake": IntakeNode(),
            "Classify": ClassifyNode(),
            "PolicyGate": PolicyGateNode(),
            "Execute": ExecuteNode(),
            "Verify": VerifyNode(),
            "Clarify": ClarifyNode(clarify_answer_provider),
            "Audit": AuditNode(store, project_root),
        }

    def run_until_done(self, state: NodeState, max_steps: int = 20) -> tuple[NodeState, list[dict[str, Any]], str]:
        trace: list[dict[str, Any]] = []
        current: NodeType = "Intake"
        status: str = "running"

        for step in range(1, max_steps + 1):
            trace.append({"step": step, "node": current})
            if current in ("Done", "Fail"):
                break
            node = self.nodes.get(current)
            if node is None:
                state.violations.append(Violation(code="V_UNRECOVERABLE", severity=3, details={"reason": "unknown_node"}))
                current = "Fail"
                continue

            state = node.run(state)
            # Audit node writes evidence; also write per-step record for other nodes (optional later)

            next_node = self.router.choose_next(state, current)
            if next_node == "Done":
                status = "done"
                trace.append({"step": step + 1, "node": "Done"})
                break
            if next_node == "Fail":
                status = "failed"
                trace.append({"step": step + 1, "node": "Fail"})
                break

            # Clarify status is exposed if we stop on Clarify without answers
            if next_node == "Clarify" and current != "Clarify":
                status = "needs_clarification"

            current = next_node

        return state, trace, status
