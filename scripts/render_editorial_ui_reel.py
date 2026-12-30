"""
Reels FYP Architect — Portable Warm Editorial UI Motion Explainer Generator CLI

Builds 22-45s Editorial UI Motion Reels for ANY brand from a JSON spec:
  - Warm paper dot-grid canvas + floating white cards + custom brand accent
  - 0.6s Visual Anchor: giant opening stat + animated SVG drop-off curve
  - Oversized macOS pointer cursor that physically glides & clicks a live UI card
  - Animated Before -> After metric surge triggered by the cursor click
  - Abrupt payoff answering Sentence 1 (zero "finally" wrap-up cues)
  - Gemini Native TTS + synthesized click/whoosh/chime SFX + --skip-tts fast iteration
  - Matching 1080x1920 grid-safe 4:5 profile cover

Usage:
    python render_editorial_ui_reel.py path/to/editorial_ui_spec.json [--render] [--skip-tts]
"""
from __future__ import annotations

import argparse
import base64
import html as html_lib
import json
import math
import os
import re
import struct
import subprocess
import time
import urllib.request
import wave
from pathlib import Path

from dotenv import load_dotenv
from playwright.sync_api import sync_playwright

load_dotenv()

TTS_MODELS = ["gemini-3.1-flash-tts-preview", "gemini-2.5-flash-preview-tts"]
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


def synth_click(dur: float = 0.055, vol: float = 0.24) -> list[float]:
    n = int(dur * SAMPLE_RATE)
    return [
        (0.6 * math.sin(2 * math.pi * 1450.0 * (i / SAMPLE_RATE)) + 0.4 * math.sin(2 * math.pi * 2420.0 * (i / SAMPLE_RATE)))
        * math.exp(-(i / SAMPLE_RATE) * 58.0)
        * min(1.0, (i / SAMPLE_RATE) / 0.002)
        * vol
        for i in range(n)
    ]


def synth_whoosh(dur: float = 0.24, vol: float = 0.16) -> list[float]:
    n = int(dur * SAMPLE_RATE)
    out, ph = [], 0.0
    for i in range(n):
        t = i / n
        ph += 2 * math.pi * (220.0 + 720.0 * (t ** 1.25)) / SAMPLE_RATE
        out.append(math.sin(ph) * (math.sin(math.pi * t) ** 1.5) * vol)
    return out


def synth_chime(dur: float = 0.65, vol: float = 0.22) -> list[float]:
    n = int(dur * SAMPLE_RATE)
    freqs = (523.25, 659.25, 783.99, 1046.50)
    return [
        (sum(math.sin(2 * math.pi * f * (i / SAMPLE_RATE)) for f in freqs) / len(freqs))
        * math.exp(-(i / SAMPLE_RATE) * 4.8)
        * min(1.0, (i / SAMPLE_RATE) / 0.01)
        * vol
        for i in range(n)
    ]


def mix_at(buf: list[float], clip: list[float], start_sec: float) -> None:
    idx = int(start_sec * SAMPLE_RATE)
    for j, s in enumerate(clip):
        if 0 <= idx + j < len(buf):
            buf[idx + j] += s


