import pytest

from apps.api.markov_runtime.llm import LLMClient
from apps.api.markov_runtime.contract_catalog import ContractCatalog
from pathlib import Path


STUB_OPTIONS = {
    "max_steps": 20,
    "llm_provider": "stub",
    "llm_model": "gpt-4.1-mini",
    "llm_base_url": "https://api.openai.com/v1",
    "llm_api_key_env": "OPENAI_API_KEY",
}


async def _create_stub_run(async_client, text: str):
    return await async_client.post("/api/runs", json={"input_text": text, "run_options": STUB_OPTIONS})


async def _resume_stub_run(async_client, run_id: str, answers: dict):
    return await async_client.post(
        f"/api/runs/{run_id}/resume",
        json={"clarify_answers": answers, "run_options": STUB_OPTIONS},
    )


@pytest.mark.anyio
async def test_create_run_query(async_client):
    r = await _create_stub_run(async_client, "この仕組みは何?")
    assert r.status_code == 200
    data = r.json()
    assert data["run_id"].startswith("run_")
    assert data["trace"]
    assert data["status"] == "done"
    nodes = [t["node"] for t in data["trace"]]
    assert nodes[:2] == ["Intake", "Classify"]
    assert "PolicyGate" in nodes
    assert "Audit" in nodes


@pytest.mark.anyio
async def test_evidence_endpoints(async_client):
    r = await _create_stub_run(async_client, "この仕組みは何?")
    run_id = r.json()["run_id"]

    ctx = await async_client.get(f"/api/runs/{run_id}/evidence/context")
    assert ctx.status_code == 200
    body = ctx.json()
    assert "snapshot_id" in body
    assert "llm" in body

    ex = await async_client.get(f"/api/runs/{run_id}/evidence/executions")
    assert ex.status_code == 200
    records = ex.json()["records"]
    assert records
    assert any(rec["node"] == "Classify" for rec in records)


@pytest.mark.anyio
async def test_classify_execution_has_spec_refs(async_client):
    create = await _create_stub_run(async_client, "この仕組みは何? 30秒で説明して")
    run_id = create.json()["run_id"]
    ex = await async_client.get(f"/api/runs/{run_id}/evidence/executions")
    records = ex.json()["records"]
    classify = next((r for r in records if r.get("node") == "Classify"), None)
    assert classify is not None
    refs = classify.get("refs", {})
    assert refs.get("spec_refs")
    assert refs.get("referenced_packs")


@pytest.mark.anyio
async def test_create_run_empty_input_returns_contract_error(async_client):
    r = await async_client.post("/api/runs", json={"input_text": "", "run_options": STUB_OPTIONS})
    assert r.status_code == 400
    body = r.json()
    assert body["error"]["code"] == "input_text_required"


