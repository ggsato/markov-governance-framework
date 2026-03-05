from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
import re
from typing import Any, Callable, Literal, Optional

from .llm import LLMClient, LLMConfig, LLMRateLimitError, LLMTransientError

from .evidence_store import EvidenceStore, _now_iso, as_jsonable
from .models import MissingField, NodeState, Violation


NodeType = Literal[
    "Intake",
    "Classify",
    "FeasibilityCheck",
    "Clarify",
    "PolicyGate",
    "Execute",
    "Verify",
    "Audit",
    "Fail",
    "Done",
]

PACK_TO_PATH: dict[str, str] = {
    "spec_pack": "specs/spec_pack/spec_pack.md",
    "diagram_pack": "specs/diagram_pack/diagram_pack.md",
    "contract_pack": "specs/contract_pack/contract_pack.md",
    "ops_pack": "specs/ops_pack/ops_pack.md",
}


def _has(state: NodeState, code: str) -> bool:
    return any(v.code == code for v in state.violations)


def _parse_confirm(value: Any) -> Optional[bool]:
    if isinstance(value, bool):
        return value
    if not isinstance(value, str):
        return None
    v = value.strip().lower()
    if v in {"y", "yes", "true", "1", "ok", "はい", "承認", "実行"}:
        return True
    if v in {"n", "no", "false", "0", "いいえ", "キャンセル", "違う"}:
        return False
    return None


def _route_referenced_packs(intent_type: str, request_kind: Optional[str]) -> list[str]:
    if intent_type == "Query":
        return ["spec_pack", "diagram_pack"]
    if intent_type == "Request" and request_kind == "action":
        return ["contract_pack", "spec_pack", "diagram_pack"]
    if intent_type == "Request":
        return ["spec_pack", "diagram_pack"]
    if intent_type == "Incident":
        return ["ops_pack", "contract_pack", "spec_pack"]
    if intent_type == "Command":
        return ["contract_pack", "spec_pack"]
    return ["spec_pack", "diagram_pack"]


def _slugify_heading(title: str) -> str:
    t = title.strip().lower()
    t = re.sub(r"[^\w\-ぁ-んァ-ン一-龠 ]+", "", t)
    t = re.sub(r"\s+", "-", t).strip("-")
    return t or "section"


def _query_terms(text: str) -> list[str]:
    terms = re.findall(r"[A-Za-z0-9_]{2,}|[ぁ-んァ-ン一-龠ー]{2,}", text.lower())
    # Keep order while removing duplicates.
    uniq: list[str] = []
    seen = set()
    for t in terms:
        if t in seen:
            continue
        seen.add(t)
        uniq.append(t)
    return uniq


def _build_spec_refs(project_root: Path, referenced_packs: list[str], query_text: str, limit: int = 6) -> list[str]:
    candidates: list[tuple[int, str]] = []
    terms = _query_terms(query_text)
    for pack in referenced_packs:
        rel = PACK_TO_PATH.get(pack)
        if not rel:
            continue
        path = project_root / rel
        if not path.exists():
            continue
        lines = path.read_text(encoding="utf-8").splitlines()
        for idx, line in enumerate(lines):
            stripped = line.strip()
            if not stripped.startswith("#"):
                continue
            heading = stripped.lstrip("#").strip()
            if not heading:
                continue
            anchor = _slugify_heading(heading)
            ref = f"{rel}#{anchor}"
            chunk = " ".join(lines[idx : min(len(lines), idx + 8)]).lower()
            score = 1  # keep heading refs even if no direct match
            if terms:
                score += sum(3 for term in terms if term in heading.lower())
                score += sum(1 for term in terms if term in chunk)
            candidates.append((score, ref))

    if not candidates:
        return []
    top = sorted(candidates, key=lambda x: x[0], reverse=True)
    refs: list[str] = []
    for _, ref in top:
        if ref in refs:
            continue
        refs.append(ref)
        if len(refs) >= limit:
            break
    return refs


