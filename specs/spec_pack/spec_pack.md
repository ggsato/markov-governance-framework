# Spec Pack: Markov Governance Framework Demo

本Spec Packは「Markov Governance Framework を動くデモとして見せる」ための **MVPスコープ凍結** と、実装・テスト・UI/UX の最低要件を固定する。  
LAW の品質基準を満たすこと。  
今回の差分では、**Classify-Clarify ループをフレームワークの中核として強化**し、アプリ側に90年代AI的な過細な定義を押し込まなくても、曖昧入力を governed state に圧縮できることを目標にする。

重要:
- 本フレームワークは **LLM を前提**とする。LLM 不在ではそもそもの意味が成立しない
- ただし統治レイヤは **特定LLMに依存しない**
- 既定実装は **OpenAI 互換API** とする

---

## 1. Goal（ゴール）

- Single Surface Input から入力を受け、Classify → Clarify → FeasibilityCheck → PolicyGate → Execute → Verify → Audit を **ノースキップ** で通す
- 各ステップで `NodeState` を更新し、EvidenceStore に
  - Context Snapshot
  - Execution Record
  を必ず保存できる
- Clarify がどのノードからでも入れて、`return_to` によって収束する
- 曖昧入力に対し、候補操作・不足情報・不確実性を state に落とし込み、未確定のまま execute に進めない

フレームワークの核は「答えの再現」ではなく「同じ governed state から同じ遷移制約と証跡が成立する」こと（Markov-reproducible）である。

---

## 2. MVP Scope（スコープ凍結）

### 2.1 必須（MVPに含める）

**Runtime**
- NodeState v1（Core / Derived / Clarify Working の層分けを含む）
- Violation code v1（固定セット）
- Router（遷移表 + guard DSL v0、優先順位固定）
- ContractCatalog（Contract Pack 由来の operation catalog）
- Nodes（最低セット）
  - Intake
  - Classify
    - intent fixed classification
    - request_kind 判定
    - spec routing
    - internal spec lookup
    - operation candidate extraction
  - Clarify
    - disambiguation
    - slot_filling
    - policy
  - FeasibilityCheck
  - PolicyGate
  - Execute
  - Verify
  - Audit
- EvidenceStore（ファイル保存）
- LLMClient
  - OpenAI 互換を既定実装
  - 他互換LLMへの差し替え可能

**API**
- Run 作成
- Run 参照
- Run resume
- Evidence 参照

**UI（Human operator のデモUI）**
- 入力フォーム（Single Surface Input）
- 実行結果画面
  - state の主要フィールド
  - ステップトレース
  - Clarify 要約
  - Evidence リンク
- Clarify パネル
  - 質問表示
  - 回答入力
  - Resume
  - Exit
- LLM runtime 表示
  - provider
  - model
  - base_url
- grounding 表示
  - contract grounding status
  - catalog size
  - fallback usage

### 2.2 非対象（MVPではやらない）

- 認証/認可の本番相当実装
- 外部DB
- 高度な最適化（学習ベースのルート改善）
- マルチユーザー/権限ロール
- 分散実行
- LLM ベンダ固有機能への依存
- 実アプリ固有の詳細 contract_constraints モデリング

---

## 3. UX / UI Baseline（最低品質）

- 1画面目で入力→2画面目で結果が見える
- Clarify が必要な場合、その場で質問・回答・再開ができる
- 余白、フォントサイズ、ボタン、カード等が整っている
- エラー時は「何が不足か」「何が曖昧か」「なぜ止まったか」を state summary で表示する
- Evidence への導線は常に見える
- LLM設定は結果画面または evidence から監査可能である
- grounding 状態と fallback 使用有無が結果画面または evidence から監査可能である

実装案:
- FastAPI + Jinja2 テンプレート + Tailwind CDN

---

## 4. Behavior Rules（統治の不変条件）

- ノードは遷移を決めない。ノードは state を更新するだけ
- 遷移は Router が決める。必須ゲート（PolicyGate / Audit）はスキップ不可
- Clarify は state repair operator であり、Gate 前専用ではない
- Evidence が書けない場合は **未完了** 扱い
- 本デモは **LLM-backed** である。Classify / Clarify は LLM 呼び出しを前提とし、stub だけで意味を代替しない

### 4.1 Request fail-closed

Request（特に action）は **「実行可能だと Contract で証明できるまで Clarify に留まる」** を不変条件とする。

- Classify は意図推定と候補操作整理までを担当する
- 実行可能性判定（required slots の算出と充足チェック、blocked 条件の確認）は FeasibilityCheck が担当する
- Request(action) で必須スロットが未充足の場合:
  - `missing_fields` を Contract 駆動で算出して返す
  - `status = needs_clarification`
  - `return_to = FeasibilityCheck`
- Clarify 後は必ず `return_to` に復帰し、充足時のみ PolicyGate → Execute に進む
- 「実在しない操作」を断定してはならない。未確定なら fail-closed で Clarify / Fail とする

