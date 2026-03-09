# Spec Pack: Markov Governance Framework Demo

本Spec Packは「Markov Governance Framework を動くデモとして見せる」ための **仕様全体** を定義する。  
本書は差分のみを記す文書ではない。既存の仕様全体を保持したうえで、今回の継続開発で確定した変更を**織り込み済みの最新版**として示す。  
LAW の品質基準を満たすこと。  
今回の変更では、**Classify-Clarify ループをフレームワークの中核として再整理し、Clarify を賢くするのではなく ClarifyRequest を first-class object として構造化する**。

重要:
- 本フレームワークは **LLM を前提**とする。LLM 不在ではそもそもの意味が成立しない
- ただし統治レイヤは **特定LLMに依存しない**
- 既定実装は **OpenAI 互換API** とする
- OpenAI API だけで添付処理から構造化候補抽出まで届く場合、MVPでもそこまで行ってよい。外部サービスが必要な場合、MVPでは添付は保持に留める

---

## 1. Goal（ゴール）

- Single Surface Input から入力を受け、Classify → Clarify → FeasibilityCheck → PolicyGate → Execute → Verify → Audit を **ノースキップ** で通す
- 各ステップで `NodeState` を更新し、EvidenceStore に
  - Context Snapshot
  - Execution Record
  を必ず保存できる
- Clarify がどのノードからでも入れて、`return_to` によって収束する
- 曖昧入力に対し、候補操作・不足情報・不確実性を state に落とし込み、未確定のまま execute に進めない
- Clarify request は「不足項目一覧」ではなく **進行不能理由と解消条件を持つ構造化オブジェクト** として state に保持される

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
    - clarify_request generation
  - Clarify
    - disambiguation
    - slot_filling
    - policy
    - path-preserving answers_by_path generation
  - FeasibilityCheck
    - required slots / blocked conditions evaluation
    - clarify_request generation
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
- ContractCatalog / operations 参照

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
- resolved paths 表示
  - clarify により解消された path 一覧

### 2.2 非対象（MVPではやらない）

- 認証/認可の本番相当実装
- 外部DB
- 高度な最適化（学習ベースのルート改善）
- マルチユーザー/権限ロール
- 分散実行
- LLM ベンダ固有機能への依存
- 実アプリ固有の詳細 contract_constraints モデリング
- 複数 governed application network をまたぐ operation 候補解決
- OpenAI API 単独では実現できない外部添付解析パイプライン

---

## 3. UX / UI Baseline（最低品質）

- 1画面目で入力→2画面目で結果が見える
- Clarify が必要な場合、その場で質問・回答・再開ができる
- 余白、フォントサイズ、ボタン、カード等が整っている
- エラー時は「何が不足か」「何が曖昧か」「なぜ止まったか」を state summary で表示する
- Evidence への導線は常に見える
- LLM設定は結果画面または evidence から監査可能である
- grounding 状態と fallback 使用有無が結果画面または evidence から監査可能である
- Clarify 回答入力は **path を落とさず**送信できる

実装案:
- FastAPI + Jinja2 テンプレート + Tailwind CDN

---

## 4. Behavior Rules（統治の不変条件）

- ノードは遷移を決めない。ノードは state を更新するだけ
- 遷移は Router が決める。必須ゲート（PolicyGate / Audit）はスキップ不可
- Clarify は state repair operator であり、Gate 前専用ではない
- Evidence が書けない場合は **未完了** 扱い
- 本デモは **LLM-backed** である。Classify / Clarify は LLM 呼び出しを前提とし、stub だけで意味を代替しない
- Router は `task_type`、violations、`return_to`、policy outcome のみを見てよい。operation 名や free text を直接見ない

### 4.1 Request fail-closed

Request（特に action）は **「実行可能だと Contract で証明できるまで Clarify に留まる」** を不変条件とする。

- Classify は意図推定と候補操作整理までを担当する
- 実行可能性判定（required slots の算出と充足チェック、blocked 条件の確認）は FeasibilityCheck が担当する
- Request(action) で必須スロットが未充足の場合:
  - `clarify_request.required_answers` を Contract 駆動で算出して返す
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
- 添付ファイルは OpenAI API 単独で処理できる範囲のみ MVP の対象に含める