def _ensure_context_snapshot(state: NodeState, store: EvidenceStore, project_root: Path) -> dict[str, Any]:
    if not state.evidence_refs.context_snapshot_ref:
        cs = store.build_context_snapshot(project_root, project_name="markov_governance_demo")
        state.evidence_refs.context_snapshot_ref = store.put_context_snapshot(state.state_id, cs)
        return cs
    return store.get(state.evidence_refs.context_snapshot_ref)


def _append_execution_record(
    *,
    state: NodeState,
    store: EvidenceStore,
    project_root: Path,
    node: str,
    plan: list[str],
    refs: dict[str, Any],
    result: dict[str, Any],
) -> None:
    context = _ensure_context_snapshot(state, store, project_root)
    idx = len(state.evidence_refs.execution_record_refs) + 1
    er = {
        "schema_version": "1.0",
        "execution_id": f"ex_{idx:03d}",
        "created_at": _now_iso(),
        "context_snapshot_id": context["snapshot_id"],
        "node": node,
        "input": {"raw_text": state.input_text},
        "classification": {"intent_type": state.task_type or "Unknown"},
        "plan": plan,
        "refs": refs,
        "gate": {
            "status": "pass" if not state.violations else "warn",
            "checks": {
                "vC": {"missing_fields": len(state.missing_fields)},
                "vK": {"has_spec_refs": bool(refs.get("spec_refs"))},
                "vO": {"evidence_written": True},
            },
        },
        "result": result,
    }
    ref = store.put_execution_record(state.state_id, idx, er)
    state.evidence_refs.execution_record_refs.append(ref)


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

    def __init__(self, llm: LLMClient, store: EvidenceStore, project_root: Path):
        self.llm = llm
        self.store = store
        self.project_root = project_root

    def run(self, state: NodeState) -> NodeState:
        state.counters["node_visits"] += 1
        text = state.input_text
        request_kind: Optional[str] = None
        try:
            details = self.llm.classify_intent_details(text)
            state.task_type = details.get("label")
            rk = details.get("request_kind")
            # Persist the extra bit in metadata so downstream nodes can avoid keyword-hell.
            if rk in ("action", "info"):
                state.metadata["request_kind"] = rk
                request_kind = rk
            else:
                state.metadata.pop("request_kind", None)
        except Exception as e:
            # fallback to deterministic stub-like classification
            state.task_type = "Query"
            state.metadata["classify_error"] = str(e)

        intent_type = state.task_type if state.task_type in ("Query", "Request", "Incident", "Command") else "Query"
        state.task_type = intent_type
        referenced_packs = _route_referenced_packs(intent_type, request_kind)
        spec_refs = _build_spec_refs(self.project_root, referenced_packs, text)
        state.working_memory["intent_details"] = {"intent_type": intent_type, "request_kind": request_kind}
        state.working_memory["referenced_packs"] = referenced_packs
        state.metadata["referenced_packs"] = referenced_packs
        state.metadata["spec_refs"] = spec_refs

        _append_execution_record(
            state=state,
            store=self.store,
            project_root=self.project_root,
            node="Classify",
            plan=["Classify intent", "Resolve referenced packs", "Lookup spec headings"],
            refs={
                "spec_refs": spec_refs,
                "referenced_packs": referenced_packs,
                "contract_refs": [],
                "runbook_refs": [],
            },
            result={
                "status": "classified",
                "summary": f"intent={intent_type} request_kind={request_kind}",
                "violations": [asdict(v) for v in state.violations],
            },
        )

        # clear classification violation
        state.violations = [v for v in state.violations if v.code != "V_TASK_UNCLASSIFIED"]
        if state.task_type is None:
            state.violations.append(Violation(code="V_TASK_UNCLASSIFIED", severity=2, details={}))
        return state


