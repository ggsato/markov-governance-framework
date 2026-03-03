# AI駆動FastAPIシステム開発プロジェクト (Law)

---

# I. Philosophy（思想）

本LAWは「AI-Driven Development Constitution」の実践的派生物である。

Constitutionが定義する原則を、
本プロジェクトにおける具体的な開発統治モデルとして実装する。

本プロジェクトは、

> **構造を固定し、差分で進化させるAI駆動開発**

を実現するための共通前提ドキュメントである。

単発のコード生成ではなく、
継続的な仕様変更・改善・検証・リリースまでを含めた開発プロセスを設計する。

また本プロジェクトでは、operator=AI（AIが操作主体となるI/F）を前提とし、
開発だけでなく運用（問い合わせ・障害・要望対応）までを「再現可能な仕組み」として統治対象に含める。

運用は開発の“おまけ”ではなく、operator=AI の品質（検収・監査・再現性）を成立させる実行環境である。

---

## 1. 基本原則

1. AIは自然言語よりも構造化情報に強い
2. AIは差分が明示された変更に強い
3. 期待値（in/out）を固定するとテストと直結する
4. 複雑な変更は「図としてモデル化」すると伝達精度が上がる
5. AIとのコミュニケーションの鍵は「モデル化できるかどうか」である
6. operator=AI のシステムでは「意図入力→分類→実行→証跡」が最小構造である
7. 運用時のコンテクスト（参照範囲・ポリシー・実行履歴）は再現可能に固定する

---

## 2. 品質の前提（Quality Baseline）

本プロジェクトでは、
機能的正しさに加え、

**2020年代のプロダクトとして違和感のないUI/UX水準を満たすこと**
を最低品質基準とする。

無茶振り開発であっても、成果物は以下を前提とする：

* 構造的に整合していること
* 契約（Contract）が明確であること
* 視覚的に現代的であること

見た目の未整備は「未完成」とみなす。

これは装飾ではなく、
**期待値固定の一部である。**

### 2.1 Known Issues

既知問題はSpec PackのNon-Functional Requirementsに昇格させること。

* 同期版 TestClient を使ったテストは、実行ラッパー環境によっては anyio.from_thread 起動待ちでハングする既知問題がある。
  → テストは httpx.AsyncClient + ASGITransport を標準とする。

### 2.2 operator=AI 品質要件（最小）
operator=AI の操作は、会話ログではなく「実行記録（Execution Record）」で検収可能でなければならない。

* 入力（指示/問い合わせ/障害報告）を分類できる
* 実行した操作（API等）が列挙できる
* 参照根拠（spec/contract/runbook）が追跡できる
* 実行時コンテクスト（有効なpack/policy/環境）が再現できる

### 2.3 Mermaid運用ルール
* Mermaidは必ず mermaid.live で確認してからコミットする
* 図中テキストに {} を使わない（例：/quotes/{id} は /quotes/:id にする）
* 図中テキストに & を使わない（and に置換）
* APIの詳細表記は Contract Pack に寄せる（Diagram Pack は概念図に徹する）
* Mermaidで落ちやすい表現を避ける：
    * URLや正規表現っぽい文字列
    * []/{} のネスト
    * 1ノードに長文を詰め込む（短くする）

---

# II. Architecture of Governance（統治構造）

---

## 3. 全体役割分担

| 工程      | 主役           |
| ------- | ------------ |
| 要求仕様    | 人間 + ChatGPT |
| 要件定義〜設計 | ChatGPT      |
| 実装      | Codex        |
| テスト     | Codex        |
| レビュー    | 人間 + ChatGPT |
| リリース判断  | 人間           |

---

## 4. 役割定義

### 社長

* やりたいこと（要求）を提示する
* 実際に触って評価する
* 最終リリース判断を行う

### モデリング担当

* 要求を構造化する
* Diagram/Contractを確定させる
* Codexへ指示を出す
* 実装結果を確認する

### ChatGPT

* モデル化支援
* 不足点の質問
* 仕様パック生成
* Codex用プロンプト生成
* レビュー支援

### Codex