def build_audio(proj_dir: Path, spec: dict) -> dict:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Missing GEMINI_API_KEY in environment/.env (or pass --skip-tts with existing timings.json + audio).")

    audio_dir = proj_dir / "assets" / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    raw_pcm = audio_dir / "raw.pcm"
    vo_wav = audio_dir / "vo.wav"

    style = spec.get(
        "voice_style",
        "Speak like a calm, sharp, credible founder explaining a visual teardown on Instagram Reels. Confident hook with zero throat clearing, crisp emphasis on numbers, abrupt confident ending.",
    )
    voice_name = spec.get("voice_name", "Fenrir")
    segments = [
        ("s1", spec["scene1"]["spoken"]),
        ("s2", spec["scene2"]["spoken"]),
        ("s3", spec["scene3"]["spoken"]),
        ("s4", spec["scene4"]["spoken"]),
    ]
    full_script = " ".join(txt for _, txt in segments)

    payload = json.dumps({
        "contents": [{"parts": [{"text": f"{style}\n\n{full_script}"}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice_name}}},
        },
    }).encode("utf-8")

    used_model = None
    for m in TTS_MODELS:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent?key={api_key}"
        try:
            req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=75) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            raw_pcm.write_bytes(base64.b64decode(data["candidates"][0]["content"]["parts"][0]["inlineData"]["data"]))
            used_model = m
            break
        except Exception as exc:
            print(f"  [{m}] {exc}")
            time.sleep(1.5)
    if not used_model:
        raise RuntimeError("Gemini TTS failed across all models.")

    tempo = float(spec.get("atempo", 1.12))
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-f", "s16le", "-ar", "24000", "-ac", "1", "-i", str(raw_pcm),
            "-ar", str(SAMPLE_RATE), "-ac", "1", "-c:a", "pcm_s16le",
            "-af", f"atempo={tempo},silenceremove=start_periods=1:start_silence=0.02:start_threshold=-42dB,areverse,silenceremove=start_periods=1:start_silence=0.03:start_threshold=-42dB,areverse,adelay=80|80,apad=pad_dur=0.45,loudnorm=I=-14.0:TP=-1.5:LRA=7",
            str(vo_wav),
        ],
        check=True,
    )
    raw_pcm.unlink(missing_ok=True)

    with wave.open(str(vo_wav), "rb") as wf:
        total_dur = round(wf.getnframes() / float(wf.getframerate()), 2)

    sd = subprocess.run(["ffmpeg", "-i", str(vo_wav), "-af", "silencedetect=noise=-34dB:d=0.10", "-f", "null", "-"], capture_output=True, text=True)
    starts = [float(x) for x in re.findall(r"silence_start:\s*([0-9.]+)", sd.stderr)]
    ends = [float(x) for x in re.findall(r"silence_end:\s*([0-9.]+)", sd.stderr)]
    pauses = [round((s + e) / 2.0, 3) for s, e in zip(starts, ends) if 0.8 < s < total_dur - 0.8]

    spoken_dur = total_dur - 0.55
    weights = [len(t) for _, t in segments]
    total_w = sum(weights)
    cuts, acc = [], 0
    for w in weights[:-1]:
        acc += w
        est = 0.08 + spoken_dur * (acc / total_w)
        best = min(pauses, key=lambda p: abs(p - est)) if pauses else est
        if abs(best - est) > 1.25:
            best = est
        cuts.append(round(best, 2))

    timings = {"model": used_model, "duration": total_dur, "s1_start": 0.0, "s2_start": cuts[0], "s3_start": cuts[1], "s4_start": cuts[2]}
    (proj_dir / "timings.json").write_text(json.dumps(timings, indent=2), encoding="utf-8")

    n_total = int(total_dur * SAMPLE_RATE)
    sfx_buf = [0.0] * n_total
    mix_at(sfx_buf, synth_click(), 0.55)
    mix_at(sfx_buf, synth_whoosh(), max(0.0, timings["s2_start"] - 0.08))
    mix_at(sfx_buf, synth_click(), timings["s2_start"] + 0.65)
    mix_at(sfx_buf, synth_whoosh(), max(0.0, timings["s3_start"] - 0.08))
    mix_at(sfx_buf, synth_click(), timings["s3_start"] + 1.05)
    mix_at(sfx_buf, synth_chime(), timings["s3_start"] + 1.22)
    mix_at(sfx_buf, synth_whoosh(), max(0.0, timings["s4_start"] - 0.08))
    write_wav(audio_dir / "sfx.wav", sfx_buf)

    music_buf = [0.0] * n_total
    beat_sec = 60.0 / 112.0
    for i in range(n_total):
        t = i / SAMPLE_RATE
        bp = (t % beat_sec) / beat_sec
        kick = math.exp(-bp * 12.0) * math.sin(2 * math.pi * (55.0 - 20.0 * bp) * bp) * 0.055
        pf = 130.81 if t < timings["s3_start"] else 164.81
        pad = (0.55 * math.sin(2 * math.pi * pf * t) + 0.45 * math.sin(2 * math.pi * pf * 1.5 * t)) * 0.018
        fade = min(1.0, t / 0.25) * min(1.0, (total_dur - t) / 0.20)
        music_buf[i] = (kick + pad) * fade
    write_wav(audio_dir / "music.wav", music_buf)
    return timings


