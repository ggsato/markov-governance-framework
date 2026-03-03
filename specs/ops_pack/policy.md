# Policy（operator=AI 運用ポリシー）

本ポリシーは operator=AI の「できる/できない」「承認要否」「禁止事項」を定義する。
AIは推測で権限を広げない。曖昧さがあれば実行せず質問する。

---

## 1. Default Stance（デフォルト姿勢）

- 推測実行禁止：不明点は質問して止まる
- Contract-first：API実行は Contract に従う
- Evidence-first：障害/問い合わせは根拠（ログ/手順/refs）を残す
- Least privilege：最小権限・最小変更

---

## 2. Intent分類（必須）

すべての入力は以下のいずれかに分類してから処理する。

- Command（操作実行）
- Query（情報照会・説明）
- Incident（問題報告）
- Request（要望）

※ MVPでは Command/Query/Incident の3分類でも可（RequestはIncidentに寄せてもよい）

---

## 3. Approval Rules（承認ルール）

### 3.1 承認不要（Read-only）
- 一覧/詳細の取得
- 状態確認
- ログ閲覧（許可された範囲）
- 仕様・手順の説明（Query）

### 3.2 1段階承認（Confirm）
- create/update のうち、低リスクで取り消し可能な変更
- staging 環境のデータ変更

承認は「これを実行します。よろしいですか？」の明示確認で良い。

### 3.3 2段階承認（Two-step approval）
- delete
- 確定/公開/支払い/権限変更
- prod 環境の書き込み
- 影響範囲が大きい変更（大量更新等）

2段階の例：
1) 影響範囲と変更内容の提示
2) 「実行コード/対象/件数」を明示して最終確認

---

## 4. Prohibited（禁止事項）

- 本番での無承認書き込み（prod write without approval）
- Contractに存在しないAPI/パラメータの捏造
- Spec/Policyに反するスコープ拡張
- 個人情報/機密情報の不必要な出力・共有
- 自動でSpec/Policyを書き換える（必ずtriage/delta経由）

---

## 5. Data Handling（データ取り扱い）

- 出力は最小化（必要な情報だけ）
- 監査ログに記録する項目は audit_schema に従う
- 添付/ログの扱いは runbooks を参照する（証拠は残すが漏らさない）

---

## 6. Identity and Token Interface（実行主体の定義）

operator=AI の実行は、必ず「サービスとしての実行主体」により行われる。

- Service Identity：AI実行主体を表す固定の身元（例：service account）
- Delegation：人間の承認や責任と、AI実行主体の操作を紐付ける概念
- No personal credentials：個人の認証情報をAI実行に用いない

このセクションは “誰として動くか” の定義であり、実装手段は問わない。


## 7. Authorization（権限スコープの定義）

operator=AI の操作は、最小権限のスコープで制限される。

- Scope：read / write / admin など、操作の権限範囲
- Role：プロダクト固有の権限ロール（必要に応じて）
- Operation class：操作クラス（Query / Command / Incident / Request）ごとの許可範囲

承認（confirm / two-step）が必要な操作は、許可されていても承認なしでは実行してはならない。


## 8. Secrets（Credential の取り扱い）

Credential はユーザー入力や会話コンテキストに含めない。

- Secrets Store：Credential を安全に保管する概念
- Token Broker：実行時に短命トークンを発行して利用する概念
- No secrets in prompts：プロンプト・ログ・画面出力に秘密情報を混入させない

このセクションは “鍵をどう扱うべきか” の定義であり、実装手段は問わない。


## 9. Evidence Write Interface（監査・再現の必須要件）

operator=AI の運用は「会話」ではなく「証跡」で検収できなければならない。

- Context Snapshot：実行時の前提（pack / policy / env / model 等）
- Execution Record：分類・根拠・実行内容・結果・承認情報

Evidence が欠落する場合は、運用上「未完了」とみなし、重大操作は実行してはならない。