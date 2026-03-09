from __future__ import annotations

import uuid
from dataclasses import asdict
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BaseModel, Field

from apps.api.markov_runtime.contract_catalog import OperationEntry
from apps.api.markov_runtime.evidence_store import EvidenceStore
from apps.api.markov_runtime.llm import LLMConfig, ProviderName
from apps.api.markov_runtime.models import AttachmentRef, NodeState
from apps.api.markov_runtime.runtime import GovernanceRuntime


router = APIRouter(prefix="/api", tags=["runs"])


class RunOptions(BaseModel):
    max_steps: int = Field(default=20, ge=1, le=200)
    llm_provider: ProviderName = Field(default="openai_compatible")
    llm_model: str = Field(default="gpt-4.1-mini")
    llm_base_url: str = Field(default="https://api.openai.com/v1")
    llm_api_key_env: str = Field(default="OPENAI_API_KEY")


class AttachmentInput(BaseModel):
    attachment_id: str
    filename: str


class RunCreateRequest(BaseModel):
    input_text: str
    attachments: list[AttachmentInput] = Field(default_factory=list)
    operator_mode: str = Field(default="ai")
    run_options: RunOptions = RunOptions()


class RunResumeRequest(BaseModel):
    answers_by_path: dict[str, Any] = Field(default_factory=dict)
    answer_metadata: dict[str, Any] = Field(default_factory=dict)
    # Temporary shim for old callers/tests.
    clarify_answers: dict[str, Any] = Field(default_factory=dict)
    run_options: RunOptions = RunOptions()


RUN_STORE: dict[str, dict[str, Any]] = {}


def _api_error(status_code: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status_code, detail={"error": {"code": code, "message": message}})


def _runtime(opts: RunOptions) -> GovernanceRuntime:
    project_root = Path(__file__).resolve().parents[3]
    store = EvidenceStore(base_dir=str(project_root / "evidence"))
    llm_cfg = LLMConfig(
        provider=opts.llm_provider,
        model=opts.llm_model,
        api_key_env=opts.llm_api_key_env,
        base_url=opts.llm_base_url,
    )
    return GovernanceRuntime(store=store, project_root=project_root, llm_cfg=llm_cfg)


def _validate_llm_runtime(opts: RunOptions) -> None:
    if opts.llm_provider != "openai_compatible":
        return
    import os

    if not os.getenv(opts.llm_api_key_env, "").strip():
        raise _api_error(500, "llm_runtime_unavailable", f"missing api key env: {opts.llm_api_key_env}")


def _run_summary(run_id: str, state: NodeState, status: str, trace: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "state_id": state.state_id,
        "run_id": run_id,
        "task_type": state.task_type,
        "status": "blocked" if status == "needs_clarification" else ("completed" if status == "done" else status),
        "return_to": state.return_to,
        "current_node": trace[-1]["node"] if trace else None,
        "context_snapshot_id": state.metadata.get("context_snapshot_id"),
        "violation_codes": [v.code for v in state.violations],
        "updated_at": state.metadata.get("updated_at"),
    }


def _serialize_state(run_id: str, state: NodeState, status: str, trace: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "state_id": state.state_id,
        "run_id": run_id,
        "input_text": state.input_text,
        "task_type": state.task_type,
        "status": status,
        "violations": [asdict(v) for v in state.violations],
        "missing_fields": [asdict(mf) for mf in state.missing_fields],
        "return_to": state.return_to,
        "counters": state.counters,
        "metadata": state.metadata,
        "working_memory": state.working_memory,
        "attachments": [asdict(attachment) for attachment in state.attachments],
        "evidence_refs": {
            "context_snapshot_ref": state.evidence_refs.context_snapshot_ref,
            "execution_record_refs": state.evidence_refs.execution_record_refs,
        },
        "active_clarify_request": state.working_memory.get("clarify_request"),
        "trace": trace,
    }


def _result_payload(run_id: str, state: NodeState, trace: list[dict[str, Any]], status: str) -> dict[str, Any]:
    payload = {
        "run_id": run_id,
        "status": status,
        "run": _run_summary(run_id, state, status, trace),
        "final_state": _serialize_state(run_id, state, status, trace),
        "trace": trace,
    }
    clarify_request = state.working_memory.get("clarify_request")
    if clarify_request:
        payload["clarify_request"] = clarify_request
    if "result" in state.working_memory:
        payload["result"] = {
            "answer": state.working_memory.get("result"),
            "operation_name": state.metadata.get("validated_operation"),
            "status": "success" if status == "done" else status,
        }
    return payload