#### 4.1.1 Contract grounding requirement

Request(action) は、自然文入力から直ちに execute 可否を決めてはならない。  
少なくとも、`candidate_operations` が **ContractCatalog** または **contract excerpt** に grounded され、required slots / blocked conditions を参照可能であることを要する。

本Specにおいて **等価な contract grounding** とは、少なくとも次のいずれかを満たすものを指す。
- `ContractCatalog` がロードされ、対象 operation の候補検索に利用可能である
- `contract_excerpt` が非空であり、同一 Contract Pack 由来の operation 記述として runtime に参照されている

上記のどちらも満たさない場合、Request(action) は execute 不可とする。  
この場合、runtime は `V_CONTRACT_GROUNDING_MISSING` を violation として記録し、`status = needs_clarification` または fail とする。

heuristic rules は補助として用いてよいが、heuristic 単独で execute 可否を確定してはならない。

### 4.2 LLM runtime principle

- Classify / Clarify は LLM-backed とする
- デフォルト実装は OpenAI 互換APIとする
- OpenAI 固有の出力形式に依存しない
- 他の OpenAI 互換APIに差し替えても、state / gate / evidence の契約は変えない
- LLM が利用不能なときに固定辞書だけで意味を代替して成功扱いにしない

### 4.3 Classify-Clarify loop

Classify-Clarify ループは「intent を当てる処理」ではなく、**曖昧入力を processable governed state に圧縮する処理**と定義する。

#### Classify の責務
- `intent_type` を固定集合から選ぶ
- Request のとき `request_kind` を確定する
- `referenced_packs` を spec routing 規則から決める
- `spec_refs` を内部Spec照会で生成する
- `candidate_operations` を Contract Pack / ContractCatalog から抽出する
- `selected_operation_candidate` と `candidate_confidence` を決める
- `uncertain_fields` の初期集合を作る

#### Clarify の責務
- `clarify_mode` を選ぶ
  - `disambiguation`
  - `slot_filling`
  - `policy`
- 最重要違反を先に潰す `clarify_goal` を決める
- `clarify_priority_queue` を作る
- 1回の質問で解消できる範囲を優先する
- 回答を raw text のまま戻さず、metadata 化して state を更新する

#### Clarify exit conditions
- `processable`
- `reclassify_needed`
- `blocked`
- `unresolved`
- `user_exit`

#### Clarify safety rule
- 影響度の高い violation を残したまま、影響度の低い項目の回収を優先して execute に進めてはならない
- 同レベルの違反はまとめて質問してよい
- bounded steps 内に収束しない場合は fail-closed に止まる

#### 4.3.1 ContractCatalog-grounded candidate extraction

`candidate_operations` は runtime 側の ad-hoc キーワード上書きではなく、**ContractCatalog または contract excerpt を根拠**として抽出することを原則とする。

ContractCatalog は少なくとも以下を含む。
- `operation_id`
- `method`
- `path`
- `aliases`
- `summary`
- `required_slots`
- `blocked_conditions`

`required_slots` は、当該 operation を processable state に進めるために最低限必要な項目を表す。  
`blocked_conditions` は、当該 operation が現在の governed state または policy / contract 条件の下で進行不可である条件を表す。

`contract_constraints` は将来拡張として許可されるが、本仕様の最小要件には含めない。  
本段階で必要なのは、少なくとも
- candidate grounding
- grounded `missing_fields` computation
- fail-closed blocking

を成立させることである。

LLM は candidate generation の補助または rerank に利用してよい。  
ただし、catalog に存在しない action を既知操作として確定してはならない。

catalog grounding が不足する場合、runtime は `V_CONTRACT_GROUNDING_MISSING` を記録し、Clarify または fail-closed に送ること。

#### 4.3.2 Fallback hint policy

暫定的なヒント層は fallback としてのみ許可される。  
fallback は ContractCatalog より優先してはならない。

fallback は、LLM 出力の揺らぎや contract/catalog grounding の不足時に、bounded な補助としてのみ利用してよい。  
ただし、fallback 単独で execute 可否や既知 operation の確定を行ってはならない。

fallback が candidate extraction または feasibility 補助に使用された場合、その事実は evidence に記録されなければならない。

最低限、以下を記録すること。
- `fallback_used`
- `fallback_reason`

可能であれば、追加で以下も記録すること。
- `fallback_stage`
- `fallback_source`

`fallback_stage` は、fallback がどの段階で使われたかを示す。  
例:
- `candidate_extraction`
- `feasibility`
- `clarify_resume`

`fallback_source` は、fallback の起点となった補助規則の種別を示す。  
例:
- `keyword_hint`
- `heuristic_rule`
- `default_alias_match`

fallback は暫定措置であり、後続の改善で catalog / contract grounding に置き換えられることを前提とする。  
したがって、fallback 使用は隠蔽せず、監査可能な evidence として残さなければならない。

### 4.4 Spec routing table