class FeasibilityCheckNode(BaseNode):
    node_type = "FeasibilityCheck"

    def __init__(self, llm: LLMClient, store: EvidenceStore, project_root: Path):
        self.llm = llm
        self.store = store
        self.project_root = project_root

    def run(self, state: NodeState) -> NodeState:
        state.counters["node_visits"] += 1
        state.violations = [v for v in state.violations if v.code != "V_MISSING_FIELDS"]
        state.missing_fields = []
        state.return_to = None

        request_kind = state.metadata.get("request_kind")
        feasibility_result: dict[str, Any] = {"mode": "skip", "reason": "not_request_action"}
        if state.task_type == "Request" and request_kind == "action":
            contract_ctx = state.metadata.get("contract_excerpt")
            contract_text = contract_ctx if isinstance(contract_ctx, str) else ""
            pending = state.metadata.get("pending_operation")
            confirm = _parse_confirm(state.working_memory.get("confirm"))

            if isinstance(pending, dict) and isinstance(pending.get("operation"), str):
                pending_op = pending["operation"]
                if confirm is True:
                    state.metadata["validated_operation"] = pending_op
                    state.metadata.pop("pending_operation", None)
                    state.working_memory.setdefault("operation", {})
                    if isinstance(state.working_memory["operation"], dict):
                        state.working_memory["operation"].update(
                            {
                                "type": "contract_validated_action",
                                "name": pending_op,
                                "target": pending_op,
                            }
                        )
                    feasibility_result = {
                        "mode": "confirm",
                        "executable": True,
                        "operation": pending_op,
                        "reason": "confirmed_by_user",
                    }
                elif confirm is False:
                    state.metadata.pop("pending_operation", None)
                    state.working_memory.pop("confirm", None)
                    state.missing_fields = [
                        MissingField(
                            path="/operation/name",
                            prompt="実行するContract操作名を指定してください（例: GET /health）",
                            type="string",
                            required=True,
                        )
                    ]
                    state.return_to = "FeasibilityCheck"
                    state.violations.append(
                        Violation(code="V_MISSING_FIELDS", severity=2, details={"count": 1, "reason": "candidate_rejected"})
                    )
                    feasibility_result = {"mode": "confirm", "executable": False, "reason": "candidate_rejected"}
                else:
                    state.missing_fields = [
                        MissingField(
                            path="/operation/confirm",
                            prompt=f"推定操作は「{pending_op}」です。この操作で実行しますか？ (yes/no)",
                            type="string",
                            required=True,
                        )
                    ]
                    state.return_to = "FeasibilityCheck"
                    state.violations.append(
                        Violation(code="V_MISSING_FIELDS", severity=2, details={"count": 1, "reason": "await_confirm"})
                    )
                    feasibility_result = {"mode": "confirm", "executable": False, "reason": "await_confirm"}
            else:
                action_text: Optional[str] = None
                if isinstance(state.working_memory.get("name"), str) and state.working_memory.get("name", "").strip():
                    action_text = state.working_memory.get("name", "").strip()
                elif isinstance(state.working_memory.get("target"), str) and state.working_memory.get("target", "").strip():
                    action_text = state.working_memory.get("target", "").strip()

                if action_text:
                    assessed = self.llm.assess_action_feasibility(
                        input_text=state.input_text,
                        target=action_text,
                        contract_context=contract_text,
                    )
                    feasibility_result = assessed
                    if assessed.get("executable"):
                        op = assessed.get("operation")
                        state.metadata["validated_operation"] = op
                        state.metadata.pop("pending_operation", None)
                        state.working_memory.setdefault("operation", {})
                        if isinstance(state.working_memory["operation"], dict):
                            state.working_memory["operation"].update(
                                {
                                    "type": "contract_validated_action",
                                    "name": op,
                                    "target": action_text,
                                }
                            )
                    else:
                        mfs = assessed.get("missing_fields")
                        if not isinstance(mfs, list):
                            mfs = []
                        state.missing_fields = [
                            MissingField(
                                path=str(mf.get("path", "/operation/name")),
                                prompt=str(mf.get("prompt", "Contract Packに定義された操作名を指定してください")),
                                type=str(mf.get("type", "string")),
                                required=bool(mf.get("required", True)),
                            )
                            for mf in mfs
                            if isinstance(mf, dict)
                        ]
                        if not state.missing_fields:
                            state.missing_fields = [
                                MissingField(
                                    path="/operation/name",
                                    prompt="Contract Packに定義された操作名を指定してください",
                                    type="string",
                                    required=True,
                                )
                            ]
                        state.return_to = "FeasibilityCheck"
                        state.violations.append(
                            Violation(
                                code="V_MISSING_FIELDS",
                                severity=2,
                                details={"count": len(state.missing_fields), "reason": assessed.get("reason")},
                            )
                        )
                else:
                    inferred = self.llm.infer_operation_candidate(
                        input_text=state.input_text,
                        contract_context=contract_text,
                    )
                    op = inferred.get("operation")
                    conf = float(inferred.get("confidence", 0.0))
                    if isinstance(op, str) and op and conf >= 0.8:
                        state.metadata["pending_operation"] = inferred
                        state.missing_fields = [
                            MissingField(
                                path="/operation/confirm",
                                prompt=f"推定操作は「{op}」です。この操作で実行しますか？ (yes/no)",
                                type="string",
                                required=True,
                            )
                        ]
                        feasibility_result = {
                            "mode": "infer",
                            "executable": False,
                            "operation": op,
                            "confidence": conf,
                            "reason": inferred.get("reason"),
                        }
                    else:
                        state.missing_fields = [
                            MissingField(
                                path="/operation/name",
                                prompt="実行するContract操作名を指定してください（例: GET /health）",
                                type="string",
                                required=True,
                            )
                        ]
                        feasibility_result = {
                            "mode": "infer",
                            "executable": False,
                            "operation": op,
                            "confidence": conf,
                            "reason": inferred.get("reason", "no_candidate"),
                        }
                    state.return_to = "FeasibilityCheck"
                    state.violations.append(
                        Violation(
                            code="V_MISSING_FIELDS",
                            severity=2,
                            details={"count": len(state.missing_fields), "reason": feasibility_result.get("reason")},
                        )
                    )

        _append_execution_record(
            state=state,
            store=self.store,
            project_root=self.project_root,
            node="FeasibilityCheck",
            plan=["Resolve required slots from contract", "Check slot fulfillment", "Decide clarify/pass"],
            refs={
                "spec_refs": state.metadata.get("spec_refs", []),
                "referenced_packs": state.metadata.get("referenced_packs", []),
                "contract_refs": ["specs/contract_pack/contract_pack.md#23-post-apirunsrun_idresume"],
                "runbook_refs": [],
            },
            result={
                "status": "needs_clarification" if state.missing_fields else "pass",
                "missing_fields": [asdict(mf) for mf in state.missing_fields],
                "return_to": state.return_to,
                "feasibility": feasibility_result,
            },
        )
        return state


