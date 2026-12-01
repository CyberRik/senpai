"""Build space/static/index.html: a self-contained page that replays recorded runs.

Each scenario in space/replay/<id>.trace.json is a real, timed run recorded from the
live Space (make_replay.py). The page replays it at the recorded speed (typing
indicator, streamed text, tool cards appearing when the call happened) as many
times as you like. No server, no model calls; always labelled as a recording.

    python space/build_static.py          # then open space/static/index.html
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import render  # noqa: E402

REPLAY = HERE / "replay"
OUT = HERE / "static"

# Scenario order: core.SCENARIOS without importing core (it needs the senpai package).
_src = (HERE / "core.py").read_text(encoding="utf-8")
ORDER = [line.split('"id": "', 1)[1].split('"', 1)[0]
         for line in _src.splitlines() if line.strip().startswith('{"id": "')]

recs = []
for sid in ORDER:
    p = REPLAY / f"{sid}.trace.json"
    if p.exists():
        recs.append(json.loads(p.read_text(encoding="utf-8")))
if not recs:
    sys.exit("no recordings in space/replay/ - run make_replay.py first")
snap = json.loads((REPLAY / "deal_health.json").read_text(encoding="utf-8"))
model = recs[0].get("model", "")
when = render.recorded_label(recs[0].get("recorded_at", ""))
featured = {line.split('"id": "', 1)[1].split('"', 1)[0]
            for line in _src.splitlines() if '"featured": True' in line}

data = []
for r in recs:
    data.append({
        "id": r["id"], "title": r.get("title", r["id"]), "role": r["role"],
        "question": r["question"], "latency": r.get("latency_s"),
        "badge": (f'▶ Replaying a recorded run · {model} via HF router · '
                  f'{render.recorded_label(r.get("recorded_at", ""))}'),
        "events": [{k: v for k, v in e.items() if k != "args"} for e in r.get("trace", [])],
        "cards": [render.tool_card(s) for s in r["steps"]],
        "answer_html": render.answer_html(r["answer"]),
        "final_html": render.transcript_html({**r, "replaying": True}),
    })


def chip(i: int, r: dict) -> str:
    who = "Manager" if r["role"] == "manager" else "Junior"
    return f'<button class="sc" data-i="{i}">{who} · {render.esc(r.get("title", r["id"]))}</button>'


feat = "".join(chip(i, r) for i, r in enumerate(recs) if r["id"] in featured)
more = "".join(chip(i, r) for i, r in enumerate(recs) if r["id"] not in featured)

page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Senpai — sales copilot demo</title>
<meta name="description" content="Recorded runs of a tool-calling sales copilot over synthetic pipeline data, replayed at real speed, plus a deterministic deal-health view.">
<style>
{render.CSS}
html,body{{margin:0;background:#f6f7f9}}
.wrap{{max-width:980px;margin:0 auto;padding:0 16px 16px}}
.bar{{position:sticky;top:0;z-index:5;background:#fff7e6;border-bottom:1px solid #f3d9a4;color:#7a5200;font-size:13px;text-align:center;padding:6px 12px}}
.tabs{{display:flex;gap:6px;margin:4px 0 10px;border-bottom:1px solid #e2e6eb}}
.tabs button{{background:none;border:0;border-bottom:2px solid transparent;padding:8px 12px;font:inherit;font-weight:600;color:#5b6673;cursor:pointer}}
.tabs button.on{{color:#0f766e;border-bottom-color:#0f766e}}
.scs{{display:flex;flex-wrap:wrap;gap:6px;margin:6px 0 8px}}
.sc{{font:inherit;font-size:13px;border:1px solid #e2e6eb;background:#fff;color:#17202a;border-radius:999px;padding:6px 12px;cursor:pointer}}
.sc.on{{background:#0f766e;border-color:#0f766e;color:#fff}}
details.more summary{{cursor:pointer;font-size:13px;color:#0f766e;margin:2px 0 6px}}
.ctl{{display:flex;gap:8px;margin:8px 0}}
.ctl button{{font:inherit;font-size:13px;border-radius:8px;padding:6px 12px;cursor:pointer;border:1px solid #0f766e;background:#0f766e;color:#fff}}
.ctl button.sec{{background:#fff;color:#0f766e}}
.ask{{display:flex;gap:8px;margin-top:12px}}
.ask input{{flex:1;min-width:0;font:inherit;padding:8px 10px;border:1px solid #e2e6eb;border-radius:8px;background:#eef0f3;color:#5b6673}}
.ask button{{font:inherit;padding:8px 12px;border-radius:8px;border:1px solid #e2e6eb;background:#eef0f3;color:#8a939e}}
.hint{{font-size:13px;color:#5b6673;margin:2px 0}}
.foot{{font-size:12px;color:#5b6673;margin:18px 0 8px;text-align:center}}
</style></head>
<body>
<div class="bar sp">Replaying recorded runs · {render.esc(model)} via Hugging Face router · recorded {render.esc(when)} · not a live model</div>
<div class="wrap sp">
{render.header_html("replay", model)}
<nav class="tabs"><button class="tab on" data-t="chat">Assistant</button><button class="tab" data-t="health">Deal health</button></nav>
<div id="chat">
  <p class="hint">{len(recs)} real runs of the model, each replayed at the speed it happened: tool calls appear when the model made them, the answer streams as it was generated.</p>
  <div class="scs">{feat}</div>
  <details class="more"><summary>More scenarios ({len(recs) - feat.count('class="sc"')})</summary><div class="scs">{more}</div></details>
  <div class="ctl"><button id="run">▶ Run</button><button id="skip" class="sec">Skip to end</button></div>
  <div id="pane"></div>
  <div class="ask"><input disabled placeholder="Live inference is off on this page" aria-label="Question (disabled)"><button disabled>Ask</button></div>
  <p class="hint">Live questions are switched off here; the runs above are recordings of the real model.
  To ask your own, run it from <a href="{render.GITHUB_URL}#readme" target="_blank" rel="noopener">GitHub</a>.</p>
</div>
<div id="health" hidden>{render.deal_health_html(snap)}</div>
<p class="foot">Static replay of recorded runs — no live model calls. Source: <a href="{render.GITHUB_URL}">{render.GITHUB_URL}</a></p>
</div>
<script id="data" type="application/json">{json.dumps(data, ensure_ascii=False).replace("</", "<\\/")}</script>
<script>
(function(){{
const D=JSON.parse(document.getElementById('data').textContent);
const pane=document.getElementById('pane');
let cur=0,timers=[];
const esc=s=>s.replace(/[&<>"]/g,c=>({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}}[c]));
function stop(){{timers.forEach(clearTimeout);timers=[];}}
function sel(i){{cur=i;document.querySelectorAll('.sc').forEach(b=>b.classList.toggle('on',+b.dataset.i===i));}}
function final(i){{stop();sel(i);pane.innerHTML=D[i].final_html;}}
function play(i){{
  stop();sel(i);const s=D[i];
  pane.innerHTML='<div class="sp"><div class="sp-chat"><div class="sp-badge"><span class="sp-pill sp-rec">'+esc(s.badge)+'</span><span class="sp-pill">'+(s.role==='manager'?'Manager view':'Junior rep view')+'</span></div><div class="sp-user">'+esc(s.question)+'</div><div class="steps"></div><div class="ans" hidden></div><div class="sp-typing"><i></i><i></i><i></i>&nbsp;<span>Choosing tools…</span></div></div></div>';
  const steps=pane.querySelector('.steps'),ans=pane.querySelector('.ans'),typ=pane.querySelector('.sp-typing'),tl=typ.querySelector('span');
  let text='',n=0;
  const apply=e=>{{
    if(e.type==='text'){{text+=e.d;const t=text.replace(/^[\\s\\S]*<\\/think>/,'').replace('<think>','');
      ans.hidden=!t.trim();ans.className='sp-ans sp-stream';ans.textContent=t.trimStart();typ.hidden=!!t.trim();}}
    else if(e.type==='reset'){{text='';ans.hidden=true;typ.hidden=false;}}
    else if(e.type==='tool_call'){{const w=document.createElement('div');w.innerHTML=s.cards[n++]||'';const c=w.firstElementChild;
      if(c){{c.classList.add('running');c.removeAttribute('open');steps.appendChild(c);}}tl.textContent='Running tools…';}}
    else if(e.type==='tool_result'){{const c=steps.children[e.i];if(c)c.classList.remove('running');
      tl.textContent='Ran '+steps.children.length+' tool call(s)… model is reading the results';}}
    else if(e.type==='done'){{typ.remove();ans.hidden=false;ans.className='sp-ans';ans.innerHTML=s.answer_html;
      const b=pane.querySelector('.sp-badge');b.insertAdjacentHTML('beforeend','<span class="sp-pill">'+steps.children.length+' tool call(s) · '+(s.latency||0).toFixed(1)+'s (recorded)</span>');}}
  }};
  s.events.forEach(e=>timers.push(setTimeout(()=>apply(e),e.t*1000)));
}}
document.querySelectorAll('.sc').forEach(b=>b.onclick=()=>play(+b.dataset.i));
document.getElementById('run').onclick=()=>play(cur);
document.getElementById('skip').onclick=()=>final(cur);
document.querySelectorAll('.tab').forEach(b=>b.onclick=()=>{{
  document.querySelectorAll('.tab').forEach(x=>x.classList.toggle('on',x===b));
  document.getElementById('chat').hidden=b.dataset.t!=='chat';
  document.getElementById('health').hidden=b.dataset.t!=='health';
}});
const reduce=window.matchMedia&&matchMedia('(prefers-reduced-motion: reduce)').matches;
reduce?final(0):play(0);
}})();
</script>
</body></html>
"""
OUT.mkdir(exist_ok=True)
(OUT / "index.html").write_text(page, encoding="utf-8")
print(f"wrote {OUT / 'index.html'} ({len(page)//1024} KB, {len(recs)} recordings)")