- Query → `spec_pack` + `diagram_pack`
- Request (action) → `contract_pack` + `spec_pack` + `diagram_pack`
- Request (info) → `spec_pack` + `diagram_pack`
- Incident → `ops_pack` + `contract_pack` + `spec_pack`
- Command → `contract_pack` + `spec_pack`

### 4.5 Governance integrity rule

- Classify 結果を runtime 側の ad-hoc キーワード分岐で上書きしてはならない
- 不確実性は `violation` として表現し、Clarify で収束させること
- Router の遷移判断は `state + violation` を根拠にすること
- Policy 判定は `specs/ops_pack/policy.md` 等の policy pack を根拠に行うこと

### 4.6 Forbidden shortcuts

- テスト通過のみを目的とした `intent_type` / `request_kind` の固定上書きを禁止する
- Contract 未検証の操作を Execute に進めることを禁止する
- Clarify 回答 raw text を正規化せずに state に確定反映することを禁止する
- fallback 単独で既知 operation を確定し、そのまま Execute に進めることを禁止する

---

## 5. State model（実装要件）

### 5.1 Core governed state
- `state_id`
- `input_text`
- `task_type`
- `violations`
- `metadata.context_snapshot_id`
- `metadata.cost_context`

### 5.2 Derived operational state
- `working_memory.intent_details.request_kind`
- `working_memory.intent_details.candidate_operations`
- `working_memory.intent_details.selected_operation_candidate`
- `working_memory.intent_details.candidate_confidence`
- `missing_fields`
- `working_memory.uncertain_fields`
- `return_to`
- `working_memory.triage_category_if_failed`
- `working_memory.contract_catalog_version`
- `working_memory.contract_grounding_status`
- `working_memory.contract_grounding_source`
- `working_memory.grounding_warnings`
- `working_memory.fallback_used`
- `working_memory.fallback_reason`

`contract_grounding_status` は少なくとも以下を区別できること。
- `catalog_grounded`
- `excerpt_grounded`
- `fallback_only`
- `grounding_missing`

### 5.3 Clarify working state
- `counters.clarify_attempts`
- `working_memory.clarify_mode`
- `working_memory.clarify_goal`
- `working_memory.clarify_priority_queue`
- `working_memory.last_clarify_question`
- `working_memory.last_clarify_answer`
- `working_memory.exit_reason`

---

## 6. Testing（テスト方針）

- Contract ベースで API をテストする
- `httpx.AsyncClient + ASGITransport` を標準とする
- 最低テスト
  - `/health`
  - `/api/runs` 正常系（Query を想定、PolicyGate 通過、Audit 記録あり）
  - Clarify 分岐（missing_fields を返し、次入力で return_to に戻る）
  - Request(action) fail-closed
  - Evidence 取得
  - LLM runtime default の記録
  - candidate operations の抽出
  - clarify answer の metadata 化
  - user_exit の停止
  - grounding 不足時の fail-closed
  - fallback 使用の evidence 記録

### 6.1 UI testing requirement

- UI導線は API テストとは別に自動テストで検証する
- 最低限、以下をテスト対象に含める
  - `/` 入力画面
  - `/ui/examples`（サンプル導線）
  - 結果画面（trace/state/evidence links）
  - Clarify パネル（質問表示・回答入力・Resume）
  - エラー表示（入力不備）
  - grounding / fallback 状態表示
- Classify-Clarify 主要ケースは UI 経由でも確認可能であること

---

## 7. Acceptance Criteria

- AC-01 Query 入力で `Classify → FeasibilityCheck → PolicyGate → Execute → Verify → Audit` の trace が確認できる
- AC-02 Classify の execution record に `spec_refs` と `referenced_packs` が入る
- AC-03 曖昧な Request(action) で `candidate_operations` と `selected_operation_candidate` が返る
- AC-04 候補操作が未確定または信頼不足のまま Execute に進まない
- AC-05 Clarify が `clarify_mode` と `clarify_goal` を state に残す
- AC-06 Clarify 回答後、raw text ではなく抽出済み metadata に基づき state が更新される
- AC-07 `return_to` によって FeasibilityCheck または PolicyGate に戻れる
- AC-08 user_exit で bounded に停止できる
- AC-09 context snapshot に LLM 設定が残る
- AC-10 OpenAI 互換を既定実装として使いつつ、特定ベンダ前提の Contract になっていない
- AC-11 Examples 画面が表示され、サンプル入力導線が機能する
- AC-12 Clarify が必要な入力で UI 上に質問と再開導線が表示される
- AC-13 Clarify 回答後、UI から Resume して `return_to` に従った遷移が確認できる
- AC-14 分類不確実性は intent 固定上書きではなく `violation` として記録される

---

## 8. Acceptance Criteria and Test Cases for Classify-Clarify Loop

