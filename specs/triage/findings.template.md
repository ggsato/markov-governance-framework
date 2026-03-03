# Findings (Triage Input)

## 使い方
- 動作確認者は「不明点・違和感（症状）」を箇条書きでメモする
- ChatGPTはメモを元に、このテンプレ構造で `findings.md` に追記する
- 不明点は推測で埋めず `unknowns` に質問として残す
- Step 4.1(3) で質問して確定まで進める（decision を必ず確定させる）
  - decision: in_spec_fix | delta | drop

---

## Finding Template

## F-0001: <短いタイトル>

```yaml
id: F-0001
area: ui|api|data|auth|workflow|test|infra|other
screen: "<該当画面のパスや名称。なければ空文字>"
role: "<actor/role。なければ空文字>"
severity: low|minor|major|critical
status: untriaged
expected: "<期待する挙動>"
actual: "<実際の挙動>"
repro_steps:
  - "<手順1>"
  - "<手順2>"
evidence:
  - "<screenshot/video/log path or url>"
unknowns:
  - "<不足情報（質問）1>"
spec_refs: []
contract_refs: []
decision: TBD # in_spec_fix | delta | drop | TBD
drop_reason: "" # decision=drop のとき必須
notes: ""
```

補足（自由記述）
- <ここに文章で補足を書いてOK>

---