def _normalize_resume_payload(req: RunResumeRequest) -> tuple[dict[str, Any], dict[str, Any]]:
    if req.answers_by_path:
        return req.answers_by_path, req.answer_metadata

    answers_by_path: dict[str, Any] = {}
    answer_metadata: dict[str, Any] = {}
    alias_map = {
        "request_kind": "/intent/request_kind",
        "operation_name": "/operation/name",
        "operation_intent": "/operation/intent",
        "target": "/entity/target",
        "run_id": "/operation/run_id",
        "operation_confirm": "/policy/confirm_execute",
        "confirm": "/policy/confirm_execute",
        "user_exit": "/ext/user_exit",
    }
    for key, value in req.clarify_answers.items():
        path = alias_map.get(key, key if str(key).startswith("/") else f"/ext/{key}")
        answers_by_path[path] = value
        answer_metadata[path] = {"source": "compat_shim", "confirmed": True}
    return answers_by_path, answer_metadata


def _validate_active_paths(state: NodeState, answers_by_path: dict[str, Any]) -> None:
    clarify_request = state.working_memory.get("clarify_request") if isinstance(state.working_memory.get("clarify_request"), dict) else {}
    required_answers = clarify_request.get("required_answers") if isinstance(clarify_request.get("required_answers"), list) else []
    allowed_paths = {item.get("path") for item in required_answers if isinstance(item, dict)}
    provided_paths = {path for path in answers_by_path if path != "/ext/user_exit"}
    supported_paths = {
        "/intent/request_kind",
        "/operation/intent",
        "/operation/name",
        "/entity/target",
        "/policy/confirm_execute",
        "/operation/run_id",
    }
    invalid = sorted(path for path in provided_paths if path not in allowed_paths and path not in supported_paths)
    if invalid:
        raise _api_error(422, "invalid_clarify_paths", f"provided paths are not active clarify targets: {invalid}")


def _store_records(run_id: str, state: NodeState, trace: list[dict[str, Any]], status: str) -> None:
    RUN_STORE[run_id] = {"run_id": run_id, "status": status, "final_state": state, "trace": trace}


async def _create_run_impl(req: RunCreateRequest) -> dict[str, Any]:
    input_text = (req.input_text or "").strip()
    if not input_text:
        raise _api_error(400, "input_text_required", "input_text is required")
    if req.operator_mode not in {"ai", "human"}:
        raise _api_error(422, "operator_mode_unsupported", "operator_mode must be ai or human")

    run_id = "run_" + uuid.uuid4().hex[:12]
    state = NodeState(
        state_id="st_" + uuid.uuid4().hex[:12],
        input_text=input_text,
        attachments=[AttachmentRef(attachment_id=item.attachment_id, filename=item.filename) for item in req.attachments],
    )
    state.metadata["run_id"] = run_id
    state.working_memory["run_id"] = run_id
    state.metadata["operator_mode"] = req.operator_mode

    _validate_llm_runtime(req.run_options)
    rt = _runtime(req.run_options)
    final_state, trace, status = rt.run_until_done(state, max_steps=req.run_options.max_steps)
    _store_records(run_id, final_state, trace, status)
    return _result_payload(run_id, final_state, trace, status)


@router.post("/runs")
async def create_run(req: RunCreateRequest, response: Response):
    response.status_code = 201
    return await _create_run_impl(req)


@router.post("/runs/{run_id}/resume")
async def resume_run(run_id: str, req: RunResumeRequest):
    if run_id not in RUN_STORE:
        raise _api_error(404, "run_not_found", "run not found")
    payload = RUN_STORE[run_id]
    state: NodeState = payload["final_state"]
    if payload["status"] != "needs_clarification":
        raise _api_error(409, "run_not_blocked", "run is not blocked")

    answers_by_path, answer_metadata = _normalize_resume_payload(req)
    _validate_active_paths(state, answers_by_path)
    state.violations = [v for v in state.violations if v.code != "V_AWAITING_USER"]
    state.working_memory["resume_answers_by_path"] = answers_by_path
    state.working_memory["resume_answer_metadata"] = answer_metadata

    _validate_llm_runtime(req.run_options)
    rt = _runtime(req.run_options)
    final_state, trace, status = rt.run_until_done(state, max_steps=req.run_options.max_steps)
    _store_records(run_id, final_state, trace, status)
    return _result_payload(run_id, final_state, trace, status)


@router.get("/runs/{run_id}")
async def get_run(run_id: str):
    if run_id not in RUN_STORE:
        raise _api_error(404, "run_not_found", "run not found")
    payload = RUN_STORE[run_id]
    state: NodeState = payload["final_state"]
    body = {
        "run": _run_summary(run_id, state, payload["status"], payload["trace"]),
        "final_state": _serialize_state(run_id, state, payload["status"], payload["trace"]),
        "trace": payload["trace"],
    }
    clarify_request = state.working_memory.get("clarify_request")
    body["active_clarify_request"] = clarify_request if clarify_request else None
    return body