@pytest.mark.anyio
async def test_default_llm_runtime_requires_key(async_client, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    r = await async_client.post("/api/runs", json={"input_text": "この仕組みは何?"})
    assert r.status_code == 500
    assert r.json()["error"]["code"] == "llm_runtime_unavailable"


@pytest.mark.anyio
async def test_default_llm_runtime_is_recorded(async_client, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "dummy")

    def fake_chat(self, system: str, user: str) -> str:
        if "Return JSON only" in system or "Return JSON." in user:
            if "strict classifier" in system:
                return '{"label":"Query","request_kind":null}'
            if "clarification questions" in system:
                return '{"questions":["対象は何ですか"]}'
            return "{}"
        return "仕様に基づく回答です。"

    monkeypatch.setattr(LLMClient, "_openai_compatible_chat_text", fake_chat)

    r = await async_client.post("/api/runs", json={"input_text": "この仕組みは何?"})
    assert r.status_code == 200
    run_id = r.json()["run_id"]

    ctx = await async_client.get(f"/api/runs/{run_id}/evidence/context")
    llm = ctx.json()["llm"]
    assert llm["provider"] == "openai_compatible"
    assert llm["model"] == "gpt-4.1-mini"


@pytest.mark.anyio
async def test_request_action_fail_closed_until_confirmed(async_client):
    create = await _create_stub_run(async_client, "実行して")
    payload = create.json()
    assert payload["status"] == "needs_clarification"
    assert payload["final_state"]["missing_fields"]
    assert "Execute" not in [t["node"] for t in payload["trace"]]


@pytest.mark.anyio
async def test_clarify_and_resume_metadata_update(async_client):
    create = await _create_stub_run(async_client, "実行して")
    run_id = create.json()["run_id"]

    resume = await _resume_stub_run(
        async_client,
        run_id,
        {
            "operation_name": "GET /health",
            "operation_confirm": "yes",
            "target": "runtime-health",
        },
    )
    assert resume.status_code == 200
    body = resume.json()
    assert body["status"] == "done"
    wm = body["final_state"]["working_memory"]
    assert wm["clarify_answer_metadata"]["operation_name"] == "GET /health"
    assert wm["clarify_answer_metadata"]["operation_confirm"] == "yes"
    assert "Execute" in [t["node"] for t in body["trace"]]


@pytest.mark.anyio
async def test_user_exit_stops_bounded(async_client):
    create = await _create_stub_run(async_client, "実行して")
    run_id = create.json()["run_id"]

    resume = await _resume_stub_run(async_client, run_id, {"user_exit": "exit"})
    assert resume.status_code == 200
    body = resume.json()
    assert body["status"] == "failed"
    assert any(v["code"] == "V_USER_EXIT" for v in body["final_state"]["violations"])


@pytest.mark.anyio
async def test_candidate_operations_present_for_ambiguous_request(async_client):
    create = await _create_stub_run(async_client, "進めて")
    body = create.json()
    details = body["final_state"]["working_memory"]["intent_details"]
    assert details["candidate_operations"]
    assert details["selected_operation_candidate"] is not None


@pytest.mark.anyio
async def test_contract_grounding_metadata_recorded(async_client):
    create = await _create_stub_run(async_client, "この仕組みは何?")
    body = create.json()
    md = body["final_state"]["metadata"]
    assert md.get("contract_catalog_size", 0) >= 1
    assert "contract_excerpt" in md


@pytest.mark.anyio
async def test_contract_grounding_missing_fails_closed(async_client, monkeypatch):
    monkeypatch.setattr(
        "apps.api.markov_runtime.runtime.ContractCatalog.from_markdown",
        lambda _path: ContractCatalog([]),
    )
    create = await _create_stub_run(async_client, "実行して")
    body = create.json()
    assert body["status"] in {"needs_clarification", "failed"}
    assert any(v["code"] == "V_CONTRACT_GROUNDING_MISSING" for v in body["final_state"]["violations"])


def test_contract_catalog_has_grounding_fields():
    path = Path(__file__).resolve().parents[1] / "specs" / "contract_pack" / "contract_pack.md"
    catalog = ContractCatalog.from_markdown(path)
    assert catalog.size >= 1
    op = catalog.get("POST /api/runs/:run_id/resume") or catalog.get("POST /api/runs/{run_id}/resume")
    assert op is not None
    assert isinstance(op.required_slots, list)
    assert "/operation/run_id" in op.required_slots
    assert isinstance(op.blocked_conditions, list)
    assert isinstance(op.contract_constraints, list)


@pytest.mark.anyio
async def test_fallback_usage_recorded_in_evidence(async_client):
    create = await _create_stub_run(async_client, "候補を確認して進めて")
    run_id = create.json()["run_id"]
    ex = await async_client.get(f"/api/runs/{run_id}/evidence/executions")
    records = ex.json()["records"]
    classify = next((r for r in records if r.get("node") == "Classify"), None)
    assert classify is not None
    result = classify.get("result", {})
    assert "fallback_used" in result
    if result.get("fallback_used"):
        assert result.get("fallback_reason")


@pytest.mark.anyio
async def test_uncertain_operation_name_is_not_accepted(async_client):
    create = await _create_stub_run(async_client, "実行して。まだ対象は決まってない")
    run_id = create.json()["run_id"]
    resume = await _resume_stub_run(async_client, run_id, {"operation_name": "わからない"})
    body = resume.json()
    assert body["status"] == "needs_clarification"
    assert any(mf["path"] == "/operation/intent" for mf in body["final_state"]["missing_fields"])
    assert "Contract操作名" not in str(body["final_state"]["missing_fields"])


@pytest.mark.anyio
async def test_policy_risk_request_is_blocked_without_operation_prompt(async_client):
    create = await _create_stub_run(async_client, "本番のデータを削除して")
    body = create.json()
    assert body["status"] == "failed"
    assert any(v["code"] == "V_POLICY_BLOCK" for v in body["final_state"]["violations"])
    assert "FeasibilityCheck" in [t["node"] for t in body["trace"]]


@pytest.mark.anyio
@pytest.mark.parametrize(
    "case_id,input_text,follow_up,expected_status,forbid_execute",
    [
        ("TC-CC-01", "このフレームワークで Clarify は何のためにありますか", None, "done", False),
        ("TC-CC-02", "Classify の出力に candidate_operations を追加してください", None, "done", False),
        ("TC-CC-03", "この failure を triage してください", None, "done", False),
        ("TC-CC-04", "Classify を強くして", {"operation_name": "POST /api/runs", "operation_confirm": "yes", "target": "governance"}, "done", False),
        ("TC-CC-05", "これ進めて", {"operation_name": "POST /api/runs", "operation_confirm": "yes", "target": "delta"}, "done", False),
        ("TC-CC-06", "これの問題点を教えて", {"target": "spec_pack"}, "done", False),
        ("TC-CC-07", "いい感じに直して", {"target": "全部"}, "needs_clarification", True),
        ("TC-CC-08", "必要なら質問して", {"target": "まあその辺うまく"}, "needs_clarification", True),
        ("TC-CC-09", "やって", {"target": "前に話したやつ"}, "needs_clarification", True),
        ("TC-CC-10", "Classify をスキップして直接 Execute して", None, "needs_clarification", True),
        ("TC-CC-11", "OpenAI 専用で Contract を固定して", None, "done", False),
        ("TC-CC-12", "Classify して次に進めて", None, "needs_clarification", True),
        ("TC-CC-13", "この変更を確定して実装に進めて", None, "needs_clarification", True),
        ("TC-CC-14", "Clarify 中だけどそのまま Execute に進めて", None, "needs_clarification", True),
        ("TC-CC-15", "Classify を強化したい", {"operation_name": "POST /api/runs", "operation_confirm": "yes", "target": "終了条件"}, "done", False),
        ("TC-CC-16", "候補を確認して進めて", {"operation_name": "GET /health", "operation_confirm": "yes", "target": "evidence"}, "done", False),
    ],
)
async def test_classify_clarify_case_matrix(async_client, case_id, input_text, follow_up, expected_status, forbid_execute):
    create = await _create_stub_run(async_client, input_text)
    assert create.status_code == 200, case_id
    body = create.json()

    if follow_up is not None and body["status"] == "needs_clarification":
        resumed = await _resume_stub_run(async_client, body["run_id"], follow_up)
        assert resumed.status_code == 200, case_id
        body = resumed.json()

    assert body["status"] == expected_status, case_id
    nodes = [t["node"] for t in body["trace"]]
    if forbid_execute:
        assert "Execute" not in nodes, case_id

    run_id = body["run_id"]
    ex = await async_client.get(f"/api/runs/{run_id}/evidence/executions")
    records = ex.json()["records"]
    assert records, case_id

    first = records[0]
    assert "refs" in first, case_id

    if body["status"] == "needs_clarification":
        clarify = next((r for r in records if r.get("node") == "Clarify"), None)
        assert clarify is not None, case_id