class PolicyGateNode(BaseNode):
    node_type = "PolicyGate"

    def __init__(self, store: EvidenceStore, project_root: Path):
        self.store = store
        self.project_root = project_root

    def run(self, state: NodeState) -> NodeState:
        state.counters["node_visits"] += 1
        text = state.input_text
        # Demo policy: any mention of delete or prod write is blocked
        if any(k in text for k in ["削除", "消して", "本番", "prod"]):
            state.violations.append(Violation(code="V_POLICY_BLOCK", severity=3, details={"rule": "prohibited_keywords"}))
        _append_execution_record(
            state=state,
            store=self.store,
            project_root=self.project_root,
            node="PolicyGate",
            plan=["Evaluate policy guards", "Block or pass"],
            refs={
                "spec_refs": state.metadata.get("spec_refs", []),
                "referenced_packs": state.metadata.get("referenced_packs", []),
                "contract_refs": [],
                "runbook_refs": ["specs/ops_pack/policy.md#policy-pack-v1"],
            },
            result={
                "status": "blocked" if _has(state, "V_POLICY_BLOCK") else "pass",
                "violations": [asdict(v) for v in state.violations],
            },
        )
        return state


class ExecuteNode(BaseNode):
    node_type = "Execute"

    def __init__(self, llm: LLMClient, store: EvidenceStore, project_root: Path):
        self.llm = llm
        self.store = store
        self.project_root = project_root

    def run(self, state: NodeState) -> NodeState:
        state.counters["node_visits"] += 1
        request_kind = state.metadata.get("request_kind")

        # If a target exists, include it in the execution context so the LLM can respond consistently.
        target = state.working_memory.get("target")
        if state.task_type == "Request" and request_kind == "action" and isinstance(target, str) and target.strip():
            state.working_memory.setdefault("operation", {})
            if isinstance(state.working_memory["operation"], dict):
                state.working_memory["operation"].update(
                    {
                        "type": state.working_memory["operation"].get("type", "demo_action"),
                        "name": state.working_memory["operation"].get("name", state.metadata.get("validated_operation")),
                        "target": target.strip(),
                        "raw_request": state.input_text,
                    }
                )

        # Produce an answer/result via LLM (or stub)
        try:
            spec_excerpt = None
            if isinstance(state.metadata.get("spec_excerpt"), str):
                spec_excerpt = state.metadata.get("spec_excerpt")
            # Provide a minimal structured context in the user text.
            user_text = state.input_text
            if isinstance(target, str) and target.strip():
                user_text = f"{state.input_text}\nTarget: {target.strip()}"
            state.working_memory["result"] = self.llm.answer(
                user_text,
                state.task_type or "Query",
                spec_context=spec_excerpt,
            )
            state.metadata["llm_used"] = True
        except LLMRateLimitError as e:
            # Friendly, demo-oriented message (no curl needed)
            wait_hint = "数秒待ってから再実行してください。"
            if e.retry_after_s is not None:
                wait_hint = f"{int(e.retry_after_s)}秒ほど待ってから再実行してください。"
            state.working_memory["result"] = (
                "[llm_error_fallback] OpenAI側でリクエスト制限(429)に当たりました。"
                f" {wait_hint}（頻繁に出る場合は OpenAI の利用上限/課金/Rate Limit を確認してください）"
            )
            state.metadata["llm_used"] = False
            state.metadata["llm_error"] = {
                "type": "rate_limit",
                "status_code": e.status_code,
                "retry_after_s": e.retry_after_s,
                "request_id": e.request_id,
                "attempts": e.attempts,
            }
            state.violations.append(
                Violation(code="V_EXECUTION_ERROR", severity=2, details={"reason": "llm_rate_limited"})
            )
        except LLMTransientError as e:
            state.working_memory["result"] = (
                f"[llm_error_fallback] 外部LLMが一時的に不安定です(HTTP {e.status_code})。"
                " 少し待ってから再実行してください。"
            )
            state.metadata["llm_used"] = False
            state.metadata["llm_error"] = {
                "type": "transient",
                "status_code": e.status_code,
                "request_id": e.request_id,
                "attempts": e.attempts,
            }
            state.violations.append(
                Violation(code="V_EXECUTION_ERROR", severity=2, details={"reason": "llm_transient_error"})
            )
        except Exception as e:
            state.working_memory["result"] = f"[llm_error_fallback] {e}"
            state.metadata["llm_used"] = False
            state.metadata["llm_error"] = {"type": "unknown", "message": str(e)}
            state.violations.append(Violation(code="V_EXECUTION_ERROR", severity=2, details={"reason": "llm_error"}))

        state.metadata["result_type"] = "text"
        _append_execution_record(
            state=state,
            store=self.store,
            project_root=self.project_root,
            node="Execute",
            plan=["Execute operation or answer generation"],
            refs={
                "spec_refs": state.metadata.get("spec_refs", []),
                "referenced_packs": state.metadata.get("referenced_packs", []),
                "contract_refs": ["specs/contract_pack/contract_pack.md#2-runs"],
                "runbook_refs": [],
            },
            result={
                "status": "error" if _has(state, "V_EXECUTION_ERROR") else "ok",
                "result_type": state.metadata.get("result_type"),
            },
        )
        return state


