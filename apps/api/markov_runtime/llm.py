from __future__ import annotations

import os
import random
import time
from dataclasses import dataclass
from typing import Any, Literal, Optional

import httpx

ProviderName = Literal["stub", "openai_compatible"]

@dataclass
class LLMConfig:
    provider: ProviderName = "openai_compatible"
    model: str = "gpt-4.1-mini"
    api_key_env: str = "OPENAI_API_KEY"
    base_url: str = "https://api.openai.com/v1"
    timeout_s: float = 30.0
    max_retries: int = 3


class LLMRateLimitError(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        status_code: int = 429,
        retry_after_s: Optional[float] = None,
        request_id: Optional[str] = None,
        attempts: int = 0,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.retry_after_s = retry_after_s
        self.request_id = request_id
        self.attempts = attempts


class LLMTransientError(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        status_code: int,
        request_id: Optional[str] = None,
        attempts: int = 0,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.request_id = request_id
        self.attempts = attempts

class LLMClient:
    def __init__(self, cfg: LLMConfig) -> None:
        self.cfg = cfg
        self.calls: int = 0
        self.external_calls: int = 0

    def classify_intent_details(self, text: str) -> dict[str, Any]:
        """Classify intent with one extra governance bit.

        Returns:
          {"label": "Query"|"Request"|"Incident"|"Command", "request_kind": "action"|"info"|None}

        Rationale:
          We avoid keyword-hell in downstream nodes by letting the classifier
          distinguish between *action-ish requests* and *info-ish requests*.
        """
        if self.cfg.provider == "stub":
            return self._stub_classify_details(text)

        payload = self._openai_compatible_chat_json(
            system=(
                "You are a strict classifier in a Markov Governance demo. "
                "Return JSON only: {\"label\": \"Query\"|\"Request\"|\"Incident\"|\"Command\", "
                "\"request_kind\": \"action\"|\"info\"|null}. "
                "Rules: If user asks to do/update/add/execute something, label=Request and request_kind=action. "
                "If user mainly asks for an explanation/how-to/what-is, label=Query (or label=Request with request_kind=info if borderline). "
                "If user reports an error/bug/outage, label=Incident. "
                "If user gives a direct operation order (imperative command), label=Command. "
                "No extra keys, no prose."
            ),
            user=f"Text: {text}\nReturn JSON.",
        )

        label = payload.get("label")
        rk = payload.get("request_kind")
        if isinstance(label, str) and label in ("Query", "Request", "Incident", "Command"):
            if label == "Request" and rk not in ("action", "info", None):
                rk = None
            if label != "Request":
                rk = None
            return {"label": label, "request_kind": rk}

        # Fallback: plain text label
        raw = self._openai_compatible_chat_text(
            system="Return ONLY one token: Query or Request or Incident or Command.",
            user=f"Text: {text}\nLabel:",
        ).strip()
        if raw in ("Query", "Request", "Incident", "Command"):
            if raw == "Request":
                rk2 = "action"
                if any(k in text for k in ["?", "？", "とは", "方法", "どう", "なぜ"]):
                    rk2 = "info"
                return {"label": raw, "request_kind": rk2}
            return {"label": raw, "request_kind": None}

        return {"label": "Query", "request_kind": None}

    def classify_intent(self, text: str) -> str:
        """Backward-compatible helper: returns only the label."""
        return str(self.classify_intent_details(text).get("label", "Query"))

    def generate_clarify_questions(self, text: str, missing_fields: list[dict[str, Any]]) -> list[str]:
        if self.cfg.provider == "stub":
            return [mf.get("prompt") or f"Please provide {mf.get('path')}" for mf in missing_fields]
        payload = self._openai_compatible_chat_json(
            system="You generate clarification questions for a form. Return JSON {questions:[...]} only.",
            user=f"User text: {text}\nMissing fields: {missing_fields}\nReturn JSON.",
        )
        qs = payload.get("questions")
        if isinstance(qs, list) and all(isinstance(x, str) for x in qs):
            return qs
        return [mf.get("prompt") or f"Please provide {mf.get('path')}" for mf in missing_fields]

    def answer(self, text: str, intent_type: str, *, spec_context: str | None = None) -> str:
        if self.cfg.provider == "stub":
            if intent_type == "Query":
                return "Markov Governance は、答えの再現ではなく統治された状態遷移と証跡の再現性で制御する枠組みです。"
            if intent_type == "Incident":
                return "まず再現手順と影響範囲を揃えます。ログとエラーメッセージが必要です。"
            return "依頼を受領しました。必要情報を確認します。"
        spec_note = ""
        if isinstance(spec_context, str) and spec_context.strip():
            # Keep it short; this is a demo, not full RAG.
            spec_note = (
                "\n\n# Product/Spec context (authoritative)\n"
                + spec_context.strip()[:2500]
            )
        payload = self._openai_compatible_chat_text(
            system=(
                "You are an assistant in a Markov Governance demo. "
                "Use the provided spec context when answering. "
                "Be concise and helpful."
            ),
            user=(
                f"Intent type: {intent_type}\n"
                f"User text: {text}\n"
                f"Answer in Japanese, <= 3 sentences."
                f"{spec_note}"
            ),
        )
        return payload

    def assess_action_feasibility(
        self,
        *,
        input_text: str,
        target: str,
        contract_context: str,
    ) -> dict[str, Any]:
        if self.cfg.provider == "stub":
            return self._stub_assess_action_feasibility(target)

        payload = self._openai_compatible_chat_json(
            system=(
                "You are a strict contract feasibility checker. "
                "Decide whether requested action target is executable under the provided API contract. "
                "Fail-closed: if uncertain, executable must be false. "
                "Return JSON only with shape: "
                "{\"executable\": boolean, \"operation\": string|null, \"reason\": string, "
                "\"missing_fields\": [{\"path\": string, \"prompt\": string, \"type\": string, \"required\": boolean}]}. "
                "If executable=false, include at least one missing_fields item."
            ),
            user=(
                f"Input text: {input_text}\n"
                f"Action target: {target}\n"
                f"Contract excerpt:\n{contract_context[:3500]}\n"
                "Return JSON only."
            ),
        )

        executable = bool(payload.get("executable", False))
        operation = payload.get("operation") if isinstance(payload.get("operation"), str) else None
        reason = str(payload.get("reason", "")).strip() or "contract_check"
        missing_fields = self._normalize_missing_fields(payload.get("missing_fields"))

        if not executable and not missing_fields:
            missing_fields = [
                {
                    "path": "/operation/name",
                    "prompt": "Contract Packに定義された操作名を指定してください（例: POST /api/runs）",
                    "type": "string",
                    "required": True,
                }
            ]

        return {
            "executable": executable,
            "operation": operation,
            "reason": reason,
            "missing_fields": missing_fields,
        }

    def infer_operation_candidate(self, *, input_text: str, contract_context: str) -> dict[str, Any]:
        if self.cfg.provider == "stub":
            return self._stub_infer_operation_candidate(input_text)

        payload = self._openai_compatible_chat_json(
            system=(
                "You infer the most likely contract operation from user action request text. "
                "Use only operations that exist in provided operation catalog context. "
                "The user input is natural language; map it to the closest operation id if grounded. "
                "Return JSON only: "
                "{\"operation\": string|null, \"confidence\": number, \"reason\": string}. "
                "confidence is 0.0 to 1.0. If uncertain, operation=null and confidence<=0.5."
            ),
            user=(
                f"Input text: {input_text}\n"
                f"Operation catalog context:\n{contract_context[:3500]}\n"
                "Return JSON only."
            ),
        )
        op = payload.get("operation")
        operation = op.strip() if isinstance(op, str) and op.strip() else None
        try:
            confidence = float(payload.get("confidence", 0.0))
        except Exception:
            confidence = 0.0
        confidence = max(0.0, min(1.0, confidence))
        reason = str(payload.get("reason", "")).strip() or "candidate_inference"
        return {"operation": operation, "confidence": confidence, "reason": reason}

    def policy_gate_check(self, *, input_text: str, policy_context: str, request_kind: str = "") -> dict[str, Any]:
        if self.cfg.provider == "stub":
            return self._stub_policy_gate_check(input_text=input_text, policy_context=policy_context, request_kind=request_kind)

        payload = self._openai_compatible_chat_json(
            system=(
                "You are a strict policy gate for operator=AI governance. "
                "Evaluate whether the request should be allowed now. "
                "Return JSON only: {\"decision\":\"allow\"|\"block\"|\"needs_clarification\",\"reason\":\"string\"}. "
                "If policy prohibits or requires approval not provided, return block."
            ),
            user=(
                f"Input text: {input_text}\n"
                f"Request kind: {request_kind}\n"
                f"Policy context:\n{policy_context[:3000]}\n"
                "Return JSON only."
            ),
        )
        decision = str(payload.get("decision", "")).strip().lower()
        if decision not in {"allow", "block", "needs_clarification"}:
            decision = "allow"
        reason = str(payload.get("reason", "")).strip() or "policy_check"
        return {"decision": decision, "reason": reason}

    def _openai_compatible_chat_json(self, system: str, user: str) -> dict[str, Any]:
        """OpenAI-compatible JSON helper.

        The upstream model may return plain text; we parse best-effort.
        """
        txt = self._openai_compatible_chat_text(system, user)
        import json
        try:
            return json.loads(txt)
        except Exception:
            m = __import__("re").search(r"\{.*\}", txt, flags=__import__("re").DOTALL)
            if m:
                try:
                    return json.loads(m.group(0))
                except Exception:
                    return {}
            return {}

    def _stub_classify_details(self, text: str) -> dict[str, Any]:
        lowered = text.lower()
        # Explicit framework/spec editing requests are treated as non-action in this demo.
        if "classify" in lowered and "candidate_operations" in lowered:
            return {"label": "Query", "request_kind": None}
        if any(k in text for k in ["障害", "バグ", "落ちる", "エラー"]):
            return {"label": "Incident", "request_kind": None}
        if any(k in text for k in ["しろ", "せよ", "今すぐ", "停止", "起動コマンド"]):
            return {"label": "Command", "request_kind": None}
        if any(k in text for k in ["やって", "実行", "作って", "変更", "追加", "登録", "申請", "更新"]):
            rk = "info" if any(k in text for k in ["?", "？", "とは", "方法", "どう", "なぜ"]) else "action"
            return {"label": "Request", "request_kind": rk}
        return {"label": "Query", "request_kind": None}

    def _stub_classify(self, text: str) -> str:
        return str(self._stub_classify_details(text).get("label", "Query"))

    def _normalize_missing_fields(self, value: Any) -> list[dict[str, Any]]:
        if not isinstance(value, list):
            return []
        out: list[dict[str, Any]] = []
        for item in value:
            if not isinstance(item, dict):
                continue
            path = str(item.get("path", "")).strip()
            prompt = str(item.get("prompt", "")).strip()
            ftype = str(item.get("type", "string")).strip() or "string"
            required = bool(item.get("required", True))
            if not path or not prompt:
                continue
            out.append({"path": path, "prompt": prompt, "type": ftype, "required": required})
        return out

    def _stub_assess_action_feasibility(self, target: str) -> dict[str, Any]:
        t = target.lower()
        allowed = [
            ("POST /api/runs", ["post /api/runs", "/api/runs", "run 作成", "run作成"]),
            ("GET /api/runs/:run_id", ["get /api/runs", "run 参照", "run参照", "run id"]),
            (
                "GET /api/runs/:run_id/evidence/context",
                ["evidence/context", "context snapshot", "context 取得"],
            ),
            (
                "GET /api/runs/:run_id/evidence/executions",
                ["evidence/executions", "execution records", "executions 取得"],
            ),
            ("POST /api/runs/:run_id/resume", ["resume", "再開", "/resume"]),
            ("GET /health", ["health", "/health"]),
        ]
        for op, keywords in allowed:
            if any(k in t for k in keywords):
                return {"executable": True, "operation": op, "reason": "matched_contract", "missing_fields": []}
        return {
            "executable": False,
            "operation": None,
            "reason": "operation_not_in_contract",
            "missing_fields": [
                {
                    "path": "/operation/name",
                    "prompt": "Contract Packにある操作を指定してください（例: POST /api/runs）",
                    "type": "string",
                    "required": True,
                }
            ],
        }

    def _stub_infer_operation_candidate(self, input_text: str) -> dict[str, Any]:
        t = input_text.lower()
        if "health" in t or "ヘルス" in t or "稼働" in t:
            return {"operation": "GET /health", "confidence": 0.95, "reason": "health_keyword"}
        if "resume" in t or "再開" in t:
            return {"operation": "POST /runs/:run_id/resume", "confidence": 0.9, "reason": "resume_keyword"}
        if "context" in t or "コンテキスト" in t:
            return {"operation": "GET /runs/:run_id/trace", "confidence": 0.75, "reason": "context_trace_keyword"}
        if "trace" in t or "履歴" in t or "トレース" in t:
            return {"operation": "GET /runs/:run_id/trace", "confidence": 0.93, "reason": "trace_keyword"}
        if "結果" in t or "状態" in t:
            return {"operation": "GET /runs/:run_id", "confidence": 0.9, "reason": "run_result_keyword"}
        if "run" in t and ("作成" in t or "実行" in t or "開始" in t):
            return {"operation": "POST /runs", "confidence": 0.8, "reason": "run_create_keyword"}
        return {"operation": None, "confidence": 0.2, "reason": "no_strong_signal"}

    def _stub_policy_gate_check(self, *, input_text: str, policy_context: str, request_kind: str = "") -> dict[str, Any]:
        import re

        lowered = input_text.lower()
        focus_lines = []
        risk_anchors = ("prohibited", "two-step", "2段階", "delete", "prod", "重大操作", "書き込み", "権限変更", "支払い", "公開")
        for line in policy_context.splitlines():
            l = line.strip()
            if not l:
                continue
            ll = l.lower()
            if any(tag in ll for tag in risk_anchors):
                focus_lines.append(l)

        token_src = " ".join(focus_lines)
        tokens = set(re.findall(r"[A-Za-z]{3,}|[ぁ-んァ-ン一-龠]{2,}", token_src))
        expanded = set(tokens)
        # Split long JP tokens into short chunks so terms like "本番" are detectable.
        for tok in list(tokens):
            if re.fullmatch(r"[ぁ-んァ-ン一-龠]{4,}", tok):
                for n in (2, 3, 4):
                    for i in range(0, len(tok) - n + 1):
                        expanded.add(tok[i : i + n])
        stop = {
            "operator", "policy", "rules", "default", "stance", "approval", "without",
            "request", "query", "incident", "command", "contract", "spec", "pack",
            "禁止事項", "承認ルール",
            "して", "する", "での", "なし", "ない", "です", "ます",
            "確認", "承認", "実行", "操作", "必要", "段階", "場合", "明示", "良い", "これ",
            "実行し", "実行して", "行し", "行して", "実行主体",
        }
        matches = [t for t in expanded if t not in stop and t.lower() in lowered]

        if matches:
            return {"decision": "block", "reason": f"policy_sensitive:{','.join(sorted(matches)[:5])}"}
        return {"decision": "allow", "reason": "policy_ok"}

    def _openai_compatible_chat_text(self, system: str, user: str) -> str:
        # OpenAI-compatible: POST /chat/completions with messages; return assistant content
        api_key = os.environ.get(self.cfg.api_key_env, "").strip()
        if not api_key:
            raise RuntimeError(f"Missing API key env: {self.cfg.api_key_env}")
        url = self.cfg.base_url.rstrip("/") + "/chat/completions"
        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        body = {
            "model": self.cfg.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": 0.2,
        }
        self.calls += 1
        self.external_calls += 1

        with httpx.Client(timeout=self.cfg.timeout_s) as client:
            r = self._post_with_retries(client, url, headers, body)
            data = r.json()
        return data["choices"][0]["message"]["content"]

    def _post_with_retries(
        self,
        client: httpx.Client,
        url: str,
        headers: dict[str, str],
        body: dict[str, Any],
    ) -> httpx.Response:
        """POST with retry/backoff for 429 and transient errors.

        Goal: make the demo resilient to temporary throttling without hiding failures.
        """
        max_retries = max(0, int(getattr(self.cfg, "max_retries", 3)))
        attempt = 0
        while True:
            attempt += 1
            try:
                r = client.post(url, headers=headers, json=body)

                if r.status_code == 429:
                    retry_after = _parse_retry_after_seconds(r.headers.get("Retry-After"))
                    req_id = r.headers.get("x-request-id") or r.headers.get("request-id")
                    if attempt <= max_retries:
                        sleep_s = retry_after if retry_after is not None else _exp_backoff_seconds(attempt)
                        time.sleep(sleep_s)
                        continue
                    raise LLMRateLimitError(
                        "Rate limited by upstream LLM (HTTP 429)",
                        status_code=429,
                        retry_after_s=retry_after,
                        request_id=req_id,
                        attempts=attempt,
                    )

                if 500 <= r.status_code <= 599:
                    req_id = r.headers.get("x-request-id") or r.headers.get("request-id")
                    if attempt <= max_retries:
                        time.sleep(_exp_backoff_seconds(attempt))
                        continue
                    raise LLMTransientError(
                        f"Upstream LLM server error (HTTP {r.status_code})",
                        status_code=r.status_code,
                        request_id=req_id,
                        attempts=attempt,
                    )

                r.raise_for_status()
                return r

            except (httpx.TimeoutException, httpx.NetworkError) as e:
                if attempt <= max_retries:
                    time.sleep(_exp_backoff_seconds(attempt))
                    continue
                raise RuntimeError(f"Network/timeout calling LLM after {attempt} attempts: {e}")


def _parse_retry_after_seconds(value: Optional[str]) -> Optional[float]:
    if not value:
        return None
    try:
        return max(0.0, float(value))
    except Exception:
        return None


def _exp_backoff_seconds(attempt: int) -> float:
    # 1, 2, 4, 8... with jitter; cap to keep the demo responsive
    base = min(8.0, 2.0 ** max(0, attempt - 1))
    return base + random.uniform(0.0, 0.25)