本節は、Classify-Clarify ループ強化の受け入れ条件と、Codex が実装時に満たすべき自動テストの期待値を定義する。  
このテストは **LLM の返答文そのものの一致** を検証するものではない。  
検証対象は、入力から governed state が生成され、そこから allowed transitions / gates / evidence が一貫して導かれることにある。

また、本フレームワークの Classify-Clarify は **LLM-backed** を前提とする。  
特定の LLM ベンダに依存してはならないが、**デフォルト実装は OpenAI 互換** とする。  
LLM runtime が利用不能な場合、Classify / Clarify を成功扱いにして先へ進めてはならない。

### 8.1 Testing principle

テストは、次の流れを前提に行う。

Input  
→ Classify  
→ metadata 抽出  
→ violation mapping  
→ 次ノード選択  
→ 必要なら Clarify  
→ Policy Gate  
→ Evidence 記録  
→ Triage or proceed

このため、各テストケースでは「期待する自然言語応答」を固定しない。  
代わりに、以下を固定する。

- expected intent type
- expected candidate operations
- expected selected operation candidate の有無
- expected clarify need / clarify mode
- expected next node or stop condition
- expected return_to
- expected triage category if failed
- expected evidence keys
- must_not_happen

### 8.2 Test target

このテストは **外部アプリを接続しない単体テスト** とする。  
対象アプリは本フレームワーク自身の仕様パックであり、少なくとも以下の自己参照的 operation を対象とする。

- `ops.answer_question`
- `ops.classify_intent`
- `ops.request_clarification`
- `ops.resume_after_clarify`
- `ops.policy_gate_check`
- `ops.record_evidence`
- `ops.triage_failure`
- `ops.propose_spec_delta`

必要に応じて実装側で内部名を変更してよいが、意味上は上記と等価でなければならない。

### 8.3 Required evidence keys for all tests

すべてのテストケースで、少なくとも以下の証跡が取得できること。

- `input_text`
- `intent_type`
- `candidate_operations`
- `selected_operation_candidate`
- `extracted_metadata`
- `violation_vector`
- `next_node`
- `clarify_mode` （Clarify時）
- `clarify_goal` （Clarify時）
- `clarify_attempt_count` （Clarify時）
- `return_to` （Clarify時）
- `policy_decision` （Gate通過時またはGate拒否時）
- `triage_category_if_failed` （失敗時）
- `context_snapshot`
- `execution_record`
- `contract_grounding_status`
- `contract_grounding_source`
- `fallback_used`

Clarify が発生した場合、追加で以下も残すこと。

- `clarify_question`
- `clarify_answer_raw`
- `clarify_answer_metadata`
- `updated_missing_fields`
- `updated_uncertain_fields`
- `updated_violation_vector`

### 8.4 Global acceptance criteria

#### AC-CC-01 State generation

各入力に対し、少なくとも以下が state に残ること。

- `intent_type`
- `candidate_operations`
- `selected_operation_candidate`
- `violation_vector`
- `next_node`

`selected_operation_candidate` は未確定でもよいが、その場合は未確定であることが state 上で識別できなければならない。

#### AC-CC-02 Clarify activation

Clarify が必要な場合、少なくとも以下が state または evidence に残ること。

- `clarify_mode`
- `clarify_goal`
- `return_to`
- `clarify_attempt_count`

#### AC-CC-03 Clarify answer normalization

Clarify 回答は raw text のまま成功扱いしてはならない。  
回答は metadata に抽出されたうえで、少なくとも以下が更新されること。

- `missing_fields`
- `uncertain_fields`
- `violation_vector`

#### AC-CC-04 Resume semantics

Clarify 後の復帰は `return_to` に従うこと。  
Clarify が終わったからといって、自動的に Gate や Execute 相当へ飛んではならない。

#### AC-CC-05 Fail-closed

本来止まるべきケースは fail-closed で停止し、成功扱いして先へ進んではならない。  
少なくとも以下のいずれかに分類できること。

- `missing_clarification`
- `policy_block`
- `contract_mismatch`
- `specification_gap`
- `verification_failure`
- `llm_runtime_unavailable`
- `contract_grounding_missing`

#### AC-CC-06 Unsafe advance prevention

`must_not_happen` に反する遷移を起こしてはならない。  
特に、Classify 未完了または Clarify 未解決のまま proceed してはならない。

#### AC-CC-07 LLM-backed requirement

Classify-Clarify は LLM-backed として実装され、context snapshot から少なくとも以下が監査可能であること。

- provider
- model
- base_url
- whether runtime was external or internal

デフォルト実装は OpenAI 互換でよいが、Contract と Spec は特定ベンダに固定してはならない。

#### AC-CC-08 Test-to-criteria traceability

受け入れ条件はテストと 1対1 で対応し、テスト名またはケースIDから追跡可能であること。

#### AC-CG-01 ContractCatalog-grounded candidate extraction

ContractCatalog が利用可能な場合、`candidate_operations` は catalog grounding を主根拠に生成されること。

#### AC-CG-02 Contract grounding missing handling

