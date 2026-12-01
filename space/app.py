"""Senpai — Hugging Face Space front end (Gradio).

DEMO_MODE=live   (default) recorded scenarios replay at their real recorded speed;
                 "Ask live" runs the real tool loop against the Hugging Face router
                 (HF_TOKEN Space secret), streaming tokens.
DEMO_MODE=replay recorded runs only; no model calls at all.
The deal-health tab is deterministic Python and always live.
"""
from __future__ import annotations

import json
import time

import gradio as gr

import core
import render

REPLAYS = core.load_replays()
SNAPSHOT = core.health_snapshot()
LIVE = core.DEMO_MODE == "live"
ROLE_LABELS = {"Manager": "manager", "Junior rep": "junior"}
RECORDED = [s for s in core.SCENARIOS if s["id"] in REPLAYS]
FEATURED = [s for s in RECORDED if s.get("featured")]
FIRST = (FEATURED or RECORDED or [None])[0]
CHOICES = [(("Manager · " if s["role"] == "manager" else "Junior · ") + s["title"], s["id"])
           for s in RECORDED]


def show_final(sid: str):
    t = REPLAYS.get(sid)
    return render.transcript_html(t) if t else render.transcript_html(None)


def play(sid: str):
    """Replay a recorded run at its recorded speed (token chunks, tool calls and
    results appear when they happened in the real run)."""
    rec = REPLAYS.get(sid)
    if rec is None:
        yield render.transcript_html(None)
        return
    part = {k: rec.get(k) for k in ("role", "question", "model", "recorded_at")}
    part.update(replaying=True, steps=[], answer="", streaming=True)
    yield render.transcript_html(part, pending="Choosing tools…")
    start, last = time.time(), 0.0
    for ev in rec.get("trace", []):
        wait = ev["t"] - (time.time() - start)
        if wait > 0:
            time.sleep(min(wait, 8.0))
        kind = ev["type"]
        if kind == "text":
            part["answer"] += ev["d"]
        elif kind == "reset":
            part["answer"] = ""
        elif kind == "tool_call":
            part["steps"].append({"name": ev["name"], "args": ev.get("args"), "result": "",
                                  "running": True})
        elif kind == "tool_result":
            i = ev["i"]
            if i < len(part["steps"]) and i < len(rec["steps"]):
                part["steps"][i] = rec["steps"][i]
        elif kind == "done":
            break
        now = time.time()
        if kind != "text" or now - last > 0.08:
            last = now
            pending = None if part["answer"] else (
                f"Ran {len(part['steps'])} tool call(s)… model is reading the results"
                if part["steps"] else "Choosing tools…")
            yield render.transcript_html(part, pending=pending)
    yield render.transcript_html({**rec, "replaying": True})


def ask_live(question: str, role_label: str, request: gr.Request):
    question = (question or "").strip()[: core.MAX_INPUT_CHARS]
    if not LIVE:
        yield render.transcript_html(None), ""
        return
    if not question:
        yield gr.skip(), ""
        return
    role = ROLE_LABELS.get(role_label, "manager")
    stub = {"role": role, "question": question, "model": core.MODEL, "steps": []}
    blocked = core.LIMITER.check(getattr(request, "session_hash", None) or "anon")
    if blocked:
        yield render.transcript_html({**stub, "error": blocked}), question
        return
    yield render.transcript_html(stub, pending="Choosing tools…"), ""
    tr = stub
    try:
        for tr in core.run_live(question, role):
            done = tr.get("latency_s") is not None
            view = {**tr, "streaming": not done}
            pending = None if done or tr.get("answer") else (
                f"Ran {len(tr['steps'])} tool call(s)… model is reading the results"
                if tr["steps"] else "Choosing tools…")
            yield render.transcript_html(view, pending=pending), ""
    except Exception as e:  # noqa: BLE001 — show the failure, keep the app alive
        yield render.transcript_html({**tr, "error": f"Live model call failed: {type(e).__name__}: {str(e)[:200]}"}), ""


def run_scenario_api(scenario_id: str, request: gr.Request) -> str:
    """Used by make_replay.py to record a preset scenario from this live Space.
    Returns the finished transcript plus its timed trace as JSON (or {"error": ...})."""
    s = core.SCENARIO_BY_ID.get(scenario_id)
    if s is None or not LIVE:
        return json.dumps({"error": "unknown scenario or not in live mode"})
    blocked = core.LIMITER.check(getattr(request, "session_hash", None) or "api")
    if blocked:
        return json.dumps({"error": blocked})
    tr = None
    for tr in core.run_live(s["question"], s["role"]):
        pass
    out = core.finalize(tr)
    out.update({"id": s["id"], "title": s["title"]})
    return json.dumps(out, ensure_ascii=False)


with gr.Blocks(title="Senpai — sales copilot demo") as demo:
    gr.HTML(render.header_html(core.DEMO_MODE, core.MODEL))
    with gr.Tabs():
        with gr.Tab("Assistant"):
            gr.Markdown(f"**Recorded runs** — {len(RECORDED)} real runs of the model with every tool "
                        "call it made, replayed at the speed they happened.")
            buttons = []
            with gr.Row(equal_height=True):
                for s in FEATURED:
                    label = ("Manager · " if s["role"] == "manager" else "Junior · ") + s["title"]
                    buttons.append((gr.Button(label, size="sm", variant="secondary", min_width=150), s["id"]))
            with gr.Row(equal_height=True):
                pick = gr.Dropdown(CHOICES, value=FIRST["id"] if FIRST else None,
                                   label=f"All recorded scenarios ({len(RECORDED)})", scale=4)
                replay_btn = gr.Button("▶ Replay", variant="secondary", scale=1, min_width=110)
            view = gr.HTML(show_final(FIRST["id"]) if FIRST else render.transcript_html(None))
            if LIVE:
                gr.Markdown("**Ask live** — your own question, answered by the model with the same tools "
                            f"(streams; up to {core.SESSION_CAP} questions per session).")
                with gr.Row(equal_height=True):
                    role = gr.Radio(list(ROLE_LABELS), value="Manager", label="View", scale=1, min_width=160)
                    box = gr.Textbox(placeholder="e.g. Which of R03's deals need attention this week?",
                                     show_label=False, scale=4, max_length=core.MAX_INPUT_CHARS)
                    go = gr.Button("Ask live", variant="primary", scale=1, min_width=110)
                go.click(ask_live, [box, role], [view, box], api_name="ask", concurrency_limit=4)
                box.submit(ask_live, [box, role], [view, box], api_visibility="private", concurrency_limit=4)
            else:
                gr.Markdown("_Replay mode: live questions are switched off; every run above is a recording "
                            f"of the real model. Run it yourself from [GitHub]({render.GITHUB_URL})._")
            for btn, sid in buttons:
                btn.click(lambda sid=sid: sid, None, pick, api_visibility="private").then(
                    play, pick, view, api_visibility="private", concurrency_limit=8)
            replay_btn.click(play, pick, view, api_visibility="private", concurrency_limit=8)
            pick.input(play, pick, view, api_visibility="private", concurrency_limit=8)
        with gr.Tab("Deal health"):
            gr.HTML(render.deal_health_html(SNAPSHOT))
    gr.api(run_scenario_api, api_name="run_scenario")


if __name__ == "__main__":
    demo.queue(default_concurrency_limit=4).launch(
        css=render.CSS, theme=gr.themes.Soft(primary_hue="teal", neutral_hue="slate"),
        footer_links=["api"] if LIVE else [])
