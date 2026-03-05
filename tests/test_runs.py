import pytest


@pytest.mark.anyio
async def test_create_run_query(async_client):
    r = await async_client.post("/api/runs", json={"input_text": "この仕組みは何?"})
    assert r.status_code == 200
    data = r.json()
    assert data["run_id"].startswith("run_")
    assert data["trace"]
    assert data["final_state"]["task_type"] in ["Query", "Incident", "Request", "Command"]
    nodes = [t["node"] for t in data["trace"]]
    assert "FeasibilityCheck" in nodes


@pytest.mark.anyio
async def test_evidence_endpoints(async_client):
    r = await async_client.post("/api/runs", json={"input_text": "この仕組みは何?"})
    run_id = r.json()["run_id"]

    ctx = await async_client.get(f"/api/runs/{run_id}/evidence/context")
    assert ctx.status_code == 200
    assert "snapshot_id" in ctx.json()

    ex = await async_client.get(f"/api/runs/{run_id}/evidence/executions")
    assert ex.status_code == 200
    assert ex.json()["records"]


@pytest.mark.anyio
async def test_clarify_and_resume(async_client):
    create = await async_client.post("/api/runs", json={"input_text": "実行して"})
    assert create.status_code == 200
    payload = create.json()
    assert payload["status"] == "needs_clarification"
    assert payload["final_state"]["missing_fields"]
    assert payload["final_state"]["return_to"] == "FeasibilityCheck"
    first_nodes = [t["node"] for t in payload["trace"]]
    assert "FeasibilityCheck" in first_nodes
    assert "Execute" not in first_nodes

    run_id = payload["run_id"]
    resume = await async_client.post(
        f"/api/runs/{run_id}/resume",
        json={"clarify_answers": {"target": "POST /api/runs を実行"}},
    )
    assert resume.status_code == 200
    resumed = resume.json()
    assert resumed["status"] == "done"
    assert resumed["final_state"]["task_type"] in ["Query", "Incident", "Request", "Command"]
    resumed_nodes = [t["node"] for t in resumed["trace"]]
    assert "Execute" in resumed_nodes


@pytest.mark.anyio
async def test_request_action_unknown_operation_stays_in_clarify(async_client):
    create = await async_client.post("/api/runs", json={"input_text": "実行して"})
    run_id = create.json()["run_id"]
    resume = await async_client.post(
        f"/api/runs/{run_id}/resume",
        json={"clarify_answers": {"target": "経費精算で明細を追加したい"}},
    )
    assert resume.status_code == 200
    payload = resume.json()
    assert payload["status"] == "needs_clarification"
    assert payload["final_state"]["return_to"] == "FeasibilityCheck"
    assert payload["final_state"]["missing_fields"]
    assert any(mf["path"] == "/operation/name" for mf in payload["final_state"]["missing_fields"])
    nodes = [t["node"] for t in payload["trace"]]
    assert "Execute" not in nodes


@pytest.mark.anyio
async def test_request_action_inferred_operation_confirm_then_done(async_client):
    create = await async_client.post("/api/runs", json={"input_text": "healthチェックを実行して"})
    assert create.status_code == 200
    p1 = create.json()
    assert p1["status"] == "needs_clarification"
    assert any(mf["path"] == "/operation/confirm" for mf in p1["final_state"]["missing_fields"])

    run_id = p1["run_id"]
    resume = await async_client.post(
        f"/api/runs/{run_id}/resume",
        json={"clarify_answers": {"confirm": "yes"}},
    )
    assert resume.status_code == 200
    p2 = resume.json()
    assert p2["status"] == "done"
    assert p2["final_state"]["metadata"].get("validated_operation") == "GET /health"
    nodes = [t["node"] for t in p2["trace"]]
    assert "Execute" in nodes


@pytest.mark.anyio
async def test_classify_execution_has_spec_refs(async_client):
    create = await async_client.post("/api/runs", json={"input_text": "この仕組みは何? 30秒で説明して"})
    assert create.status_code == 200
    run_id = create.json()["run_id"]

    ex = await async_client.get(f"/api/runs/{run_id}/evidence/executions")
    assert ex.status_code == 200
    records = ex.json()["records"]
    classify = next((r for r in records if r.get("node") == "Classify"), None)
    assert classify is not None
    refs = classify.get("refs", {})
    assert refs.get("spec_refs")
    assert refs.get("referenced_packs")


@pytest.mark.anyio
async def test_create_run_empty_input_returns_contract_error(async_client):
    r = await async_client.post("/api/runs", json={"input_text": ""})
    assert r.status_code == 400
    body = r.json()
    assert "error" in body
    assert body["error"]["code"] == "input_text_required"