### 4.3 Classify-Clarify loop

Classify-Clarify ループは「intent を当てる処理」ではなく、**曖昧入力を processable governed state に圧縮する処理**と定義する。

#### Classify の責務
- `intent_type` を固定集合から選ぶ
- Request のとき `request_kind` を確定する
- `referenced_packs` を spec routing 規則から決める
- `spec_refs` を内部Spec照会で生成する
- `candidate_operations` を自然文入力から LLM で推定する
- 推定した `candidate_operations` を Contract Pack / ContractCatalog または contract excerpt に grounded する
- `selected_operation_candidate` と `candidate_confidence` を決める
- `uncertain_fields` の初期集合を作る
- `clarify_request` を生成する。ただし free-form prompt の寄せ集めではなく、blocking reason / goal / required answers / success condition を持つ構造として生成する

#### Clarify の責務
- `clarify_request` を読み取る
- `clarify_mode` を選ぶ
  - `disambiguation`
  - `slot_filling`
  - `policy`
- 最重要違反を先に潰す `clarify_goal` を決める
- `clarify_priority_queue` を作る
- 1回の質問で解消できる範囲を優先する
- 回答を **path-preserving** な `answers_by_path` として返す
- 軽微な型整形はしてよいが、正規化不能な場合はその場で確定せず `return_to` 先へ戻す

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

#### 4.3.1 ClarifyRequest semantics

`clarify_request` は `missing_fields` の上位概念であり、最低限以下を含む。

- `source_node`
- `return_to`
- `mode`
- `goal`
- `blocking_reason`
- `current_hypothesis`
- `required_answers`
- `success_condition`
- `candidate_answers`（任意）

`required_answers` は少なくとも以下を含む。
- `key`
- `path`
- `question`
- `reason`
- `expected_type`
- `required`
- `enum`（任意）

Clarify は `question` だけを使ってはならない。  
少なくとも `goal`、`blocking_reason`、`success_condition` を参照し、何のために何を聞くのかが state から追跡可能でなければならない。

#### 4.3.2 Path schema rule

`required_answers[].path` および `answers_by_path` の path は、固定列挙に閉じない。  
ただし無秩序な自由文字列ではなく、runtime が認識できる一定の path ルールに従うこと。

最低限、以下のような名前空間を許可する。
- `/intent/*`
- `/operation/*`
- `/policy/*`
- `/entity/*`
- `/attachments/*`
- `/ext/*`

MVP では path-preserving を優先し、UI も API も path を落として最後のセグメントのみで扱ってはならない。

#### 4.3.3 LLM-first candidate extraction with Contract grounding

`candidate_operations` の一次生成は、自然文入力を LLM で解釈して行ってよい。  
ただし execute に進める前に、各 candidate は **ContractCatalog または contract excerpt に grounded** されていなければならない。

ContractCatalog は少なくとも以下を含む。
- `operation_id`
- `method`
- `path`
- `aliases`
- `summary`
- `required_slots`
- `blocked_conditions`
- `user_labels`
- `slot_descriptions`
- `clarify_templates`

以下は任意拡張として許可する。
- `disambiguation_examples`
- `slot_reasoning`
- `evidence_defaults`
- `contract_constraints`

`required_slots` は、当該 operation を processable state に進めるために最低限必要な項目を表す。  
`blocked_conditions` は、当該 operation が現在の governed state または policy / contract 条件の下で進行不可である条件を表す。

本段階で必要なのは、少なくとも
- candidate grounding
- grounded `clarify_request` generation
- grounded `missing_fields` / blockers computation
- fail-closed blocking

を成立させることである。

LLM は自然文からの candidate generation の一次ソースとして利用してよい。  
ただし、catalog に存在しない action を既知操作として確定してはならない。

Classify / Clarify の責務は、自然文を `operation candidate` と不足条件へ圧縮することである。  
Execute は、圧縮後に grounded 済みの `operation_id` を受けて実行するだけであり、自然文解釈を担わない。

