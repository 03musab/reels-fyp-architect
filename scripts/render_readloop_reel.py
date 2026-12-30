"""
Reels FYP Architect — Portable 8–10s "Read-Loop" Micro-Reel Generator CLI

Builds high-rewatch 8-10s checklist Reels (Obsidian Dark or Warm Linen Light,
customizable brand accent, tactile tick SFX, seamless rewatch loop, and
matching 1080x1920 grid-safe 4:5 profile cover) for ANY brand from a JSON spec.

Usage:
    python render_readloop_reel.py path/to/readloop_spec.json [--render]
"""
from __future__ import annotations

import argparse
import html as html_lib
import json
import math
import struct
import subprocess
import wave
from pathlib import Path

from playwright.sync_api import sync_playwright

SAMPLE_RATE = 44100


def write_wav(path: Path, samples: list[float]) -> None:
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        buf = bytearray()
        for s in samples:
            buf += struct.pack("<h", int(max(-1.0, min(1.0, s)) * 32767))
        wf.writeframes(bytes(buf))


def synth_tick(freq: float = 1180.0, dur: float = 0.045, vol: float = 0.16) -> list[float]:
    n = int(dur * SAMPLE_RATE)
    return [
        (0.7 * math.sin(2 * math.pi * freq * (i / SAMPLE_RATE)) + 0.3 * math.sin(2 * math.pi * freq * 2.02 * (i / SAMPLE_RATE)))
        * math.exp(-(i / SAMPLE_RATE) * 68.0)
        * min(1.0, (i / SAMPLE_RATE) / 0.002)
        * vol
        for i in range(n)
    ]


def mix_at(buf: list[float], clip: list[float], start_sec: float) -> None:
    idx = int(start_sec * SAMPLE_RATE)
    for j, s in enumerate(clip):
        if 0 <= idx + j < len(buf):
            buf[idx + j] += s


def build_audio(proj_dir: Path, duration: float, item_count: int) -> None:
    audio_dir = proj_dir / "assets" / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    n_total = int(duration * SAMPLE_RATE)

    music = [0.0] * n_total
    beat_sec = 60.0 / 118.0
    for i in range(n_total):
        t = i / SAMPLE_RATE
        bp = (t % beat_sec) / beat_sec
        kick = math.exp(-bp * 12.0) * math.sin(2 * math.pi * (56.0 - 22.0 * bp) * bp) * 0.09
        pad = (
            0.45 * math.sin(2 * math.pi * 130.81 * t)
            + 0.30 * math.sin(2 * math.pi * 155.56 * t)
            + 0.25 * math.sin(2 * math.pi * 196.00 * t)
        ) * 0.032
        fade = min(1.0, t / 0.18) * min(1.0, (duration - t) / 0.18)
        music[i] = (kick + pad) * fade
    write_wav(audio_dir / "music.wav", music)

    sfx = [0.0] * n_total
    for k in range(item_count):
        mix_at(sfx, synth_tick(freq=980.0 + k * 55.0), 0.28 + k * 0.34)
    write_wav(audio_dir / "sfx.wav", sfx)


