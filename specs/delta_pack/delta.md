# Delta Pack（今回の差分）

## ■ なぜ変更したのか

- AI統治デモなのに、AI APIを呼ばないためインパクトが弱い。
- Intake が「固定プロトコル入力」しか扱えず、Clarify が質問生成できない（対話I/Fとして成立しない）。
- 社長向けデモ（Spec Pack 6章）を「実際にAIを呼ぶ」形にし、さらに **他AIにも差し替え可能**（統治の上位性）を見せたい。

------------------------------------------------------------------------

## ■ 何を変更したか（Delta）

1. Spec Pack
   - 6. Demo Script を実際の API 呼び出し手順（curl）に更新
   - Clarify を「AIが質問生成 → 回答で再開（resume）」の2段に変更

2. Contract Pack
   - Run API の run_options を LLM設定（provider/model/base_url/api_key_env）に更新
   - Clarify停止後に続行する `POST /api/runs/{run_id}/resume` を追加

3. Runtime（実装）
   - LLM Provider 抽象（stub / openai_compatible）を追加し、Execute / Classify / Clarify で実際にAI APIを呼べるようにする
   - Clarify は「質問生成して停止」できるようにし、ユーザー回答で再開できるようにする

------------------------------------------------------------------------

## ■ 触ってはいけない領域（Non-target）

- Evidence スキーマ（Context Snapshot / Execution Record）の互換性を壊さない
- PolicyGate の「禁止操作はAIではなく統治で止める」方針は維持
- UI/UX の大規模改修（今回の差分はデモの筋を強くする範囲に限定）

------------------------------------------------------------------------

## ■ 受け入れ基準（Acceptance Criteria）

- Query 入力で、LLM（openai_compatible）が生成した `result` が返る
- Request 入力で missing_fields が発生した場合：
  - status が `needs_clarification` で止まり
  - `working_memory.clarify_questions` にAI生成の質問が入る
  - resume API で回答を渡すと Done まで到達する
- 禁止操作入力で PolicyGate が `V_POLICY_BLOCK` を立て、Fail へ落ちる
- evidence に context snapshot と execution records が保存され、UI または API で参照できる
