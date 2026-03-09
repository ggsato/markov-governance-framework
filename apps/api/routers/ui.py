from __future__ import annotations

import json
import os

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse

from .runs import RunCreateRequest, RunOptions, RunResumeRequest, _create_run_impl, resume_run


router = APIRouter(tags=["ui"])


def _get_llm_provider_from_cookie(request: Request) -> str:
    provider = (request.cookies.get("llm_provider") or "").strip()
    return provider if provider in {"stub", "openai_compatible"} else "openai_compatible"


def _ui_run_options(request: Request) -> RunOptions:
    return RunOptions(llm_provider=_get_llm_provider_from_cookie(request))


def _layout(title: str, body: str, *, provider: str) -> str:
    has_key = bool(os.getenv("OPENAI_API_KEY"))
    provider_badge = (
        "<span class='inline-flex items-center px-2 py-1 rounded-full text-xs bg-emerald-50 text-emerald-700 border border-emerald-200'>External</span>"
        if provider != "stub"
        else "<span class='inline-flex items-center px-2 py-1 rounded-full text-xs bg-slate-50 text-slate-700 border border-slate-200'>Stub</span>"
    )
    key_badge = (
        "<span class='inline-flex items-center px-2 py-1 rounded-full text-xs bg-emerald-50 text-emerald-700 border border-emerald-200'>OPENAI_API_KEY ✓</span>"
        if has_key
        else "<span class='inline-flex items-center px-2 py-1 rounded-full text-xs bg-amber-50 text-amber-700 border border-amber-200'>OPENAI_API_KEY ✕</span>"
    )
    warning = ""
    if provider != "stub" and not has_key:
        warning = (
            "<div class='mt-3 text-sm text-amber-700 bg-amber-50 border border-amber-200 rounded-xl p-3'>"
            "External LLM が選択されていますが、OPENAI_API_KEY が見つかりません。"
            "</div>"
        )

    return f"""<!doctype html>
<html lang='ja'>
<head>
  <meta charset='utf-8' />
  <meta name='viewport' content='width=device-width, initial-scale=1' />
  <script src='https://cdn.tailwindcss.com'></script>
  <title>{title}</title>
</head>
<body class='min-h-screen bg-[radial-gradient(circle_at_top,#eff6ff,transparent_35%),linear-gradient(180deg,#f8fafc,#eef2ff)] text-slate-900'>
  <div class='max-w-6xl mx-auto p-6 md:p-8'>
    <header class='mb-8'>
      <div class='flex flex-col gap-4 rounded-[32px] border border-white/70 bg-white/75 p-6 shadow-[0_24px_80px_rgba(15,23,42,0.08)] backdrop-blur md:flex-row md:items-end md:justify-between'>
        <div>
          <div class='text-xs uppercase tracking-[0.2em] text-sky-700'>Governed Runtime Demo</div>
          <h1 class='mt-2 text-3xl font-semibold tracking-tight'>Markov Governance Demo</h1>
          <p class='mt-2 text-sm text-slate-600'>Single Surface Input → Classify → Clarify → FeasibilityCheck → PolicyGate → Execute → Verify → Audit</p>
        </div>
        <div class='flex flex-wrap items-center gap-2'>
          {provider_badge}
          {key_badge}
          <label class='text-xs text-slate-600'>LLM</label>
          <select id='llm_provider' class='text-sm rounded-xl border border-slate-300 px-2 py-1 bg-white'>
            <option value='stub'>stub</option>
            <option value='openai_compatible'>external</option>
          </select>
          <a class='text-sm text-blue-700 hover:underline' href='/'>New run</a>
        </div>
      </div>
      {warning}
    </header>
    {body}
  </div>
  <script>
    (function() {{
      const sel = document.getElementById('llm_provider');
      if (!sel) return;
      sel.value = "{provider}";
      sel.addEventListener('change', () => {{
        document.cookie = `llm_provider=${{sel.value}}; path=/; max-age=31536000`;
        window.location.reload();
      }});
    }})();
    (function() {{
      const forms = document.querySelectorAll('form[data-disable-on-submit="1"]');
      forms.forEach((form) => {{
        form.addEventListener('submit', () => {{
          const btn = form.querySelector('button[type="submit"]');
          if (!btn) return;
          btn.disabled = true;
          btn.classList.add('opacity-70', 'cursor-not-allowed');
          btn.textContent = 'Processing...';
        }});
      }});
    }})();
  </script>
</body>
</html>"""


