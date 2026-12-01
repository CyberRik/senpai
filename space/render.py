"""HTML rendering shared by the live Gradio app and the static replay page.

Both front ends call the same functions, so a recorded run looks exactly like a
live one. Everything here is pure string building (no Gradio import).
"""
from __future__ import annotations

import html
import json

from markdown_it import MarkdownIt

_MD = MarkdownIt("commonmark", {"html": False, "linkify": False}).enable("table")

GITHUB_URL = "https://github.com/CyberRik/senpai"

# Deal-health signal and flag names -> short English labels (the engine's own
# reasons are Japanese; we show both).
SIGNAL_EN = {
    "staleness": "No recent contact",
    "rank_age": "Stuck at current rank",
    "order_date_past": "Expected order date passed",
    "rank_regression": "Rank went backwards",
    "missing_dm": "No decision-maker met",
    "stall_language": "Stall language in reports",
    "low_activity": "Low activity",
}
FLAG_EN = {
    "close_date_passed": "Close date passed",
    "missing_fields": "Missing fields",
    "optimism_mismatch": "Optimistic rank vs. red health",
    "stale_active": "Marked active but stale",
    "unsupported_rank": "Rank not supported by activity",
}
TOOL_BLURB = {
    "query_spr": "Look up deals and recent activity",
    "find_deals": "Filter the deal table",
    "find_similar_deals": "Find comparable past deals",
    "retrieve_playbook": "Search senior reps' playbook",
    "search_notes": "Semantic search over daily reports",
    "lookup_customer_environment": "Customer IT environment",
    "get_product_info": "Product catalogue",
    "score_deal_health": "Deterministic deal-health score",
    "get_seasonal_context": "Fiscal-calendar context",
    "route_to_expert": "Match a senior expert",
    "draft_daily_report": "Draft a daily report",
    "list_at_risk_deals": "Rank at-risk deals",
    "team_pipeline_overview": "Team pipeline overview",
    "team_report_digest": "Flagged deals by rep",
    "rep_coaching_focus": "Where to coach each rep",
    "query_graph": "Knowledge-graph query",
    "draft_message": "Draft a message (never sent)",
    "morning_briefing": "Morning briefing",
}

