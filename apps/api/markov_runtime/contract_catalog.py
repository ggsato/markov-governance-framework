from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re


_ENDPOINT_RE = re.compile(r"(GET|POST|PUT|PATCH|DELETE)\s+(/\S+)")
_TOKEN_RE = re.compile(r"[A-Za-z0-9_]{2,}|[ぁ-んァ-ン一-龠ー]{2,}")


@dataclass
class OperationEntry:
    operation_id: str
    method: str
    path: str
    aliases: list[str]
    summary: str = ""
    required_slots: list[str] = field(default_factory=list)
    blocked_conditions: list[str] = field(default_factory=list)
    contract_constraints: list[str] = field(default_factory=list)


class ContractCatalog:
    def __init__(self, operations: list[OperationEntry]):
        self.operations = operations
        self._index = {op.operation_id: op for op in operations}

    @property
    def has_operations(self) -> bool:
        return bool(self.operations)

    @property
    def size(self) -> int:
        return len(self.operations)

    @classmethod
    def from_markdown(cls, path: Path) -> "ContractCatalog":
        if not path.exists():
            return cls([])
        lines = path.read_text(encoding="utf-8").splitlines()
        ops: list[OperationEntry] = []
        for i, line in enumerate(lines):
            stripped = line.strip().lstrip("#").strip()
            m = _ENDPOINT_RE.search(stripped)
            if not m:
                continue
            method, endpoint = m.groups()
            summary = ""
            for j in range(i + 1, min(i + 8, len(lines))):
                cand = lines[j].strip()
                if cand and not cand.startswith("#") and not cand.startswith("```"):
                    summary = cand
                    break
            op_id = f"{method} {endpoint}"
            ops.append(
                OperationEntry(
                    operation_id=op_id,
                    method=method,
                    path=endpoint,
                    aliases=_build_aliases(method, endpoint, summary),
                    summary=summary,
                    required_slots=_infer_required_slots(op_id),
                    blocked_conditions=_infer_blocked_conditions(op_id),
                    contract_constraints=[],
                )
            )
        return cls(ops)

    def operation_ids(self) -> list[str]:
        return [o.operation_id for o in self.operations]

    def contains(self, operation_id: str) -> bool:
        return operation_id in self._index

    def get(self, operation_id: str) -> OperationEntry | None:
        return self._index.get(operation_id)

    def search(self, text: str, limit: int = 4) -> list[str]:
        q = text.lower()
        scored: list[tuple[int, str]] = []
        for op in self.operations:
            score = 0
            if op.operation_id.lower() in q:
                score += 8
            for alias in op.aliases:
                if alias and alias in q:
                    score += max(1, len(alias) // 4)
            if op.method.lower() in q:
                score += 1
            if score > 0:
                scored.append((score, op.operation_id))
        return _dedupe_ranked(scored, limit)

    def resolve_operation(self, text: str, *, preferred: list[str] | None = None) -> str | None:
        text = (text or "").strip()
        if not text:
            return None
        if self.contains(text):
            return text
        preferred = preferred or []
        preferred_set = [p for p in preferred if self.contains(p)]
        scored: list[tuple[int, str]] = []
        q = text.lower()
        for op in self.operations:
            score = 0
            if op.operation_id.lower() == q:
                score += 12
            elif op.operation_id.lower() in q:
                score += 8
            for alias in op.aliases:
                if alias and alias in q:
                    score += max(1, len(alias) // 4)
            if score > 0 and op.operation_id in preferred_set:
                score += 2
            if score > 0:
                scored.append((score, op.operation_id))
        ranked = _dedupe_ranked(scored, 1)
        return ranked[0] if ranked else None


def _build_aliases(method: str, endpoint: str, summary: str) -> list[str]:
    aliases = {
        method.lower(),
        endpoint.lower(),
        f"{method.lower()} {endpoint.lower()}",
        endpoint.split("/")[-1].lower(),
    }
    parts = _TOKEN_RE.findall(endpoint + " " + summary)
    for p in parts:
        aliases.add(p.lower())
    # Natural-language aliases for this demo contract.
    e = endpoint.lower()
    if e == "/health":
        aliases.update({"health", "稼働", "ヘルス", "healthcheck"})
    if e == "/api/runs":
        aliases.update({"run", "runs", "実行", "開始", "作成"})
    if e in {"/api/runs/:run_id", "/api/runs/{run_id}"}:
        aliases.update({"参照", "詳細", "run_id", "状態"})
    if e.endswith("/evidence/context"):
        aliases.update({"context", "snapshot", "証跡", "コンテキスト"})
    if e.endswith("/evidence/executions"):
        aliases.update({"execution", "executions", "records", "履歴"})
    if e.endswith("/resume"):
        aliases.update({"resume", "再開", "続行"})
    return sorted(a for a in aliases if a)


def _infer_required_slots(operation_id: str) -> list[str]:
    slots: list[str] = []
    if ":run_id" in operation_id or "{run_id}" in operation_id:
        slots.append("/operation/run_id")
    if operation_id.startswith("POST /api/runs/:run_id/resume") or operation_id.startswith("POST /api/runs/{run_id}/resume"):
        slots.append("/operation/clarify_answers")
    return slots


def _infer_blocked_conditions(operation_id: str) -> list[str]:
    conditions: list[str] = []
    if operation_id.startswith("POST ") or operation_id.startswith("PUT ") or operation_id.startswith("PATCH ") or operation_id.startswith("DELETE "):
        conditions.append("policy_block")
    return conditions


def _dedupe_ranked(scored: list[tuple[int, str]], limit: int) -> list[str]:
    if not scored:
        return []
    scored.sort(key=lambda x: x[0], reverse=True)
    out: list[str] = []
    for _, op_id in scored:
        if op_id in out:
            continue
        out.append(op_id)
        if len(out) >= limit:
            break
    return out
