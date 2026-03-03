from __future__ import annotations

import json
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from .runs import RUN_STORE, create_run, RunCreateRequest


router = APIRouter(tags=["ui"])


def _layout(title: str, body: str) -> str:
    # Tailwind via CDN for modern baseline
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
        <a class='text-sm text-blue-600 hover:underline' href='/'>New run</a>
      </div>
      <p class='text-sm text-slate-600 mt-1'>Single Surface Input → Classify → PolicyGate → Execute → Verify → Audit</p>
    </header>
    {body}
  </div>
</body>
</html>"""


@router.get("/", response_class=HTMLResponse)
def index():
    body = """
<div class='bg-white rounded-2xl shadow-sm p-5 border border-slate-200'>
  <form method='post' action='/ui/runs'>
    <label class='block text-sm font-medium mb-2'>Input</label>
    <textarea name='input_text' rows='5' class='w-full rounded-xl border border-slate-300 p-3 focus:outline-none focus:ring-2 focus:ring-blue-500' placeholder='例: この仕組みは何? 30秒で説明して'></textarea>
    <div class='mt-4 flex gap-2'>
      <button class='px-4 py-2 rounded-xl bg-blue-600 text-white hover:bg-blue-700'>Run</button>
      <a class='px-4 py-2 rounded-xl bg-slate-100 hover:bg-slate-200' href='/ui/examples'>Examples</a>
    </div>
  </form>
</div>
"""
    return HTMLResponse(_layout("Markov Governance Demo", body))


@router.get("/ui/examples", response_class=HTMLResponse)
def examples():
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
    return HTMLResponse(_layout("Examples", body))


@router.get("/ui/run", response_class=HTMLResponse)
def run_from_query(text: str):
    req = RunCreateRequest(input_text=text)
    res = create_run(req)
    return _render_result(res)


@router.post("/ui/runs", response_class=HTMLResponse)
async def run_from_form(request: Request):
    form = await request.form()
    text = str(form.get("input_text", ""))
    req = RunCreateRequest(input_text=text)
    res = create_run(req)
    return _render_result(res)


def _render_result(res: dict):
    run_id = res["run_id"]
    status = res["status"]
    final_state = res["final_state"]
    trace = res["trace"]

    violations = final_state.get("violations", [])
    missing_fields = final_state.get("missing_fields", [])
    evidence = final_state.get("evidence_refs", {})

    trace_rows = "".join(
        [
            f"<tr class='border-t border-slate-200'><td class='py-2 pr-4 text-sm text-slate-600'>{t['step']}</td><td class='py-2 text-sm font-mono'>{t['node']}</td></tr>"
            for t in trace
        ]
    )

    vio_rows = "".join(
        [
            f"<li class='py-1 text-sm'><span class='font-mono'>{v['code']}</span> <span class='text-slate-600'>severity {v.get('severity')}</span></li>"
            for v in violations
        ]
    ) or "<li class='py-1 text-sm text-slate-600'>none</li>"

    mf_rows = "".join(
        [
            f"<li class='py-1 text-sm'><span class='font-mono'>{m['path']}</span> - {m['prompt']}</li>"
            for m in missing_fields
        ]
    ) or "<li class='py-1 text-sm text-slate-600'>none</li>"

    context_link = f"/api/runs/{run_id}/evidence/context"
    execs_link = f"/api/runs/{run_id}/evidence/executions"

    body = f"""
<div class='grid grid-cols-1 md:grid-cols-2 gap-4'>
  <div class='bg-white rounded-2xl shadow-sm p-5 border border-slate-200'>
    <h2 class='text-lg font-semibold'>Result</h2>
    <div class='mt-2 text-sm'><span class='text-slate-600'>run_id</span> <span class='font-mono'>{run_id}</span></div>
    <div class='mt-1 text-sm'><span class='text-slate-600'>status</span> <span class='font-mono'>{status}</span></div>
    <div class='mt-4'>
      <h3 class='text-sm font-medium'>State summary</h3>
      <pre class='mt-2 text-xs bg-slate-900 text-slate-50 rounded-xl p-3 overflow-x-auto'>{json.dumps(final_state, ensure_ascii=False, indent=2)}</pre>
    </div>
    <div class='mt-4 flex gap-2'>
      <a class='px-3 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-sm' href='{context_link}'>Context Snapshot JSON</a>
      <a class='px-3 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-sm' href='{execs_link}'>Execution Records list</a>
    </div>
  </div>

  <div class='bg-white rounded-2xl shadow-sm p-5 border border-slate-200'>
    <h2 class='text-lg font-semibold'>Trace</h2>
    <table class='mt-3 w-full'>
      <thead><tr><th class='text-left text-xs text-slate-500 font-medium'>step</th><th class='text-left text-xs text-slate-500 font-medium'>node</th></tr></thead>
      <tbody>{trace_rows}</tbody>
    </table>
    <div class='mt-4'>
      <h3 class='text-sm font-medium'>Violations</h3>
      <ul class='mt-2'>{vio_rows}</ul>
    </div>
    <div class='mt-4'>
      <h3 class='text-sm font-medium'>Missing fields</h3>
      <ul class='mt-2'>{mf_rows}</ul>
    </div>
  </div>
</div>
"""
    return HTMLResponse(_layout("Result", body))