CSS = """
.sp{--bg:#f6f7f9;--card:#ffffff;--ink:#17202a;--muted:#5b6673;--line:#e2e6eb;
  --accent:#0f766e;--accent-soft:#e6f4f2;--tool:#f3f5f8;--user:#17202a;--user-ink:#ffffff;
  --red:#d64545;--amber:#d9930d;--green:#2f9e5b;
  font-family:Inter,ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,"Hiragino Sans","Noto Sans JP",sans-serif;
  color:var(--ink);line-height:1.5;font-size:15px}
.sp *{box-sizing:border-box}
.sp a{color:var(--accent)}
.sp-hero{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px 20px;margin-bottom:12px}
.sp-hero h1{font-size:24px;margin:0 0 4px;letter-spacing:-.01em;color:var(--ink)}
.sp-hero .pitch{font-size:16px;color:var(--ink);margin:0 0 10px}
.sp-meta{display:flex;flex-wrap:wrap;gap:6px 14px;font-size:13px;color:var(--muted)}
.sp-meta b{color:var(--ink);font-weight:600}
.sp-pill{display:inline-block;border:1px solid var(--line);border-radius:999px;padding:1px 9px;font-size:12px;background:var(--bg);color:var(--muted)}
.sp-limits{margin-top:10px;font-size:12.5px;color:var(--muted);border-top:1px dashed var(--line);padding-top:8px}
.sp-chat{display:flex;flex-direction:column;gap:10px;background:var(--bg);border:1px solid var(--line);border-radius:14px;padding:14px}
.sp-badge{font-size:12px;color:var(--muted);display:flex;flex-wrap:wrap;gap:6px;align-items:center}
.sp-user{align-self:flex-end;max-width:88%;background:var(--user);color:var(--user-ink);border-radius:14px 14px 4px 14px;padding:9px 13px;white-space:pre-wrap}
.sp-tool{background:var(--card);border:1px solid var(--line);border-left:3px solid var(--accent);border-radius:10px;overflow:hidden}
.sp-tool summary{cursor:pointer;list-style:none;padding:8px 12px;display:flex;flex-wrap:wrap;gap:6px 10px;align-items:center}
.sp-tool summary::-webkit-details-marker{display:none}
.sp-tool .n{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-weight:600;color:var(--accent);font-size:13.5px}
.sp-tool .d{color:var(--muted);font-size:12.5px}
.sp-tool .ms{margin-left:auto;color:var(--muted);font-size:12px}
.sp-args{display:flex;flex-wrap:wrap;gap:4px;padding:0 12px 8px}
.sp-arg{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:12px;background:var(--accent-soft);color:var(--ink);border-radius:6px;padding:1px 7px;word-break:break-all}
.sp-res{margin:0;padding:9px 12px;background:var(--tool);border-top:1px solid var(--line);font-family:ui-monospace,Menlo,Consolas,"Noto Sans Mono CJK JP",monospace;font-size:12.5px;white-space:pre-wrap;word-break:break-word;max-height:260px;overflow:auto;color:var(--ink)}
.sp-ans{background:var(--card);border:1px solid var(--line);border-radius:14px 14px 14px 4px;padding:10px 14px;max-width:100%;overflow-x:auto}
.sp-ans p{margin:.35em 0}.sp-ans ul,.sp-ans ol{margin:.3em 0;padding-left:1.3em}
.sp-ans table{border-collapse:collapse;font-size:13px}.sp-ans th,.sp-ans td{border:1px solid var(--line);padding:3px 7px}
.sp-ans code{background:var(--tool);padding:0 4px;border-radius:4px}
.sp-wait{color:var(--muted);font-style:italic}
.sp-err{background:#fff4f4;border:1px solid #f1c4c4;color:#8a1f1f;border-radius:10px;padding:8px 12px}
.sp-kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:8px;margin-bottom:10px}
.sp-kpi{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:9px 12px}
.sp-kpi .v{font-size:20px;font-weight:650}.sp-kpi .l{font-size:12px;color:var(--muted)}
.sp-dot{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:5px;vertical-align:baseline}
.sp-dot.red{background:var(--red)}.sp-dot.yellow{background:var(--amber)}.sp-dot.green{background:var(--green)}
.sp-deals{display:flex;flex-direction:column;gap:6px}
.sp-deal{background:var(--card);border:1px solid var(--line);border-radius:10px}
.sp-deal summary{cursor:pointer;list-style:none;padding:9px 12px;display:grid;grid-template-columns:auto 1fr auto;gap:2px 10px;align-items:center}
.sp-deal summary::-webkit-details-marker{display:none}
.sp-deal .id{font-family:ui-monospace,Menlo,Consolas,monospace;font-weight:600}
.sp-deal .who{font-size:13px;color:var(--muted);grid-column:2}
.sp-deal .risk{font-weight:650;text-align:right}
.sp-deal .sp-riskbar{grid-column:1/-1;height:5px;background:var(--tool);border-radius:4px;overflow:hidden}
.sp-deal .sp-riskbar i{display:block;height:100%}
.sp-sig{margin:0;padding:0 12px 10px 32px;font-size:13px}
.sp-sig li{margin:2px 0}.sp-sig .jp{color:var(--muted)}
.sp-note{font-size:12.5px;color:var(--muted);margin:6px 0}
.sp-tool.running{border-left-color:var(--amber)}
.sp-tool.running .sp-res{display:none}
.sp-tool.running .ms::after{content:"running…";color:var(--amber)}
.sp-typing{display:inline-flex;gap:4px;align-items:center;color:var(--muted);font-size:13px}
.sp-typing i{width:6px;height:6px;border-radius:50%;background:var(--muted);animation:spb 1s infinite ease-in-out}
.sp-typing i:nth-child(2){animation-delay:.15s}.sp-typing i:nth-child(3){animation-delay:.3s}
@keyframes spb{0%,80%,100%{opacity:.25}40%{opacity:1}}
.sp-stream{white-space:pre-wrap}
.sp-stream::after{content:"▍";color:var(--accent);animation:spb 1s infinite}
.sp-rec{background:#fff7e6;border-color:#f3d9a4;color:#7a5200}
@media (prefers-reduced-motion:reduce){.sp-typing i,.sp-stream::after{animation:none}}
@media (max-width:640px){.sp{font-size:14px}.sp-hero{padding:12px 14px}.sp-hero h1{font-size:18px}.sp-hero .pitch{font-size:14px;margin-bottom:6px}.sp-meta{font-size:12px}.sp-limits{font-size:11.5px;margin-top:6px;padding-top:6px}.sp-user{max-width:95%}}
"""