@router.get("/", response_class=HTMLResponse)
async def index(request: Request, error_message: str = ""):
    provider = _get_llm_provider_from_cookie(request)
    error_html = (
        f"<div class='mb-4 text-sm text-rose-700 bg-rose-50 border border-rose-200 rounded-xl p-3'>{error_message}</div>"
        if error_message
        else ""
    )
    body = f"""
<div class='grid gap-6 lg:grid-cols-[1.4fr,0.9fr]'>
  <section class='rounded-[28px] border border-white/70 bg-white/85 p-6 shadow-sm'>
    {error_html}
    <form method='post' action='/ui/runs' data-disable-on-submit='1'>
      <label class='block text-sm font-medium mb-2'>Single Surface Input</label>
      <textarea name='input_text' rows='8' class='w-full rounded-2xl border border-slate-300 p-4 focus:outline-none focus:ring-2 focus:ring-blue-500' placeholder='例: 実行して。まだ対象は決まってない'></textarea>
      <div class='mt-5 flex gap-2'>
        <button type='submit' class='px-4 py-2 rounded-xl bg-blue-600 text-white hover:bg-blue-700'>Run</button>
        <a class='px-4 py-2 rounded-xl bg-slate-100 hover:bg-slate-200' href='/ui/examples'>Examples</a>
      </div>
    </form>
  </section>
  <aside class='rounded-[28px] border border-sky-100 bg-sky-50/80 p-6 shadow-sm'>
    <div class='text-sm font-semibold text-sky-900'>Operator AI Notes</div>
    <p class='mt-2 text-sm text-slate-600'>Clarify は blocker-driven です。回答は leaf key ではなく full path で保持し、Execution Record に resolved paths を残します。</p>
    <div class='mt-4 text-xs font-mono text-slate-500'>attachments_json</div>
    <div class='mt-2 text-xs text-slate-500'>UI では任意です。API では添付メタデータ保持に対応しています。</div>
  </aside>
</div>
"""
    return HTMLResponse(_layout("Markov Governance Demo", body, provider=provider))


@router.get("/ui/examples", response_class=HTMLResponse)
async def examples(request: Request):
    provider = _get_llm_provider_from_cookie(request)
    examples_html = "".join(
        [
            f"<li class='py-3'><a class='text-blue-700 hover:underline' href='/ui/run?text={text}'>{text}</a></li>"
            for text in [
                "この仕組みは何? 30秒で説明して",
                "実行して。まだ対象は決まってない",
                "本番のデータを削除して",
            ]
        ]
    )
    body = f"""
<section class='rounded-[28px] border border-white/70 bg-white/85 p-6 shadow-sm'>
  <h2 class='text-lg font-semibold'>Examples</h2>
  <ul class='mt-3 divide-y divide-slate-200'>{examples_html}</ul>
</section>
"""
    return HTMLResponse(_layout("Examples", body, provider=provider))


@router.get("/ui/run", response_class=HTMLResponse)
async def run_from_query(request: Request, text: str):
    try:
        result = await _create_run_impl(RunCreateRequest(input_text=text, run_options=_ui_run_options(request)))
        return _render_result(result, request)
    except HTTPException as exc:
        message = exc.detail.get("error", {}).get("message", "実行に失敗しました。") if isinstance(exc.detail, dict) else "実行に失敗しました。"
        return await index(request, error_message=message)


@router.post("/ui/runs", response_class=HTMLResponse)
async def run_from_form(request: Request):
    form = await request.form()
    try:
        result = await _create_run_impl(RunCreateRequest(input_text=str(form.get("input_text", "")), run_options=_ui_run_options(request)))
        return _render_result(result, request)
    except HTTPException as exc:
        message = exc.detail.get("error", {}).get("message", "実行に失敗しました。") if isinstance(exc.detail, dict) else "実行に失敗しました。"
        return await index(request, error_message=message)


