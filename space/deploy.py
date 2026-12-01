"""Deploy space/ (plus the senpai package it imports) to the Hugging Face Space.

    python space/deploy.py --setup --mode live     # create Space, secret, hardware, upload
    python space/deploy.py                         # re-upload code only
    python space/deploy.py --mode live             # Gradio app, live model (paid CPU, sleeps)
    python space/deploy.py --mode replay           # Gradio app, recordings only (no LLM calls)
    python space/deploy.py --mode static           # free: static replay page (build_static.py)
    python space/deploy.py --stage-only            # just build the upload folder (local test)

Gradio on free cpu-basic needs a PRO plan on the owner's account; without PRO the
Gradio modes run on cpu-upgrade with a short sleep time, and --mode static is the
free fallback once credits run out (no hardware, no secret needed).

Needs HF_TOKEN in the environment (written to the Space as a secret, never to code).
"""
from __future__ import annotations

import argparse
import os
import shutil
import tempfile
from pathlib import Path

REPO = "Rik0411/senpai"
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
HARDWARE = {"live": "cpu-upgrade", "replay": "cpu-upgrade", "static": "cpu-basic"}
SLEEP_SEC = 600

# Parts of the senpai package the demo never touches, or that should not be published
# in the demo (the crawled company-website index, slide templates, runtime state).
SENPAI_IGNORE = shutil.ignore_patterns(
    "__pycache__", "*.pyc", "otsuka_kb.*", "templates", "generated", "chat_history.db",
    "users.json", "apps", "workspace")
APP_FILES = ["app.py", "core.py", "render.py", "requirements.txt", "README.md"]


def stage() -> Path:
    out = Path(tempfile.mkdtemp(prefix="senpai-space-"))
    for name in APP_FILES:
        shutil.copy2(HERE / name, out / name)
    shutil.copytree(HERE / "replay", out / "replay",
                    ignore=shutil.ignore_patterns("deal_health.json"))
    shutil.copytree(ROOT / "senpai", out / "senpai", ignore=SENPAI_IGNORE)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--setup", action="store_true")
    ap.add_argument("--mode", choices=sorted(HARDWARE))
    ap.add_argument("--hardware", help="override the hardware for --mode live/replay")
    ap.add_argument("--stage-only", action="store_true")
    args = ap.parse_args()

    if args.stage_only:
        print(stage())
        return

    from huggingface_hub import HfApi
    token = os.environ["HF_TOKEN"]
    api = HfApi(token=token)

    if args.setup:
        if not api.repo_exists(REPO, repo_type="space"):
            # Gradio on free cpu-basic is refused without PRO, so create on paid CPU.
            api.create_repo(REPO, repo_type="space", space_sdk="gradio", private=False,
                            space_hardware=args.hardware or HARDWARE["live"],
                            space_sleep_time=SLEEP_SEC)
        api.add_space_secret(REPO, "HF_TOKEN", token)
        api.add_space_variable(REPO, "SENPAI_TODAY", "2026-07-10")

    if args.mode == "static":
        static = HERE / "static"
        for name in ("index.html", "README.md"):
            api.upload_file(path_or_fileobj=str(static / name), path_in_repo=name, repo_id=REPO,
                            repo_type="space", commit_message=f"Static replay: {name}")
        api.add_space_variable(REPO, "DEMO_MODE", "static")
        try:  # a static Space needs no hardware; drop any paid tier
            api.request_space_hardware(REPO, "cpu-basic")
        except Exception as exc:  # noqa: BLE001
            print(f"[note] hardware request: {type(exc).__name__}: {str(exc)[:200]}")
    else:
        folder = stage()
        api.upload_folder(repo_id=REPO, repo_type="space", folder_path=str(folder),
                          delete_patterns=["index.html"],
                          commit_message="Update Space from CyberRik/senpai space/")
        shutil.rmtree(folder, ignore_errors=True)
        if args.mode:
            api.add_space_variable(REPO, "DEMO_MODE", args.mode)
            hw = args.hardware or HARDWARE[args.mode]
            if hw == "cpu-basic":
                api.request_space_hardware(REPO, hw)
            else:
                api.request_space_hardware(REPO, hw, sleep_time=SLEEP_SEC)
                api.set_space_sleep_time(REPO, SLEEP_SEC)

    rt = api.get_space_runtime(REPO)
    print(f"{REPO}: stage={rt.stage} hardware={rt.hardware} requested={rt.requested_hardware} "
          f"sleep_time={rt.sleep_time}")


if __name__ == "__main__":
    main()