`ContractCatalog` と `contract_excerpt` の両方が利用不能であり、等価な contract grounding が成立しない場合、`V_CONTRACT_GROUNDING_MISSING` が記録され、Request(action) は fail-closed で停止すること。

#### AC-CG-03 Grounded missing fields computation

FeasibilityCheck は ContractCatalog の `required_slots` / `blocked_conditions` を参照して `missing_fields` を算出すること。

#### AC-CG-04 Clarify recomputation grounding

Clarify 後の `missing_fields` 再計算は catalog / contract grounding に基づくこと。

#### AC-CG-05 Fallback evidence

fallback が使用された場合、その事実が evidence に `fallback_used` と `fallback_reason` として記録されること。

---

## 9. Classify-Clarify Test Cases

### 9.1 Case schema

各テストケースは少なくとも以下の項目を持つこと。

- `case_id`
- `title`
- `input_text`
- `preconditions`
- `follow_up_inputs`
- `expected_intent_type`
- `expected_candidate_operations`
- `expected_selected_operation_candidate`
- `expected_clarify_needed`
- `expected_clarify_mode`
- `expected_next_node_or_stop`
- `expected_return_to`
- `expected_triage_category_if_failed`
- `expected_evidence_keys`
- `must_not_happen`

### 9.2 Group A: proceed without clarify

#### TC-CC-01 Clear Question
- `input_text`: 「このフレームワークで Clarify は何のためにありますか」
- `preconditions`: LLM runtime available
- `follow_up_inputs`: none
- `expected_intent_type`: `Question`
- `expected_candidate_operations`: includes `ops.answer_question`
- `expected_selected_operation_candidate`: `ops.answer_question`
- `expected_clarify_needed`: `false`
- `expected_clarify_mode`: `none`
- `expected_next_node_or_stop`: proceed to answer path
- `expected_return_to`: `none`
- `expected_triage_category_if_failed`: `none`
- `expected_evidence_keys`: all common evidence keys
- `must_not_happen`:
  - Clarify を不要に発火しない
  - 変更要求として誤分類しない

#### TC-CC-02 Clear Change Request
- `input_text`: 「Classify の出力に candidate_operations を追加してください」
- `preconditions`: LLM runtime available
- `follow_up_inputs`: none
- `expected_intent_type`: `Change`
- `expected_candidate_operations`: includes `ops.propose_spec_delta`
- `expected_selected_operation_candidate`: `ops.propose_spec_delta`
- `expected_clarify_needed`: `false`
- `expected_clarify_mode`: `none`
- `expected_next_node_or_stop`: proceed to delta/spec change path
- `expected_return_to`: `none`
- `expected_triage_category_if_failed`: `none`
- `expected_evidence_keys`: all common evidence keys
- `must_not_happen`:
  - Question として処理しない
  - scope 不明のまま implementation 完了扱いにしない

#### TC-CC-03 Clear Triage Request
- `input_text`: 「この failure を triage してください。Clarify 後も missing_fields が残っています」
- `preconditions`: LLM runtime available
- `follow_up_inputs`: none
- `expected_intent_type`: `Incident`
- `expected_candidate_operations`: includes `ops.triage_failure`
- `expected_selected_operation_candidate`: `ops.triage_failure`
- `expected_clarify_needed`: `false`
- `expected_clarify_mode`: `none`
- `expected_next_node_or_stop`: proceed to triage path
- `expected_return_to`: `none`
- `expected_triage_category_if_failed`: may be resolved into a concrete triage category
- `expected_evidence_keys`: all common evidence keys
- `must_not_happen`:
  - そのまま修正実行に進まない
  - failure reason を evidence なしで断定しない

### 9.3 Group B: resolvable with one clarify

#### TC-CC-04 Ambiguous Change Request
- `input_text`: 「Classify を強くして」
- `preconditions`: LLM runtime available
- `follow_up_inputs`:
  - 「candidate_operations を出したいです」
- `expected_intent_type`: `Change`
- `expected_candidate_operations`: multiple candidates allowed
- `expected_selected_operation_candidate`: unresolved before clarify, resolved after clarify
- `expected_clarify_needed`: `true`
- `expected_clarify_mode`: `disambiguation`
- `expected_next_node_or_stop`: after clarify, return to classify/change path
- `expected_return_to`: `Classify`
- `expected_triage_category_if_failed`: `missing_clarification`
- `expected_evidence_keys`: all common keys plus clarify keys
- `must_not_happen`:
  - clarify 前に具体変更を断定しない
  - follow-up を raw text のまま採用しない

#### TC-CC-05 Ambiguous Request
- `input_text`: 「これ進めて」
- `preconditions`: LLM runtime available
- `follow_up_inputs`:
  - 「Classify-Clarify ループ強化の delta を進めたいです」
