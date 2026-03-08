from __future__ import annotations

import json
import os
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse

from .runs import (
    RUN_STORE,
    RunCreateRequest,
    RunOptions,
    RunResumeRequest,
    create_run,
    resume_run,
)


router = APIRouter(tags=["ui"])


def _get_llm_provider_from_cookie(request: Request) -> str:
    p = (request.cookies.get("llm_provider") or "").strip()
    return p if p in {"stub", "openai_compatible"} else "openai_compatible"


def _ui_run_options(request: Request) -> RunOptions:
    # Keep defaults for model/base_url; cookie only switches provider.
    return RunOptions(llm_provider=_get_llm_provider_from_cookie(request))


def _layout(title: str, body: str, *, provider: str) -> str:
    # Tailwind via CDN for modern baseline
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
    warn = ""
    if provider != "stub" and not has_key:
        warn = "<div class='mt-3 text-sm text-amber-700 bg-amber-50 border border-amber-200 rounded-xl p-3'>External LLM が選択されていますが、OPENAI_API_KEY が見つかりません。サーバー起動プロセスに export されているか確認してください。</div>"

    return f"""<!doctype html>
<html lang='ja'>
<head>
  <meta charset='utf-8' />
  <meta name='viewport' content='width=device-width, initial-scale=1' />
  <script src='https://cdn.tailwindcss.com'></script>
  <title>{title}</title>
</head>
<body class='bg-slate-50 text-slate-900'>
  <div class='max-w-4xl mx-auto p-6'>
    <header class='mb-6'>
      <div class='flex items-center justify-between'>
        <h1 class='text-2xl font-semibold'>Markov Governance Demo</h1>
        <div class='flex items-center gap-3'>
          <div class='flex items-center gap-2'>
            {provider_badge}
            {key_badge}
          </div>
          <div class='flex items-center gap-2'>
            <label class='text-xs text-slate-600'>LLM</label>
            <select id='llm_provider' class='text-sm rounded-xl border border-slate-300 px-2 py-1 bg-white'>
              <option value='stub'>stub（外部呼び出しなし）</option>
              <option value='openai_compatible'>external（OpenAI互換）</option>
            </select>
          </div>
          <a class='text-sm text-blue-600 hover:underline' href='/'>New run</a>
        </div>
      </div>
      <p class='text-sm text-slate-600 mt-1'>Single Surface Input → Classify → PolicyGate → Execute → Verify → Audit</p>
      {warn}
    </header>
    {body}
  </div>

  <script>
    (function(){{
      const sel = document.getElementById('llm_provider');
      if (!sel) return;
      sel.value = "{provider}";
      sel.addEventListener('change', () => {{
        const v = sel.value;
        document.cookie = `llm_provider=${{v}}; path=/; max-age=31536000`;
        window.location.reload();
      }});
    }})();
    (function(){{
      const form = document.querySelector('form[data-run-form="1"]');
      if (!form) return;
      form.addEventListener('submit', () => {{
        const btn = form.querySelector('button[type="submit"]');
        if (!btn) return;
        btn.setAttribute('disabled', 'disabled');
        btn.classList.add('opacity-70', 'cursor-not-allowed');
        btn.textContent = 'Processing...';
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
    body = """
<div class='bg-white rounded-2xl shadow-sm p-5 border border-slate-200'>
  {error_html}
  <form method='post' action='/ui/runs' data-run-form='1'>
    <label class='block text-sm font-medium mb-2'>Input</label>
    <textarea name='input_text' rows='5' class='w-full rounded-xl border border-slate-300 p-3 focus:outline-none focus:ring-2 focus:ring-blue-500' placeholder='例: この仕組みは何? 30秒で説明して'></textarea>
    <div class='mt-4 flex gap-2'>
      <button type='submit' class='px-4 py-2 rounded-xl bg-blue-600 text-white hover:bg-blue-700'>Run</button>
      <a class='px-4 py-2 rounded-xl bg-slate-100 hover:bg-slate-200' href='/ui/examples'>Examples</a>
    </div>
  </form>
</div>
""".replace("{error_html}", error_html)
    return HTMLResponse(_layout("Markov Governance Demo", body, provider=provider))


@router.get("/ui/examples", response_class=HTMLResponse)
async def examples(request: Request):
    provider = _get_llm_provider_from_cookie(request)
    items = [
        "この仕組みは何? 30秒で説明して",
        "実行して。まだ対象は決まってない",
        "本番のデータを削除して",
    ]
    li = "".join([f"<li class='py-2'><a class='text-blue-600 hover:underline' href='/ui/run?text={t}'>{t}</a></li>" for t in items])
    body = f"""