def esc(s) -> str:
    return html.escape(str(s), quote=True)


def header_html(mode: str, model: str) -> str:
    live = mode == "live"
    status = (f'<span class="sp-pill">live model: {esc(model)} via Hugging Face router</span>'
              if live else
              '<span class="sp-pill">replay mode: recorded real model outputs, no live calls</span>')
    return f"""
<div class="sp"><div class="sp-hero">
  <h1>Senpai — sales knowledge &amp; deal-health copilot</h1>
  <p class="pitch">A tool-calling assistant that briefs junior reps and flags dying deals for
  managers, grounded in a sales-pipeline database and a deterministic deal-health engine.</p>
  <div class="sp-meta">
    <span>Built during an internship at Otsuka Corporation (Tokyo, 2026) by
      <b>Ritankar Mondal</b> and <b>Abhay Chandra</b></span>
    <span><a href="{GITHUB_URL}" target="_blank" rel="noopener">Code on GitHub</a></span>
    {status}
  </div>
  <div class="sp-limits"><b>All data is synthetic</b> (customers, deals, reps and daily reports
  are generated; Japanese-language seed). The health scores are computed by plain Python, never
  by the model. Known limits: the model can misread a tool result or pick a weaker tool; live
  answers take 5–20 s and are capped in length; no real CRM is connected and nothing is sent.</div>
</div></div>"""


def _args_html(args) -> str:
    if isinstance(args, str):
        try:
            args = json.loads(args or "{}")
        except json.JSONDecodeError:
            return f'<span class="sp-arg">{esc(args)}</span>'
    if not args:
        return '<span class="sp-arg">(no arguments)</span>'
    return "".join(f'<span class="sp-arg">{esc(k)}={esc(json.dumps(v, ensure_ascii=False))}</span>'
                   for k, v in args.items())


def tool_card(step: dict, open_: bool = False) -> str:
    name = step.get("name", "?")
    res = str(step.get("result", ""))
    if len(res) > 2500:
        res = res[:2500] + "\n…(truncated)"
    ms = step.get("ms")
    ms_html = f'<span class="ms">{ms/1000:.2f}s</span>' if isinstance(ms, (int, float)) else ""
    return (f'<details class="sp-tool"{" open" if open_ else ""}><summary>'
            f'<span class="n">{esc(name)}</span>'
            f'<span class="d">{esc(TOOL_BLURB.get(name, "tool call"))}</span>{ms_html}</summary>'
            f'<div class="sp-args">{_args_html(step.get("args"))}</div>'
            f'<pre class="sp-res">{esc(res)}</pre></details>')


def transcript_html(t: dict | None, pending: str | None = None) -> str:
    """Render one run: question, tool cards, answer. `pending` shows a status line
    while a live run is still going."""
    if not t:
        return '<div class="sp"><div class="sp-chat"><div class="sp-wait">Pick a scenario or ask a question.</div></div></div>'
    parts = []
    badge = []
    role = t.get("role")
    if role:
        badge.append(f'<span class="sp-pill">{"Manager view" if role == "manager" else "Junior rep view"}</span>')
    if t.get("recorded_at"):
        badge.append(f'<span class="sp-pill sp-rec">{"▶ Replaying a" if t.get("replaying") else "A"} recorded run · '
                     f'{esc(t.get("model", ""))} via HF router · {esc(recorded_label(t["recorded_at"]))}</span>')
    elif t.get("model"):
        badge.append(f'<span class="sp-pill">live · {esc(t["model"])}</span>')
    if t.get("latency_s") is not None:
        badge.append(f'<span class="sp-pill">{len(t.get("steps", []))} tool call(s) · {t["latency_s"]:.1f}s</span>')
    if badge:
        parts.append(f'<div class="sp-badge">{"".join(badge)}</div>')
    parts.append(f'<div class="sp-user">{esc(t.get("question", ""))}</div>')
    steps = t.get("steps", [])
    for i, s in enumerate(steps):
        card = tool_card(s, open_=(i == 0 and len(steps) <= 2 and not s.get("running")))
        if s.get("running"):
            card = card.replace('class="sp-tool"', 'class="sp-tool running"', 1)
        parts.append(card)
    ans = t.get("answer")
    if ans and t.get("streaming"):
        parts.append(f'<div class="sp-ans sp-stream">{esc(ans)}</div>')
    elif ans:
        parts.append(f'<div class="sp-ans">{_MD.render(ans)}</div>')
    if t.get("error"):
        parts.append(f'<div class="sp-err">{esc(t["error"])}</div>')
    if pending:
        parts.append(f'<div class="sp-typing"><i></i><i></i><i></i>&nbsp;{esc(pending)}</div>')
    return f'<div class="sp"><div class="sp-chat">{"".join(parts)}</div></div>'


