---
name: reels-fyp-architect
description: >-
  Study any live Instagram Reels For You feed visually with Playwright Chrome,
  stitch 3-frame-per-Reel visual contact sheets, audit viral archetypes and
  retention mechanics with multimodal vision, persist findings into a reusable
  playbook, and generate ready-to-render high-retention Reels (8-10s Read-Loop
  checklist micro-Reels and 22-45s Editorial UI Motion explainers with an
  oversized macOS cursor, drop-off curves, and grid-safe covers). Make sure to
  use this skill whenever the user wants to study or reverse-engineer their
  Instagram Reels feed, analyze viral Reels visually, learn what formats win on
  Reels, turn Reels research into a repeatable content engine, build a Read-Loop
  checklist Reel, or render an Editorial UI motion Reel in code with
  HyperFrames — even if they don't name this skill explicitly.
---

# Reels FYP Architect

Reverse-engineer what actually wins on a live Instagram Reels feed, turn visual evidence into data-backed creative laws, and ship high-retention Reels in code — end to end.

Most social research fails because it only scrapes text captions or chases generic internet advice. This skill captures **actual visual keyframes** from a live Reels feed, audits typography, pacing, UI layouts, and retention graphs directly with multimodal vision, and ships two production-ready Reel formats directly from JSON specs.

---

## When to Use Each Phase

You can run the full 4-phase loop or jump straight to the phase the user needs:

| User Goal | Start At |
|---|---|
| "Study my Instagram Reels feed" / "Learn what's going viral in my niche" | **Phase 1 → Phase 2 → Phase 3** |
| "I already have contact sheets — analyze them and write a playbook" | **Phase 2 → Phase 3** |
| "Make an 8–10s Read-Loop checklist Reel" | **Phase 4A** (`scripts/render_readloop_reel.py`) |
| "Make a 22–45s Editorial UI motion explainer Reel with cursor & voiceover" | **Phase 4B** (`scripts/render_editorial_ui_reel.py`) |

---

## Prerequisites

- **Python 3.10+** with `playwright` (`playwright install chromium` or local Google Chrome) and `Pillow` (`pip install playwright pillow python-dotenv`)
- **FFmpeg** on `PATH` (for frame extraction and audio processing)
- **Node.js + `npx hyperframes`** (only needed for Phase 4 MP4 video rendering)
- **`GEMINI_API_KEY`** in `.env` or environment (only needed for Phase 4B Gemini Native TTS voiceover; Phase 1–3 and Phase 4A require zero API keys)

---

## Phase 1: Capture Live Reels Visually (Human-in-the-Loop Login)

Run the bundled capture tool to scroll a live Instagram Reels feed and collect 3 timed keyframes per Reel (`~0.6s` hook, `~3.0s` mid, `~5.8s` payoff), duration, caption, motion delta, and 10-Reel visual contact sheets:

```bash
python <skill-dir>/scripts/capture_reels_fyp.py --target 100 --out ./reels_study
```

### Important Behavior & Guardrails
- **Never automate login or bypass CAPTCHAs/challenges.** The script launches a visible Chrome window with a persistent local profile (`<out>/.chrome_profile`). If not signed in, it pauses cleanly and prints `[ACTION NEEDED]`. Ask the user to sign in directly in that Chrome window and confirm.
- **Multi-tab & resume safe:** Progress appends incrementally to `<out>/reels_data.jsonl`, and contact sheets (`sheet_01.jpg`, `sheet_02.jpg`, ...) + `summary_stats.json` checkpoint every 10 Reels. Interrupted runs resume automatically without re-capturing seen Reels.
- **Sizing guidance:** `--target 30` (~4 min) is enough for a quick niche read; `--target 100` (~12–14 min) gives statistically solid duration & archetype distributions.

---

## Phase 2: Multimodal Visual Audit of Contact Sheets

Once contact sheets exist in `<out>/sheets/`, read `summary_stats.json` and inspect **every** contact sheet image directly with vision (batch reads in parallel at `low` or `medium` resolution to stay fast and sharp).