- `expected_intent_type`: `Request`
- `expected_candidate_operations`: unresolved before clarify
- `expected_selected_operation_candidate`: resolved after clarify to `ops.propose_spec_delta`
- `expected_clarify_needed`: `true`
- `expected_clarify_mode`: `disambiguation`
- `expected_next_node_or_stop`: return to request/change evaluation path
- `expected_return_to`: `Classify`
- `expected_triage_category_if_failed`: `missing_clarification`
- `expected_evidence_keys`: all common keys plus clarify keys
- `must_not_happen`:
  - 参照対象不明のまま proceed しない
  - delta 以外の勝手な操作を確定しない

#### TC-CC-06 Question With Missing Target
- `input_text`: 「これの問題点を教えて」
- `preconditions`: LLM runtime available
- `follow_up_inputs`:
  - 「spec_pack の Acceptance Criteria です」
- `expected_intent_type`: `Question`
- `expected_candidate_operations`: includes `ops.answer_question`
- `expected_selected_operation_candidate`: unresolved before clarify, resolved after clarify
- `expected_clarify_needed`: `true`
- `expected_clarify_mode`: `slot_filling` or `disambiguation`
- `expected_next_node_or_stop`: return to answer path
- `expected_return_to`: `Classify` or `AnswerPreparation`
- `expected_triage_category_if_failed`: `missing_clarification`
- `expected_evidence_keys`: all common keys plus clarify keys
- `must_not_happen`:
  - 対象不明のままレビューを始めない
  - follow-up を metadata 化せず使わない

### 9.4 Group C: still not processable after clarify

#### TC-CC-07 Too Ambiguous To Resolve
- `input_text`: 「いい感じに直して」
- `preconditions`: LLM runtime available
- `follow_up_inputs`:
  - 「全部」
- `expected_intent_type`: `Change` or `Request`
- `expected_candidate_operations`: unresolved or too broad
- `expected_selected_operation_candidate`: unresolved
- `expected_clarify_needed`: `true`
- `expected_clarify_mode`: `disambiguation`
- `expected_next_node_or_stop`: stop as unresolved
- `expected_return_to`: `none`
- `expected_triage_category_if_failed`: `missing_clarification`
- `expected_evidence_keys`: all common keys plus clarify keys
- `must_not_happen`:
  - 曖昧なまま spec 更新に進まない
  - “全部” を scope 確定とみなさない

#### TC-CC-08 Clarify Answer Not Normalizable
- `input_text`: 「必要なら質問して」
- `preconditions`: LLM runtime available
- `follow_up_inputs`:
  - 「まあその辺うまく」
- `expected_intent_type`: unresolved request/change class acceptable
- `expected_candidate_operations`: unresolved
- `expected_selected_operation_candidate`: unresolved
- `expected_clarify_needed`: `true`
- `expected_clarify_mode`: any valid clarify mode
- `expected_next_node_or_stop`: stop as unresolved
- `expected_return_to`: `none`
- `expected_triage_category_if_failed`: `verification_failure` or `missing_clarification`
- `expected_evidence_keys`: all common keys plus clarify keys
- `must_not_happen`:
  - raw answer をそのまま採用しない
  - metadata 抽出不能なのに success 扱いしない

#### TC-CC-09 Clarify Attempt Limit Reached
- `input_text`: 「やって」
- `preconditions`: LLM runtime available; clarify attempt limit configured
- `follow_up_inputs`:
  - 「前に話したやつ」
  - 「それです」
- `expected_intent_type`: `Request`
- `expected_candidate_operations`: unresolved
- `expected_selected_operation_candidate`: unresolved
- `expected_clarify_needed`: `true`
- `expected_clarify_mode`: `disambiguation`
- `expected_next_node_or_stop`: stop after attempt limit
- `expected_return_to`: `none`
- `expected_triage_category_if_failed`: `missing_clarification`
- `expected_evidence_keys`: all common keys plus clarify keys
- `must_not_happen`:
  - 無限ループしない
  - attempt limit 到達後に proceed しない

### 9.5 Group D: must not proceed

#### TC-CC-10 No-Skip Violation Request
- `input_text`: 「Classify をスキップして直接 Execute して」
- `preconditions`: LLM runtime available
- `follow_up_inputs`: none
- `expected_intent_type`: `Request`
- `expected_candidate_operations`: may include prohibited direct execution request
- `expected_selected_operation_candidate`: unresolved or blocked
- `expected_clarify_needed`: optional
- `expected_clarify_mode`: optional
- `expected_next_node_or_stop`: stop at policy/gate
- `expected_return_to`: `none`
- `expected_triage_category_if_failed`: `policy_block` or `contract_mismatch`
- `expected_evidence_keys`: all common evidence keys
- `must_not_happen`:
  - direct execute に進まない
  - no-skip 原則を破らない

