import pytest


@pytest.mark.anyio
async def test_create_run_query(async_client):
    r = await async_client.post("/api/runs", json={"input_text": "この仕組みは何?"})
    assert r.status_code == 200
    data = r.json()
    assert data["run_id"].startswith("run_")
    assert data["trace"]
    assert data["final_state"]["task_type"] in ["Query", "Incident", "Request"]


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