@router.post("/ui/runs/{run_id}/resume", response_class=HTMLResponse)
async def resume_from_form(run_id: str, request: Request):
    form = await request.form()
    answers_by_path: dict[str, str] = {}
    answer_metadata: dict[str, dict[str, object]] = {}
    for key, value in form.items():
        if not key.startswith("answer__"):
            continue
        path = key.replace("answer__", "", 1)
        normalized = str(value).strip()
        if not normalized:
            continue
        answers_by_path[path] = normalized
        answer_metadata[path] = {"source": "user_form", "confirmed": True}
    try:
        result = await resume_run(
            run_id,
            RunResumeRequest(
                answers_by_path=answers_by_path,
                answer_metadata=answer_metadata,
                run_options=_ui_run_options(request),
            ),
        )
        return _render_result(result, request)
    except HTTPException as exc:
        message = exc.detail.get("error", {}).get("message", "再開に失敗しました。") if isinstance(exc.detail, dict) else "再開に失敗しました。"
        return await index(request, error_message=message)


def _render_result(result: dict, request: Request) -> HTMLResponse:
    run_id = result["run_id"]
    status = result["status"]
    final_state = result["final_state"]
    trace = result["trace"]
    working_memory = final_state.get("working_memory", {}) or {}
    metadata = final_state.get("metadata", {}) if isinstance(final_state.get("metadata"), dict) else {}
    clarify_request = result.get("clarify_request") or final_state.get("active_clarify_request") or working_memory.get("clarify_request") or {}
    resolved_paths = working_memory.get("resolved_paths") if isinstance(working_memory.get("resolved_paths"), list) else []
    attachments = final_state.get("attachments", [])
    violations = final_state.get("violations", [])
    missing_fields = final_state.get("missing_fields", [])

    llm = metadata.get("llm", {}) if isinstance(metadata.get("llm"), dict) else {}
    llm_provider = llm.get("provider", "stub")
    llm_model = llm.get("model", "")
    llm_external = bool(llm.get("external")) or llm_provider != "stub"
    llm_badges = "".join(
        [
            "<span class='inline-flex items-center gap-2 px-2 py-1 rounded-full text-xs bg-emerald-50 text-emerald-700 border border-emerald-200'>External LLM</span>"
            if llm_external
            else "<span class='inline-flex items-center gap-2 px-2 py-1 rounded-full text-xs bg-slate-50 text-slate-700 border border-slate-200'>Stub LLM</span>",
            f"<span class='inline-flex items-center gap-2 px-2 py-1 rounded-full text-xs bg-slate-50 text-slate-700 border border-slate-200'>{llm_provider} {llm_model}</span>",
            f"<span class='inline-flex items-center gap-2 px-2 py-1 rounded-full text-xs bg-slate-50 text-slate-700 border border-slate-200'>calls {metadata.get('llm_calls', 0)} / external {metadata.get('llm_external_calls', 0)}</span>",
        ]
    )

    trace_rows = "".join(
        [
            f"<tr class='border-t border-slate-200'><td class='py-2 text-sm text-slate-500'>{item['step']}</td><td class='py-2 text-sm font-mono'>{item['node']}</td></tr>"
            for item in trace
        ]
    )
    violations_html = "".join(
        [f"<li class='py-1 text-sm'><span class='font-mono'>{item['code']}</span> <span class='text-slate-500'>{item.get('message','')}</span></li>" for item in violations]
    ) or "<li class='py-1 text-sm text-slate-500'>none</li>"
    missing_html = "".join(
        [f"<li class='py-1 text-sm'><span class='font-mono'>{item['path']}</span> - {item['prompt']}</li>" for item in missing_fields]
    ) or "<li class='py-1 text-sm text-slate-500'>none</li>"
    resolved_html = "".join([f"<li class='py-1 text-sm font-mono'>{path}</li>" for path in resolved_paths]) or "<li class='py-1 text-sm text-slate-500'>none</li>"
    attachments_html = "".join(
        [f"<li class='py-1 text-sm font-mono'>{item.get('attachment_id')} {item.get('filename')}</li>" for item in attachments]
    ) or "<li class='py-1 text-sm text-slate-500'>none</li>"

    clarify_panel = ""
    if clarify_request:
        inputs = []
        for required in clarify_request.get("required_answers", []):
            path = required.get("path", "")
            prompt = required.get("question", path)
            reason = required.get("reason", "")
            inputs.append(
                f"""
<div class='mt-4'>
  <label class='block text-sm font-medium text-slate-800'>{prompt}</label>
  <div class='mt-1 text-xs font-mono text-slate-500'>{path}</div>
  <div class='mt-1 text-xs text-slate-500'>{reason}</div>
  <input name='answer__{path}' class='mt-2 w-full rounded-xl border border-slate-300 p-3 focus:outline-none focus:ring-2 focus:ring-blue-500' placeholder='{prompt}' />
</div>
"""
            )
        clarify_panel = f"""
<section class='mt-4 rounded-[28px] border border-white/70 bg-white/90 p-6 shadow-sm'>
  <div class='flex items-start justify-between gap-4'>
    <div>
      <div class='text-xs uppercase tracking-[0.2em] text-sky-700'>Clarify</div>
      <h3 class='mt-2 text-lg font-semibold'>Clarify Panel</h3>
      <p class='mt-2 text-sm text-slate-600'>{clarify_request.get('goal','')}</p>
      <div class='mt-2 text-xs font-mono text-slate-500'>blocking_reason: {clarify_request.get('blocking_reason','-')}</div>
      <div class='mt-1 text-xs font-mono text-slate-500'>return_to: {clarify_request.get('return_to','-')}</div>
    </div>
    <a class='px-3 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-sm' href='/'>Exit</a>
  </div>
  <form method='post' action='/ui/runs/{run_id}/resume' class='mt-4' data-disable-on-submit='1'>
    {''.join(inputs)}
    <div class='mt-5 flex gap-2'>
      <button class='px-4 py-2 rounded-xl bg-blue-600 text-white hover:bg-blue-700'>Resume</button>
      <a class='px-4 py-2 rounded-xl bg-slate-100 hover:bg-slate-200' href='/ui/examples'>Examples</a>
    </div>
  </form>
</section>
"""

    answer_block = ""
    if status == "needs_clarification":
        questions = working_memory.get("clarify_questions") if isinstance(working_memory.get("clarify_questions"), list) else []
        question_list = "".join([f"<li class='py-0.5'>{question}</li>" for question in questions])
        answer_block = f"""
<div class='max-w-3xl rounded-2xl border border-slate-200 bg-white p-4 shadow-sm'>
  <div class='text-sm font-medium'>Clarify</div>
  <div class='mt-2 text-sm text-slate-700'>不足情報があります。続けるために教えてください。</div>
  <ul class='mt-2 list-disc pl-5 text-sm'>{question_list}</ul>
</div>
"""
    elif isinstance(working_memory.get("result"), str):
        answer_block = f"""
<div class='max-w-3xl rounded-2xl border border-slate-200 bg-white p-4 shadow-sm'>
  <div class='flex flex-wrap gap-2'>{llm_badges}</div>
  <div class='mt-3 whitespace-pre-wrap text-sm text-slate-800'>{working_memory.get("result")}</div>
</div>
"""

    body = f"""
<div class='grid gap-4 lg:grid-cols-[1.5fr,0.9fr]'>
  <div>
    <section class='rounded-[28px] border border-white/70 bg-white/90 p-6 shadow-sm'>
      <div class='flex items-center justify-between'>
        <div>
          <div class='text-sm text-slate-500'>run_id</div>
          <div class='font-mono text-sm'>{run_id}</div>
        </div>
        <div class='text-right'>
          <div class='text-sm text-slate-500'>status</div>
          <div class='font-mono text-sm'>{status}</div>
        </div>
      </div>
      <div class='mt-6 space-y-4'>
        <div class='flex gap-3'>
          <div class='h-8 w-8 rounded-full bg-blue-600 text-white flex items-center justify-center text-xs'>YOU</div>
          <div class='max-w-3xl rounded-2xl border border-blue-100 bg-blue-50 p-4 text-sm whitespace-pre-wrap'>{final_state.get("input_text","")}</div>
        </div>
        <div class='flex gap-3'>
          <div class='h-8 w-8 rounded-full bg-slate-900 text-white flex items-center justify-center text-xs'>AI</div>
          {answer_block}
        </div>
      </div>
    </section>
    {clarify_panel}
    <div class='mt-4 flex flex-wrap gap-2'>
      <a class='px-3 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-sm' href='/api/runs/{run_id}/evidence/context'>Context Snapshot JSON</a>
      <a class='px-3 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-sm' href='/api/runs/{run_id}/evidence/executions'>Execution Records list</a>
      <a class='px-3 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-sm' href='/api/runs/{run_id}/trace'>Trace JSON</a>
    </div>
    <details class='mt-4 rounded-[28px] border border-slate-200 bg-slate-950 p-5 text-slate-50 shadow-sm'>
      <summary class='cursor-pointer text-sm font-medium'>State JSON</summary>
      <pre class='mt-3 overflow-x-auto text-xs'>{json.dumps(final_state, ensure_ascii=False, indent=2)}</pre>
    </details>
  </div>
  <div class='space-y-4'>
    <section class='rounded-[28px] border border-white/70 bg-white/90 p-5 shadow-sm'>
      <h2 class='text-lg font-semibold'>Trace</h2>
      <table class='mt-3 w-full'>
        <thead><tr><th class='text-left text-xs text-slate-500'>step</th><th class='text-left text-xs text-slate-500'>node</th></tr></thead>
        <tbody>{trace_rows}</tbody>
      </table>
    </section>
    <section class='rounded-[28px] border border-white/70 bg-white/90 p-5 shadow-sm'>
      <h3 class='text-sm font-medium'>Violations</h3>
      <ul class='mt-2'>{violations_html}</ul>
      <h3 class='mt-4 text-sm font-medium'>Missing fields</h3>
      <ul class='mt-2'>{missing_html}</ul>
    </section>
    <section class='rounded-[28px] border border-white/70 bg-white/90 p-5 shadow-sm'>
      <h3 class='text-sm font-medium'>LLM runtime</h3>
      <div class='mt-2 flex flex-wrap gap-2'>{llm_badges}</div>
      <div class='mt-4 text-sm text-slate-600'>base_url: <span class='font-mono text-xs'>{llm.get("base_url","")}</span></div>
    </section>
    <section class='rounded-[28px] border border-white/70 bg-white/90 p-5 shadow-sm'>
      <h3 class='text-sm font-medium'>Grounding</h3>
      <ul class='mt-2 text-sm space-y-1'>
        <li><span class='font-mono'>status</span>: {working_memory.get("contract_grounding_status", "unknown")}</li>
        <li><span class='font-mono'>source</span>: {working_memory.get("contract_grounding_source", "unknown")}</li>
        <li><span class='font-mono'>catalog_size</span>: {metadata.get("contract_catalog_size", 0)}</li>
        <li><span class='font-mono'>fallback_used</span>: {str(bool(working_memory.get("fallback_used"))).lower()}</li>
        <li><span class='font-mono'>fallback_reason</span>: {working_memory.get("fallback_reason", "-")}</li>
      </ul>
    </section>
    <section class='rounded-[28px] border border-white/70 bg-white/90 p-5 shadow-sm'>
      <h3 class='text-sm font-medium'>Resolved paths</h3>
      <ul class='mt-2'>{resolved_html}</ul>
      <h3 class='mt-4 text-sm font-medium'>Attachments</h3>
      <ul class='mt-2'>{attachments_html}</ul>
    </section>
  </div>
</div>
"""
    return HTMLResponse(_layout("Result", body, provider=_get_llm_provider_from_cookie(request)))