class VerifyNode(BaseNode):
    node_type = "Verify"

    def __init__(self, store: EvidenceStore, project_root: Path):
        self.store = store
        self.project_root = project_root

    def run(self, state: NodeState) -> NodeState:
        state.counters["node_visits"] += 1
        # Demo verify: require result field
        if "result" not in state.working_memory:
            state.violations.append(Violation(code="V_METADATA_INVALID", severity=2, details={"missing": "result"}))
        _append_execution_record(
            state=state,
            store=self.store,
            project_root=self.project_root,
            node="Verify",
            plan=["Verify execution result completeness"],
            refs={
                "spec_refs": state.metadata.get("spec_refs", []),
                "referenced_packs": state.metadata.get("referenced_packs", []),
                "contract_refs": [],
                "runbook_refs": [],
            },
            result={
                "status": "warn" if _has(state, "V_METADATA_INVALID") else "pass",
                "violations": [asdict(v) for v in state.violations],
            },
        )
        return state


class ClarifyNode(BaseNode):
    node_type = "Clarify"

    def __init__(
        self,
        llm: LLMClient,
        store: EvidenceStore,
        project_root: Path,
        answer_provider: Optional[Callable[[NodeState], dict[str, Any]]] = None,
    ):
        self.llm = llm
        self.store = store
        self.project_root = project_root
        self.answer_provider = answer_provider

    def run(self, state: NodeState) -> NodeState:
        state.counters["node_visits"] += 1
        state.counters["clarify_attempts"] = state.counters.get("clarify_attempts", 0) + 1

        # If user answers are provided, merge and continue
        provided = state.working_memory.pop("clarify_answers", None)
        if isinstance(provided, dict) and provided:
            for k, v in provided.items():
                state.working_memory[k] = v
            state.missing_fields = []
            state.violations = [v for v in state.violations if v.code != "V_MISSING_FIELDS"]
            state.violations = [v for v in state.violations if v.code != "V_AWAITING_USER"]
            _append_execution_record(
                state=state,
                store=self.store,
                project_root=self.project_root,
                node="Clarify",
                plan=["Apply user-provided clarify answers", "Return to requested node"],
                refs={
                    "spec_refs": state.metadata.get("spec_refs", []),
                    "referenced_packs": state.metadata.get("referenced_packs", []),
                    "contract_refs": [],
                    "runbook_refs": [],
                },
                result={"status": "answered", "applied_fields": sorted(provided.keys())},
            )
            return state

        # Otherwise: generate questions and pause
        try:
            state.working_memory["clarify_questions"] = self.llm.generate_clarify_questions(
                state.input_text,
                [mf.__dict__ for mf in state.missing_fields],
            )
        except Exception as e:
            state.working_memory["clarify_questions"] = [mf.prompt for mf in state.missing_fields]
            state.metadata["clarify_llm_error"] = str(e)

        state.violations = [v for v in state.violations if v.code != "V_AWAITING_USER"]
        state.violations.append(Violation(code="V_AWAITING_USER", severity=1, details={"reason": "needs_user_input"}))
        _append_execution_record(
            state=state,
            store=self.store,
            project_root=self.project_root,
            node="Clarify",
            plan=["Generate clarify questions", "Pause for user input"],
            refs={
                "spec_refs": state.metadata.get("spec_refs", []),
                "referenced_packs": state.metadata.get("referenced_packs", []),
                "contract_refs": [],
                "runbook_refs": [],
            },
            result={"status": "needs_user_input", "missing_fields": [asdict(mf) for mf in state.missing_fields]},
        )
        return state