def recorded_label(iso: str) -> str:
    """'2026-12-02T…' -> 'Dec 2026'."""
    months = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
    try:
        return f"{months[int(iso[5:7]) - 1]} {iso[:4]}"
    except (ValueError, IndexError):
        return iso[:10]


def answer_html(md: str) -> str:
    return _MD.render(md or "")


def _yen(v) -> str:
    try:
        return f"¥{int(v):,}"
    except (TypeError, ValueError):
        return "—"


def deal_health_html(snap: dict, limit: int = 30) -> str:
    """Render the deterministic deal-health snapshot (see core.health_snapshot)."""
    s = snap["summary"]
    kpis = [
        (f'{s["open_deals"]}', "open deals"),
        (_yen(s["pipeline_yen"]), "open pipeline"),
        (f'<span class="sp-dot red"></span>{s["red"]}', "red (at risk)"),
        (f'<span class="sp-dot yellow"></span>{s["yellow"]}', "yellow (watch)"),
        (f'<span class="sp-dot green"></span>{s["green"]}', "green (healthy)"),
        (f'{s["flagged"]}', "reliability flags"),
    ]
    k = "".join(f'<div class="sp-kpi"><div class="v">{v}</div><div class="l">{esc(l)}</div></div>'
                for v, l in kpis)
    rows = []
    color = {"red": "var(--red)", "yellow": "var(--amber)", "green": "var(--green)"}
    for d in snap["deals"][:limit]:
        sig = "".join(
            f'<li><b>{esc(SIGNAL_EN.get(g["name"], g["name"]))}</b> (+{g["points"]}) '
            f'<span class="jp">{esc(g["reason"])}</span></li>' for g in d["signals"])
        fl = "".join(
            f'<li>⚑ <b>{esc(FLAG_EN.get(f["name"], f["name"]))}</b> '
            f'<span class="jp">{esc(f["message"])}</span></li>' for f in d["flags"])
        rows.append(
            f'<details class="sp-deal"><summary>'
            f'<span class="id"><span class="sp-dot {esc(d["band"])}"></span>{esc(d["deal_id"])}</span>'
            f'<span>{esc(d["deal_name"])}</span>'
            f'<span class="risk">{d["score"]}/100</span>'
            f'<span></span><span class="who">{esc(d["customer"])} · rep {esc(d["rep"])} · '
            f'rank {esc(d["rank"])} · {_yen(d["amount"])}</span><span></span>'
            f'<span class="sp-riskbar"><i style="width:{d["score"]}%;background:{color.get(d["band"], "#999")}"></i></span>'
            f'</summary><ul class="sp-sig">{sig or "<li>No risk signals.</li>"}{fl}</ul></details>')
    note = (f'<p class="sp-note">Scored as of {esc(snap["today"])} (the synthetic data\'s anchor date). '
            f'Seven rank-aware signals, each with a Japanese reason from the engine; '
            f'showing the {min(limit, len(snap["deals"]))} riskiest of {s["open_deals"]} open deals. '
            f'Click a deal for its signals.</p>')
    return f'<div class="sp"><div class="sp-kpis">{k}</div>{note}<div class="sp-deals">{"".join(rows)}</div></div>'
