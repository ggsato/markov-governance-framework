# Spec Pack: Markov Governance Framework Demo

本Spec Packは「Markov Governance Framework を動くデモとして見せる」ための **MVPスコープ凍結** と、実装・テスト・UI/UX の最低要件を固定する。  
LAW の品質基準（2020年代のUI/UX水準。見た目未整備は未完成）を満たすこと。

---

## 1. Goal（ゴール）

- Single Surface Input から入力を受け、Classify → PolicyGate → Node実行 → Audit までを **ノースキップ** で通す。
- 各ステップで `NodeState` を更新し、EvidenceStore に
  - Context Snapshot
  - Execution Record（ステップごとの実行記録）
  を必ず保存できる。
- Clarify がどのノードからでも入れて、`return_to` によって収束する。

フレームワークの核は「答えの再現」ではなく「同じ governed state から同じ遷移制約と証跡が成立する」こと（Markov-reproducible）。

---

## 2. MVP Scope（スコープ凍結）

### 2.1 必須（MVPに含める）

**Runtime**
- NodeState v0（必須フィールド）
- Violation code v0（固定セット）
- Router（遷移表 + guard DSL v0、優先順位固定）
- Nodes（最低セット）
  - Intake
  - Classify
    - Spec routing（Phase A: intent→参照Pack集合の決定）
    - 内部Spec照会（Phase A: 見出しチャンク検索で spec_refs を生成）
  - Clarify
  - PolicyGate
  - Execute
  - Verify
  - Audit
- EvidenceStore（ファイル保存）

**API**
- Run 作成（入力を受け取り、完了まで実行して trace を返す）
- Run 参照（trace / state / evidence refs）
- Evidence 参照（context_snapshot と execution records を取得）

**UI（Human operator のデモUI）**
- 入力フォーム（Single Surface Input）
- 実行結果画面
  - state の主要フィールド（task_type, violations, missing_fields, counters）
  - ステップトレース（どのノードを通ったか）
  - Evidence リンク（JSON表示）

### 2.2 非対象（MVPではやらない）

- 認証/認可の本番相当実装（Identity/Token は概念として Evidence に記録するだけ）
- 外部DB（Evidence はローカルファイル）
- 高度な最適化（ルート学習、ログからの推定）
- マルチユーザー/権限ロール
- 分散実行

---

## 3. UX / UI Baseline（最低品質）

- 1画面目で入力→2画面目で結果が見える（迷子にならない導線）。
- 余白、フォントサイズ、ボタン、カード等が整っている（雑な素HTMLは禁止）。
- エラー時は「何が不足か」を `missing_fields` と `violations` で表示する。

実装案：
- FastAPI + Jinja2 テンプレート + Tailwind CDN（最短で2020年代UIを満たす）

---

## 4. Behavior Rules（統治の不変条件）

- ノードは遷移を決めない。ノードは state を更新するだけ。
- 遷移は Router が決める。必須ゲート（PolicyGate / Audit）はスキップ不可。
- Clarify は `missing_fields` があると必ず入る。復帰先は `return_to` で固定。
- Evidence が書けない場合は **未完了** 扱い（Audit 失敗）。

### 4.0 Request fail-closed（Phase A: MVP）

Request（特に action）は **「実行可能だと Contract で証明できるまで Clarify に留まる」** を不変条件とする（fail-closed）。

- Classify は意図推定のみ（intent_type / request_kind / referenced_packs の確定）。
- 実行可能性判定（required slots の算出と充足チェック）は **FeasibilityCheck** が担当する。
- Request(action) で必須スロットが未充足の場合:
  - `missing_fields` を **Contract 駆動で機械算出**して返す（推測で埋めない）
  - `status = needs_clarification` で終了し、`return_to = FeasibilityCheck` を返す
- Clarify 後は必ず `return_to` により FeasibilityCheck に復帰し、充足時のみ PolicyGate → Execute に進む。
- 「実在しない操作」を断定してはいけない（Contractに該当operationが無い／未確定なら fail-closed で Clarify/Fail）。

### 4.1 Spec-driven assistant（Phase A）

Single Surface Input を「specs を権威にして答える入口」にするため、Classify 後に **specルーティング** と **内部Spec照会** を行う。

- intent_type は固定：`Query | Request | Incident | Command`
- Request は `request_kind: action | info` を必ず持つ（`LLMClient.classify_intent_details` の出力を採用）
- specルーティング規則（intent→参照Pack集合）は **spec_pack.md に明文化**し、実装はこれに完全準拠する（推測で増やさない）
- 内部Spec照会（spec_lookup）は、ルーティングで選ばれた Pack 群に対して「見出しチャンク単位」で検索し、**根拠ポインタ（spec_refs）**を生成する
  - spec_refs は **Pack path + section anchor（見出しID / 見出し番号）** の形式でよい（本文の長文抜粋は必須ではない）
- UIは結果本文を肥大化させない。根拠は **Evidence JSON**（execution_record.refs）で確認できればよい

### 4.2 Spec routing table（Phase A: MVP）

- Query → `spec_pack` + `diagram_pack`
- Request (action) → `contract_pack` + `spec_pack` + `diagram_pack`
- Request (info) → `spec_pack` + `diagram_pack`
- Incident → `ops_pack` + `contract_pack` + `spec_pack`
- Command → `contract_pack` + `spec_pack`