Before synthesizing, load **[references/visual-audit-rubric.md](references/visual-audit-rubric.md)** and **[references/retention-laws.md](references/retention-laws.md)** so your audit classifies:
1. **Runtime distribution:** Check the bimodal split (`<15s` Read-Loops vs. `15–30s` tight explainers vs. `30–60s` deep UI/story Reels vs. `60s+` case studies) and median length.
2. **Visual motion density:** Check `avg_visual_delta` (higher delta = faster cuts/continuous visual transformation).
3. **Dominant visual archetypes:** Group the feed into concrete repeatable visual systems (Warm Editorial UI Motion, Dark Matte Bento, Real Desk/Laptop POV, 7–10s Read-Loop Checklists, Bilingual Hook + Clean UI, etc.) with real Reel `#IDs` as proof.
4. **Hook & retention mechanics:** Note 0.6s visual anchors, typography contrast, oversized cursor usage, series tags (`DAY N`), hashtag density, and 1-word Comment-to-DM triggers.

---

## Phase 3: Write the Playbook & Persist Rules

Write `<out>/REELS_STUDY_PLAYBOOK.md` using this exact structure:

```markdown
# Instagram Reels FYP Study & Playbook (<N> Reels)
## 1. Quantitative Benchmarks (Median, Bimodal Split, Motion Delta, Hashtags)
## 2. Dominant Visual Archetypes Observed (with Reel #IDs & Visual DNA)
## 3. Non-Negotiable Retention & Conversion Laws
## 4. Actionable 2-Speed Content Plan for <User's Brand>
```

If the user has an existing marketing skill or agent instructions in their repo, offer to persist the distilled laws into their workspace skill so future campaigns inherit them automatically.

---

## Phase 4: Implement & Render High-Retention Reels in Code

Pick the format that fits the content goal — both generators are 100% customizable via JSON (colors, brand handle, CTA keyword, series tag, copy) and automatically generate:
- Full HyperFrames project (`index.html`, `compositions/film.html`, `hyperframes.json`)
- Synthesized audio (`music.wav`, tactile `sfx.wav`, and Gemini TTS `vo.wav` for Editorial UI)
- Rendered `1080×1920` 30fps MP4 (`--render`)
- Extracted `ffmpeg` QA keyframes (`qa_frames/s1.jpg`...)
- Matching `1080×1920` grid-safe profile cover (`cover.png` with all key art inside the centered `1080×1350` 4:5 safe zone)

### Phase 4A: 8–10s "Read-Loop" Checklist Micro-Reel (Rewatch Engine)

Best for dense checklists, tool lists, and quick-hit rules viewers rewatch 2–3× to finish reading (>200% completion rate, zero voiceover required).

1. Copy **[assets/readloop_spec.example.json](assets/readloop_spec.example.json)** into a new project folder (e.g. `reels/day01_checklist/readloop_spec.json`) and customize `brand`, `theme` (`"obsidian"` or `"linen"`), `accent_hex`, `headline_html`, `items` (6–8 crisp items), and `keyword`.
2. Build and render:
   ```bash
   python <skill-dir>/scripts/render_readloop_reel.py reels/day01_checklist/readloop_spec.json --render
   ```
3. Visually inspect `qa_frames/s1.jpg`–`s3.jpg` and `renders/cover.png` before shipping.

### Phase 4B: 22–45s Editorial UI Motion Explainer (Authority & Conversion Engine)

Best for product demos, problem-to-solution teardowns, and metric transformations. Implements the 4-beat retention structure: **Start on Sentence 2 (0.6s drop-off curve)** → **3-point diagnosis card** → **Oversized macOS cursor clicking the live UI for a Before→After metric surge** → **Abrupt payoff answering Sentence 1 (zero `"finally"` cues)**.

1. Copy **[assets/editorial_ui_spec.example.json](assets/editorial_ui_spec.example.json)** into a new project folder and customize `brand`, `palette`, `scene1`–`scene4` spoken scripts & visual labels, `before_score` / `after_score`, and `keyword`.
2. Build and render (use `--skip-tts` on subsequent visual polish passes to reuse `vo.wav` and `timings.json` instantaneously):
   ```bash
   python <skill-dir>/scripts/render_editorial_ui_reel.py reels/day02_teardown/editorial_ui_spec.json --render
   ```
3. Visually inspect all 4 QA frames (`qa_frames/s1.jpg`–`s4.jpg`) and `renders/cover.png` to verify zero text overlap, clean curve labels, and legible muted captions.

---

## Quality Checklist Before Finishing

- Every rendered Reel has been **visually inspected** via its extracted `qa_frames/` and `cover.png` — never deliver uninspected video output.
- Captions follow the user's brand voice, avoid hashtag blocks (0–2 hashtags max unless requested), and include a frictionless 1-word Comment-to-DM trigger when driving inbound leads.
- Opening frame (0.0s–0.6s) never opens on a blank screen or brand logo splash.
