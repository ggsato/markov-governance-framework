# Delta Pack（今回の差分）

## ■ なぜ変更したのか

- 社長要求「Markov Governance Framework を、1週間以内に動くデモとして見せられる状態にする」ため。


------------------------------------------------------------------------

## ■ 何を変更したか

1.  Diagram Pack
    - Markov Governance Demo の構造図、状態遷移、UI導線、API surface を追加
2.  Contract Pack
    - Run API と Evidence API の in out と Acceptance を追加
3.  Spec Pack
    - MVPスコープ、UI/UX最低品質、テスト方針、デモ手順を追加

------------------------------------------------------------------------

## ■ 受け入れ基準（Delta）

- ブラウザで入力し、trace と evidence を確認できる
- Clarify と Policy block の分岐を再現できる
- evidence に context snapshot と execution records が保存される