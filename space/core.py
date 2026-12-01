"""Senpai Space core: scenarios, the live tool loop, the deal-health snapshot.

The live loop talks to an OpenAI-compatible endpoint (the Hugging Face router by
default) and executes tools with senpai's own schemas and dispatcher
(`senpai.tools.schemas`, `senpai.tools.impl.dispatch`) over the synthetic store.
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
# In the repo, senpai/ sits one level up; in the Space it is copied next to us.
for p in (HERE, HERE.parent):
    if (p / "senpai" / "__init__.py").exists() and str(p) not in sys.path:
        sys.path.insert(0, str(p))

os.environ.setdefault("SENPAI_TODAY", "2026-07-10")  # anchor of the synthetic seed

from senpai.data import store  # noqa: E402
from senpai.health.flags import deal_flags  # noqa: E402
from senpai.health.scoring import score_deal  # noqa: E402
from senpai.tools.impl import dispatch  # noqa: E402
from senpai.tools.schemas import TOOLS  # noqa: E402
from senpai import config  # noqa: E402

DEMO_MODE = os.environ.get("DEMO_MODE", "live").strip().lower()
BASE_URL = os.environ.get("SENPAI_LLM_BASE_URL", "https://router.huggingface.co/v1")
MODEL = os.environ.get("SENPAI_LLM_MODEL", "Qwen/Qwen3.6-35B-A3B")
MAX_TOKENS = int(os.environ.get("SENPAI_MAX_TOKENS", "1400"))      # tool rounds (incl. hidden reasoning)
FINAL_TOKENS = int(os.environ.get("SENPAI_FINAL_TOKENS", "3000"))  # synthesis rounds: reasoning + answer
MAX_ROUNDS = int(os.environ.get("SENPAI_MAX_ROUNDS", "6"))
SESSION_CAP = int(os.environ.get("SENPAI_SESSION_CAP", "8"))        # live questions per session
COOLDOWN_S = float(os.environ.get("SENPAI_COOLDOWN_S", "8"))
DAILY_CAP = int(os.environ.get("SENPAI_DAILY_CAP", "300"))          # whole Space, per UTC day
MAX_INPUT_CHARS = 600
REPLAY_DIR = HERE / "replay"

# Read-only, side-effect-free tools only (no email, no file writes, no web crawl).
_BY_NAME = {t["function"]["name"]: t for t in TOOLS}
ROLE_TOOLS = {
    "junior": ["query_spr", "find_deals", "find_similar_deals", "retrieve_playbook",
               "search_notes", "lookup_customer_environment", "get_product_info",
               "score_deal_health", "get_seasonal_context", "route_to_expert",
               "draft_daily_report"],
    "manager": ["query_spr", "find_deals", "score_deal_health", "list_at_risk_deals",
                "team_pipeline_overview", "team_report_digest", "rep_coaching_focus",
                "query_graph", "search_notes", "draft_message"],
}
ALLOWED = {r: {n for n in names} for r, names in ROLE_TOOLS.items()}

SYSTEM = {
    "junior": (
        "You are Senpai, a sales copilot for a junior rep at a Japanese B2B IT sales team. "
        "All records are synthetic demo data in Japanese. Always call tools to ground your "
        "answer; never invent deals, numbers or names. Customer ids look like C28, deal ids "
        "like D005, rep ids like R03. Tool results are in Japanese, but you must ALWAYS "
        "answer in clear, concise English (keep company and person names as written, and cite deal ids). Prefer short "
        "bullet points. Today is {today}."),
    "manager": (
        "You are Senpai, a pipeline copilot for a sales manager at a Japanese B2B IT sales "
        "team. All records are synthetic demo data in Japanese. Always call tools to ground "
        "your answer; health scores come from a deterministic engine, so quote them, never "
        "estimate them. Tool results are in Japanese, but you must ALWAYS answer "
        "in clear, concise English (keep company and person names as written, cite deal ids and risk scores). Prefer short "
        "bullet points and end with one concrete next step. Today is {today}."),
}

# Preset scenarios. Their recorded runs live in replay/<id>.json (make_replay.py).
SCENARIOS = [
    # featured (shown as buttons)
    {"id": "manager-at-risk", "role": "manager", "featured": True, "title": "Which deals are dying?",
     "question": "Which deals are most at risk right now, and why? Give me the top 5."},
    {"id": "manager-coach", "role": "manager", "featured": True, "title": "Where should I coach?",
     "question": "Give me a quick pipeline overview for the team, then tell me which rep I should coach first and on what."},
    {"id": "manager-nudge", "role": "manager", "featured": True, "title": "Check a deal, nudge the rep",
     "question": "Is deal D002 healthy? If not, draft a short, friendly nudge to the rep who owns it."},
    {"id": "junior-brief", "role": "junior", "featured": True, "title": "Brief me before a call",
     "question": "I have a call with customer C28 tomorrow. Brief me: their open deals, their IT environment, and what I should watch out for."},
    {"id": "junior-similar", "role": "junior", "featured": True, "title": "How did seniors win similar deals?",
     "question": "Find past deals similar to customer C28 that we won, and tell me which senior tactics from the playbook I should reuse."},
    {"id": "junior-expert", "role": "junior", "featured": True, "title": "Who should I ask?",
     "question": "I'm new and have a server-replacement deal. Which senior should I ask for help, and what timing should I keep in mind this month?"},
    # more manager questions
    {"id": "manager-digest", "role": "manager", "title": "Daily-report digest",
     "question": "Summarise the team's daily-report digest: which reps have the most flagged deals, and what is the common problem?"},
    {"id": "manager-optimism", "role": "manager", "title": "Over-optimistic deals",
     "question": "Which deals look over-optimistic, with a strong rank (A+ or A) but poor health? List up to 5 and say why."},
    {"id": "manager-rep-r05", "role": "manager", "title": "How is R05 doing?",
     "question": "How is junior rep R05's pipeline looking? Are there deals I should step in on?"},
    {"id": "manager-rep-r11", "role": "manager", "title": "1:1 prep for R11",
     "question": "Show me R11's at-risk deals and draft a short coaching note I can use in our 1:1."},
    {"id": "manager-d051", "role": "manager", "title": "Is D051's rank justified?",
     "question": "Deal D051 is yellow. What is holding it back, and is its B rank actually supported by the activity?"},
    {"id": "manager-good-news", "role": "manager", "title": "Good news for the weekly",
     "question": "Which open deals are healthy (green) and closest to their order date? I want some good news for the weekly meeting."},
    {"id": "manager-graph-server", "role": "manager", "title": "Who wins server deals?",
     "question": "Who on the team wins server deals most often, and after what kind of activity?"},
    {"id": "manager-account-c148", "role": "manager", "title": "Account C148, full picture",
     "question": "Give me the full picture of account C148: open deals, the reps involved, and how healthy each deal is."},
    {"id": "manager-d010", "role": "manager", "title": "What went wrong on D010?",
     "question": "Deal D010 is red. Walk me through what went wrong from the activity history, and what the rep should do this week."},
    {"id": "manager-d088", "role": "manager", "title": "Draft a client follow-up", "jp_ok": True,
     "question": "Check deal D088 and draft a polite follow-up message to the client to restart the conversation. Explain the deal status and the draft to me in English."},
    {"id": "manager-red-r03", "role": "manager", "title": "R03's red deals",
     "question": "List R03's red deals worst-first and tell me the single most important fix for each."},
    {"id": "manager-pipeline-mix", "role": "manager", "title": "Pipeline by rank",
     "question": "Break the open pipeline down by rank and health. Where is the biggest gap between what reps report and what the signals say?"},
    # more junior questions
    {"id": "junior-c148", "role": "junior", "title": "First meeting with C148",
     "question": "Prep me for a first meeting with customer C148: what are they buying from us, and who has worked with them before?"},
    {"id": "junior-env-c81", "role": "junior", "title": "C81's IT environment",
     "question": "What does customer C81's IT environment look like, and which of our products might fit?"},
    {"id": "junior-price-objection", "role": "junior", "title": "\"Too expensive\" objection",
     "question": "A customer says our quote is too expensive compared with a competitor. What do senior reps do in that situation?"},
    {"id": "junior-budget-notes", "role": "junior", "title": "Budget postponements",
     "question": "Find daily reports where a customer postponed because of budget, and summarise how the reps handled it."},
    {"id": "junior-daily-report", "role": "junior", "title": "Draft my daily report",
     "question": "Draft today's daily report: I visited C70, demoed the network switch, and their IT manager asked for a quote by Friday."},
    {"id": "junior-d008", "role": "junior", "title": "My deal is past its date",
     "question": "My deal D008 is past its expected order date. How bad is it, and what should I do next?"},
]
SCENARIO_BY_ID = {s["id"]: s for s in SCENARIOS}


# --------------------------------------------------------------------------- replay
def load_replays() -> dict[str, dict]:
    out = {}
    for s in SCENARIOS:
        p = REPLAY_DIR / f"{s['id']}.trace.json"
        if p.exists():
            out[s["id"]] = json.loads(p.read_text(encoding="utf-8"))
    return out


# --------------------------------------------------------------------------- health
def health_snapshot() -> dict:
    """Deterministic deal-health view of every open deal (no model involved)."""
    deals = []
    for d in store.open_deals():
        acts = store.activities_for_deal(d["deal_id"])
        h = score_deal(d, acts)
        fl = deal_flags(d, acts)
        cust = store.get_customer(d["customer_id"]) or {}
        rep = store.get_rep(store.deal_rep_id(d)) or {}
        deals.append({
            "deal_id": d["deal_id"], "deal_name": d.get("deal_name", ""),
            "customer": f'{cust.get("name", d["customer_id"])} ({d["customer_id"]})',
            "rep": f'{rep.get("name", "?")} ({rep.get("employee_id", "?")})',
            "rank": d.get("order_rank", ""), "amount": d.get("total_order_amount") or d.get("amount"),
            "score": h.score, "band": h.band,
            "signals": [{"name": s.name, "points": s.points, "reason": s.reason} for s in h.signals],
            "flags": [{"name": f.name, "severity": f.severity, "message": f.message} for f in fl],
        })
    deals.sort(key=lambda x: (-x["score"], x["deal_id"]))
    bands = [d["band"] for d in deals]
    return {
        "today": str(config.today()),
        "summary": {
            "open_deals": len(deals),
            "pipeline_yen": sum(int(d["amount"] or 0) for d in deals),
            "red": bands.count("red"), "yellow": bands.count("yellow"), "green": bands.count("green"),
            "flagged": sum(1 for d in deals if d["flags"]),
        },
        "deals": deals,
    }


# --------------------------------------------------------------------------- limits
class RateLimiter:
    """Per-session cap + cooldown, plus a Space-wide daily cap (in memory)."""

    def __init__(self):
        self._lock = threading.Lock()
        self._sessions: dict[str, list[float]] = {}
        self._day = ""
        self._day_count = 0

    def check(self, session: str) -> str | None:
        now = time.time()
        day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        with self._lock:
            if day != self._day:
                self._day, self._day_count = day, 0
            hist = self._sessions.setdefault(session, [])
            if self._day_count >= DAILY_CAP:
                return "The live demo has hit its daily budget. The recorded scenarios still work."
            if len(hist) >= SESSION_CAP:
                return (f"You've used all {SESSION_CAP} live questions for this session. "
                        "The recorded scenarios still work, or reload the page later.")
            if hist and now - hist[-1] < COOLDOWN_S:
                return f"Please wait {COOLDOWN_S - (now - hist[-1]):.0f}s between live questions."
            hist.append(now)
            self._day_count += 1
            return None


LIMITER = RateLimiter()


# --------------------------------------------------------------------------- live loop
_client = None
_LAST_FINISH = threading.local()   # finish_reason of the last streamed round


def _get_client():
    global _client
    if _client is None:
        from openai import OpenAI
        key = os.environ.get("HF_TOKEN") or os.environ.get("LLM_API_KEY")
        if not key:
            raise RuntimeError("No HF_TOKEN secret configured for live mode.")
        _client = OpenAI(base_url=BASE_URL, api_key=key, timeout=60, max_retries=1)
    return _client


def _stream_round(messages, tools, max_tokens, allow_tools=True):
    """One streamed completion. Yields ("text", delta) as tokens arrive, and finally
    ("done", (content, tool_calls, usage))."""
    # Tools stay declared on every round (the history holds tool calls); the final
    # round just forbids new calls.
    extra = ({"tools": tools, "tool_choice": "auto" if allow_tools else "none"}
             if tools else {})
    resp = _get_client().chat.completions.create(
        model=MODEL, messages=messages, **extra,
        temperature=0.2, top_p=0.9, max_tokens=max_tokens, stream=True,
        stream_options={"include_usage": True},
        extra_body={"chat_template_kwargs": {"enable_thinking": False}},
    )
    content, calls, usage, fin, reasoning = [], {}, None, None, 0
    for chunk in resp:
        if getattr(chunk, "usage", None):
            usage = chunk.usage
        if not chunk.choices:
            continue
        delta = chunk.choices[0].delta
        fin = chunk.choices[0].finish_reason or fin
        reasoning += len(getattr(delta, "reasoning_content", None)
                         or (delta.model_extra or {}).get("reasoning") or "")
        if delta.content:
            content.append(delta.content)
            yield "text", delta.content
        for tc in delta.tool_calls or []:
            slot = calls.setdefault(tc.index, {"id": None, "name": "", "args": ""})
            if tc.id:
                slot["id"] = tc.id
            if tc.function and tc.function.name:
                slot["name"] += tc.function.name
            if tc.function and tc.function.arguments:
                slot["args"] += tc.function.arguments
    tool_calls = [calls[i] for i in sorted(calls)]
    print(f"[round] tools={'on' if allow_tools else 'off'} finish={fin} content={len(''.join(content))} "
          f"reasoning_chars={reasoning} calls={[c['name'] for c in tool_calls]}", file=sys.stderr, flush=True)
    _LAST_FINISH.value = fin
    yield "done", ("".join(content), tool_calls, usage)


def _strip_think(text: str) -> str:
    if "</think>" in text:
        text = text.split("</think>", 1)[1]
    return text.replace("<think>", "").strip()


def run_live(question: str, role: str):
    """Generator: drives one question through the tool loop. Yields the transcript
    dict (growing) after every event; the last yield is final."""
    role = role if role in ROLE_TOOLS else "manager"
    tools = [_BY_NAME[n] for n in ROLE_TOOLS[role]]
    t0 = time.time()
    tr = {"role": role, "question": question, "model": MODEL, "steps": [], "answer": "",
          "latency_s": None, "tokens": {"prompt": 0, "completion": 0}, "trace": []}
    trace = tr["trace"]

    def ev(kind: str, **kw):
        trace.append({"t": round(time.time() - t0, 3), "type": kind, **kw})
    msgs = [{"role": "system", "content": SYSTEM[role].format(today=config.today())},
            {"role": "user", "content": question}]
    nudge = {"role": "user", "content": "Now answer my question in English using the tool results above."}
    forced = False
    kept = ""  # text the model wrote before calling more tools: part of the answer
    for rnd in range(MAX_ROUNDS + 1):
        if not forced and rnd >= MAX_ROUNDS - 1 and tr["steps"]:
            forced = True
            msgs.append(nudge)
        streamed, result = [], None
        cap = FINAL_TOKENS if (forced or tr["steps"]) else MAX_TOKENS
        for kind, val in _stream_round(msgs, tools, cap, allow_tools=not forced):
            if kind == "text":
                ev("text", d=val)
                streamed.append(val)
                tr["answer"] = kept + _strip_think("".join(streamed))
                yield tr
            else:
                result = val
        content, calls, usage = result
        if usage:
            tr["tokens"]["prompt"] += getattr(usage, "prompt_tokens", 0) or 0
            tr["tokens"]["completion"] += getattr(usage, "completion_tokens", 0) or 0
        calls = [c for c in calls if c["name"]] if not forced else []
        if not calls:
            text = _strip_think(content)
            if not text and not kept and tr["steps"] and not forced:
                forced = True          # went quiet after the tools: ask once more
                msgs.append(nudge)
                continue
            tr["answer"] = (kept + text).strip()
            tr["finish"] = getattr(_LAST_FINISH, "value", None)
            break
        pre = _strip_think(content or "")
        if pre:
            kept += pre + "\n\n"
            ev("text", d="\n\n")
            tr["answer"] = kept
        msgs.append({"role": "assistant", "content": content or None, "tool_calls": [
            {"id": c["id"] or f"call_{rnd}_{i}", "type": "function",
             "function": {"name": c["name"], "arguments": c["args"] or "{}"}}
            for i, c in enumerate(calls)]})
        for i, c in enumerate(calls):
            try:
                args = json.loads(c["args"] or "{}")
            except json.JSONDecodeError:
                args = {}
            ts = time.time()
            ev("tool_call", name=c["name"], args=args)
            if c["name"] in ALLOWED[role]:
                res = dispatch(c["name"], args)
            else:
                res = f"[error] tool {c['name']} is not available in this demo"
            tr["steps"].append({"name": c["name"], "args": args, "result": res,
                                "ms": round((time.time() - ts) * 1000)})
            ev("tool_result", i=len(tr["steps"]) - 1)
            msgs.append({"role": "tool", "tool_call_id": c["id"] or f"call_{rnd}_{i}",
                         "content": res[:6000]})
            yield tr
    if not tr["answer"] and tr["steps"]:
        # Last resort: same model, tool results inlined as plain text, no tool schema.
        sep = "\n\n"
        facts = sep.join(
            f"### {s['name']}({json.dumps(s['args'], ensure_ascii=False)})\n{s['result'][:2000]}"
            for s in tr["steps"])
        flat = [msgs[0], {"role": "user", "content":
                f"{question}{sep}Tool results already gathered:{sep}{facts}{sep}"
                "Answer my question in English using only these results."}]
        streamed = []
        for kind, val in _stream_round(flat, None, FINAL_TOKENS):
            if kind == "text":
                ev("text", d=val)
                streamed.append(val)
                tr["answer"] = _strip_think("".join(streamed))
                yield tr
            else:
                content, _, usage = val
                tr["answer"] = _strip_think(content)
                tr["finish"] = getattr(_LAST_FINISH, "value", None)
                if usage:
                    tr["tokens"]["prompt"] += getattr(usage, "prompt_tokens", 0) or 0
                    tr["tokens"]["completion"] += getattr(usage, "completion_tokens", 0) or 0
    tr["answer"] = tr["answer"] or "(the model returned no answer; try rephrasing)"
    tr["latency_s"] = round(time.time() - t0, 1)
    ev("done")
    yield tr


def finalize(tr: dict) -> dict:
    """Stamp a finished live transcript for recording."""
    out = dict(tr)
    out["recorded_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    return out
