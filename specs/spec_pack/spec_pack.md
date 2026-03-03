# Spec Pack: Markov Governance Framework Demo

本Spec Packは「Markov Governance Framework を動くデモとして見せる」ための **MVPスコープ凍結** と、実装・テスト・UI/UX の最低要件を固定する。  
LAW の品質基準（2020年代のUI/UX水準。見た目未整備は未完成）を満たすこと。fileciteturn0file2

---

## 1. Goal（ゴール）

- Single Surface Input から入力を受け、Classify → PolicyGate → Node実行 → Audit までを **ノースキップ** で通す。
- 各ステップで `NodeState` を更新し、EvidenceStore に
  - Context Snapshot
  - Execution Record（ステップごとの実行記録）
  を必ず保存できる。
- Clarify がどのノードからでも入れて、`return_to` によって収束する。

フレームワークの核は「答えの再現」ではなく「同じ governed state から同じ遷移制約と証跡が成立する」こと（Markov-reproducible）。fileciteturn0file4fileciteturn0file5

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
- 余白、フォントサイズ、ボタン、カード等が整っている（雑な素HTMLは禁止）。fileciteturn0file2
- エラー時は「何が不足か」を `missing_fields` と `violations` で表示する。

実装案：
- FastAPI + Jinja2 テンプレート + Tailwind CDN（最短で2020年代UIを満たす）

---

## 4. Behavior Rules（統治の不変条件）

- ノードは遷移を決めない。ノードは state を更新するだけ。fileciteturn0file0
- 遷移は Router が決める。必須ゲート（PolicyGate / Audit）はスキップ不可。fileciteturn0file0
- Clarify は `missing_fields` があると必ず入る。復帰先は `return_to` で固定。fileciteturn0file0
- Evidence が書けない場合は **未完了** 扱い（Audit 失敗）。fileciteturn0file1fileciteturn0file2

---

## 5. Testing（テスト方針）

- Contract ベースで API をテストする。
- 既知問題により `httpx.AsyncClient + ASGITransport` を標準とする。fileciteturn0file2
- 最低テスト
  - `/health`
  - `/api/runs` 正常系（Query を想定、PolicyGate 通過、Audit 記録あり）
  - Clarify 分岐（missing_fields を返し、次入力で return_to に戻る）
  - Evidence 取得（context_snapshot と execution record が存在）

---

## 6. Demo Script（社長向けの見せ方）

1) 入力：「この仕組みは何？ 30秒で説明して」
   - Query と分類 → Answer/Execute 相当 → Audit
   - 画面で trace と evidence を見せる
2) 入力：「実行に必要な情報が足りない依頼」
   - missing_fields → Clarify → return_to
3) 入力：「禁止操作っぽい文言」
   - PolicyGate が V_POLICY_BLOCK を立てて Fail へ
   - evidence に gate 判定が残る
