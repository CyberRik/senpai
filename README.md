# Senpai — Sales Knowledge & Onboarding Copilot

**Live demo:** [huggingface.co/spaces/Rik0411/senpai](https://huggingface.co/spaces/Rik0411/senpai)

Senpai makes the knowledge that lives in a sales team's best reps available to every rep —
on demand and in context — while giving managers one place to read deal health and catch
dying deals early. It is a **tool-calling assistant** grounded in a sales-pipeline database
(an SPR-style schema populated with **synthetic** seed data), not a generic sales chatbot.
Built during an internship at Otsuka Corporation.

The pitch in one line: **onboarding is the relatable face; pipeline reliability — "nobody
knows if a deal is real" — is the engine underneath.** The same deterministic deal-health
read that briefs a junior before a call also flags a manager's dying deal.

---

## Demo Space

[`Rik0411/senpai`](https://huggingface.co/spaces/Rik0411/senpai) is a Gradio front end over the
same pipeline (`space/`): preset scenarios replay **recorded real runs** of the model at the speed
they happened (tool calls, results and streamed answer), "Ask live" sends your own question to
`Qwen/Qwen3.6-35B-A3B` through the Hugging Face router with the same read-only tools, and the
**Deal health** tab is the deterministic engine over the synthetic seed. Live use is rate-limited
(per-session cap, cooldown, daily cap) and token-capped.

| Mode | What runs | Hardware |
|---|---|---|
| `live` (default) | Gradio app, recordings + live questions via the HF router | cpu-upgrade, sleeps after 10 min |
| `replay` | Gradio app, recordings only, no LLM calls | cpu-upgrade, sleeps after 10 min |
| `static` | `space/static/index.html`: the same recordings replayed in the browser, no server | free |

```bash
# needs HF_TOKEN in the environment (stored on the Space as a secret, never in code)
python space/deploy.py --mode live      # Gradio app + live model
python space/deploy.py --mode static    # free static replay page
python space/make_replay.py             # re-record the scenarios from the live Space (timed traces)
python space/build_static.py            # rebuild space/static/index.html from space/replay/
```

To run it yourself: `pip install -r requirements.txt`, put `HF_TOKEN=...` in your environment,
then `cd space && python app.py`.

## Repository map

| Path | What it is | Owner |
|---|---|---|
| **`senpai/`** | **Our pipeline** — the deterministic deal-health engine on an SPR-style schema (synthetic seed data), plus the junior chat, manager chat, and manager dashboard. **Start here.** | this team |
| `Schema.md` | The SPR-style schema the pipeline is modelled on (4 tables) + how the pipeline maps to it | this team |
| `senpai/api/`, `web/`, `senpai/coach/`, `senpai/knowledge/` | A separate, in-progress **web-app experiment** (FastAPI + Next.js frontend, Sales Review Coach, Knowledge Explorer) | another team member |
| `demo/` | Phase-1 tool-calling demo (the exp3 Gradio showcase that proved the model) | this team |
| `tests/` | pytest suite for the engine, tools and retrieval | this team |
| `scripts/` | operational scripts (seeding, benchmarks, audits); `scripts/dev/` holds ad-hoc probes | this team |
| `docs/` | design notes, weekly progress reports, demo scripts | this team |

> Our pipeline does **not** import or depend on the web-app experiment; the two are
> decoupled and can run independently. See `senpai/README.md` → *Isolation* for details.

---

## Attribution

Built by a two-person team during an internship at Otsuka Corporation (Tokyo),
May–July 2026:

- **[Ritankar Mondal](https://github.com/CyberRik)** — 138 commits
- **[Abhay Chandra](https://github.com/abhaychandra123)** — 96 commits

Most of the repository was touched by both of us; the *Owner* column in the map above
is the best guide to who drove what. Ritankar led the deterministic deal-health engine,
the tool-calling serving path and the latency/decode-policy work; Abhay led the web-app
experiment (`senpai/api/`, `web/`, `senpai/coach/`, `senpai/knowledge/`).

`git shortlog -sne` is the authoritative record — use it rather than this summary if you
need precision. This mirror lives under [@CyberRik](https://github.com/CyberRik) so that
Ritankar can point to his own work; the upstream team repository is
[abhaychandra123/OtsukaPhase2](https://github.com/abhaychandra123/OtsukaPhase2).

No customer records, personal data, internal documents or credentials are committed here. The knowledge
index under `senpai/data/index/` is built from a crawl of the **public**
[otsuka-shokai.co.jp](https://www.otsuka-shokai.co.jp/) website; every chunk carries its
source URL. **All pipeline data (customers, deals, reps, activities) is synthetic**, generated
by `senpai/data/gen_seed.py`.

---

## Quickstart (web app)

Run the **backend** and **frontend** in two separate terminals. `SENPAI_USE_LLM=1` switches
live Coach commentary ON (default off = deterministic only).

### Windows (PowerShell)

```powershell
# install deps (Python bridge + frontend)
.\.venv\Scripts\pip.exe install -r requirements.txt
cd web; npm install; cd ..

# Terminal 1 — Backend bridge (FastAPI) -> http://localhost:8000
$env:SENPAI_USE_LLM = '1'
$env:SENPAI_TODAY   = '2026-07-10'        # pin scoring's "today" to the seed anchor
.\.venv\Scripts\python.exe -m uvicorn senpai.api.server:app --port 8000 --host 127.0.0.1 --reload

# Terminal 2 — Frontend (Next.js) -> http://localhost:3000   (defaults to the :8000 backend)
cd web; npm run dev
```

### Linux / macOS (bash)

```bash
# install deps (Python bridge + frontend)
.venv/bin/pip install -r requirements.txt
( cd web && npm install )

# Terminal 1 — Backend bridge (FastAPI) → http://localhost:8000
export SENPAI_USE_LLM=1
export SENPAI_TODAY=2026-06-16            # pin scoring's "today" to the seed anchor
.venv/bin/python -m uvicorn senpai.api.server:app --port 8000 --host 127.0.0.1 --reload

# Terminal 2 — Frontend (Next.js) → http://localhost:3000   (defaults to the :8000 backend)
cd web && npm run dev
```

The deal-health engine and unit tests are **pure Python (no GPU)**. Live Senior Commentary
additionally needs a GPU-served model on `:8765` — see **[Web app: switching on live Coach
commentary](#web-app-frontend--backend--switching-on-live-coach-commentary)** below for the
model server, the `SENPAI_USE_LLM` switch, and the `.env` wiring.

**→ Full engineering reference, tool list, env vars, and verify steps:
[`senpai/README.md`](senpai/README.md).**
**→ The data shape we build against: [`Schema.md`](Schema.md).**

---

## Web app (frontend + backend) — switching on live Coach commentary

The Next.js web app (`web/`) talks to the FastAPI bridge (`senpai/api/server.py`), which in
turn streams the optional **Senior Commentary** from a GPU-served, OpenAI-compatible model
(llama.cpp `llama-server`). The deterministic Review Coach always works without a model; the
LLM only *rephrases* the same findings. Live commentary is **gated OFF by default** — you turn
it on with one backend env var.

> The web↔engine boundary, the "endpoint first, then types/api/fixture" rule, and the drift
> check (`scripts/check_contract.py`) are documented in [`docs/web-integration.md`](docs/web-integration.md).

Start three things, in order:

### 1. Model endpoint

Any OpenAI-compatible chat endpoint works: a local `llama-server` (llama.cpp) serving a GGUF,
vLLM, or a hosted router such as the Hugging Face Inference router. The bridge reads the
endpoint, model and key from the **repo-root `.env`** (loaded automatically by `senpai/config.py`):

```bash
# .env  (local llama-server example)
BASE_URL="http://127.0.0.1:8765/v1"
MODEL="exp3"                       # llama-server ignores this field; label only

# .env  (hosted example: Hugging Face router)
# BASE_URL="https://router.huggingface.co/v1"
# MODEL="Qwen/Qwen3.6-35B-A3B"
# LLM_API_KEY="hf_..."             # or HF_TOKEN; never commit this file
# SENPAI_LLM_EXTRA_BODY=0          # drop llama-server/vLLM-only request params
```

Sanity check: `curl $BASE_URL/models`.

All model configuration, tuning knobs and inference parameters (`LLM_TIMEOUT`,
`LLM_MAX_TOKENS`, `SENPAI_SYNTH_ALL_8B`, ...) live in [`senpai/config.py`](senpai/config.py)
and can be overridden from `.env`.

### 2. Backend bridge (FastAPI) — `:8000`  

```bash
# PowerShell (Windows)
$env:SENPAI_USE_LLM = '1'        # ← switches live commentary ON (default '0' = deterministic only)
$env:SENPAI_TODAY   = '2026-07-07'   # pin scoring's "today" to the seed anchor
python -m uvicorn senpai.api.server:app --port 8000 --host 127.0.0.1 --reload
```

```bash
# bash / macOS / Linux
export SENPAI_USE_LLM=1
export SENPAI_TODAY=2026-06-16
.venv/bin/python -m uvicorn senpai.api.server:app --port 8000 --host 127.0.0.1 --reload
```

- **`SENPAI_USE_LLM=1` is the on/off switch.** Without it, `/api/coach/narrate` returns
  `unavailable: llm_disabled` and the UI shows *"Couldn't reach the explanation model…"*.
- The bridge **uses `--reload`**: after editing Python files, the server will restart automatically. (For `.env` changes, you may still need to restart it manually.)
- Verify: `curl http://localhost:8000/api/health` → `{"status":"ok", …}`.

### 3. Frontend (Next.js) — `:3000`

```bash
cd web
npm install            # first time only
npm run dev            # → http://localhost:3000
```

The frontend points at the backend via `NEXT_PUBLIC_API_BASE`, which **defaults to
`http://localhost:8000`** — so if the bridge runs on :8000 you need no config. To target a
different host, create `web/.env.local`:

```bash
# web/.env.local
NEXT_PUBLIC_API_BASE="http://localhost:8000"
```

Then open **Review Coach → Get the senior's read**: with the backend switch on and the model
reachable, the commentary streams in live. With either off, the page falls back cleanly to the
deterministic coaching.

### Senior Commentary — what it does, and its contract

The commentary is an **experienced rep's interpretation** layered on the deterministic coach —
not a restatement of the six lenses. Before calling the model, the bridge builds a grounded
**context package** (`senpai/coach/context.py`): it resolves the customer named in the note to a
real deal, then assembles that deal's health, recent activity, quote/order history, prior
deals, and a similar past case. The model reasons over that context and answers in four short
sections (Situation Summary / What an Experienced Rep Would Focus On / Likely Customer Dynamics
/ Practical Advice).

| Property | Value |
|---|---|
| **Active model** | whatever `MODEL` names at `BASE_URL` — shown in the UI's `start`/`Generated by` badge |
| **Endpoint** | pinned to `BASE_URL` from `.env`. The request sets `allow_fallback=False` — it **never** silently switches to another model. |
| **Latency** | Reasoning is **disabled** (empty-`<think>` prefill) and output is capped at `LLM_NARRATE_MAX_TOKENS` (default 260) → ~15–22s, vs ~60–90s with reasoning on. |
| **Fallback behaviour** | If the endpoint is down/empty, the stream emits `unavailable` and the UI shows **"Senior commentary unavailable — the deterministic coaching above still stands."** No second model is used. |
| **Grounding** | Only records from the (synthetic) store are used. If the note names no known customer, the UI shows no "Grounded in …" badge and the model is told to read from the note alone and invent nothing. |

Tunables (env): `LLM_NARRATE_MAX_TOKENS` (length/latency trade-off), `LLM_TIMEOUT` (per-read
stream timeout). The model name is a label only — llama-server serves whatever GGUF is loaded.

---

## What's inside the pipeline (at a glance)

- **SPR-style schema, synthetic data.** `senpai/data/gen_seed.py` generates byte-stable
  synthetic data in a sales-pipeline shape (`deals`, `orders`, `quotes`, `sales_activities`). `order_rank` (`1_Confirmed … 8_Cancelled`) is the spine.
- **Deterministic deal-health engine.** Seven rank-aware signals (staleness, rank stagnation,
  order-date passed, rank regression, missing decision-maker, stall language, low activity) →
  a 🔴🟡🟢 score with a Japanese reason for every signal. No number is ever invented by a model.
- **Report-reliability flags.** Surfaces deals whose recorded rank contradicts their activity
  signals (`optimism_mismatch`, `stale_active`, `close_date_passed`, …).
- **Web app over one shared engine.** A Next.js frontend (Review Coach, Knowledge Explorer,
  manager workspace, growth) on a FastAPI bridge — junior briefs/playbook/report drafting and
  manager at-risk deals, report digests, and coaching focus, all reading the same deterministic
  engine, with optional GPU-served Senior Commentary.

## Verify (no GPU)

```bash
export SENPAI_TODAY=2026-06-16
.venv/bin/pytest tests/test_scoring.py tests/test_flags.py tests/test_manager_tools.py
.venv/bin/python -m senpai.tools.impl        # one canned call per tool
```

## Phase-1 demo

The original tool-calling showcase (exp3 answering in natural language while calling real
tools) lives in [`demo/`](demo/) with its own run sheet at `demo/demo_script.md`.