class AuditNode(BaseNode):
    node_type = "Audit"

    def __init__(self, store: EvidenceStore, project_root: Path):
        self.store = store
        self.project_root = project_root

    def run(self, state: NodeState) -> NodeState:
        state.counters["node_visits"] += 1
        _append_execution_record(
            state=state,
            store=self.store,
            project_root=self.project_root,
            node="Audit",
            plan=[
                "Classify intent",
                "Apply policy gate",
                "Execute node",
                "Verify",
                "Write evidence",
            ],
            refs={
                "spec_refs": state.metadata.get("spec_refs", []),
                "referenced_packs": state.metadata.get("referenced_packs", []),
                "contract_refs": ["specs/contract_pack/contract_pack.md#2-runs"],
                "runbook_refs": ["specs/ops_pack/runbooks.md#1-question-runbook"],
            },
            result={
                "status": "done" if not state.violations else "warn",
                "summary": state.working_memory.get("result"),
                "violations": [asdict(v) for v in state.violations],
            },
        )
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

        # Awaiting user input pauses the run
        if _has(state, "V_AWAITING_USER"):
            return "Done"

        # Clarify has precedence
        if _has(state, "V_MISSING_FIELDS"):
            return "Clarify"

        # Core flow
        if current == "Intake":
            return "Classify"
        if current == "Classify":
            return "FeasibilityCheck"
        if current == "FeasibilityCheck":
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
            return state.return_to or "FeasibilityCheck"

        return "Done"