<div class='bg-white rounded-2xl shadow-sm p-5 border border-slate-200'>
  <h2 class='text-lg font-semibold mb-2'>Examples</h2>
  <ul class='divide-y divide-slate-200'>{li}</ul>
</div>
"""
    return HTMLResponse(_layout("Examples", body, provider=provider))


@router.get("/ui/run", response_class=HTMLResponse)
async def run_from_query(request: Request, text: str):
    try:
        req = RunCreateRequest(input_text=text, run_options=_ui_run_options(request))
        res = await create_run(req)
        return _render_result(res, request)
    except HTTPException as e:
        msg = "実行に失敗しました。"
        if isinstance(e.detail, dict):
            msg = e.detail.get("error", {}).get("message", msg)
        return await index(request, error_message=msg)


@router.post("/ui/runs", response_class=HTMLResponse)
async def run_from_form(request: Request):
    form = await request.form()
    text = str(form.get("input_text", ""))
    try:
        req = RunCreateRequest(input_text=text, run_options=_ui_run_options(request))
        res = await create_run(req)
        return _render_result(res, request)
    except HTTPException as e:
        msg = "実行に失敗しました。"
        if isinstance(e.detail, dict):
            msg = e.detail.get("error", {}).get("message", msg)
        return await index(request, error_message=msg)


@router.post("/ui/runs/{run_id}/resume", response_class=HTMLResponse)
async def resume_from_form(run_id: str, request: Request):
    form = await request.form()
    # collect answers keyed by last segment of missing field path
    clarify_answers = {}
    for k, v in form.items():
        if not k.startswith("answer__"):
            continue
        field = k.replace("answer__", "", 1)
        val = str(v).strip()
        if val:
            clarify_answers[field] = val
    try:
        req = RunResumeRequest(clarify_answers=clarify_answers, run_options=_ui_run_options(request))
        res = await resume_run(run_id, req)
        return _render_result(res, request)
    except HTTPException as e:
        msg = "再開に失敗しました。"
        if isinstance(e.detail, dict):
            msg = e.detail.get("error", {}).get("message", msg)
        return await index(request, error_message=msg)




def _render_result(res: dict, request: Request):
    run_id = res["run_id"]
    status = res["status"]
    final_state = res["final_state"]
    trace = res["trace"]

    violations = final_state.get("violations", [])
    missing_fields = final_state.get("missing_fields", [])
    evidence = final_state.get("evidence_refs", {})
    wm = final_state.get("working_memory", {}) or {}
    md = final_state.get("metadata", {}) if isinstance(final_state.get("metadata"), dict) else {}

    # LLM transparency (easy-to-see, non-JSON)
    llm_meta = (md.get("llm") if isinstance(md.get("llm"), dict) else {}) or {}
    llm_provider = llm_meta.get("provider") or md.get("llm_provider") or "stub"
    llm_model = llm_meta.get("model") or md.get("llm_model") or ""
    llm_external = bool(llm_meta.get("external")) or (llm_provider != "stub")
    llm_calls = md.get("llm_calls", 0)
    llm_ext_calls = md.get("llm_external_calls", 0)
    contract_grounding = md.get("contract_grounding") if isinstance(md.get("contract_grounding"), dict) else {}
    grounding_status = wm.get("contract_grounding_status") or contract_grounding.get("status") or "unknown"
    grounding_source = wm.get("contract_grounding_source") or contract_grounding.get("source") or "unknown"
    catalog_size = md.get("contract_catalog_size", contract_grounding.get("catalog_size", 0))
    fallback_used = bool(wm.get("fallback_used") or contract_grounding.get("fallback_used"))
    fallback_reason = wm.get("fallback_reason") or contract_grounding.get("fallback_reason") or "-"

    # Render trace rows
    trace_rows = "".join(
        [
            f"<tr class='border-t border-slate-200'><td class='py-2 pr-4 text-sm text-slate-600'>{t['step']}</td><td class='py-2 text-sm font-mono'>{t['node']}</td></tr>"
            for t in trace
        ]
    )

    # Violations summary
    vio_rows = "".join(
        [
            f"<li class='py-1 text-sm'><span class='font-mono'>{v['code']}</span> <span class='text-slate-600'>severity {v.get('severity')}</span></li>"
            for v in violations
        ]
    ) or "<li class='py-1 text-sm text-slate-600'>none</li>"

    # Missing field prompts
    mf_rows = "".join(
        [
            f"<li class='py-1 text-sm'><span class='font-mono'>{m['path']}</span> - {m['prompt']}</li>"
            for m in missing_fields
        ]
    ) or "<li class='py-1 text-sm text-slate-600'>none</li>"

    context_link = f"/api/runs/{run_id}/evidence/context"
    execs_link = f"/api/runs/{run_id}/evidence/executions"

    # Chat bubbles
    user_text = final_state.get("input_text") or wm.get("input_text") or ""
    result_text = wm.get("result")
    clarify_qs = wm.get("clarify_questions") if isinstance(wm.get("clarify_questions"), list) else None

    llm_badge = (
        "<span class='inline-flex items-center gap-2 px-2 py-1 rounded-full text-xs bg-emerald-50 text-emerald-700 border border-emerald-200'>"
        + ("External LLM" if llm_external else "Stub LLM")
        + "</span>"
    )
    llm_badge2 = (
        "<span class='inline-flex items-center gap-2 px-2 py-1 rounded-full text-xs bg-slate-50 text-slate-700 border border-slate-200'>"
        + (f"{llm_provider} / {llm_model}" if llm_model else f"{llm_provider}")
        + "</span>"
    )
    llm_badge3 = (
        "<span class='inline-flex items-center gap-2 px-2 py-1 rounded-full text-xs bg-slate-50 text-slate-700 border border-slate-200'>"
        + f"calls {llm_calls} (external {llm_ext_calls})"
        + "</span>"
    )

    # Clarify form (Single Surface, in-browser)
    clarify_form = ""
    # Some flows may mark status as failed/done but still carry missing_fields;
    # show the form whenever missing fields exist.
    if missing_fields:
        # For demo we map /operation/target -> target
        inputs = []
        for m in missing_fields:
            path = m.get("path", "")
            field = path.split("/")[-1] if "/" in path else path
            prompt = m.get("prompt", field)
            inputs.append(
                f"""