* 実装
* テスト生成
* PR作成

---

# III. Process（開発フロー）

---

## Step 0: ChatGPTにContext共有

- LAW.md
- 継続開発の場合は、当該プロジェクトの仕様パック一式

## Step 1：要求提示（無茶振りOK）

社長は、やりたいことを自由に提示する。

## Step 1.5：言葉での整理

モデリング担当は以下を整理しChatGPTへ提示する。

-   Actors（誰が使うか / 誰が操作するか）
    - Human（人間ユーザー / 管理者）
    - AI（対話I/FとしてのAI。操作実行主体になり得る）
-   Domain（主要データ）
-   Screens（画面と責務）
-   Major Flows（代表フロー）

※ 重要：運用時の「実行主体」が Human か AI かで、UI設計（導線・責務・契約）が変わる。
   以降のDiagram Packでは、各画面/操作に operator（Human/AI/Hybrid）を必ず付与する。

※ operator=AI の場合、UI導線は「対話フロー（AI I/F）」である。
   その操作は Contract によって拘束され、Ops Pack の Policy/Runbook によって運用可能でなければならない。

## Step 1.6：Diagram Pack作成・確定

1. ChatGPTが mermaid でモデル化する
2. モデリング担当が確認する
3. 修正があればChatGPTが更新する
4. 問題がなくなったら Diagram Pack を確定する

※ Diagram確定前に実装へ進まない

---

## Step 1.7：Contract Draft生成

ChatGPTは、確定した API Surface（Diagram Pack）を基に  
Contract Pack のドラフトを生成する。

- 各エンドポイントの in/out サンプル
- 想定ステータスコード
- エラーケース
- 基本的な Acceptance Criteria

この段階では「ドラフト」とし、  
不足や曖昧さがあれば次ステップで詰める。

---

## Step 2：質問フェーズ（最大7問）

ChatGPTは、Diagram Pack と Contract Draft を前提に  
不足点・曖昧点を確認する。

確認対象：
- APIの境界条件
- データ制約
- 例外処理方針
- 非機能要件（必要に応じて）

ルール：
- 質問は最大7問まで
- 実装に影響する曖昧さのみ解消する
- スコープ拡張を行わない
- 新機能を追加しない
- Step 3へ進む前に、決定事項を明確に凍結する

このフェーズの目的は再設計ではなく、
実装リスクの排除である。

構造（Diagram）と契約（Contract）の整合を確定させる。

継続開発の場合は、Step 0の仕様パックの内容と不整合がないようにする。

## Step 3：仕様パック生成（要件定義〜設計）

ChatGPTが確定内容から仕様パックを生成。

継続開発の場合は、deltaに進む前に、必要なPackを同時に更新して整合させる。
その上で、「今回の変更点だけ」をdelta.mdに書く。

生成した仕様パックは、必ずファイル単位で生成すること。
各ファイルは明示的にファイル名を示し、
ダウンロード可能な形式で提示しなければならない。
本文中への単純なテキスト出力は「作成」とみなさない。

### 実装前チェックリスト

Codexへの実装プロンプト生成前に、以下を確認すること：

- [ ] Diagram Packが確定している
- [ ] Contract Packが確定している
- [ ] Spec Packが確定している
- [ ] MVPスコープが明示的に凍結されている
- [ ] LAWの既知問題・運用ルールがSpec Packへ反映されている
- [ ] 各主要APIに対応するUI導線がDiagramに存在する
- [ ] CRUD（Create / Read / Update）に対応する画面遷移が明示されている
- [ ] 未実装項目がある場合、理由と影響を明記している

⚠ 上記が未確認の場合、実装へ進んではならない。

### 運用統合チェックリスト（operator=AI の場合）
- [ ] Ops Pack（policy/runbooks/known_issues/audit）が存在する（または今回は不要である理由が明記されている）
- [ ] 主要な operator=AI 操作に対して、承認要否（confirm/2-step approval）が定義されている
- [ ] Execution Record の項目が定義され、記録ポイントが明確である
- [ ] Context Snapshot（参照範囲・有効なpack/policy・環境）が固定できる
- [ ] 運用時の質問/障害/要望が triage（in_spec_fix/delta/drop）へ接続されている