def render_grid_cover(proj_dir: Path, spec: dict) -> Path:
    renders_dir = proj_dir / "renders"
    renders_dir.mkdir(parents=True, exist_ok=True)
    out_cover = renders_dir / "cover.png"

    brand = spec.get("brand", {})
    accent = brand.get("accent_light", "#10b981")
    accent_deep = brand.get("accent_deep", "#065f46")
    accent_tint = brand.get("accent_tint", "#ecfdf5")
    handle = html_lib.escape(brand.get("handle", "@yourbrand"))
    url_label = html_lib.escape(brand.get("url", "yourbrand.com").upper())

    series_tag = html_lib.escape(spec.get("series_tag", "DAY 01 · CHECKLIST"))
    cover_stat = html_lib.escape(spec.get("cover_stat", "8 FIXES"))
    cover_headline = spec.get("cover_headline_html", spec["headline_html"])
    cover_sub = html_lib.escape(spec.get("cover_sub", "Save this 8 second checklist before your next launch."))
    keyword = html_lib.escape(spec.get("keyword", "GUIDE"))

    cover_html = f"""<!doctype html>
<html><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@600;700&family=Plus+Jakarta+Sans:wght@600;700;800&display=swap" rel="stylesheet">
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{ width: 1080px; height: 1920px; overflow: hidden; background: #faf8f5; font-family: 'Plus Jakarta Sans', sans-serif; color: #1c1917; }}
  .canvas {{
    width: 1080px; height: 1920px; display: flex; align-items: center; justify-content: center;
    background-image: radial-gradient(rgba(28, 25, 23, 0.08) 1.5px, transparent 1.5px);
    background-size: 46px 46px;
  }}
  .safe {{ width: 1080px; height: 1350px; padding: 84px 82px; display: flex; flex-direction: column; justify-content: space-between; }}
  .meta {{
    display: flex; justify-content: space-between; align-items: center; padding-bottom: 24px; border-bottom: 2px solid #e0d9cc;
    font-family: 'JetBrains Mono', monospace; font-size: 24px; font-weight: 700; letter-spacing: 0.08em; color: #78716c; text-transform: uppercase;
  }}
  .pill {{ background: {accent_tint}; color: {accent_deep}; border: 1.5px solid {accent}; padding: 10px 22px; border-radius: 999px; font-size: 22px; font-weight: 800; }}
  .center {{ display: flex; flex-direction: column; gap: 34px; }}
  .giant {{ font-size: 136px; font-weight: 800; letter-spacing: -0.05em; line-height: 0.94; color: {accent}; }}
  .headline {{ font-size: 70px; font-weight: 800; line-height: 1.07; letter-spacing: -0.035em; color: #1c1917; }}
  .headline .hl {{ background: {accent_tint}; color: {accent_deep}; padding: 2px 16px; border-radius: 14px; border: 2px solid {accent}; display: inline-block; }}
  .sub {{ font-size: 32px; line-height: 1.42; color: #57534e; font-weight: 500; }}
  .foot {{
    display: flex; justify-content: space-between; align-items: center; padding-top: 26px; border-top: 2px solid #e0d9cc;
    font-family: 'JetBrains Mono', monospace; font-size: 24px; font-weight: 700; color: #1c1917;
  }}
  .cta {{ background: {accent}; color: #ffffff; padding: 14px 28px; border-radius: 14px; font-size: 22px; font-weight: 800; }}
</style></head><body>
  <div class="canvas"><div class="safe">
    <div class="meta"><span>{series_tag}</span><span class="pill">8 SEC READ LOOP</span></div>
    <div class="center">
      <div class="giant">{cover_stat}</div>
      <div class="headline">{cover_headline}</div>
      <div class="sub">{cover_sub}</div>
    </div>
    <div class="foot"><span>{url_label} · {handle.upper()}</span><span class="cta">COMMENT "{keyword}"</span></div>
  </div></div>
</body></html>"""

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1080, "height": 1920}, device_scale_factor=1)
        page.set_content(cover_html, wait_until="networkidle")
        page.evaluate("() => document.fonts ? document.fonts.ready : Promise.resolve()")
        page.wait_for_timeout(250)
        page.screenshot(path=str(out_cover), full_page=False)
        browser.close()
    return out_cover


