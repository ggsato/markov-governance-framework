# Markov Governance Demo

Markov Governance Framework のMVPデモ実装です。Single Surface Input から Run を実行し、trace / state / evidence を確認できます。

## 起動手順

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn apps.api.main:app --reload
```

ブラウザ:

- 入力画面: `http://localhost:8000/`
- サンプル実行: `http://localhost:8000/ui/examples`

## テスト

```bash
pytest -q
```

テストは `httpx.AsyncClient + ASGITransport` を使用しています（同期 `TestClient` は未使用）。

## フロント実装方針

FastAPI + サーバレンダリングHTML + Tailwind CDN を採用し、最短実装で2020年代のUI最低品質を満たす構成にしています。

Run API の `run_options` 省略時は Contract どおり `openai_compatible`（`gpt-4.1-mini` / `https://api.openai.com/v1`）を既定とし、ローカル検証時のみ `llm_provider=stub` を選択できます。