def render_grid_cover(proj_dir: Path, spec: dict) -> Path:
    renders_dir = proj_dir / "renders"
    renders_dir.mkdir(parents=True, exist_ok=True)
    out_cover = renders_dir / "cover.png"

    brand = spec.get("brand", {})
    accent = brand.get("accent_light", "#10b981")
    accent_deep = brand.get("accent_deep", "#065f46")
    alert = brand.get("alert_hex", "#be123c")
    alert_tint = brand.get("alert_tint", "#fff1f2")
    handle = html_lib.escape(brand.get("handle", "@yourbrand").upper())
    url_label = html_lib.escape(brand.get("url", "yourbrand.com").upper())

    series_tag = html_lib.escape(spec.get("series_tag", "DAY 02 · TEARDOWN"))
    stat = html_lib.escape(spec["scene1"]["big_stat"])
    stat_kicker = html_lib.escape(spec["scene1"].get("stat_kicker", "DROP-OFF RATE"))
    headline_html = spec.get("cover_headline_html", spec["scene1"]["headline_html"])
    sub = html_lib.escape(spec.get("cover_sub", "Why performance drops early and the 10 second fix."))
    keyword = html_lib.escape(spec["scene4"]["keyword"])

    cover_html = f"""<!doctype html>
<html><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Instrument+Serif:ital@0;1&family=JetBrains+Mono:wght@600;700&family=Plus+Jakarta+Sans:wght@600;700;800&display=swap" rel="stylesheet">
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{ width: 1080px; height: 1920px; overflow: hidden; background: #faf8f5; font-family: 'Plus Jakarta Sans', sans-serif; color: #1c1917; }}
  .canvas {{ width: 1080px; height: 1920px; display: flex; align-items: center; justify-content: center; background-image: radial-gradient(rgba(28, 25, 23, 0.085) 1.5px, transparent 1.5px); background-size: 46px 46px; }}
  .safe {{ width: 1080px; height: 1350px; padding: 84px 82px; display: flex; flex-direction: column; justify-content: space-between; }}
  .meta {{ display: flex; justify-content: space-between; align-items: center; padding-bottom: 24px; border-bottom: 2px solid #e0d9cc; font-family: 'JetBrains Mono', monospace; font-size: 24px; font-weight: 700; letter-spacing: 0.08em; color: #78716c; text-transform: uppercase; }}
  .pill {{ background: {alert_tint}; color: {alert}; border: 1.5px solid {alert}; padding: 10px 22px; border-radius: 999px; font-size: 22px; font-weight: 800; }}
  .center {{ display: flex; flex-direction: column; gap: 28px; }}
  .chart-card {{ background: #ffffff; border: 2px solid #e0d9cc; border-radius: 28px; padding: 36px 40px; box-shadow: 0 20px 50px rgba(28,25,23,0.06); display: flex; align-items: center; justify-content: space-between; }}
  .giant {{ font-size: 146px; font-weight: 800; letter-spacing: -0.05em; line-height: 0.9; color: {alert}; }}
  .headline {{ font-size: 68px; font-weight: 800; line-height: 1.07; letter-spacing: -0.03em; color: #1c1917; }}
  .headline em {{ font-family: 'Instrument Serif', serif; font-style: italic; font-weight: 400; font-size: 82px; color: {accent_deep}; }}
  .sub {{ font-size: 30px; line-height: 1.42; color: #57534e; font-weight: 500; }}
  .foot {{ display: flex; justify-content: space-between; align-items: center; padding-top: 26px; border-top: 2px solid #e0d9cc; font-family: 'JetBrains Mono', monospace; font-size: 24px; font-weight: 700; color: #1c1917; }}
  .cta {{ background: {accent}; color: #ffffff; padding: 14px 28px; border-radius: 14px; font-size: 22px; font-weight: 800; }}
</style></head><body>
  <div class="canvas"><div class="safe">
    <div class="meta"><span>{series_tag}</span><span class="pill">VISUAL TEARDOWN</span></div>
    <div class="center">
      <div class="chart-card">
        <div>
          <div style="font-family:'JetBrains Mono',monospace;font-size:20px;color:#78716c;margin-bottom:10px;">{stat_kicker}</div>
          <div class="giant">{stat}</div>
        </div>
        <svg width="310" height="175" viewBox="0 0 310 175" fill="none">
          <line x1="16" y1="155" x2="294" y2="155" stroke="#e0d9cc" stroke-width="3"/>
          <line x1="16" y1="16" x2="16" y2="155" stroke="#e0d9cc" stroke-width="3"/>
          <path d="M18 28 C 68 28, 86 134, 152 142 L 290 148" stroke="{alert}" stroke-width="8" stroke-linecap="round"/>
          <circle cx="96" cy="116" r="11" fill="{alert}"/>
        </svg>
      </div>
      <div class="headline">{headline_html}</div>
      <div class="sub">{sub}</div>
    </div>
    <div class="foot"><span>{url_label} · {handle}</span><span class="cta">COMMENT "{keyword}"</span></div>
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


def write_composition(proj_dir: Path, spec: dict, timings: dict) -> None:
    dur, s2t, s3t, s4t = timings["duration"], timings["s2_start"], timings["s3_start"], timings["s4_start"]
    brand = spec.get("brand", {})
    accent = brand.get("accent_light", "#10b981")
    accent_bright = brand.get("accent_dark", "#19D889")
    accent_deep = brand.get("accent_deep", "#065f46")
    accent_tint = brand.get("accent_tint", "#ecfdf5")
    alert = brand.get("alert_hex", "#be123c")
    alert_tint = brand.get("alert_tint", "#fff1f2")
    url_pill = html_lib.escape(brand.get("url", "yourbrand.com"))

    (proj_dir / "hyperframes.json").write_text(json.dumps({"width": 1080, "height": 1920, "fps": 30, "quality": "high"}, indent=2), encoding="utf-8")
    (proj_dir / "index.html").write_text(
        f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=1080, height=1920" />
    <script src="https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"></script>
    <style>
      * {{ margin: 0; padding: 0; box-sizing: border-box; }}
      html, body, #root {{ position: relative; width: 1080px; height: 1920px; overflow: hidden; background: #faf8f5; }}
      #film {{ position: absolute; inset: 0; width: 1080px; height: 1920px; z-index: 10; }}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{dur}" data-width="1080" data-height="1920">
      <div id="film" data-composition-id="film" data-composition-src="compositions/film.html" data-start="0" data-duration="{dur}" data-track-index="0" data-track-kind="graphics" data-width="1080" data-height="1920"></div>
      <audio id="vo" class="clip" src="assets/audio/vo.wav" data-start="0" data-duration="{dur}" data-track-index="1" data-volume="1"></audio>
      <audio id="music" class="clip" src="assets/audio/music.wav" data-start="0" data-duration="{dur}" data-track-index="2" data-volume="1"></audio>
      <audio id="sfx" class="clip" src="assets/audio/sfx.wav" data-start="0" data-duration="{dur}" data-track-index="3" data-volume="1"></audio>
    </div>
    <script>
      window.__timelines = window.__timelines || {{}};
      window.__timelines["main"] = gsap.timeline({{ paused: true }});
    </script>
  </body>
</html>""",
        encoding="utf-8",
    )

    series_tag = html_lib.escape(spec.get("series_tag", "DAY 02 · TEARDOWN"))
    s1, s2, s3, s4 = spec["scene1"], spec["scene2"], spec["scene3"], spec["scene4"]
    axis_y = html_lib.escape(s1.get("axis_y_label", "100% START"))
    axis_x1 = html_lib.escape(s1.get("axis_x1_label", "EARLY DROP"))
    axis_x2 = html_lib.escape(s1.get("axis_x2_label", "CONVERTED"))

    before_val = int(s3.get("before_value", 41))
    after_val = int(s3.get("after_value", 91))
    unit = html_lib.escape(s3.get("unit", "%"))
    before_status = html_lib.escape(s3.get("before_status", "LOW FIT"))
    after_status = html_lib.escape(s3.get("after_status", "OPTIMIZED ✓"))
    window_title = html_lib.escape(s3.get("window_title", f"{brand.get('url', 'yourbrand.com')} · Live Audit"))
    cta_btn = html_lib.escape(s3.get("button_label", "Fix 3 Gaps Free →"))

    diag_cards = [
        f"""<div class="diag-item" id="diag-{i}">
          <div class="diag-badge">{i}</div>
          <div><div class="diag-t">{html_lib.escape(item['title'])}</div><div class="diag-d">{html_lib.escape(item['detail'])}</div></div>
        </div>"""
        for i, item in enumerate(s2["points"], start=1)
    ]
    fix_chips = "".join(f'<span class="fix-chip" id="fc-{i}">✓ {html_lib.escape(c)}</span>' for i, c in enumerate(s3["fixed_chips"], start=1))

    comp_dir = proj_dir / "compositions"
    comp_dir.mkdir(parents=True, exist_ok=True)
    (comp_dir / "film.html").write_text(
        f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=1080, height=1920" />
  <link href="https://fonts.googleapis.com/css2?family=Instrument+Serif:ital@0;1&family=JetBrains+Mono:wght@600;700;800&family=Plus+Jakarta+Sans:wght@500;600;700;800&display=swap" rel="stylesheet" />
  <script src="https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"></script>
  <style>
    :root {{
      --linen: #faf8f5; --paper: #ffffff; --oat: #f2efe8; --ink: #1c1917; --stone: #64605b; --line: #e0d9cc;
      --accent: {accent}; --accent-bright: {accent_bright}; --accent-deep: {accent_deep}; --accent-tint: {accent_tint};
      --alert: {alert}; --alert-tint: {alert_tint};
    }}
    * {{ margin: 0; padding: 0; box-sizing: border-box; }}
    html, body {{ width: 1080px; height: 1920px; overflow: hidden; background: var(--linen); color: var(--ink); font-family: "Plus Jakarta Sans", sans-serif; -webkit-font-smoothing: antialiased; }}
    .stage {{ position: relative; width: 1080px; height: 1920px; overflow: hidden; background-color: var(--linen); background-image: radial-gradient(rgba(28, 25, 23, 0.08) 1.5px, transparent 1.5px); background-size: 44px 44px; }}
    .top-pill {{ position: absolute; top: 112px; left: 50%; transform: translateX(-50%); z-index: 40; background: var(--paper); border: 1.5px solid var(--line); border-radius: 999px; padding: 12px 28px; font-family: "JetBrains Mono", monospace; font-size: 22px; font-weight: 700; letter-spacing: 0.08em; color: var(--stone); box-shadow: 0 8px 24px rgba(28,25,23,0.05); white-space: nowrap; }}
    .scene {{ position: absolute; inset: 0; width: 1080px; height: 1920px; padding: 215px 68px 340px 68px; display: flex; flex-direction: column; justify-content: center; gap: 36px; }}
    .card {{ background: var(--paper); border: 2px solid var(--line); border-radius: 34px; padding: 46px; box-shadow: 0 24px 60px rgba(28, 25, 23, 0.07); }}
    .s1-head {{ font-size: 74px; font-weight: 800; line-height: 1.05; letter-spacing: -0.035em; text-align: center; }}
    .s1-head em {{ font-family: "Instrument Serif", serif; font-style: italic; font-weight: 400; font-size: 90px; color: var(--alert); }}
    .chart-head {{ display: flex; justify-content: space-between; align-items: baseline; margin-bottom: 20px; }}
    .big-stat {{ font-size: 92px; font-weight: 800; color: var(--alert); letter-spacing: -0.04em; line-height: 1; }}
    .stat-note {{ font-family: "JetBrains Mono", monospace; font-size: 22px; font-weight: 700; background: var(--alert-tint); color: var(--alert); padding: 10px 18px; border-radius: 12px; border: 1.5px solid var(--alert); }}
    .s1-callout {{ text-align: center; font-size: 56px; font-weight: 800; letter-spacing: -0.03em; line-height: 1.12; }}
    .s1-callout .mark {{ background: var(--alert-tint); color: var(--alert); padding: 4px 18px; border-radius: 16px; border: 2px solid var(--alert); display: inline-block; }}
    .s2-head {{ font-size: 62px; font-weight: 800; line-height: 1.08; letter-spacing: -0.03em; text-align: center; }}
    .s2-head em {{ font-family: "Instrument Serif", serif; font-style: italic; font-weight: 400; font-size: 76px; color: var(--accent-deep); }}
    .diag-list {{ display: flex; flex-direction: column; gap: 22px; }}
    .diag-item {{ background: var(--paper); border: 2px solid var(--line); border-radius: 26px; padding: 30px 32px; display: grid; grid-template-columns: 74px 1fr; gap: 22px; align-items: center; box-shadow: 0 14px 34px rgba(28,25,23,0.05); }}
    .diag-badge {{ width: 68px; height: 68px; border-radius: 18px; background: var(--alert-tint); color: var(--alert); border: 2px solid var(--alert); display: flex; align-items: center; justify-content: center; font-family: "JetBrains Mono", monospace; font-size: 32px; font-weight: 800; }}
    .diag-t {{ font-size: 34px; font-weight: 800; color: var(--ink); letter-spacing: -0.02em; }}
    .diag-d {{ font-size: 25px; color: var(--stone); margin-top: 6px; line-height: 1.35; }}
    .ui-window {{ background: var(--paper); border: 2px solid var(--line); border-radius: 34px; overflow: hidden; box-shadow: 0 28px 70px rgba(28,25,23,0.09); }}
    .ui-bar {{ background: var(--oat); padding: 20px 30px; border-bottom: 1.5px solid var(--line); display: flex; align-items: center; justify-content: space-between; font-family: "JetBrains Mono", monospace; font-size: 22px; font-weight: 700; color: var(--stone); }}
    .ui-dots {{ display: flex; gap: 10px; }}
    .ui-dots span {{ width: 14px; height: 14px; border-radius: 50%; }}
    .ui-body {{ padding: 42px 42px 46px 42px; display: flex; flex-direction: column; gap: 30px; }}
    .score-row {{ display: flex; justify-content: space-between; align-items: center; }}
    .score-big {{ font-size: 118px; font-weight: 800; letter-spacing: -0.05em; line-height: 1; color: var(--alert); }}
    .score-status {{ font-family: "JetBrains Mono", monospace; font-size: 24px; font-weight: 800; padding: 12px 22px; border-radius: 14px; background: var(--alert-tint); color: var(--alert); border: 1.5px solid var(--alert); }}
    .meter-track {{ width: 100%; height: 22px; border-radius: 999px; background: var(--oat); overflow: hidden; }}
    .meter-fill {{ width: {before_val}%; height: 100%; border-radius: 999px; background: var(--alert); }}
    .fix-chips {{ display: flex; flex-wrap: wrap; gap: 12px; }}
    .fix-chip {{ font-family: "JetBrains Mono", monospace; font-size: 21px; font-weight: 700; padding: 10px 18px; border-radius: 12px; background: var(--accent-tint); color: var(--accent-deep); border: 1.5px solid var(--accent); opacity: 0; }}
    .scan-btn {{ align-self: flex-start; background: var(--accent); color: #ffffff; font-size: 30px; font-weight: 800; padding: 22px 44px; border-radius: 18px; box-shadow: 0 14px 34px rgba(16,185,129,0.28); }}
    #s4 {{ align-items: center; text-align: center; }}
    .s4-badge {{ font-family: "JetBrains Mono", monospace; font-size: 24px; font-weight: 800; background: var(--accent-tint); color: var(--accent-deep); border: 1.5px solid var(--accent); padding: 12px 26px; border-radius: 999px; letter-spacing: 0.08em; }}
    .s4-title {{ font-size: 80px; font-weight: 800; line-height: 1.04; letter-spacing: -0.035em; color: var(--ink); }}
    .s4-title em {{ font-family: "Instrument Serif", serif; font-style: italic; font-weight: 400; font-size: 98px; color: var(--accent-deep); }}
    .s4-url {{ background: var(--ink); color: var(--accent-bright); font-family: "JetBrains Mono", monospace; font-size: 52px; font-weight: 800; padding: 28px 60px; border-radius: 26px; box-shadow: 0 24px 60px rgba(28,25,23,0.18); }}
    .s4-comment {{ background: var(--paper); border: 2px solid var(--line); border-radius: 22px; padding: 22px 40px; font-size: 34px; font-weight: 800; color: var(--ink); }}
    .s4-comment span {{ color: var(--accent-deep); }}
    #cursor {{ position: absolute; left: 0; top: 0; z-index: 80; pointer-events: none; filter: drop-shadow(0 14px 20px rgba(28, 25, 23, 0.25)); transform-origin: 6px 6px; }}
    .caption-rail {{ position: absolute; left: 64px; right: 64px; bottom: 235px; z-index: 70; text-align: center; pointer-events: none; }}
    .cap-line {{ position: absolute; left: 0; right: 0; bottom: 0; display: inline-block; margin: 0 auto; background: rgba(28, 25, 23, 0.92); color: #faf8f5; padding: 16px 30px; border-radius: 20px; font-size: 40px; font-weight: 800; line-height: 1.24; box-shadow: 0 14px 36px rgba(28, 25, 23, 0.22); opacity: 0; }}
    .cap-em {{ color: var(--accent-bright); }}
    .cap-rose {{ color: #fda4af; }}
  </style>
</head>
<body>
  <div class="stage" data-composition-id="film" data-start="0" data-duration="{dur}" data-width="1080" data-height="1920">
    <div class="top-pill">{series_tag}</div>
    <div id="s1" class="scene">
      <div class="s1-head">{s1["headline_html"]}</div>
      <div class="card">
        <div class="chart-head">
          <div class="big-stat">{html_lib.escape(s1["big_stat"])}</div>
          <div class="stat-note">{html_lib.escape(s1["stat_badge"])}</div>
        </div>
        <svg width="850" height="330" viewBox="0 0 850 330" fill="none">
          <line x1="36" y1="286" x2="820" y2="286" stroke="#e0d9cc" stroke-width="4"/>
          <line x1="36" y1="24" x2="36" y2="286" stroke="#e0d9cc" stroke-width="4"/>
          <line x1="36" y1="156" x2="820" y2="156" stroke="#e0d9cc" stroke-width="2" stroke-dasharray="10 10"/>
          <text x="52" y="34" fill="#78716c" font-family="JetBrains Mono" font-size="21" font-weight="700">{axis_y}</text>
          <text x="48" y="320" fill="#78716c" font-family="JetBrains Mono" font-size="21" font-weight="700">{axis_x1}</text>
          <text x="642" y="320" fill="#78716c" font-family="JetBrains Mono" font-size="21" font-weight="700">{axis_x2}</text>
          <path id="drop-curve" d="M 42 54 C 155 54, 185 240, 315 254 L 810 264" stroke="{alert}" stroke-width="11" stroke-linecap="round" stroke-dasharray="950" stroke-dashoffset="950"/>
          <circle id="drop-dot" cx="242" cy="232" r="15" fill="{alert}" opacity="0"/>
        </svg>
      </div>
      <div id="s1-call" class="s1-callout">{s1["bottom_callout_html"]}</div>
    </div>

    <div id="s2" class="scene">
      <div class="s2-head">{s2["headline_html"]}</div>
      <div class="diag-list">{"".join(diag_cards)}</div>
    </div>

    <div id="s3" class="scene">
      <div class="s2-head">{s3["headline_html"]}</div>
      <div class="ui-window">
        <div class="ui-bar">
          <div class="ui-dots"><span style="background:#ef4444"></span><span style="background:#f59e0b"></span><span style="background:#10b981"></span></div>
          <span>{window_title}</span>
          <span style="color:var(--accent-deep);">LIVE</span>
        </div>
        <div class="ui-body">
          <div class="score-row"><div id="score-num" class="score-big">{before_val}{unit}</div><div id="score-st" class="score-status">{before_status}</div></div>
          <div class="meter-track"><div id="meter" class="meter-fill"></div></div>
          <div class="fix-chips">{fix_chips}</div>
          <div id="scan-btn" class="scan-btn">{cta_btn}</div>
        </div>
      </div>
    </div>

    <div id="s4" class="scene">
      <div class="s4-badge">{html_lib.escape(s4.get("badge", "TRY IT FREE"))}</div>
      <div class="s4-title">{s4["headline_html"]}</div>
      <div id="s4-url" class="s4-url">{url_pill}</div>
      <div id="s4-com" class="s4-comment">Comment <span>"{html_lib.escape(s4["keyword"])}"</span> for the link</div>
    </div>

    <svg id="cursor" width="92" height="92" viewBox="0 0 64 64" fill="none">
      <path d="M10 6L10 50L22 39L31 56L38 52L29 35L45 35L10 6Z" fill="#1c1917" stroke="#ffffff" stroke-width="4" stroke-linejoin="round"/>
    </svg>

    <div class="caption-rail">
      <div id="c1" class="cap-line">{s1["caption_html"]}</div>
      <div id="c2" class="cap-line">{s2["caption_html"]}</div>
      <div id="c3" class="cap-line">{s3["caption_html"]}</div>
      <div id="c4" class="cap-line">{s4["caption_html"]}</div>
    </div>
  </div>
  <script>
    const tl = gsap.timeline({{ paused: true }});
    const scoreObj = {{ val: {before_val} }};
    tl.set(["#s2", "#s3", "#s4"], {{ visibility: "hidden", opacity: 0 }}, 0);
    tl.set(["#diag-1", "#diag-2", "#diag-3"], {{ opacity: 0, y: 36 }}, 0);
    tl.set(["#c1", "#c2", "#c3", "#c4"], {{ opacity: 0, y: 18 }}, 0);
    tl.set("#cursor", {{ x: 760, y: 760, opacity: 1 }}, 0);

    tl.to("#c1", {{ opacity: 1, y: 0, duration: 0.22, ease: "power3.out" }}, 0.06);
    tl.to("#drop-curve", {{ strokeDashoffset: 0, duration: 1.15, ease: "power2.out" }}, 0.12);
    tl.to("#drop-dot", {{ opacity: 1, duration: 0.2 }}, 0.65);
    tl.to("#cursor", {{ x: 325, y: 1030, duration: 0.72, ease: "power3.inOut" }}, 0.22);
    tl.fromTo("#s1-call", {{ opacity: 0, y: 24 }}, {{ opacity: 1, y: 0, duration: 0.36, ease: "power3.out", immediateRender: false }}, 0.95);

    tl.to("#c1", {{ opacity: 0, y: -14, duration: 0.16 }}, {round(s2t - 0.20, 2)});
    tl.to("#s1", {{ y: -1920, duration: 0.42, ease: "power3.inOut" }}, {round(s2t - 0.16, 2)});
    tl.set("#s2", {{ visibility: "visible", opacity: 1, y: 1920 }}, {round(s2t - 0.16, 2)});
    tl.to("#s2", {{ y: 0, duration: 0.42, ease: "power3.out" }}, {round(s2t - 0.16, 2)});
    tl.set("#s1", {{ visibility: "hidden" }}, {round(s2t + 0.30, 2)});

    tl.to("#c2", {{ opacity: 1, y: 0, duration: 0.22, ease: "power3.out" }}, {round(s2t + 0.08, 2)});
    tl.to("#diag-1", {{ opacity: 1, y: 0, duration: 0.34, ease: "power3.out" }}, {round(s2t + 0.18, 2)});
    tl.to("#cursor", {{ x: 820, y: 760, duration: 0.48, ease: "power2.inOut" }}, {round(s2t + 0.22, 2)});
    tl.to("#diag-2", {{ opacity: 1, y: 0, duration: 0.34, ease: "power3.out" }}, {round(s2t + 1.05, 2)});
    tl.to("#cursor", {{ x: 820, y: 970, duration: 0.48, ease: "power2.inOut" }}, {round(s2t + 1.10, 2)});
    tl.to("#diag-3", {{ opacity: 1, y: 0, duration: 0.34, ease: "power3.out" }}, {round(s2t + 1.95, 2)});
    tl.to("#cursor", {{ x: 820, y: 1180, duration: 0.48, ease: "power2.inOut" }}, {round(s2t + 2.00, 2)});

    tl.to("#c2", {{ opacity: 0, y: -14, duration: 0.16 }}, {round(s3t - 0.20, 2)});
    tl.to("#s2", {{ x: -1080, duration: 0.42, ease: "power3.inOut" }}, {round(s3t - 0.16, 2)});
    tl.set("#s3", {{ visibility: "visible", opacity: 1, x: 1080 }}, {round(s3t - 0.16, 2)});
    tl.to("#s3", {{ x: 0, duration: 0.42, ease: "power3.out" }}, {round(s3t - 0.16, 2)});
    tl.set("#s2", {{ visibility: "hidden" }}, {round(s3t + 0.30, 2)});

    tl.to("#c3", {{ opacity: 1, y: 0, duration: 0.22, ease: "power3.out" }}, {round(s3t + 0.08, 2)});
    tl.to("#cursor", {{ x: 290, y: 1215, duration: 0.72, ease: "power3.inOut" }}, {round(s3t + 0.26, 2)});
    tl.to(["#cursor", "#scan-btn"], {{ scale: 0.88, duration: 0.10, ease: "power2.in" }}, {round(s3t + 1.02, 2)});
    tl.to(["#cursor", "#scan-btn"], {{ scale: 1.0, duration: 0.16, ease: "back.out(2)" }}, {round(s3t + 1.12, 2)});

    tl.to(scoreObj, {{
      val: {after_val}, duration: 0.85, ease: "power2.out",
      onUpdate: () => {{ const el = document.getElementById("score-num"); if (el) el.textContent = Math.round(scoreObj.val) + "{unit}"; }}
    }}, {round(s3t + 1.16, 2)});
    tl.to("#score-num", {{ color: "{accent}", duration: 0.45 }}, {round(s3t + 1.20, 2)});
    tl.to("#meter", {{ width: "{min(100, after_val)}%", backgroundColor: "{accent}", duration: 0.85, ease: "power2.out" }}, {round(s3t + 1.16, 2)});
    tl.set("#score-st", {{ innerText: "{after_status}", backgroundColor: "{accent_tint}", color: "{accent_deep}", borderColor: "{accent}" }}, {round(s3t + 1.55, 2)});
    tl.to(["#fc-1", "#fc-2", "#fc-3"], {{ opacity: 1, duration: 0.28, stagger: 0.16, ease: "power2.out" }}, {round(s3t + 1.35, 2)});

    tl.to("#c3", {{ opacity: 0, y: -14, duration: 0.14 }}, {round(s4t - 0.18, 2)});
    tl.to("#cursor", {{ opacity: 0, duration: 0.18 }}, {round(s4t - 0.18, 2)});
    tl.to("#s3", {{ y: -1920, duration: 0.38, ease: "power3.inOut" }}, {round(s4t - 0.14, 2)});
    tl.set("#s4", {{ visibility: "visible", opacity: 1, y: 1920 }}, {round(s4t - 0.14, 2)});
    tl.to("#s4", {{ y: 0, duration: 0.38, ease: "power3.out" }}, {round(s4t - 0.14, 2)});
    tl.set("#s3", {{ visibility: "hidden" }}, {round(s4t + 0.28, 2)});

    tl.to("#c4", {{ opacity: 1, y: 0, duration: 0.22, ease: "power3.out" }}, {round(s4t + 0.08, 2)});
    tl.fromTo("#s4-url", {{ scale: 0.88 }}, {{ scale: 1.0, duration: 0.36, ease: "back.out(1.7)", immediateRender: false }}, {round(s4t + 0.16, 2)});
    tl.fromTo("#s4-com", {{ opacity: 0, y: 20 }}, {{ opacity: 1, y: 0, duration: 0.32, ease: "power3.out", immediateRender: false }}, {round(s4t + 0.55, 2)});
    tl.to({{}}, {{ duration: 0.01 }}, {round(dur - 0.01, 2)});

    window.__timelines = window.__timelines || {{}};
    window.__timelines["film"] = tl;
  </script>
</body>
</html>""",
        encoding="utf-8",
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Build & render a Warm Editorial UI Motion Reel from JSON.")
    parser.add_argument("spec", help="Path to editorial_ui_spec.json")
    parser.add_argument("--render", action="store_true", help="Render MP4 via HyperFrames, extract 4 QA frames & cover")
    parser.add_argument("--skip-tts", action="store_true", help="Reuse existing timings.json and audio WAVs for fast visual re-renders")
    args = parser.parse_args()

    spec_path = Path(args.spec).resolve()
    spec = json.loads(spec_path.read_text(encoding="utf-8-sig"))
    proj_dir = spec_path.parent
    if args.skip_tts and (proj_dir / "timings.json").exists():
        timings = json.loads((proj_dir / "timings.json").read_text(encoding="utf-8-sig"))
    else:
        timings = build_audio(proj_dir, spec)
    write_composition(proj_dir, spec, timings)
    print(f"[OK] Generated Editorial UI Motion project in {proj_dir} (duration={timings['duration']}s)")

    if args.render:
        renders_dir = proj_dir / "renders"
        renders_dir.mkdir(parents=True, exist_ok=True)
        out_mp4 = renders_dir / spec.get("output_filename", f"{proj_dir.name}.mp4")
        subprocess.run(["npx", "hyperframes", "render", "-o", str(out_mp4)], cwd=str(proj_dir), check=True, shell=True)
        qa_dir = proj_dir / "qa_frames"
        qa_dir.mkdir(parents=True, exist_ok=True)
        sample_ts = (
            1.4,
            round(timings["s2_start"] + 2.4, 2),
            round(timings["s3_start"] + 2.1, 2),
            round(min(timings["duration"] - 0.5, timings["s4_start"] + 1.2), 2),
        )
        for idx, ts in enumerate(sample_ts, start=1):
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(ts), "-i", str(out_mp4), "-vframes", "1", str(qa_dir / f"s{idx}.jpg")], check=True)
        cover_path = render_grid_cover(proj_dir, spec)
        print(f"[OK] Rendered {out_mp4}, 4 QA frames in {qa_dir}, and cover {cover_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
