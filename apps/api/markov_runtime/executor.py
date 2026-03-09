from __future__ import annotations

from typing import Any, Callable

from .models import NodeState


class OperationExecutionError(RuntimeError):
    pass


class OperationExecutor:
    def __init__(self) -> None:
        self._handlers: dict[str, Callable[[NodeState], dict[str, Any]]] = {
            "GET /health": self._execute_health,
            "GET /runs/:run_id": self._execute_get_run,
            "GET /runs/:run_id/trace": self._execute_get_trace,
        }

    def supports(self, operation_id: str) -> bool:
        return operation_id in self._handlers

    def execute(self, operation_id: str, state: NodeState) -> dict[str, Any]:
        handler = self._handlers.get(operation_id)
        if handler is None:
            raise OperationExecutionError(f"no executor adapter for {operation_id}")
        return handler(state)

    def _execute_health(self, state: NodeState) -> dict[str, Any]:
        return {
            "operation_name": "GET /health",
            "status": "success",
            "output": {"status": "ok"},
            "summary": "ヘルス確認の結果は正常です。",
        }

    def _execute_get_run(self, state: NodeState) -> dict[str, Any]:
        target_run_id = str(state.working_memory.get("target") or state.metadata.get("run_id") or "").strip()
        current_run_id = str(state.metadata.get("run_id") or "").strip()
        if target_run_id and current_run_id and target_run_id != current_run_id:
            raise OperationExecutionError("run summary adapter supports current run only in MVP")
        return {
            "operation_name": "GET /runs/:run_id",
            "status": "success",
            "output": {
                "run_id": current_run_id,
                "state_id": state.state_id,
                "task_type": state.task_type,
                "violation_codes": [violation.code for violation in state.violations],
            },
            "summary": "現在の run 状態を取得しました。",
        }

    def _execute_get_trace(self, state: NodeState) -> dict[str, Any]:
        target_run_id = str(state.working_memory.get("target") or state.metadata.get("run_id") or "").strip()
        current_run_id = str(state.metadata.get("run_id") or "").strip()
        if target_run_id and current_run_id and target_run_id != current_run_id:
            raise OperationExecutionError("trace adapter supports current run only in MVP")
        return {
            "operation_name": "GET /runs/:run_id/trace",
            "status": "success",
            "output": {
                "run_id": current_run_id,
                "resolved_paths": state.working_memory.get("resolved_paths", []),
                "execution_record_refs": state.evidence_refs.execution_record_refs,
            },
            "summary": "現在の run の trace を取得しました。",
        }