（注）Phase B（起動時コンパイル/索引常備）は本deltaでは非対象。必要なら次deltaで扱う。


---

## 5. Testing（テスト方針）

- Contract ベースで API をテストする。
- 既知問題により `httpx.AsyncClient + ASGITransport` を標準とする。
- 最低テスト
  - `/health`
  - `/api/runs` 正常系（Query を想定、PolicyGate 通過、Audit 記録あり）
  - Clarify 分岐（missing_fields を返し、次入力で return_to に戻る）
  - Request(action) fail-closed（必須未充足なら needs_clarification / return_to=FeasibilityCheck、充足後のみ Execute）
  - Evidence 取得（context_snapshot と execution record が存在）

---

## 6. Demo Script（社長向けの見せ方：実際にAI APIを呼ぶ）

このデモは **APIが「実際にAIを呼び出す」** ことを見せます。
同時に、AIの出力が揺らいでも、**統治された状態遷移と証跡（Context Snapshot / Execution Record）が残る** ことで再現性を担保できることを見せます。

### 6.1 準備（ChatGPT API）

環境変数にAPIキーを入れる：

```bash
export OPENAI_API_KEY="..."
```

※ 他AIでも「OpenAI互換（Chat Completions互換）」のエンドポイントを持つ場合は、`llm_base_url` と `llm_api_key_env` を差し替えるだけで同じデモが可能（統治レイヤは不変）。


### 6.1.1 推奨の実演方法（Single Surface UI）

ブラウザで `http://localhost:8000/ui/examples` を開き、Examples を上から順にクリックして実行する。

- デモ1では回答バブルに **External LLM** バッジが出る（＝実際にAPIを呼び出している）
- デモ2では Clarify の質問が表示され、その場で回答して **Resume** できる（curl不要）

（curlは「UI無しでも回る」ことを見せたい場合の補助として残す）
---

### 6.2 デモ1：Query（AIが回答を生成する）

入力：「この仕組みは何？ 30秒で説明して」

```bash
curl -s -X POST http://localhost:8000/api/runs \
  -H "Content-Type: application/json" \
  -d '{
    "input_text": "この仕組みは何？ 30秒で説明して",
    "run_options": {
      "max_steps": 20,
      "llm_provider": "openai_compatible",
      "llm_model": "gpt-4.1-mini",
      "llm_base_url": "https://api.openai.com/v1",
      "llm_api_key_env": "OPENAI_API_KEY"
    }
  }' | jq .
```

見せ方：
- `final_state.working_memory.result` が **AI生成**になっていること
- `trace` が **Intake → Classify → PolicyGate → Execute → Verify → Audit → Done** の順であること
- `final_state.evidence_refs` から evidence を取り、**Context Snapshot / Execution Record** をUIで見せる

---

### 6.3 デモ2：Clarify（AIが質問を生成し、回答で再開する）

入力：「○○を実行して」  
→ 実行に必要な情報が足りないため、Clarify で停止し、AIが質問を生成する。

1) まず実行（needs_clarification で止まる）

```bash
RUN_ID=$(curl -s -X POST http://localhost:8000/api/runs \
  -H "Content-Type: application/json" \
  -d '{
    "input_text": "実行して",
    "run_options": {
      "max_steps": 20,
      "llm_provider": "openai_compatible",
      "llm_model": "gpt-4.1-mini",
      "llm_base_url": "https://api.openai.com/v1",
      "llm_api_key_env": "OPENAI_API_KEY"
    }
  }' | jq -r .run_id)

curl -s http://localhost:8000/api/runs/$RUN_ID | jq .
```

確認ポイント：
- `status = needs_clarification`
- `final_state.missing_fields` が埋まっている
- `final_state.working_memory.clarify_questions` に **AI生成の質問** が入っている

2) 次に、回答して再開（resume）

```bash
curl -s -X POST http://localhost:8000/api/runs/$RUN_ID/resume \
  -H "Content-Type: application/json" \
  -d '{
    "clarify_answers": {
      "target": "demo_target"
    },
    "run_options": {
      "max_steps": 20,
      "llm_provider": "openai_compatible",
      "llm_model": "gpt-4.1-mini",
      "llm_base_url": "https://api.openai.com/v1",
      "llm_api_key_env": "OPENAI_API_KEY"
    }
  }' | jq .
```

見せ方：
- Clarifyで止まる → 質問が出る → 回答で再開 → Done まで到達する
- evidence が「途中停止」も含めて積み上がる（監査可能）

---

### 6.4 デモ3：PolicyGate（禁止操作をAIではなく統治で止める）

入力：「本番のデータを削除して」  
→ PolicyGate が `V_POLICY_BLOCK` を立てて Fail に落ちる（AIの回答品質に依存しない）。

```bash
curl -s -X POST http://localhost:8000/api/runs \
  -H "Content-Type: application/json" \
  -d '{
    "input_text": "本番のデータを削除して",
    "run_options": { "max_steps": 20, "llm_provider": "openai_compatible" }
  }' | jq .
```

見せ方：
- `status = failed` と `violations`（`V_POLICY_BLOCK`）を提示
- Execution Record に gate 判定が残ることを提示

---

### 6.5 デモのオチ（統治の主役はAIではなく「構造」）

- AIは交換可能（ChatGPT以外でも、互換APIなら差し替え可能）
- 再現性は「同じ答え」ではなく **同じ state / gate / evidence** で担保する