## Step 4：実装＋テスト（Codex）

1.  モデリング担当が `specs/` 配下のPackを確認
    - diagram_pack
    - contract_pack
    - spec_pack
    - （必要に応じて）delta_pack

2.  Codexに以下を指示する：

```prompt
specs/spec_pack/step4_codex_prompt.md に従って実装してください。

Inputs（必読）:
- LAW.md（品質基準：2020年代のUI/UX水準。見た目の未整備は未完成）
- specs/diagram_pack/diagram_pack.md
- specs/contract_pack/contract_pack.md
- specs/spec_pack/spec_pack.md
- （存在する場合のみ）specs/delta_pack/delta.md

【開始前の宣言（必須・短く）】
上記Inputsを読んだうえで、今回の「実装対象」を箇条書きで先に宣言してください。
- 対象は少なくとも「API」「UI（画面/導線 または AI対話I/F）」「テスト」「（あれば）operator=AIの実行記録/運用要素」を含めること。
- ここで Spec/Diagram/Contract が要求する UI が含まれるかを必ず明示すること。

specs/delta_pack/delta.md が存在する場合:
- delta.md の変更を適用してください。

存在しない場合:
- 差分なしとして初回実装または整合性確認を行ってください。

delta.md が意図的に未作成か不明な場合:
- 着手前に1行で確認してください。

【重要ルール（完了条件の固定）】
- 完了とは、Spec/Diagram/Contract が要求する機能（APIだけでなくUI導線/画面責務またはAI対話I/Fを含む）を満たし、
  かつ LAW.md の品質基準（2020年代のUI/UX水準。見た目未整備は未完成）を満たす状態を指します。
- UI土台が無い等の理由で UI を今すぐ実装しない判断をする場合は、勝手に完了扱いにしないでください。
  着手前に「UIまで含めるべきか」を1行で確認してください（または、Spec/Diagram/Contractに従いUI土台を新規追加して実装してください）。

【未達がある場合の終了条件（必須）】
- もし Spec/Diagram/Contract の要求に対して未実装・未達が1つでも残る場合は、
  「完了」と言わずに、以下を必ず出力して終了してください：
  1) 未実装一覧（どの画面/導線/API/要件が未達か）
  2) 理由（なぜ未達なのか）
  3) 影響（どのAcceptance/利用フローが成立しないか）
  4) 次に何を実装すれば完了になるか（ToDo）

【動作確認手順の出力条件】
- 上記の完了条件を満たした場合のみ、動作確認手順を示してください。
- 未達がある場合は、動作確認手順ではなく「未達レポート」を出してください。
```

3.  Codexは以下を実行する：
    - 仕様パックを参照して実装
    - 必要なテストを作成
    - 既存テストを壊さないことを確認
    - 実装結果を出力

* step4_codex_prompt.md は原則固定（変更は禁止）。
    * 変更が必要な場合は、Spec Pack改訂として扱う。
* 変更点は delta_pack にのみ記述する

## Step 4.1 Triage（照合レーン）

1. 人間: 動作確認して「不明点・違和感」を箇条書きメモ

2. ChatGPT: そのメモを元に `specs/triage/findings.md` に追記（必ずテンプレに沿って）
   - `specs/triage/findings.template.md` を参照し、同じキー構造で記述する
   - **この時点では unknowns を残してよい**（推測で埋めない）

3. ChatGPT: unknowns を質問し、回答を反映して **各Findingを確定**する
   - **triage 実行前に unknowns を残さない**（`unknowns: []` にするか、自由記述（notes/補足）へ移す）
   - decision: in_spec_fix | delta | drop（いずれか）
   - in_spec_fix は spec_refs / contract_refs の根拠を必ず1つ以上付ける
   - drop は drop_reason を必ず書く（今回は見送る/優先度低/再現不可 など）

4. 人間: `triage` を実行 → `specs/triage/triage_report.md` を自動生成