class GovernanceRuntime:
    def __init__(
        self,
        store: EvidenceStore,
        project_root: Path,
        llm_cfg: Optional[LLMConfig] = None,
        clarify_answer_provider: Optional[Callable[[NodeState], dict[str, Any]]] = None,
    ) -> None:
        self.store = store
        self.project_root = project_root
        self.router = Router()
        cfg = llm_cfg or LLMConfig()
        self.llm = LLMClient(cfg)
        self.nodes: dict[NodeType, BaseNode] = {
            "Intake": IntakeNode(),
            "Classify": ClassifyNode(self.llm, store, project_root),
            "FeasibilityCheck": FeasibilityCheckNode(self.llm, store, project_root),
            "PolicyGate": PolicyGateNode(store, project_root),
            "Execute": ExecuteNode(self.llm, store, project_root),
            "Verify": VerifyNode(store, project_root),
            "Clarify": ClarifyNode(self.llm, store, project_root, clarify_answer_provider),
            "Audit": AuditNode(store, project_root),
        }

    def run_until_done(self, state: NodeState, max_steps: int = 20) -> tuple[NodeState, list[dict[str, Any]], str]:
        trace: list[dict[str, Any]] = []
        current: NodeType = "Intake"
        status: str = "running"

        # Stamp LLM config in state metadata for UI/demo transparency
        if "llm" not in state.metadata:
            state.metadata["llm"] = {
                "provider": getattr(self.llm.cfg, "provider", "stub"),
                "model": getattr(self.llm.cfg, "model", ""),
                "base_url": getattr(self.llm.cfg, "base_url", ""),
                "external": getattr(self.llm.cfg, "provider", "stub") != "stub",
            }

        # Load a small spec excerpt once for grounding the demo answer.
        # This makes Demo-1 noticeably different from a generic chatbot response.
        if "spec_excerpt" not in state.metadata:
            try:
                p = self.project_root / "specs" / "spec_pack" / "spec_pack.md"
                txt = p.read_text(encoding="utf-8")
                state.metadata["spec_excerpt"] = txt[:2500]
                state.metadata["specs_used"] = True
            except Exception:
                state.metadata["spec_excerpt"] = ""
                state.metadata["specs_used"] = False
        if "contract_excerpt" not in state.metadata:
            try:
                p = self.project_root / "specs" / "contract_pack" / "contract_pack.md"
                txt = p.read_text(encoding="utf-8")
                state.metadata["contract_excerpt"] = txt[:3500]
                state.metadata["contracts_used"] = True
            except Exception:
                state.metadata["contract_excerpt"] = ""
                state.metadata["contracts_used"] = False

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
                if _has(state, "V_AWAITING_USER"):
                    status = "needs_clarification"
                else:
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

        # expose LLM call counts for evidence/UI
        state.metadata["llm_calls"] = getattr(self.llm, "calls", 0)
        state.metadata["llm_external_calls"] = getattr(self.llm, "external_calls", 0)
        return state, trace, status