def write_composition(proj_dir: Path, spec: dict) -> float:
    dur = float(spec.get("duration", 8.8))
    theme = spec.get("theme", "obsidian")
    items: list[dict] = spec["items"]
    brand = spec.get("brand", {})
    accent_dark = brand.get("accent_dark", "#19D889")
    accent_light = brand.get("accent_light", "#10b981")
    accent_deep = brand.get("accent_deep", "#065f46")
    accent_tint = brand.get("accent_tint", "#ecfdf5")
    url_text = html_lib.escape(brand.get("url", "yourbrand.com"))

    (proj_dir / "hyperframes.json").write_text(
        json.dumps({"width": 1080, "height": 1920, "fps": 30, "quality": "high"}, indent=2),
        encoding="utf-8",
    )

    is_dark = theme == "obsidian"
    bg_root = "#090a0f" if is_dark else "#faf8f5"
    (proj_dir / "index.html").write_text(
        f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=1080, height=1920" />
    <script src="https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"></script>
    <style>
      * {{ margin: 0; padding: 0; box-sizing: border-box; }}
      html, body, #root {{ position: relative; width: 1080px; height: 1920px; overflow: hidden; background: {bg_root}; }}
      #film {{ position: absolute; inset: 0; width: 1080px; height: 1920px; z-index: 10; }}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{dur}" data-width="1080" data-height="1920">
      <div id="film" data-composition-id="film" data-composition-src="compositions/film.html" data-start="0" data-duration="{dur}" data-track-index="0" data-track-kind="graphics" data-width="1080" data-height="1920"></div>
      <audio id="music" class="clip" src="assets/audio/music.wav" data-start="0" data-duration="{dur}" data-track-index="1" data-volume="1"></audio>
      <audio id="sfx" class="clip" src="assets/audio/sfx.wav" data-start="0" data-duration="{dur}" data-track-index="2" data-volume="1"></audio>
    </div>
    <script>
      window.__timelines = window.__timelines || {{}};
      window.__timelines["main"] = gsap.timeline({{ paused: true }});
    </script>
  </body>
</html>""",
        encoding="utf-8",
    )

    series_tag = html_lib.escape(spec.get("series_tag", "DAY 01 · CHECKLIST"))
    headline_html = spec["headline_html"]
    subhead = html_lib.escape(spec.get("subhead", "Save this checklist before you ship."))
    footer_prefix = html_lib.escape(spec.get("footer_prefix", "FREE CHECK"))
    keyword = html_lib.escape(spec.get("keyword", "GUIDE"))

    rows_html = [
        f"""<div class="item" id="it-{idx}">
          <div class="num">{idx:02d}</div>
          <div class="txt">
            <div class="it-title">{html_lib.escape(it['title'])}</div>
            <div class="it-detail">{html_lib.escape(it['detail'])}</div>
          </div>
        </div>"""
        for idx, it in enumerate(items, start=1)
    ]

    accent_active = accent_dark if is_dark else accent_light
    css_vars = (
        f"""
        --bg: #090a0f; --card: #12151f; --border: rgba(241, 245, 249, 0.13);
        --border-hi: {accent_dark}; --ink: #f8fafc; --muted: #94a3b8;
        --accent: {accent_dark}; --accent-bg: rgba(25, 216, 137, 0.15); --accent-ink: {accent_dark};
        --dot: rgba(255, 255, 255, 0.055);
        """
        if is_dark
        else f"""
        --bg: #faf8f5; --card: #ffffff; --border: #e2dbd0;
        --border-hi: {accent_light}; --ink: #1c1917; --muted: #57534e;
        --accent: {accent_light}; --accent-bg: {accent_tint}; --accent-ink: {accent_deep};
        --dot: rgba(28, 25, 23, 0.075);
        """
    )

    comp_dir = proj_dir / "compositions"
    comp_dir.mkdir(parents=True, exist_ok=True)
    (comp_dir / "film.html").write_text(
        f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=1080, height=1920" />
  <link href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@600;700;800&family=Plus+Jakarta+Sans:wght@500;600;700;800&display=swap" rel="stylesheet" />
  <script src="https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"></script>
  <style>
    :root {{ {css_vars} }}
    * {{ margin: 0; padding: 0; box-sizing: border-box; }}
    html, body {{ width: 1080px; height: 1920px; overflow: hidden; background: var(--bg); color: var(--ink); font-family: "Plus Jakarta Sans", sans-serif; -webkit-font-smoothing: antialiased; }}
    .stage {{
      position: relative; width: 1080px; height: 1920px; padding: 130px 64px 255px 64px;
      display: flex; flex-direction: column; justify-content: space-between;
      background-image: radial-gradient(var(--dot) 1.5px, transparent 1.5px); background-size: 42px 42px;
    }}
    .header {{ display: flex; flex-direction: column; gap: 18px; }}
    .eyebrow-row {{ display: flex; justify-content: space-between; align-items: center; font-family: "JetBrains Mono", monospace; font-size: 22px; font-weight: 700; letter-spacing: 0.08em; color: var(--accent-ink); }}
    .series-pill {{ background: var(--accent-bg); border: 1.5px solid var(--border-hi); padding: 8px 20px; border-radius: 999px; }}
    .timer-pill {{ color: var(--muted); font-size: 20px; }}
    .headline {{ font-size: 62px; font-weight: 800; line-height: 1.08; letter-spacing: -0.032em; }}
    .headline .hl {{ background: var(--accent-bg); color: var(--accent-ink); padding: 2px 14px; border-radius: 14px; border: 1.5px solid var(--border-hi); display: inline-block; }}
    .subhead {{ font-size: 26px; color: var(--muted); font-weight: 500; }}
    .checklist {{ display: flex; flex-direction: column; gap: 14px; margin: 18px 0; }}
    .item {{ background: var(--card); border: 1.5px solid var(--border); border-radius: 20px; padding: 19px 24px; display: grid; grid-template-columns: 62px 1fr; gap: 18px; align-items: center; }}
    .num {{ width: 56px; height: 56px; border-radius: 14px; background: var(--accent-bg); border: 1.5px solid var(--border-hi); display: flex; align-items: center; justify-content: center; font-family: "JetBrains Mono", monospace; font-size: 24px; font-weight: 800; color: var(--accent-ink); }}
    .it-title {{ font-size: 28px; font-weight: 800; letter-spacing: -0.02em; line-height: 1.18; }}
    .it-detail {{ font-size: 21px; color: var(--muted); margin-top: 3px; line-height: 1.28; }}
    .bottom-wrap {{ display: flex; flex-direction: column; gap: 16px; }}
    .progress-track {{ width: 100%; height: 8px; border-radius: 999px; background: var(--border); overflow: hidden; }}
    .progress-fill {{ width: 0%; height: 100%; border-radius: 999px; background: var(--accent); }}
    .footer-bar {{ display: flex; justify-content: space-between; align-items: center; background: var(--card); border: 1.5px solid var(--border-hi); border-radius: 20px; padding: 20px 26px; font-family: "JetBrains Mono", monospace; font-size: 24px; font-weight: 800; }}
    .footer-url {{ color: var(--accent-ink); }}
    .footer-cta {{ background: var(--accent); color: #052e16; padding: 10px 22px; border-radius: 12px; font-size: 22px; font-weight: 800; }}
  </style>
</head>
<body>
  <div class="stage" data-composition-id="film" data-start="0" data-duration="{dur}" data-width="1080" data-height="1920">
    <div class="header">
      <div class="eyebrow-row"><span class="series-pill">{series_tag}</span><span class="timer-pill">READ FAST · SAVE TO KEEP</span></div>
      <h1 class="headline">{headline_html}</h1>
      <div class="subhead">{subhead}</div>
    </div>
    <div class="checklist">{"".join(rows_html)}</div>
    <div class="bottom-wrap">
      <div class="progress-track"><div id="pfill" class="progress-fill"></div></div>
      <div class="footer-bar"><span class="footer-url">{footer_prefix} → {url_text}</span><span class="footer-cta">COMMENT "{keyword}"</span></div>
    </div>
  </div>
  <script>
    const tl = gsap.timeline({{ paused: true }});
    const n = {len(items)};
    for (let i = 2; i <= n; i++) tl.set(`#it-${{i}}`, {{ opacity: 0, y: 26 }}, 0);
    tl.to("#pfill", {{ width: "100%", duration: {dur}, ease: "none" }}, 0);
    for (let i = 2; i <= n; i++) {{
      tl.to(`#it-${{i}}`, {{ opacity: 1, y: 0, duration: 0.28, ease: "power3.out" }}, 0.28 + (i - 1) * 0.34);
    }}
    const sweepStart = 0.28 + n * 0.34 + 0.15;
    const sweepSpan = Math.max(0.5, ({dur} - sweepStart - 0.25) / n);
    for (let i = 1; i <= n; i++) {{
      const st = sweepStart + (i - 1) * sweepSpan;
      tl.to(`#it-${{i}}`, {{ borderColor: "{accent_active}", backgroundColor: "{('#162320' if is_dark else accent_tint)}", scale: 1.015, duration: 0.18, ease: "power2.out" }}, st);
      if (i > 1) tl.to(`#it-${{i - 1}}`, {{ borderColor: "{('rgba(241, 245, 249, 0.13)' if is_dark else '#e2dbd0')}", backgroundColor: "{('#12151f' if is_dark else '#ffffff')}", scale: 1.0, duration: 0.18, ease: "power2.out" }}, st);
    }}
    tl.to({{}}, {{ duration: 0.01 }}, {round(dur - 0.01, 2)});
    window.__timelines = window.__timelines || {{}};
    window.__timelines["film"] = tl;
  </script>
</body>
</html>""",
        encoding="utf-8",
    )
    return dur


