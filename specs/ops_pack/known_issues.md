# Known Issues（既知問題）

運用で再現可能な形で記録する。推測で埋めない。

---

## 記載テンプレ

### [ID] タイトル
- 症状（symptom）：
- 影響範囲（impact）：
- 再現手順（steps）：
- 原因仮説（hypothesis）：※不明なら unknown
- 回避策（workaround）：
- 恒久対応方針（fix plan）：in_spec_fix / delta / drop
- 根拠（refs）：spec_refs / contract_refs / logs
- 更新履歴（history）：日付・変更点

---

## 例

### [KI-001] 同期版 TestClient のハング
- 症状：テストが anyio.from_thread 起動待ちで停止することがある
- 影響範囲：テスト実行
- 回避策：httpx.AsyncClient + ASGITransport を標準化
- 根拠：LAW 2.1 Known Issues を参照

