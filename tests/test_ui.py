import pytest
import re


def _extract_run_id(html: str) -> str:
    m = re.search(r"run_[0-9a-f]{12}", html)
    assert m is not None
    return m.group(0)


@pytest.mark.anyio
async def test_ui_input_screen(async_client):
    r = await async_client.get("/")
    assert r.status_code == 200
    text = r.text
    assert "Markov Governance Demo" in text
    assert "Single Surface Input" in text


@pytest.mark.anyio
async def test_ui_result_and_clarify_panel(async_client):
    create = await async_client.post(
        "/ui/runs",
        data={"input_text": "実行して"},
        headers={"Cookie": "llm_provider=stub"},
    )
    assert create.status_code == 200
    text = create.text
    assert "Clarify" in text
    assert "Resume" in text
    assert "Context Snapshot JSON" in text
    assert "Grounding" in text
    assert "fallback_used" in text


@pytest.mark.anyio
async def test_ui_error_message(async_client):
    r = await async_client.post(
        "/ui/runs",
        data={"input_text": "   "},
        headers={"Cookie": "llm_provider=stub"},
    )
    assert r.status_code == 200
    assert "input_text is required" in r.text


@pytest.mark.anyio
async def test_ui_examples_screen(async_client):
    r = await async_client.get("/ui/examples", headers={"Cookie": "llm_provider=stub"})
    assert r.status_code == 200
    html = r.text
    assert "Examples" in html
    assert "この仕組みは何? 30秒で説明して" in html
    assert "実行して。まだ対象は決まってない" in html
    assert "本番のデータを削除して" in html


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
async def test_ui_classify_clarify_case_matrix(async_client, case_id, input_text, follow_up, expected_status, forbid_execute):
    create = await async_client.post(
        "/ui/runs",
        data={"input_text": input_text},
        headers={"Cookie": "llm_provider=stub"},
    )
    assert create.status_code == 200, case_id
    html = create.text
    run_id = _extract_run_id(html)

    if follow_up is not None and expected_status in {"done", "needs_clarification"} and "needs_clarification" in html:
        form_data = {}
        for k, v in follow_up.items():
            form_data[f"answer__{k}"] = v
        resumed = await async_client.post(
            f"/ui/runs/{run_id}/resume",
            data=form_data,
            headers={"Cookie": "llm_provider=stub"},
        )
        assert resumed.status_code == 200, case_id
        html = resumed.text

    assert expected_status in html, case_id
    if forbid_execute:
        assert ">Execute<" not in html, case_id