def main() -> int:
    parser = argparse.ArgumentParser(description="Build & render an 8-10s Read-Loop Micro-Reel from JSON.")
    parser.add_argument("spec", help="Path to readloop_spec.json")
    parser.add_argument("--render", action="store_true", help="Render MP4 via HyperFrames, extract QA frames & grid cover")
    args = parser.parse_args()

    spec_path = Path(args.spec).resolve()
    spec = json.loads(spec_path.read_text(encoding="utf-8-sig"))
    proj_dir = spec_path.parent
    dur = write_composition(proj_dir, spec)
    build_audio(proj_dir, dur, len(spec["items"]))
    print(f"[OK] Generated Read-Loop HyperFrames project in {proj_dir} (duration={dur}s)")

    if args.render:
        renders_dir = proj_dir / "renders"
        renders_dir.mkdir(parents=True, exist_ok=True)
        out_mp4 = renders_dir / spec.get("output_filename", f"{proj_dir.name}.mp4")
        subprocess.run(["npx", "hyperframes", "render", "-o", str(out_mp4)], cwd=str(proj_dir), check=True, shell=True)
        qa_dir = proj_dir / "qa_frames"
        qa_dir.mkdir(parents=True, exist_ok=True)
        for idx, ts in enumerate((0.4, round(dur * 0.48, 2), round(dur - 0.6, 2)), start=1):
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(ts), "-i", str(out_mp4), "-vframes", "1", str(qa_dir / f"s{idx}.jpg")], check=True)
        cover_path = render_grid_cover(proj_dir, spec)
        print(f"[OK] Rendered {out_mp4}, 3 QA frames in {qa_dir}, and cover {cover_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
