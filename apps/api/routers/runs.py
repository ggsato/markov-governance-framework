from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from apps.api.markov_runtime.evidence_store import EvidenceStore
from apps.api.markov_runtime.models import NodeState
from apps.api.markov_runtime.runtime import GovernanceRuntime
from apps.api.markov_runtime.llm import LLMConfig, ProviderName


router = APIRouter(prefix="/api", tags=["runs"])


class RunOptions(BaseModel):
    max_steps: int = Field(default=20, ge=1, le=200)
    # LLM configuration for the demo
    llm_provider: ProviderName = Field(default="openai_compatible")
    llm_model: str = Field(default="gpt-4.1-mini")
    llm_base_url: str = Field(default="https://api.openai.com/v1")
    llm_api_key_env: str = Field(default="OPENAI_API_KEY")


class RunCreateRequest(BaseModel):
    input_text: str
    run_options: RunOptions = RunOptions()


class RunResumeRequest(BaseModel):
    clarify_answers: dict[str, Any] = Field(default_factory=dict)
    run_options: RunOptions = RunOptions()

RUN_STORE: dict[str, dict[str, Any]] = {}


def _api_error(status_code: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status_code, detail={"error": {"code": code, "message": message}})


def _runtime(opts: RunOptions) -> GovernanceRuntime:
    project_root = Path(__file__).resolve().parents[3]  # .../project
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


@router.post("/runs")
async def create_run(req: RunCreateRequest):
    input_text = (req.input_text or "").strip()
    if not input_text:
        raise _api_error(400, "input_text_required", "input_text is required")

    run_id = "run_" + uuid.uuid4().hex[:12]
    state = NodeState(state_id="st_" + uuid.uuid4().hex[:12], input_text=input_text)

    _validate_llm_runtime(req.run_options)
    rt = _runtime(req.run_options)
    final_state, trace, status = rt.run_until_done(state, max_steps=req.run_options.max_steps)

    RUN_STORE[run_id] = {"run_id": run_id, "status": status, "final_state": final_state, "trace": trace}

    return {
        "run_id": run_id,
        "status": status,
        "final_state": {
            "state_id": final_state.state_id,
            "input_text": final_state.input_text,
            "task_type": final_state.task_type,
            "violations": [v.__dict__ for v in final_state.violations],
            "missing_fields": [mf.__dict__ for mf in final_state.missing_fields],
            "return_to": final_state.return_to,
            "counters": final_state.counters,
            "metadata": final_state.metadata,
            "working_memory": final_state.working_memory,
            "evidence_refs": {
                "context_snapshot_ref": final_state.evidence_refs.context_snapshot_ref,
                "execution_record_refs": final_state.evidence_refs.execution_record_refs,
            },
        },
        "trace": trace,
    }


@router.post("/runs/{run_id}/resume")
async def resume_run(run_id: str, req: RunResumeRequest):
    if run_id not in RUN_STORE:
        raise _api_error(404, "run_not_found", "run not found")
    payload = RUN_STORE[run_id]
    state: NodeState = payload["final_state"]
    # clear V_AWAITING_USER violations since user has now provided answers (even if partial)
    state.violations = [v for v in state.violations if v.code != "V_AWAITING_USER"]
    # attach answers then rerun
    state.working_memory["clarify_answers"] = req.clarify_answers or {}
    _validate_llm_runtime(req.run_options)
    rt = _runtime(req.run_options)
    final_state, trace, status = rt.run_until_done(state, max_steps=req.run_options.max_steps)
    payload.update({"status": status, "final_state": final_state, "trace": trace})
    return {
        "run_id": run_id,
        "status": status,
        "final_state": {
            "state_id": final_state.state_id,
            "input_text": final_state.input_text,
            "task_type": final_state.task_type,
            "violations": [v.__dict__ for v in final_state.violations],
            "missing_fields": [mf.__dict__ for mf in final_state.missing_fields],
            "return_to": final_state.return_to,
            "counters": final_state.counters,
            "metadata": final_state.metadata,
            "working_memory": final_state.working_memory,
            "evidence_refs": {
                "context_snapshot_ref": final_state.evidence_refs.context_snapshot_ref,
                "execution_record_refs": final_state.evidence_refs.execution_record_refs,
            },
        },
        "trace": trace,
    }

@router.get("/runs/{run_id}")
async def get_run(run_id: str):
    if run_id not in RUN_STORE:
        raise _api_error(404, "run_not_found", "run not found")
    payload = RUN_STORE[run_id]
    s = payload["final_state"]
    return {
        "run_id": payload["run_id"],
        "status": payload["status"],
        "final_state": {
            "state_id": s.state_id,
            "task_type": s.task_type,
            "violations": [v.__dict__ for v in s.violations],
            "missing_fields": [mf.__dict__ for mf in s.missing_fields],
            "return_to": s.return_to,
            "counters": s.counters,
            "working_memory": s.working_memory,
            "evidence_refs": {
                "context_snapshot_ref": s.evidence_refs.context_snapshot_ref,
                "execution_record_refs": s.evidence_refs.execution_record_refs,
            },
        },
        "trace": payload["trace"],
    }


@router.get("/runs/{run_id}/evidence/context")
async def get_context(run_id: str):
    if run_id not in RUN_STORE:
        raise _api_error(404, "run_not_found", "run not found")
    s: NodeState = RUN_STORE[run_id]["final_state"]
    ref = s.evidence_refs.context_snapshot_ref
    if not ref:
        raise _api_error(404, "context_snapshot_not_found", "context snapshot not found")
    store = _runtime(RunOptions()).store
    return store.get(ref)


@router.get("/runs/{run_id}/evidence/executions")
async def get_executions(run_id: str):
    if run_id not in RUN_STORE:
        raise _api_error(404, "run_not_found", "run not found")
    s: NodeState = RUN_STORE[run_id]["final_state"]
    store = _runtime(RunOptions()).store
    records = []
    for ref in s.evidence_refs.execution_record_refs:
        rec = store.get(ref)
        records.append({
            "execution_id": rec.get("execution_id"),
            "created_at": rec.get("created_at"),
            "node": rec.get("node"),
            "refs": rec.get("refs", {}),
            "result": rec.get("result", {}),
        })
    return {"run_id": run_id, "records": records}