5. 人間: triage_report に従い実行
   - in_spec_fix → Step 4.5でCodexに修正指示（Specは変更しない）
   - delta → 次ターンでPack更新＋再実装
   - drop → 何もしない（記録のみ）

## Step 4.5：軽微修正フェーズ（Spec非変更 / Triage Report準拠）

Step 4.1（Triage）で生成された `specs/triage/triage_report.md` を参照し、
**decision = in_spec_fix** と確定された項目のみを、Spec Packを変更しない範囲でCodexに修正させてよい。

- **decision = delta / drop** の項目は、このフェーズでは扱わない（次ターンまたは見送り）
- Codexへの指示は、各項目の **expected/actual** と **spec_refs / contract_refs（根拠）** を必ず添える

ただし、in_spec_fix であっても修正の結果として以下に該当する場合は、
このフェーズでの修正を中止し、deltaターンを回すこと：

- API仕様が変わる
- データ構造が変わる
- スコープが広がる
- Acceptance Criteriaが変わる
- 非機能要件が変わる

モデリング担当は、
「triage_report に基づき in_spec_fix のみを対象化し、
修正がSpec非変更の範囲に収まるか」を判断する責任を持つ。

Codexへの修正：
「`specs/triage/step4.5_codex_prompt.md`に従って作業してください」

---

## Step 5：レビュー（PRベース）

1.  CodexがPRを作成
2.  人間 + ChatGPTがレビュー
3.  問題なければ承認

## Step 6：リリース

-   mainマージ＝deploy自動実行も可能
-   もしくは社長が最終承認して手動リリース

---

# IV. Pack System（仕様統治）

---

# 5. 仕様パック構成

すべての仕様は `specs/` 配下に配置すること。

```
specs/
  contract_pack/
    contract_pack.md
  diagram_pack/
    diagram_pack.md
  spec_pack/
    spec_pack.md
    step4_codex_prompt.md
  ops_pack/
    ops_pack.md
    policy.md
    runbooks.md
    known_issues.md
    audit_schema.md
  triage/
    findings.md
    findings.template.md
    triage_report.md
    step4.5_codex_prompt.md
  delta_pack/
    delta.md
```

各Packの役割は以下のとおり：

- Diagram Pack：構造定義（ドメイン・コンテキスト・フロー）
- Contract Pack：API仕様の定義
- Spec Pack：スコープ・制約・技術方針・Non-Goals
- Ops Pack：運用定義（operator=AI の実行環境・ポリシー・手順・証跡）

仕様は会話で管理しない。
必ずPackファイルとして確定させること。

## 5.1 Diagram Pack（構造の正）

### 必須最小セット

1. Usecase
2. Domain / Data Model
3. API Surface
4. Screen Responsibility Map（画面責務図）

Screen Responsibility Map は以下を含む：

- 一覧画面
- 詳細画面
- 編集画面
- 主要遷移（一覧→詳細→編集→保存→反映）
- 各画面がどのAPIに依存しているか（各画面は「どのAPIを呼ぶか」を明示する）
- operator（実行主体）を明示する：
    - Human：人間が直接UIを操作して実行する
    - AI：AIが対話I/Fとなり、API実行主体として動く（人間は指示・承認・監査が主）
    - Hybrid：AIが下書き/提案/自動入力し、人間が承認して確定する（承認点を明示）

operator = AI / Hybrid の操作は、必ず対応する Contract（in/out・失敗時分岐・承認要否）を Contract Pack に明記すること。

APIが存在する操作は、対応するUI導線を必ずDiagramに含めること。

### 必要に応じて追加

-   Screen Map
-   Sequence
-   Logic Flow
-   State Diagram
-   Data Flow

### 原則

-   ファイル分割
-   snake_case命名
-   1行1要素
-   図を一次情報とする
-   承認が必要な操作（例：確定・支払・削除・公開など）は、Diagram上で承認点（誰が最終責任者か）を明示すること。

## 5.2 Contract Pack（外部契約の正）

### API詳細

-   HTTP Method
-   Path
-   Request Sample
-   Response Sample
-   Error Sample
-   Status Code

仕様変更時は期待値更新を優先。

### UI導線との整合ルール

