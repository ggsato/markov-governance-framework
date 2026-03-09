import re

import pytest


def _extract_run_id(html: str) -> str:
    match = re.search(r"run_[0-9a-f]{12}", html)
    assert match is not None
    return match.group(0)


@pytest.mark.anyio
async def test_ui_input_screen(async_client):
    response = await async_client.get("/")
    assert response.status_code == 200
    assert "Markov Governance Demo" in response.text
    assert "Single Surface Input" in response.text


@pytest.mark.anyio
async def test_ui_result_and_clarify_panel(async_client):
    response = await async_client.post("/ui/runs", data={"input_text": "実行して"}, headers={"Cookie": "llm_provider=stub"})
    assert response.status_code == 200
    assert "Clarify Panel" in response.text
    assert "blocking_reason" in response.text
    assert "Trace JSON" in response.text


@pytest.mark.anyio
async def test_ui_error_message(async_client):
    response = await async_client.post("/ui/runs", data={"input_text": "   "}, headers={"Cookie": "llm_provider=stub"})
    assert response.status_code == 200
    assert "input_text is required" in response.text


@pytest.mark.anyio
async def test_ui_examples_screen(async_client):
    response = await async_client.get("/ui/examples", headers={"Cookie": "llm_provider=stub"})
    assert response.status_code == 200
    assert "Examples" in response.text
    assert "本番のデータを削除して" in response.text


@pytest.mark.anyio
async def test_ui_resume_preserves_paths(async_client):
    create = await async_client.post("/ui/runs", data={"input_text": "実行して"}, headers={"Cookie": "llm_provider=stub"})
    run_id = _extract_run_id(create.text)
    resume = await async_client.post(
        f"/ui/runs/{run_id}/resume",
        data={
            "answer__/operation/intent": "GET /health",
            "answer__/entity/target": "runtime-health",
            "answer__/policy/confirm_execute": "yes",
        },
        headers={"Cookie": "llm_provider=stub"},
    )
    assert resume.status_code == 200
    assert "done" in resume.text
    assert "/operation/intent" in resume.text
    assert "Resolved paths" in resume.text