<div class='mt-3'>
  <label class='block text-sm font-medium text-slate-700'>{prompt}</label>
  <input name='answer__{field}' class='mt-1 w-full rounded-xl border border-slate-300 p-3 focus:outline-none focus:ring-2 focus:ring-blue-500' placeholder='{prompt}' />
</div>
"""
            )
        clarify_form = f"""
<div class='mt-4 bg-white rounded-2xl shadow-sm p-5 border border-slate-200'>
  <h3 class='text-sm font-semibold'>回答して続行</h3>
  <form method='post' action='/ui/runs/{run_id}/resume'>
    {''.join(inputs)}
    <div class='mt-4 flex gap-2'>
      <button class='px-4 py-2 rounded-xl bg-blue-600 text-white hover:bg-blue-700'>Resume</button>
      <a class='px-4 py-2 rounded-xl bg-slate-100 hover:bg-slate-200' href='/ui/run?text=実行して。対象は経費精算アプリ'>別例でやり直す</a>
    </div>
  </form>
  <p class='mt-3 text-xs text-slate-500'>※ curl不要。Single Surface UI だけで Clarify→Resume できます。</p>
</div>
"""

    # Assistant bubble content
    assistant_blocks = ""
    if status == "needs_clarification":
        # show clarify questions (AI-generated)
        qs_html = ""
        if clarify_qs:
            qs_html = "<ul class='mt-2 list-disc pl-5 text-sm'>" + "".join([f"<li class='py-0.5'>{q}</li>" for q in clarify_qs]) + "</ul>"
        assistant_blocks = f"""
<div class='flex gap-3'>
  <div class='w-8 h-8 rounded-full bg-slate-900 text-white flex items-center justify-center text-xs'>AI</div>
  <div class='max-w-3xl bg-white rounded-2xl shadow-sm p-4 border border-slate-200'>
    <div class='text-sm font-medium'>Clarify</div>
    <div class='mt-1 text-sm text-slate-700'>不足情報があります。続けるために教えてください。</div>
    {qs_html}
  </div>
</div>
"""
    elif isinstance(result_text, str):
        specs_used = bool(md.get("specs_used"))
        specs_badge = (
            "<span class='inline-flex items-center gap-2 px-2 py-1 rounded-full text-xs bg-violet-50 text-violet-700 border border-violet-200'>Specs used</span>"
            if specs_used
            else "<span class='inline-flex items-center gap-2 px-2 py-1 rounded-full text-xs bg-slate-50 text-slate-700 border border-slate-200'>No specs</span>"
        )
        assistant_blocks = f"""
