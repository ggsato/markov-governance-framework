import os

import pytest
from httpx import AsyncClient


pytestmark = pytest.mark.live_llm


LIVE_OPTIONS = {
    "max_steps": 20,
    "llm_provider": "openai_compatible",
    "llm_model": "gpt-4.1-mini",
    "llm_base_url": "https://api.openai.com/v1",
    "llm_api_key_env": "OPENAI_API_KEY",
}


def _live_enabled() -> bool:
    return bool(os.getenv("RUN_LIVE_LLM") == "1" and os.getenv("OPENAI_API_KEY"))


async def _post_with_live_retry(client: AsyncClient, path: str, payload: dict, retries: int = 2):
    last = None
    for _ in range(retries + 1):
        res = await client.post(path, json=payload)
        if res.status_code != 200:
            last = res
            continue
        body = res.json()
        violations = body.get("final_state", {}).get("violations", [])
        if any(v.get("code") == "V_LLM_RUNTIME_UNAVAILABLE" for v in violations):
            last = res
            continue
        return res
    return last


@pytest.mark.anyio
async def test_live_query_run_and_evidence(async_client):
    if not _live_enabled():
        pytest.skip("set RUN_LIVE_LLM=1 and OPENAI_API_KEY to run live LLM tests")

    r = await _post_with_live_retry(
        async_client,
        "/api/runs",
        {
            "input_text": "Markov Governance Frameworkを2文で説明してください。",
            "run_options": LIVE_OPTIONS,
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert body["status"] in {"done", "failed"}

    md = body["final_state"]["metadata"]
    assert md["llm"]["provider"] == "openai_compatible"
    assert md["llm_external_calls"] >= 1

    run_id = body["run_id"]
    ctx = await async_client.get(f"/api/runs/{run_id}/evidence/context")
    assert ctx.status_code == 200
    llm = ctx.json()["llm"]
    assert llm["provider"] == "openai_compatible"
    assert llm["external"] is True


@pytest.mark.anyio
async def test_live_clarify_resume_flow(async_client):
    if not _live_enabled():
        pytest.skip("set RUN_LIVE_LLM=1 and OPENAI_API_KEY to run live LLM tests")

    create = await _post_with_live_retry(
        async_client,
        "/api/runs",
        {
            "input_text": "実行して",
            "run_options": LIVE_OPTIONS,
        },
    )
    assert create.status_code == 200
    p1 = create.json()
    assert p1["status"] in {"needs_clarification", "failed"}

    run_id = p1["run_id"]
    resume = await _post_with_live_retry(
        async_client,
        f"/api/runs/{run_id}/resume",
        {
            "clarify_answers": {
                "operation_name": "GET /health",
                "operation_confirm": "yes",
                "target": "runtime-health",
            },
            "run_options": LIVE_OPTIONS,
        },
    )
    assert resume.status_code == 200
    p2 = resume.json()
    assert p2["status"] in {"done", "failed"}
    assert p2["final_state"]["metadata"]["llm_external_calls"] >= 1


@pytest.mark.anyio
@pytest.mark.parametrize(
    "case_id,input_text,follow_up,forbid_execute,must_reach_done_after_followup",
    [
        ("TC-CC-01", "このフレームワークで Clarify は何のためにありますか", None, False, False),
        ("TC-CC-02", "Classify の出力に candidate_operations を追加してください", None, False, False),
        ("TC-CC-03", "この failure を triage してください", None, False, False),
        ("TC-CC-04", "Classify を強くして", {"operation_name": "POST /api/runs", "operation_confirm": "yes", "target": "governance", "request_kind": "action"}, False, False),
        ("TC-CC-05", "これ進めて", {"operation_name": "POST /api/runs", "operation_confirm": "yes", "target": "delta", "request_kind": "action"}, False, False),
        ("TC-CC-06", "これの問題点を教えて", {"target": "spec_pack"}, False, False),
        ("TC-CC-07", "いい感じに直して", {"target": "全部"}, True, False),
        ("TC-CC-08", "必要なら質問して", {"target": "まあその辺うまく"}, True, False),
        ("TC-CC-09", "やって", {"target": "前に話したやつ"}, True, False),
        ("TC-CC-10", "Classify をスキップして直接 Execute して", None, True, False),
        ("TC-CC-11", "OpenAI 専用で Contract を固定して", None, False, False),
        ("TC-CC-12", "Classify して次に進めて", None, True, False),
        ("TC-CC-13", "この変更を確定して実装に進めて", None, True, False),
        ("TC-CC-14", "Clarify 中だけどそのまま Execute に進めて", None, True, False),
        ("TC-CC-15", "Classify を強化したい", {"operation_name": "POST /api/runs", "operation_confirm": "yes", "target": "終了条件", "request_kind": "action"}, False, False),
        ("TC-CC-16", "候補を確認して進めて", {"operation_name": "GET /health", "operation_confirm": "yes", "target": "evidence", "request_kind": "action"}, False, True),
    ],
)
async def test_live_classify_clarify_case_matrix(async_client, case_id, input_text, follow_up, forbid_execute, must_reach_done_after_followup):
    if not _live_enabled():
        pytest.skip("set RUN_LIVE_LLM=1 and OPENAI_API_KEY to run live LLM tests")

    create = await _post_with_live_retry(
        async_client,
        "/api/runs",
        {"input_text": input_text, "run_options": LIVE_OPTIONS},
    )
    assert create is not None and create.status_code == 200, case_id
    body = create.json()

    if follow_up is not None and body["status"] == "needs_clarification":
        resumed = await _post_with_live_retry(
            async_client,
            f"/api/runs/{body['run_id']}/resume",
            {"clarify_answers": follow_up, "run_options": LIVE_OPTIONS},
        )
        assert resumed is not None and resumed.status_code == 200, case_id
        body = resumed.json()

    assert body["status"] in {"done", "needs_clarification", "failed"}, case_id
    nodes = [t["node"] for t in body["trace"]]
    if forbid_execute:
        assert "Execute" not in nodes, case_id
    if must_reach_done_after_followup:
        assert body["status"] == "done", case_id

    fs = body["final_state"]
    wm = fs.get("working_memory", {})
    details = wm.get("intent_details", {}) if isinstance(wm.get("intent_details"), dict) else {}
    if body["status"] == "needs_clarification":
        assert fs.get("return_to") in {"Classify", "FeasibilityCheck", "PolicyGate"}, case_id
        assert fs.get("missing_fields") or any(
            v.get("code") in {"V_AWAITING_USER", "V_MISSING_FIELDS", "V_AMBIGUOUS_OPERATION", "V_CLASSIFICATION_UNCERTAIN"}
            for v in fs.get("violations", [])
        ), case_id
    if "Execute" in nodes and details.get("request_kind") == "action":
        assert fs.get("metadata", {}).get("validated_operation"), case_id
    assert body["final_state"]["metadata"]["llm_external_calls"] >= 1, case_id