catalog grounding が不足する場合、runtime は `V_CONTRACT_GROUNDING_MISSING` を記録し、Clarify または fail-closed に送ること。

#### 4.3.4 Fallback hint policy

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
- Router の遷移判断は `state + violation + return_to + policy outcome` を根拠にすること
- Policy 判定は `specs/ops_pack/policy.md` 等の policy pack を根拠に行うこと
- 単一アプリ選択後の `candidate_operations` は当該アプリ内に閉じる

### 4.6 Forbidden shortcuts

- テスト通過のみを目的とした `intent_type` / `request_kind` の固定上書きを禁止する
- Contract 未検証の操作を Execute に進めることを禁止する
- Clarify 回答 raw text を正規化せずに state に確定反映することを禁止する
- fallback 単独で既知 operation を確定し、そのまま Execute に進めることを禁止する
- UI / API が path を落として回答を送信することを禁止する
- Clarify が正規化不能値をその場で勝手に確定することを禁止する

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
- `working_memory.clarify_request`
- `working_memory.resolved_paths`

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
- `working_memory.answers_by_path`

### 5.4 ClarifyRequest state

`working_memory.clarify_request` は少なくとも以下を保持できること。
- `source_node`
- `return_to`
- `mode`
- `goal`
- `blocking_reason`
- `current_hypothesis`
- `required_answers`
- `success_condition`
- `candidate_answers`

---

## 6. Testing（テスト方針）

- Contract ベースで API をテストする
- `httpx.AsyncClient + ASGITransport` を標準とする
- 最低テスト
  - `/health`
  - `/api/runs` 正常系（Query を想定、PolicyGate 通過、Audit 記録あり）
  - Clarify 分岐（clarify_request を返し、次入力で return_to に戻る）
  - Request(action) fail-closed
  - Evidence 取得
  - LLM runtime default の記録
  - candidate operations の抽出
  - clarify answer の metadata 化
  - user_exit の停止
  - grounding 不足時の fail-closed
  - fallback 使用の evidence 記録
  - path-preserving resume
  - Clarify 正規化不能時に return_to ノードが再判定すること

### 6.1 UI testing requirement

- UI導線は API テストとは別に自動テストで検証する
- 最低限、以下をテスト対象に含める
  - `/` 入力画面
  - `/ui/examples`（サンプル導線）
  - 結果画面（trace/state/evidence links）
  - Clarify パネル（質問表示・回答入力・Resume）
  - エラー表示（入力不備）
  - grounding / fallback 状態表示
  - resolved paths 表示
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
- AC-15 ClarifyRequest が state に保存され、`goal`、`blocking_reason`、`success_condition` が監査可能である
- AC-16 Resume API と UI は path-preserving answers を扱える
- AC-17 Clarify で正規化不能な値はその場で成功扱いされず、`return_to` 先ノードで再判定される
- AC-18 Execution Record に clarify により解消された path 一覧が記録される
- AC-19 candidate_operations は単一アプリ選択後、当該アプリ内候補に閉じる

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
- `clarify_request`
- `answers_by_path`
- `resolved_paths`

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
- `clarify_request`

#### AC-CC-03 Clarify answer normalization

Clarify 回答は raw text のまま成功扱いしてはならない。  
回答は metadata に抽出されたうえで、少なくとも以下が更新されること。

- `missing_fields`
- `uncertain_fields`
- `violation_vector`

ただし、Clarify ノードで正規化不能な場合は、その場で再質問して確定する必要はない。  
`return_to` 先ノードが再判定し、必要なら新たな `clarify_request` を発行する。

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

#### AC-CC-08 Path-preserving contract

Clarify / Resume 契約は path-preserving であること。  
`answers_by_path` は `/intent/*` や `/operation/*` などの正規 path を保持し、UI / API ともに path を最後のセグメントへ潰してはならない。

#### AC-CC-09 Execution record inspectability

Execution Record には、MVP では少なくとも以下が含まれること。
- `intent_type`
- `refs`
- `actions`
- `result`
- `resolved_paths`

将来 `resolved_paths` を debug mode 限定へ下げる余地は残すが、MVP では必須とする。
