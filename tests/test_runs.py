from pathlib import Path

import pytest

from apps.api.markov_runtime.contract_catalog import ContractCatalog
from apps.api.markov_runtime.llm import LLMClient


STUB_OPTIONS = {
    "max_steps": 20,
    "llm_provider": "stub",
    "llm_model": "gpt-4.1-mini",
    "llm_base_url": "https://api.openai.com/v1",
    "llm_api_key_env": "OPENAI_API_KEY",
}


async def _create_stub_run(async_client, text: str, *, attachments: list[dict] | None = None):
    return await async_client.post(
        "/api/runs",
        json={"input_text": text, "attachments": attachments or [], "run_options": STUB_OPTIONS},
    )


async def _resume_stub_run(async_client, run_id: str, answers_by_path: dict, *, answer_metadata: dict | None = None):
    return await async_client.post(
        f"/api/runs/{run_id}/resume",
        json={
            "answers_by_path": answers_by_path,
            "answer_metadata": answer_metadata or {path: {"source": "test", "confirmed": True} for path in answers_by_path},
            "run_options": STUB_OPTIONS,
        },
    )


@pytest.mark.anyio
async def test_create_run_query(async_client):
    response = await _create_stub_run(async_client, "この仕組みは何?")
    assert response.status_code == 201
    body = response.json()
    assert body["run_id"].startswith("run_")
    assert body["status"] == "done"
    assert body["run"]["status"] == "completed"
    nodes = [item["node"] for item in body["trace"]]
    assert nodes[:2] == ["Intake", "Classify"]
    assert "Audit" in nodes


@pytest.mark.anyio
async def test_blocked_run_exposes_structured_clarify_request(async_client):
    response = await _create_stub_run(async_client, "実行して")
    body = response.json()
    clarify_request = body["clarify_request"]
    assert body["status"] == "needs_clarification"
    assert clarify_request["goal"]
    assert clarify_request["blocking_reason"]
    assert clarify_request["required_answers"]
    assert clarify_request["success_condition"]["all_required_answers_present"] is True


@pytest.mark.anyio
async def test_resume_is_path_preserving(async_client):
    create = await _create_stub_run(async_client, "実行して")
    run_id = create.json()["run_id"]
    resume = await _resume_stub_run(
        async_client,
        run_id,
        {
            "/operation/intent": "GET /health",
            "/entity/target": "runtime-health",
            "/policy/confirm_execute": "yes",
        },
    )
    body = resume.json()
    assert body["status"] == "done"
    answers_by_path = body["final_state"]["working_memory"]["answers_by_path"]
    assert "/operation/intent" in answers_by_path
    assert "/policy/confirm_execute" in answers_by_path
    assert "/operation/intent" in body["final_state"]["working_memory"]["resolved_paths"]
    assert body["final_state"]["working_memory"]["execution_output"]["operation_name"] == "GET /health"
    assert body["result"]["answer"] == "ヘルス確認の結果は正常です。"


@pytest.mark.anyio
async def test_execute_uses_adapter_for_validated_operation(async_client):
    create = await _create_stub_run(async_client, "実行して")
    run_id = create.json()["run_id"]
    resume = await _resume_stub_run(async_client, run_id, {"/operation/intent": "ヘルス確認"})
    body = resume.json()
    assert body["status"] == "done"
    assert body["final_state"]["working_memory"]["execution_output"]["output"] == {"status": "ok"}


@pytest.mark.anyio
async def test_trace_intent_resolves_to_trace_adapter(async_client):
    create = await _create_stub_run(async_client, "実行可能性チェックしてください")
    run_id = create.json()["run_id"]
    first_resume = await _resume_stub_run(async_client, run_id, {"/operation/intent": "実行履歴の確認"})
    first_body = first_resume.json()
    assert first_body["status"] == "done"
    assert first_body["final_state"]["working_memory"]["execution_output"]["operation_name"] == "GET /runs/:run_id/trace"
    assert "trace を取得しました" in first_body["result"]["answer"]


@pytest.mark.anyio
async def test_run_result_reference_resolves_to_get_run(async_client):
    create = await _create_stub_run(async_client, "実行して。まだ対象は決まってない")
    run_id = create.json()["run_id"]
    resume = await _resume_stub_run(async_client, run_id, {"/operation/intent": "実行結果参照"})
    body = resume.json()
    assert body["status"] == "done"
    assert body["final_state"]["working_memory"]["execution_output"]["operation_name"] == "GET /runs/:run_id"
    assert "run 状態を取得しました" in body["result"]["answer"]