@router.get("/runs/{run_id}/trace")
async def get_trace(run_id: str):
    if run_id not in RUN_STORE:
        raise _api_error(404, "run_not_found", "run not found")
    payload = RUN_STORE[run_id]
    state: NodeState = payload["final_state"]
    store = _runtime(RunOptions()).store
    execution_records = [store.get(ref) for ref in state.evidence_refs.execution_record_refs]
    clarify_history = []
    for record in execution_records:
        result = record.get("result", {})
        request = record.get("clarify_request") or result.get("clarify_request")
        if request:
            clarify_history.append(
                {
                    "source_node": request.get("source_node"),
                    "blocking_reason": request.get("blocking_reason"),
                    "resolved_paths": record.get("resolved_paths", []),
                }
            )
    context_snapshot = store.get(state.evidence_refs.context_snapshot_ref) if state.evidence_refs.context_snapshot_ref else {}
    execution_record = execution_records[-1] if execution_records else {}
    return {
        "run": {"run_id": run_id, "task_type": state.task_type, "status": payload["status"]},
        "violations": [asdict(v) for v in state.violations],
        "clarify_history": clarify_history,
        "execution_record": {
            "intent_type": execution_record.get("intent_type"),
            "refs": execution_record.get("refs", {}),
            "actions": execution_record.get("result", {}),
            "blocker": state.working_memory.get("clarify_request", {}).get("blocking_reason") if isinstance(state.working_memory.get("clarify_request"), dict) else None,
            "resolved_paths": execution_record.get("resolved_paths", []),
            "result": execution_record.get("result", {}).get("status"),
        },
        "context_snapshot": {
            "context_snapshot_id": context_snapshot.get("snapshot_id"),
            "active_pack_set": sorted((context_snapshot.get("governance", {}).get("packs") or {}).keys()),
            "active_policy_set": ["policy.md"],
            "environment": context_snapshot.get("environment", {}).get("runtime"),
            "model_info": context_snapshot.get("llm", {}),
        },
    }


@router.get("/runs/{run_id}/evidence/context")
async def get_context(run_id: str):
    if run_id not in RUN_STORE:
        raise _api_error(404, "run_not_found", "run not found")
    state: NodeState = RUN_STORE[run_id]["final_state"]
    ref = state.evidence_refs.context_snapshot_ref
    if not ref:
        raise _api_error(404, "context_snapshot_not_found", "context snapshot not found")
    return _runtime(RunOptions()).store.get(ref)


@router.get("/runs/{run_id}/evidence/executions")
async def get_executions(run_id: str):
    if run_id not in RUN_STORE:
        raise _api_error(404, "run_not_found", "run not found")
    state: NodeState = RUN_STORE[run_id]["final_state"]
    store = _runtime(RunOptions()).store
    records = []
    for ref in state.evidence_refs.execution_record_refs:
        record = store.get(ref)
        records.append(
            {
                "execution_id": record.get("execution_id"),
                "created_at": record.get("created_at"),
                "node": record.get("node"),
                "refs": record.get("refs", {}),
                "result": record.get("result", {}),
                "resolved_paths": record.get("resolved_paths", []),
                "clarify_request": record.get("clarify_request"),
            }
        )
    return {"run_id": run_id, "records": records}


def _operation_to_contract(entry: OperationEntry) -> dict[str, Any]:
    blocked_conditions = [{"code": code, "when": code} for code in entry.blocked_conditions]
    return {
        "operation_name": entry.operation_id,
        "title": entry.title or entry.operation_id,
        "description": entry.description or entry.summary,
        "user_labels": entry.user_labels or entry.aliases,
        "disambiguation_examples": entry.disambiguation_examples,
        "slot_descriptions": entry.slot_descriptions,
        "slot_reasoning": entry.slot_reasoning,
        "required_slots": [slot.split("/")[-1] for slot in entry.required_slots],
        "blocked_conditions": blocked_conditions,
        "execution_contract": entry.execution_contract or {"method": entry.method, "path": entry.path},
    }


@router.get("/contracts/operations")
async def get_contract_operations(
    q: str = Query(default=""),
    intent_type: str = Query(default=""),
    request_kind: str = Query(default=""),
):
    rt = _runtime(RunOptions(llm_provider="stub"))
    operations = rt.contract_catalog.operations
    if q:
        ranked = rt.contract_catalog.search(q, limit=20)
        operations = [rt.contract_catalog.get(op_id) for op_id in ranked]
        operations = [op for op in operations if op is not None]
    if intent_type:
        operations = [op for op in operations if intent_type.lower() in {"request", "query", "incident", "command"}]
    if request_kind:
        operations = [op for op in operations if request_kind.lower() in {"action", "info"}]
    return {"operations": [_operation_to_contract(entry) for entry in operations]}