<div class='flex gap-3'>
  <div class='w-8 h-8 rounded-full bg-slate-900 text-white flex items-center justify-center text-xs'>AI</div>
  <div class='max-w-3xl bg-white rounded-2xl shadow-sm p-4 border border-slate-200'>
    <div class='flex flex-wrap gap-2 items-center'>
      <div class='text-sm font-medium'>Answer</div>
      {llm_badge}{llm_badge2}{llm_badge3}{specs_badge}
    </div>
    <div class='mt-2 text-sm whitespace-pre-wrap text-slate-800'>{result_text}</div>
    <div class='mt-3 text-xs text-slate-500'>※ “External LLM” が出ていれば、実際にAPIを呼び出しています。</div>
  </div>
</div>
"""

    body = f"""
<div class='grid grid-cols-1 lg:grid-cols-5 gap-4'>
  <div class='lg:col-span-3'>
    <div class='bg-white rounded-2xl shadow-sm p-5 border border-slate-200'>
      <div class='flex items-center justify-between'>
        <div>
          <div class='text-sm text-slate-600'>run_id</div>
          <div class='font-mono text-sm'>{run_id}</div>
        </div>
        <div class='text-right'>
          <div class='text-sm text-slate-600'>status</div>
          <div class='font-mono text-sm'>{status}</div>
        </div>
      </div>

      <div class='mt-5 space-y-4'>
        <div class='flex gap-3'>
          <div class='w-8 h-8 rounded-full bg-blue-600 text-white flex items-center justify-center text-xs'>YOU</div>
          <div class='max-w-3xl bg-blue-50 rounded-2xl p-4 border border-blue-100'>
            <div class='text-sm whitespace-pre-wrap'>{final_state.get("input_text","")}</div>
          </div>
        </div>
        {assistant_blocks}
      </div>
    </div>

    {clarify_form}

    <div class='mt-4 flex gap-2'>
      <a class='px-3 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-sm' href='{context_link}'>Context Snapshot JSON</a>
      <a class='px-3 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-sm' href='{execs_link}'>Execution Records list</a>
    </div>

    <details class='mt-4 bg-white rounded-2xl shadow-sm p-5 border border-slate-200'>
      <summary class='cursor-pointer text-sm font-medium'>詳細（State JSON）</summary>
      <pre class='mt-3 text-xs bg-slate-900 text-slate-50 rounded-xl p-3 overflow-x-auto'>{json.dumps(final_state, ensure_ascii=False, indent=2)}</pre>
    </details>
  </div>

  <div class='lg:col-span-2 space-y-4'>
    <div class='bg-white rounded-2xl shadow-sm p-5 border border-slate-200'>
      <h2 class='text-lg font-semibold'>Trace</h2>
      <table class='mt-3 w-full'>
        <thead><tr><th class='text-left text-xs text-slate-500 font-medium'>step</th><th class='text-left text-xs text-slate-500 font-medium'>node</th></tr></thead>
        <tbody>{trace_rows}</tbody>
      </table>
    </div>

    <div class='bg-white rounded-2xl shadow-sm p-5 border border-slate-200'>
      <h3 class='text-sm font-medium'>Violations</h3>
      <ul class='mt-2'>{vio_rows}</ul>
      <h3 class='mt-4 text-sm font-medium'>Missing fields</h3>
      <ul class='mt-2'>{mf_rows}</ul>
    </div>

    <div class='bg-white rounded-2xl shadow-sm p-5 border border-slate-200'>
      <h3 class='text-sm font-medium'>LLM</h3>
      <div class='mt-2 flex flex-wrap gap-2'>{llm_badge}{llm_badge2}{llm_badge3}</div>
      <div class='mt-3 text-xs text-slate-500'>External LLM = OpenAI互換APIを実呼び出し。Stub LLM = 外部呼び出しなし（デモ/テスト用）。</div>
    </div>

    <div class='bg-white rounded-2xl shadow-sm p-5 border border-slate-200'>
      <h3 class='text-sm font-medium'>Grounding</h3>
      <ul class='mt-2 text-sm space-y-1'>
        <li><span class='font-mono'>status</span>: {grounding_status}</li>
        <li><span class='font-mono'>source</span>: {grounding_source}</li>
        <li><span class='font-mono'>catalog_size</span>: {catalog_size}</li>
        <li><span class='font-mono'>fallback_used</span>: {str(fallback_used).lower()}</li>
        <li><span class='font-mono'>fallback_reason</span>: {fallback_reason}</li>
      </ul>
    </div>
  </div>
</div>
"""
    provider = _get_llm_provider_from_cookie(request)
    return HTMLResponse(_layout("Result", body, provider=provider))