@pytest.mark.anyio
async def test_invalid_resume_path_is_rejected(async_client):
    create = await _create_stub_run(async_client, "実行して")
    run_id = create.json()["run_id"]
    resume = await _resume_stub_run(async_client, run_id, {"/intent/not_allowed": "x"})
    assert resume.status_code == 422
    assert resume.json()["error"]["code"] == "invalid_clarify_paths"


@pytest.mark.anyio
async def test_unresolved_answer_returns_to_return_to_node(async_client):
    create = await _create_stub_run(async_client, "実行して。まだ対象は決まってない")
    run_id = create.json()["run_id"]
    resume = await _resume_stub_run(async_client, run_id, {"/operation/intent": "わからない"})
    body = resume.json()
    assert body["status"] == "needs_clarification"
    assert body["run"]["return_to"] == "Classify"
    assert body["clarify_request"]["return_to"] == "Classify"


@pytest.mark.anyio
async def test_evidence_endpoints_include_resolved_paths(async_client):
    create = await _create_stub_run(async_client, "実行して")
    run_id = create.json()["run_id"]
    await _resume_stub_run(
        async_client,
        run_id,
        {
            "/operation/intent": "GET /health",
            "/entity/target": "runtime-health",
            "/policy/confirm_execute": "yes",
        },
    )
    context = await async_client.get(f"/api/runs/{run_id}/evidence/context")
    executions = await async_client.get(f"/api/runs/{run_id}/evidence/executions")
    assert context.status_code == 200
    assert "snapshot_id" in context.json()
    records = executions.json()["records"]
    assert any("/operation/intent" in record.get("resolved_paths", []) for record in records)


@pytest.mark.anyio
async def test_trace_endpoint_returns_clarify_history(async_client):
    create = await _create_stub_run(async_client, "実行して")
    run_id = create.json()["run_id"]
    await _resume_stub_run(
        async_client,
        run_id,
        {
            "/operation/intent": "GET /health",
            "/entity/target": "runtime-health",
            "/policy/confirm_execute": "yes",
        },
    )
    trace = await async_client.get(f"/api/runs/{run_id}/trace")
    body = trace.json()
    assert trace.status_code == 200
    assert body["clarify_history"]
    assert "resolved_paths" in body["execution_record"]


@pytest.mark.anyio
async def test_contract_operations_endpoint(async_client):
    response = await async_client.get("/api/contracts/operations?q=resume")
    assert response.status_code == 200
    operations = response.json()["operations"]
    assert operations
    assert "user_labels" in operations[0]
    assert "required_slots" in operations[0]


@pytest.mark.anyio
async def test_attachments_are_retained(async_client):
    response = await _create_stub_run(
        async_client,
        "この bundle を確認して",
        attachments=[{"attachment_id": "att_001", "filename": "bundle.zip"}],
    )
    body = response.json()
    assert body["final_state"]["attachments"][0]["attachment_id"] == "att_001"


@pytest.mark.anyio
async def test_default_llm_runtime_requires_key(async_client, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    response = await async_client.post("/api/runs", json={"input_text": "この仕組みは何?"})
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "llm_runtime_unavailable"


@pytest.mark.anyio
async def test_default_llm_runtime_is_recorded(async_client, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "dummy")

    def fake_chat(self, system: str, user: str) -> str:
        if "strict classifier" in system:
            return '{"label":"Query","request_kind":null}'
        return "仕様に基づく回答です。"

    monkeypatch.setattr(LLMClient, "_openai_compatible_chat_text", fake_chat)
    response = await async_client.post("/api/runs", json={"input_text": "この仕組みは何?"})
    run_id = response.json()["run_id"]
    context = await async_client.get(f"/api/runs/{run_id}/evidence/context")
    assert context.json()["llm"]["provider"] == "openai_compatible"


def test_contract_catalog_has_grounding_fields():
    path = Path(__file__).resolve().parents[1] / "specs" / "contract_pack" / "contract_pack.md"
    catalog = ContractCatalog.from_markdown(path)
    assert catalog.size >= 1
    operation = catalog.get("POST /runs/:run_id/resume") or catalog.get("POST /runs/{run_id}/resume")
    assert operation is not None
    assert isinstance(operation.user_labels, list)
    assert isinstance(operation.slot_descriptions, dict)
    assert isinstance(operation.clarify_templates, dict)
    trace_op = catalog.get("GET /runs/:run_id/trace")
    assert trace_op is not None
    assert "実行履歴" in trace_op.user_labels
    run_op = catalog.get("GET /runs/:run_id")
    assert run_op is not None
    assert "結果参照" in run_op.user_labels
