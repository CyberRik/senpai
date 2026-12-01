"""Record the preset scenarios from the LIVE Space into space/replay/<id>.trace.json.

Every recording is a real, timed run of the deployed model: streamed token chunks,
each tool call (name, args) and result with timestamps, and the final answer,
fetched through the Space's /run_scenario API. Nothing is hand-written. Also snapshots the deterministic deal-health view for the static page.

    python space/make_replay.py                          # all scenarios, from Rik0411/senpai
    python space/make_replay.py --only manager-nudge
    python space/make_replay.py --src http://127.0.0.1:7860/   # a local live run
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

ap = argparse.ArgumentParser()
ap.add_argument("--src", default="Rik0411/senpai")
ap.add_argument("--only", nargs="*")
ap.add_argument("--pause", type=float, default=10.0, help="seconds between runs (Space cooldown)")
args = ap.parse_args()

import core  # noqa: E402  (after sys.path)
from gradio_client import Client  # noqa: E402

def _cjk_share(text: str) -> float:
    """Share of Japanese characters: the demo asks for English answers."""
    letters = [c for c in text if c.isalpha()]
    return sum("぀" <= c <= "鿿" for c in letters) / max(len(letters), 1)


out_dir = HERE / "replay"
out_dir.mkdir(exist_ok=True)

ids = args.only or [s["id"] for s in core.SCENARIOS]
ok = 0
for i, sid in enumerate(ids):
    rec = None
    for attempt in range(2):
        if i or attempt:
            time.sleep(args.pause)
        client = Client(args.src, verbose=False)   # fresh session per run
        raw = client.predict(sid, api_name="/run_scenario")
        rec = json.loads(raw) if isinstance(raw, str) else raw
        problem = (rec.get("error")
                   or ("empty answer" if rec.get("answer", "").startswith("(the model returned no answer") else None)
                   or ("answer cut off (length)" if rec.get("finish") == "length" else None)
                   or ("answer not in English" if _cjk_share(rec.get("answer", "")) > 0.3
                       and not core.SCENARIO_BY_ID[sid].get("jp_ok") else None))
        if not problem:
            break
        print(f"{sid}: attempt {attempt + 1} unusable ({problem})")
        rec = None
    if rec is None:
        continue
    rec["source"] = f"recorded from {args.src} via /run_scenario"
    (out_dir / f"{sid}.trace.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1) + "\n",
                                               encoding="utf-8")
    ok += 1
    print(f"{sid}: {len(rec['steps'])} tool call(s), {rec['latency_s']}s, "
          f"{len(rec['trace'])} trace events, {len(rec['answer'])} chars")
print(f"recorded {ok}/{len(ids)}")

snap = core.health_snapshot()
(out_dir / "deal_health.json").write_text(json.dumps(snap, ensure_ascii=False, indent=1) + "\n",
                                          encoding="utf-8")
print(f"deal_health.json: {snap['summary']}")