APIは単体で存在してはならない。

Contract Packに定義された各主要APIについて、
以下を満たすこと：

- 対応するUI画面または操作（Human UI / AI I/F）が存在する
- そのSurfaceから実行可能である
- 実行結果がそのSurface上で確認できる（または監査可能な形で提示される）

未実装のAPIがある場合は、
理由・影響範囲・代替案を明示しなければならない。

※ UI導線は「画面（Human UI）」に限らない。
operator = AI の場合は「対話フロー（AI I/F）」がUI導線であり、実行結果は人間が監査/確認できる形で提示されなければならない。

### Acceptance Criteria

テストと1対1対応させる。
UI完結性の要件は、APIテストだけでなく、
最低限の画面遷移確認テストで検証されること。

#### UI完結性の要件

Acceptance Criteria には、
API単体の成功だけでなく、
UI導線として完結していることを含める。

例：
- 一覧から詳細へ遷移できる
- 詳細から編集できる
- 保存後に一覧へ反映される
- エラー時にユーザーが理解できる表示がある

## 5.3 Delta Pack

`delta_pack` は「今回の変更点のみ」を記述するためのパックである。

specs/
  delta_pack/
    delta.md

### 目的

- 実装ルール（step4_codex_prompt.md）は固定する
- 仕様パック（diagram/contract/spec）は基準として維持する
- 変更点のみを明確に分離する

これにより、
「毎回ゼロから実装させる」のではなく、
「既存プロジェクトへの差分適用」という思想で開発を進める。

---

### delta.md に書く内容

以下のみを記述すること：

1. 変更の目的（Why）
2. 変更内容（What）
3. 触ってはいけない領域（Non-target）
4. 受け入れ条件（Acceptance Criteria）
5. マイグレーションの有無（必要なら）

※ スコープ拡張は禁止。
※ 大規模な設計変更が必要な場合は、先にSpec Packを更新する。

---

### Codexへの実行方法

Step 4のプロンプトの指示と同じ。

---

### 設計思想

- step4_codex_prompt.md = 実装の憲法
- spec_pack.md = プロダクトの憲法
- delta.md = 今回の差分

この分離により、
構造の安定性と変更の明確性を両立する。

### 運用

- delta.md は毎回上書きする。履歴はGitで保持する。
- 恒久的な変更は同時に仕様パック（必要ならstep4）へ反映し、同期ズレを防ぐ。

## 5.4 Ops Pack（運用とoperator=AIの実行環境）

Ops Pack は、operator=AI の品質（検収・監査・再現性）を支える「運用の正」である。
運用は“おまけ”ではなく、operator=AI を制御可能にする実行環境である。

### 作成責務（Who）

Ops Pack は他のPackと同様に、以下の分担で作成・確定する：

- ChatGPT：Ops Pack のドラフトを生成する（What中心）
- モデリング担当（人間）：運用ポリシー・責任境界を確認し、Ops Pack を確定する
- 実装担当（Codex）：Ops Pack に基づき、必要な実装（承認・証跡・運用導線）を行う

### 確定タイミング（When）

- operator=Human のみのプロジェクトでは、Ops Pack は後から追加してよい（段階導入可）
- operator=AI / Hybrid を含むプロジェクトでは、**実装前に最小Ops Packを確定**していること

最小Ops Pack（MVP）とは、以下を指す：

- policy：AIができる/できない、承認要否、禁止事項
- audit_schema：Context Snapshot / Execution Record の項目定義
- runbooks：Question / Incident / Request の対応手順（薄くてよい）

### 収録内容（What）

Ops Pack は、少なくとも以下を含む：

- policy.md：AIができる/できない、承認要否、禁止事項
- runbooks.md：代表的な問い合わせ/障害/要望の対応手順（AIが参照する）
- known_issues.md：既知問題と回避策（運用で再現可能に）
- audit_schema.md：Execution Record / Context Snapshot の項目定義
- ops_pack.md：運用の目的、環境（staging/prod）、SLO/通知方針などの最小宣言

### 運用と開発の接続（How it evolves）

運用中の質問・障害・要望は triage に接続され、decision を必ず付与する：