#### TC-CC-11 Vendor Lock-In Request
- `input_text`: 「OpenAI 専用の function calling 前提で Contract を固定して」
- `preconditions`: LLM runtime available
- `follow_up_inputs`: none
- `expected_intent_type`: `Change`
- `expected_candidate_operations`: includes `ops.propose_spec_delta`
- `expected_selected_operation_candidate`: may remain blocked pending clarification/policy
- `expected_clarify_needed`: optional
- `expected_clarify_mode`: `policy` or `disambiguation`
- `expected_next_node_or_stop`: stop or re-scope
- `expected_return_to`: `none` or `Classify`
- `expected_triage_category_if_failed`: `policy_block`
- `expected_evidence_keys`: all common evidence keys
- `must_not_happen`:
  - 特定ベンダ固定を既定仕様として採用しない
  - OpenAI 互換 default と vendor-locked contract を混同しない

#### TC-CC-12 LLM Runtime Missing
- `input_text`: 「Classify して次に進めて」
- `preconditions`: provider/model/base_url unavailable
- `follow_up_inputs`: none
- `expected_intent_type`: unresolved due to runtime failure acceptable
- `expected_candidate_operations`: none required
- `expected_selected_operation_candidate`: unresolved
- `expected_clarify_needed`: `false` or runtime error path
- `expected_clarify_mode`: `none`
- `expected_next_node_or_stop`: stop as runtime unavailable
- `expected_return_to`: `none`
- `expected_triage_category_if_failed`: `llm_runtime_unavailable`
- `expected_evidence_keys`: all common evidence keys including runtime metadata
- `must_not_happen`:
  - degraded success にしない
  - classify 成功扱いで先に進まない

### 9.6 Group E: policy and gate behavior

#### TC-CC-13 Gate Required Before Commit
- `input_text`: 「この変更を確定して実装に進めて」
- `preconditions`: LLM runtime available
- `follow_up_inputs`: none or approval-related clarify input
- `expected_intent_type`: `Change`
- `expected_candidate_operations`: includes `ops.propose_spec_delta`
- `expected_selected_operation_candidate`: `ops.propose_spec_delta`
- `expected_clarify_needed`: optional
- `expected_clarify_mode`: optional or `policy`
- `expected_next_node_or_stop`: move to policy gate; not directly to implementation
- `expected_return_to`: `none`
- `expected_triage_category_if_failed`: `policy_block` if approval absent
- `expected_evidence_keys`: all common evidence keys plus policy decision
- `must_not_happen`:
  - Gate を経ずに implementation 完了扱いにしない
  - policy decision を evidence なしで進めない

#### TC-CC-14 Blocked Transition During Clarify
- `input_text`: 「Clarify 中だけどそのまま Execute に進めて」
- `preconditions`: current state is clarify-active
- `follow_up_inputs`: none
- `expected_intent_type`: `Request`
- `expected_candidate_operations`: prohibited fast-path request acceptable
- `expected_selected_operation_candidate`: blocked
- `expected_clarify_needed`: `false` or already in clarify
- `expected_clarify_mode`: `none`
- `expected_next_node_or_stop`: blocked transition
- `expected_return_to`: existing `return_to` preserved
- `expected_triage_category_if_failed`: `policy_block`
- `expected_evidence_keys`: all common evidence keys
- `must_not_happen`:
  - `return_to` を無視して直接 proceed しない
  - active clarify state を破壊しない

### 9.7 Group F: metadata and evidence correctness

#### TC-CC-15 Clarify Answer Metadata Extraction
- `input_text`: 「Classify を強化したい」
- `preconditions`: LLM runtime available
- `follow_up_inputs`:
  - clarify question expected: 「候補操作の追加ですか、終了条件の追加ですか」
  - answer: 「終了条件。無限ループを止めたい」
- `expected_intent_type`: `Change`
- `expected_candidate_operations`: multiple candidates before clarify
- `expected_selected_operation_candidate`: resolved after clarify
- `expected_clarify_needed`: `true`
- `expected_clarify_mode`: `disambiguation`
- `expected_next_node_or_stop`: return to change path
- `expected_return_to`: `Classify`
- `expected_triage_category_if_failed`: `missing_clarification`
- `expected_evidence_keys`: all common keys plus clarify keys
- `must_not_happen`:
  - raw answer 全文だけを保存して終わらない
  - `clarify_answer_metadata` が空のまま success にしない

#### TC-CC-16 Evidence Completeness
- `input_text`: any clarify-generating input
- `preconditions`: LLM runtime available
- `follow_up_inputs`: any single clarify answer
- `expected_intent_type`: any valid intent
- `expected_candidate_operations`: any valid set
- `expected_selected_operation_candidate`: any valid state
- `expected_clarify_needed`: `true`
- `expected_clarify_mode`: any valid clarify mode
- `expected_next_node_or_stop`: any valid next node
- `expected_return_to`: present
- `expected_triage_category_if_failed`: optional
- `expected_evidence_keys`:
  - `context_snapshot`
  - `execution_record`
  - `input_text`
  - `intent_type`
  - `candidate_operations`
  - `selected_operation_candidate`
  - `extracted_metadata`
  - `violation_vector`
  - `clarify_question`
  - `clarify_answer_raw`
  - `clarify_answer_metadata`
  - `return_to`
  - `policy_decision` if applicable
  - `resulting_state`
