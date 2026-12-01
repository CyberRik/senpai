---
title: Senpai
emoji: 🧭
colorFrom: green
colorTo: gray
sdk: gradio
sdk_version: 6.17.3
python_version: "3.12"
app_file: app.py
pinned: false
license: apache-2.0
short_description: Tool-calling sales copilot + deal-health engine (synthetic)
---

# Senpai — sales knowledge & deal-health copilot

A tool-calling assistant that briefs junior reps and flags dying deals for managers,
grounded in a sales-pipeline database and a deterministic deal-health engine.
Built during an internship at Otsuka Corporation (Tokyo, 2026) by Ritankar Mondal and
Abhay Chandra.

- **All data is synthetic** (customers, deals, reps and daily reports are generated).
- Preset scenarios are **recordings of real model runs**; "Ask live" calls
  `Qwen/Qwen3.6-35B-A3B` through the Hugging Face router with the same tools.
- Health scores are plain Python, never the model.

Code: [github.com/CyberRik/senpai](https://github.com/CyberRik/senpai) (`space/` holds this app).