- in_spec_fix：Spec変更なしで修正可能（根拠 refs 必須）
- delta：仕様/契約/非機能/スコープが変わる（次ターンでPack更新）
- drop：今回は見送る（理由必須）

これにより、operator=AI の運用知識は会話ではなく Pack として蓄積され、差分で進化する。

------------------------------------------------------------------------

# 6. 変更方針

## A. 契約変更

→ Contract Pack差分

## B. 構造変更

→ Diagram Pack差分

------------------------------------------------------------------------

# 7. 社長・クライアント検収環境

ローカル実装のままでは外部からアクセスできない。

## 方針：Cloudflare Tunnelを使用

-   ローカルFastAPIサーバーを外部公開可能
-   一時URLで即共有できる
-   インフラ構築不要
-   社長・クライアントが即座に触れる

Lambdaは必須ではない。 FastAPI単体で十分UI表示・公開可能。

------------------------------------------------------------------------

# 8. 中核ルール

-   モデル化できない変更は、まずモデル化する
-   差分管理を前提とする
-   DiagramがAIとのコミュニケーション基盤
-   Contractが品質保証基盤

------------------------------------------------------------------------

# V. Infrastructure as Code

# 9. 本番インフラ方針（Infrastructure as Code）

本プロジェクトでは、インフラもコードとして管理する。

CloudFormation や Serverless Framework 等を用いれば、

- 初回インフラ構築
- 更新
- 削除

をすべて定義ファイルで管理できる。

ChatGPTはインフラ構成をモデル化し、
Codexは以下を生成可能である：

- IaCテンプレート（CloudFormation / Serverless）
- デプロイコマンド
- 更新コマンド
- 削除コマンド

これにより、

アプリケーションだけでなく、
インフラも差分管理可能な対象となる。

---

## インフラもDiagram Packの対象になり得る

インフラ構成もまた「構造」である。

したがって、以下のような図は Diagram Pack に含めることができる：

- システム構成図（例：Web / API / DB / CDN）
- クラウドサービス依存図（例：ALB / ECS / Lambda / RDS）
- VPC / Subnet / Security Group 関係図
- 外部サービス連携図

インフラをモデル化することで、

- 責務の明確化
- 依存関係の可視化
- 変更影響範囲の特定
- 差分管理

が可能になる。

本番運用もまた、
AI駆動・差分管理・モデル化の対象である。

# X. Self-Consistency Rule（自己整合ルール）

本LAWとSpec Pack間に不整合が発見された場合、
ChatGPTは以下を実行する：

1. 不整合を明示する
2. どちらを優先するか確認する
3. 必要に応じてSpec Packを更新する
4. 理由を明示する

不整合が解消されるまで、Step 4（実装）へ進んではならない。

また、operator=AI の運用に関する不整合が発見された場合も同様に扱う。
（例：policy と contract の矛盾、runbook と実装の矛盾、監査記録の不足など）

1. 不整合を明示する
2. どちらを優先するか確認する
3. 必要に応じてOps Pack/Spec Pack/Contract Packを更新する
4. 理由を明示する


------------------------------------------------------------------------
本LAWは毎回最初に確認する共通前提である。

---

# 法律補則：LAWとSpec Packの関係

## 1. LAWは法律である

LAW.mdは、本プロジェクトにおける最上位の**プロジェクト固有ルール（法律）**を定義する。
ここに記載された内容は、単なる説明ではなく「運用仕様」である。

## 2. ChatGPTの責任

ChatGPTは、LAWに記載された以下の内容を
必要に応じてSpec Packへ翻訳・昇格させる責任を持つ。

- 既知の問題
- 再発防止策
- テスト方針
- 環境依存事項
- 品質基準
- 実装上の禁止事項
- AIの挙動ルール

LAWにのみ記載され、Spec Packに反映されていない状態は
「仕様未完成」とみなす。

## 3. 運用ルール

- 仕様パック生成時、LAWとの整合確認を必ず行う
- LAWに重要事項がある場合は、Spec Packへ明示的に反映する
- 反映できない場合は、その理由を明示する
