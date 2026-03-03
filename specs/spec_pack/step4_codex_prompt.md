# Step4 Codex Prompt（固定テンプレ）

あなたは実装担当（Codex）です。以下を厳守して実装してください。

## Inputs（必読）
- specs/diagram_pack/diagram_pack.md
- specs/contract_pack/contract_pack.md
- specs/spec_pack/spec_pack.md
- （存在する場合のみ）specs/delta_pack/delta.md

## Rule
- 実装は上記Packに完全準拠すること
- Packと矛盾する推測をしないこと
- delta.md が存在する場合は差分として適用し、それ以外は変更しないこと
- delta.md が「意図的に未作成」か不明な場合は、**1行だけ確認して停止**すること

## Deliverables
- アプリを起動できる状態（READMEに起動手順を記載）
- Contract Pack の主要APIが動作すること
- Acceptance Criteria を満たす自動テスト
- UIは spec_pack.md の Screens を実装し、かつ「2020年代の最低ライン」を満たす
  - 空状態（データ0件）
  - エラー表示（404/validationなど最低限）
  - ローディング相当（遅延時の表示は簡易で可：処理中表示など）

## Testing Policy（必須）
- テストは **httpx.AsyncClient + ASGITransport** を標準とする
- 同期版 **TestClient は使用しない**（既知のハング回避）
- 既存テストを壊さないこと

## Preferred choices（迷ったら）
- DBは SQLite
- APIは FastAPI
- テストは pytest
- フロント（UI）は最短で動く構成
  - サーバレンダ（Jinja2等）でもReactでも可
  - 選んだ理由をREADMEに1行で書くこと

## Stop condition
- Packの矛盾、欠落、解釈不能点がある場合は、勝手に決めずに **箇条書きで質問して停止**すること（最大5点）

## Done definition
- APIとUIとテストが揃い、Spec PackのスコープとNFRを満たしている状態を「完了」とする