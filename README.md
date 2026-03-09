# Markov Governance Demo

Markov Governance Framework の MVP デモ実装です。Single Surface Input から Run を作成し、`clarify_request`、trace、state、evidence、resolved paths を UI と API の両方で確認できます。

## 起動手順

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn apps.api.main:app --reload
```

ブラウザ:

- 入力画面: `http://localhost:8000/`
- サンプル導線: `http://localhost:8000/ui/examples`

主要 API:

- `POST /api/runs`
- `GET /api/runs/{run_id}`
- `POST /api/runs/{run_id}/resume`
- `GET /api/runs/{run_id}/trace`
- `GET /api/contracts/operations`

## テスト

```bash
pytest -q
```

テストは `httpx.AsyncClient + ASGITransport` を使用しています（同期 `TestClient` は未使用）。

## フロント実装方針

FastAPI + サーバレンダリング HTML + Tailwind CDN を採用し、状態遷移と監査情報を最短で一体表示できるため、このデモに最も短い構成で UI 要件を満たせます。

Run API の `run_options` 省略時は Contract どおり `openai_compatible`（`gpt-4.1-mini` / `https://api.openai.com/v1`）を既定とし、ローカル検証時のみ `llm_provider=stub` を選択できます。

## 確認ポイント

- 曖昧な action request は `clarify_request` を返し、UI の Clarify Panel で full path のまま回答できます。
- Resume 後の結果画面で `resolved paths`、LLM runtime、grounding、evidence 導線を確認できます。
- `GET /api/runs/{run_id}/trace` で blocker と resolved paths をまとめて監査できます。
