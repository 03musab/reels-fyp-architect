# Reels FYP Architect — Portable AI Agent Skill

Turn any AI coding agent (Google Antigravity, Claude Code, Codex, Cursor, etc.) into an end-to-end **Instagram Reels researcher, visual auditor, and code-based Reel studio**.

Born from an autonomous 100-Reel live study built with Google Antigravity (`agy` CLI) + Gemini Neon while building [AI JobSnap](https://ats.jobsnap.me/).

---

## What It Does

1. **Captures Live Reels Visually (`scripts/capture_reels_fyp.py`)**
   - Opens a visible Chrome window via Playwright (manual sign-in — never bypasses auth or CAPTCHAs).
   - Scrolls any target number of Reels (`--target 30` to `100+`), capturing 3 timed keyframes per Reel (`0.6s` hook, `3.0s` mid, `5.8s` payoff), duration, caption, and frame-to-frame motion deltas.
   - Stitches 10-Reel visual contact sheets (`sheet_01.jpg`–`sheet_10.jpg`) + `summary_stats.json`, checkpointing every 10 Reels with clean JSONL resume.
2. **Audits Visual Patterns with Multimodal Vision**
   - Classifies the feed into repeatable visual archetypes, bimodal runtime sweet spots, retention curves, typography systems, and Comment-to-DM funnels using `references/visual-audit-rubric.md` and `references/retention-laws.md`.
3. **Ships Production 1080×1920 Reels Directly in Code**
   - **`scripts/render_readloop_reel.py`** — 8–10s high-rewatch "Read-Loop" checklist micro-Reels (Obsidian Dark or Warm Linen Light, custom brand accent, tactile tick SFX, seamless loop, grid-safe cover).
   - **`scripts/render_editorial_ui_reel.py`** — 22–45s Warm Editorial UI Motion Explainers (animated SVG drop-off curve, oversized macOS pointer cursor clicking a live Before→After UI score jump, Gemini Native TTS, `--skip-tts` fast visual iteration, grid-safe cover).

---

## Quick Install

### Option 1 — One-Line Skills CLI (Antigravity / Claude Code / Codex / Cursor)
```bash
npx skills add 03musab/reels-fyp-architect
```

### Option 2 — Direct Git Clone
```bash
# Workspace-level install
git clone https://github.com/03musab/reels-fyp-architect.git .agents/skills/reels-fyp-architect

# Or global user-level install
git clone https://github.com/03musab/reels-fyp-architect.git ~/.agents/skills/reels-fyp-architect
```

Install Python dependencies:
```bash
pip install -r requirements.txt
playwright install chromium
```

For Phase 4 MP4 rendering, also ensure **FFmpeg** and **Node.js** (`npx hyperframes`) are available. Set `GEMINI_API_KEY` in `.env` if using Gemini Native TTS voiceovers in `render_editorial_ui_reel.py`.

---

## Example Prompts Once Installed

- *"Study 50 Reels from my Instagram feed and write a visual playbook for my SaaS."*
- *"Analyze the contact sheets in `./reels_study/sheets` and tell me what formats are winning."*
- *"Build an 8.8-second Read-Loop checklist Reel for my brand about 8 landing page mistakes."*
- *"Generate a 25-second Editorial UI Motion Reel showing our conversion score jumping from 34% to 88%."*

---

## Folder Layout

```text
reels-fyp-architect/
├── SKILL.md
├── README.md
├── scripts/
│   ├── capture_reels_fyp.py
│   ├── render_readloop_reel.py
│   └── render_editorial_ui_reel.py
├── references/
│   ├── visual-audit-rubric.md
│   └── retention-laws.md
└── assets/
    ├── readloop_spec.example.json
    └── editorial_ui_spec.example.json
```

---

## License & Safety

Designed strictly for personal creative research and original content creation. Never use `capture_reels_fyp.py` to automate login, bypass security challenges, or infringe creator copyrights — study structural/visual patterns and build original work for your own brand.
