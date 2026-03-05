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
    provider: ProviderName = "stub"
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
