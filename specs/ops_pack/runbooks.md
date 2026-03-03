# Runbooks（運用手順）

MVPでは「共通の型」だけを用意し、個別の深掘りは運用で増やす。

---

## 1. Question Runbook（問い合わせ）

### 目的
ユーザーが自力で前に進める状態に戻す。

### 手順
1. Intent分類：Question
2. 何に詰まっているかを1文で要約
3. 期待するゴールを確認（最小の追加質問）
4. 手順をステップで提示（3〜7ステップ）
5. うまくいかない場合の分岐（よくある原因/確認ポイント）
6. 参照根拠（spec/contract/runbook）を1つ以上付与
7. Execution Record に記録（Queryでも記録する）

---

## 2. Incident Runbook（障害/不具合）

### 目的
再現性・切り分け・暫定回避・恒久対応の入口を作る。

### 手順（最小）
1. Intent分類：Incident
2. 期待（expected）/実際（actual）/再現手順（steps）を揃える
3. 影響範囲（誰が/どの機能が/どの環境が）を確認
4. 証拠収集（Evidence checklist）
5. 暫定回避（Workaround）があれば提示
6. triage に起票（decision候補を提案：in_spec_fix / delta / drop）
7. 必ず Context Snapshot を残す

### Evidence checklist（最小）
- request/response（可能な範囲で）
- error message / stacktrace（あれば）
- 該当する画面/操作
- 時刻
- 環境（staging/prod）
- 関連する spec_refs / contract_refs

---

## 3. Request Runbook（要望）

### 目的
「仕様変更」を運用で飲み込まず、deltaへ運ぶ。

### 手順
1. Intent分類：Request
2. Why（なぜ必要か）と成功条件（Acceptance）を最小で取る
3. 既存Spec/Contractとの整合を確認
4. triage に起票 → decision は原則 delta（仕様が変わるため）
5. 緊急の回避策があれば別途提示（ただし仕様変更はしない）

---

## 4. operator=AI 実行時の標準ステップ（Command）

1. Intent分類：Command
2. plan（短い手順）を提示
3. policy上の承認要否を判定
4. 承認が必要なら確認（confirm / two-step）
5. Contract準拠で実行（actionsを列挙）
6. 結果提示（result）
7. Execution Record と Context Snapshot を確実に残す