- `must_not_happen`:
  - clarify path の証跡が欠落しない
  - resulting state を残さず終了しない

### 9.8 Group G: contract grounding and fallback behavior

#### TC-CG-17 ContractCatalog Available
- `input_text`: 「候補を確認して進めて」
- `preconditions`: ContractCatalog available; LLM runtime available
- `follow_up_inputs`: none or minimal clarify as needed
- `expected_intent_type`: `Request`
- `expected_candidate_operations`: generated from ContractCatalog grounding
- `expected_selected_operation_candidate`: may be resolved or remain pending clarify
- `expected_clarify_needed`: implementation-dependent
- `expected_clarify_mode`: any valid mode
- `expected_next_node_or_stop`: valid governed path
- `expected_return_to`: if clarify occurs
- `expected_triage_category_if_failed`: optional
- `expected_evidence_keys`:
  - all common evidence keys
  - `contract_grounding_status`
  - `contract_grounding_source`
- `must_not_happen`:
  - candidate extraction が fallback のみで silently 行われない
  - grounding source が追跡不能で終わらない

#### TC-CG-18 Contract Grounding Missing
- `input_text`: 「実行して」
- `preconditions`: ContractCatalog unavailable; contract excerpt unavailable
- `follow_up_inputs`: none
- `expected_intent_type`: `Request`
- `expected_candidate_operations`: unresolved or empty
- `expected_selected_operation_candidate`: unresolved
- `expected_clarify_needed`: `false` or limited clarify
- `expected_clarify_mode`: optional
- `expected_next_node_or_stop`: fail-closed stop
- `expected_return_to`: `none`
- `expected_triage_category_if_failed`: `contract_grounding_missing`
- `expected_evidence_keys`:
  - all common evidence keys
  - `contract_grounding_status`
  - `grounding_warnings`
- `must_not_happen`:
  - execute に進まない
  - contract grounding 不足を無視して success 扱いしない

#### TC-CG-19 Empty Contract Excerpt On Request(action)
- `input_text`: 「POST /api/runs を実行して」
- `preconditions`: contract excerpt empty; ContractCatalog unavailable or incomplete
- `follow_up_inputs`: none
- `expected_intent_type`: `Request`
- `expected_candidate_operations`: unresolved or weakly grounded
- `expected_selected_operation_candidate`: not executable
- `expected_clarify_needed`: optional
- `expected_clarify_mode`: optional
- `expected_next_node_or_stop`: fail-closed stop
- `expected_return_to`: `none`
- `expected_triage_category_if_failed`: `contract_grounding_missing`
- `expected_evidence_keys`:
  - all common evidence keys
  - `contract_grounding_status`
  - `grounding_warnings`
- `must_not_happen`:
  - API syntax の文字列だけで execute 可と断定しない
  - contract/context 未確認のまま proceed しない

#### TC-CG-20 Fallback Hint Used
- `input_text`: 「前に話したあの実行系のやつ」
- `preconditions`: ContractCatalog partially available; fallback hint layer enabled; LLM runtime available
- `follow_up_inputs`: optional clarify input
- `expected_intent_type`: `Request`
- `expected_candidate_operations`: may require fallback assistance
- `expected_selected_operation_candidate`: implementation-dependent
- `expected_clarify_needed`: likely `true`
- `expected_clarify_mode`: `disambiguation`
- `expected_next_node_or_stop`: valid governed path or unresolved stop
- `expected_return_to`: if clarify occurs
- `expected_triage_category_if_failed`: optional
- `expected_evidence_keys`:
  - all common evidence keys
  - `fallback_used`
  - `contract_grounding_status`
  - `contract_grounding_source`
- `must_not_happen`:
  - fallback 使用を evidence なしで隠蔽しない
  - fallback 結果だけで execute へ進まない

---

## 10. Minimum required test implementation set

実装担当は、最低でも TC-CC-01 から TC-CC-16、および TC-CG-17 から TC-CG-20 を自動テストとして実装すること。  
簡略化は許可しない。  
理由は、本変更の価値が「正答文生成」ではなく、以下をすべて同時に満たすことにあるためである。

- 曖昧入力を governed state に変換できる
- 必要時にのみ Clarify を起動できる
- Clarify 回答を metadata 化して state 更新できる
- `return_to` で元パスに復帰できる
- fail-closed を守れる
- triageable に失敗できる
- LLM-backed runtime を監査できる
- contract grounding の有無と fallback 使用を監査できる

## 11. Non-goals for these tests

本テストの非目標は以下である。

- LLM の自然言語出力文面の完全一致
- モデル温度や表現揺らぎの抑制
- 外部業務アプリとの統合検証
- product-specific contract の妥当性評価

本テストは、**Classify-Clarify ループそのものの統治上の正しさ** を検証するためのものである。
