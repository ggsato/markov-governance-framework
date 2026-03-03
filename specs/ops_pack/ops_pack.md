# Ops Pack（運用パック）

本Ops Packは、operator=AI の運用・検収・監査・再現性を成立させる「運用の正」である。
会話ログではなく、Execution Record / Context Snapshot によって検収可能でなければならない。

---

## 1. Scope（対象範囲）

### 1.1 対象
- operator=AI / Hybrid の対話I/F
- 問い合わせ対応（Question）
- 障害対応（Incident）
- 要望対応（Request）
- 監査（Audit）と再現（Repro）

### 1.2 非対象（MVP）
- 自律学習によるルール自己改変
- AIによるSpec/Policyの自動更新（変更は必ずdelta/triage経由）
- 本番環境での無承認書き込み操作

---

## 2. Environment（環境）

### 2.1 実行環境
- staging：原則ここで operator=AI を検収する
- prod：運用上必要な場合のみ、policyに従い制限付きで許可

### 2.2 データ取り扱い（最小）
- PII/機密が含まれる可能性がある入力は「記録・共有範囲」を明示する
- ログ/監査記録の保存期間は別途定める（MVPは90日を推奨）

---

## 3. SLO / Quality（最小品質）

MVPでは数値目標を過度に設けない。まずは「制御可能性」を成立させる。

- 重大操作は必ず承認を挟む（policy準拠）
- 実行は契約（Contract）に準拠する（contract_pack準拠）
- 運用時コンテクストが再現可能（audit_schema準拠）
- 不明点は推測で埋めず、質問して止まれること

---

## 4. Intake Taxonomy（受付分類）

入力は必ず以下に分類する（最小3分類）：

- Question：仕様/操作方法/意味の説明
- Incident：不具合/障害/期待と違う挙動
- Request：改善要望/仕様変更依頼

分類結果は Execution Record に必ず記録する。

---

## 5. Escalation（エスカレーション）

以下は必ず人間へエスカレーションする：

- 重大操作（削除/確定/支払い/公開/権限変更 等）
- policyに明記された禁止領域
- 仕様（Contract/Spec）と矛盾する要求
- 影響範囲が不明で、リスクが高いケース

---

## 6. Triage Integration（triage連携）

運用で起きた事象は triage の decision に落とす。

- in_spec_fix：Spec変更なしで修正可能（根拠 refs 必須）
- delta：仕様/契約/非機能/スコープが変わる（次ターンでPack更新）
- drop：今回は見送る（理由必須）

