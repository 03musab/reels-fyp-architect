"""
Reels FYP Architect — Portable Instagram Reels FYP Visual Capture Tool

Opens a visible Google Chrome window with a dedicated persistent profile to
https://www.instagram.com/reels/. If not signed in, waits patiently for the
user to sign in directly in Chrome (never automating login or bypassing challenges).

Captures per Reel:
  - 3 timed keyframes (~0.6s hook, ~3.0s mid, ~5.8s payoff)
  - Frame-to-frame visual motion deltas (delta_1_2, delta_2_3)
  - Permalink, shortcode, creator handle (when exposed), caption, hashtags, duration
  - 10-Reel visual contact sheets (30 keyframes/sheet) + summary_stats.json

Progress appends incrementally to <out>/reels_data.jsonl so interrupted runs
resume automatically with zero lost work.

Usage:
    python capture_reels_fyp.py --target 100 --out ./reels_study
"""
from __future__ import annotations

import argparse
import io
import json
import random
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageStat
from playwright.sync_api import Page, sync_playwright


def parse_compact_number(raw: str | None) -> int | None:
    if not raw:
        return None
    s = raw.strip().replace(",", "").upper()
    m = re.match(r"^(\d+(?:\.\d+)?)\s*([KMB])?$", s)
    if not m:
        return None
    val = float(m.group(1))
    mult = {"K": 1_000, "M": 1_000_000, "B": 1_000_000_000}.get(m.group(2) or "", 1)
    return int(round(val * mult))


def load_existing_records(jsonl_path: Path) -> list[dict[str, Any]]:
    if not jsonl_path.exists():
        return []
    out: list[dict[str, Any]] = []
    for line in jsonl_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            out.append(json.loads(line))
        except Exception:
            continue
    return out


def append_record(jsonl_path: Path, rec: dict[str, Any]) -> None:
    with jsonl_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def compute_frame_delta(img1: Image.Image | None, img2: Image.Image | None) -> float | None:
    if img1 is None or img2 is None:
        return None
    a = img1.convert("RGB").resize((180, 320))
    b = img2.convert("RGB").resize((180, 320))
    diff = ImageChops.difference(a, b)
    stat = ImageStat.Stat(diff)
    return round(sum(stat.mean) / 3.0, 2)


def is_login_or_challenge(page: Page) -> tuple[bool, str]:
    url = (page.url or "").lower()
    if any(k in url for k in ("/accounts/login", "/challenge", "/checkpoint", "/consent")):
        return True, f"URL is {page.url}"
    try:
        loc = page.locator("input[name='username'], input[name='password']")
        cnt = loc.count()
        for i in range(cnt):
            if loc.nth(i).is_visible():
                return True, "Login form visible"
    except Exception:
        pass
    return False, ""


def find_best_instagram_page(ctx, fallback: Page) -> Page:
    pages = [p for p in ctx.pages if not p.is_closed()]
    if not pages:
        return fallback
    for p in pages:
        u = (p.url or "").lower()
        if "instagram.com" in u and "/reel" in u and "/accounts/login" not in u:
            return p
    for p in pages:
        u = (p.url or "").lower()
        if "instagram.com" in u:
            return p
    return pages[0]


def wait_until_reels_ready(ctx, page: Page, reels_url: str, poll_sec: float = 3.0) -> Page:
    last_status = ""
    while True:
        page = find_best_instagram_page(ctx, page)
        blocked, reason = is_login_or_challenge(page)
        if blocked:
            msg = f"[ACTION NEEDED] {reason}. Please sign into Instagram directly in the Chrome window..."
            if msg != last_status:
                print(msg, flush=True)
                last_status = msg
            time.sleep(poll_sec)
            continue

        url = (page.url or "").lower()
        if "instagram.com" in url and "/reel" not in url:
            msg = f"[NAV] Signed in at {page.url} -> navigating to {reels_url} ..."
            if msg != last_status:
                print(msg, flush=True)
                last_status = msg
            try:
                page.goto(reels_url, wait_until="domcontentloaded", timeout=20000)
                time.sleep(2.5)
            except Exception as e:
                print(f"[WARN] Navigation error: {e}", flush=True)
            continue

        try:
            vid_info = page.evaluate(
                """() => {
                    const vids = Array.from(document.querySelectorAll('video'));
                    const vh = window.innerHeight || 900;
                    const visible = vids.filter(v => {
                        const r = v.getBoundingClientRect();
                        return r.width > 120 && r.height > 200 && r.bottom > 40 && r.top < vh - 40;
                    });
                    return { total: vids.length, visible: visible.length, url: window.location.href };
                }"""
            )
            if vid_info.get("visible", 0) > 0:
                print(
                    f"[READY] Reels feed detected ({vid_info['visible']}/{vid_info['total']} visible videos at {vid_info['url']})! Starting study...",
                    flush=True,
                )
                return page
            msg = f"[WAITING] On {vid_info.get('url')} (tabs={len(ctx.pages)}, videos={vid_info.get('total')}, visible={vid_info.get('visible')})..."
            if msg != last_status:
                print(msg, flush=True)
                last_status = msg
        except Exception as e:
            msg = f"[WAITING] Eval retry on {page.url}: {e}"
            if msg != last_status:
                print(msg, flush=True)
                last_status = msg

        time.sleep(poll_sec)


EXTRACT_ACTIVE_REEL_JS = r"""
() => {
    const vh = window.innerHeight || 900;
    const vids = Array.from(document.querySelectorAll('video'));
    let best = null;
    let bestScore = -1e9;
    let bestIdx = -1;

    vids.forEach((v, idx) => {
        const r = v.getBoundingClientRect();
        if (r.width < 120 || r.height < 200) return;
        const visibleTop = Math.max(0, r.top);
        const visibleBot = Math.min(vh, r.bottom);
        const visibleH = Math.max(0, visibleBot - visibleTop);
        if (visibleH < 150) return;
        const centerDist = Math.abs((r.top + r.bottom) / 2 - vh / 2);
        const score = visibleH * 2 - centerDist;
        if (score > bestScore) {
            bestScore = score;
            best = v;
            bestIdx = idx;
        }
    });

    if (!best) return null;
    const vr = best.getBoundingClientRect();

    let container = best.parentElement;
    for (let i = 0; i < 12 && container && container.parentElement; i++) {
        const pr = container.parentElement.getBoundingClientRect();
        if (pr.height > vh * 1.6) break;
        container = container.parentElement;
    }

    let shortcode = null;
    const urlMatch = window.location.pathname.match(/\/reels?\/([A-Za-z0-9_-]+)/);
    if (urlMatch) shortcode = urlMatch[1];

    const links = Array.from(container.querySelectorAll('a[href]'));
    let creator = null;
    let audioText = null;
    let permalink = window.location.href;

    for (const a of links) {
        const href = a.getAttribute('href') || '';
        const text = (a.innerText || '').trim();
        if (!shortcode) {
            const m = href.match(/\/reels?\/([A-Za-z0-9_-]+)/);
            if (m) {
                shortcode = m[1];
                permalink = 'https://www.instagram.com/reel/' + shortcode + '/';
            }
        }
        if (href.includes('/reels/audio/') || href.includes('/audio/')) {
            if (text && !audioText) audioText = text;
        } else if (/^\/[A-Za-z0-9._]+\/?$/.test(href)) {
            const handle = href.replace(/\//g, '');
            const blocked = new Set(['reels', 'explore', 'direct', 'accounts', 'p', 'stories', 'notifications']);
            if (!blocked.has(handle.toLowerCase()) && !creator) {
                creator = handle;
            }
        }
    }

    const metricCandidates = [];
    const captionLines = [];
    const seen = new Set();

    const walker = document.createTreeWalker(container, NodeFilter.SHOW_ELEMENT);
    let node;
    while ((node = walker.nextNode())) {
        if (node.childElementCount > 0) continue;
        const txt = (node.innerText || node.textContent || '').trim();
        if (!txt || txt.length > 800) continue;
        const r = node.getBoundingClientRect();
        if (r.width === 0 || r.height === 0 || r.bottom < 0 || r.top > vh) continue;

        if (r.left >= vr.right - 20 && /^[\d.,]+\s*[KMBkmb]?$/.test(txt)) {
            metricCandidates.push({ text: txt, top: Math.round(r.top) });
            continue;
        }
        if (r.top >= vr.top + vr.height * 0.45 && r.right <= vr.right + 40) {
            if (!seen.has(txt)) {
                seen.add(txt);
                captionLines.push(txt);
            }
        }
    }

    metricCandidates.sort((a, b) => a.top - b.top);
    const dedupMetrics = [];
    for (const m of metricCandidates) {
        if (!dedupMetrics.length || Math.abs(dedupMetrics[dedupMetrics.length - 1].top - m.top) > 15) {
            dedupMetrics.push(m.text);
        }
    }

    const noise = new Set(['follow', 'following', 'more', 'less', 'like', 'comment', 'share', 'save', 'audio is muted', 'original audio']);
    const cleanedCaption = captionLines.filter(l => {
        const low = l.toLowerCase();
        if (noise.has(low)) return false;
        if (creator && low === creator.toLowerCase()) return false;
        if (audioText && l === audioText) return false;
        if (/^\d+\s*(h|d|w|m|s|hr|min|sec)$/i.test(l)) return false;
        return l.length >= 2;
    });

    return {
        videoIndex: bestIdx,
        shortcode: shortcode,
        url: window.location.href,
        permalink: shortcode ? ('https://www.instagram.com/reel/' + shortcode + '/') : permalink,
        creator: creator,
        caption: cleanedCaption.join(' '),
        audio: audioText,
        metricsRail: dedupMetrics,
        duration: Number.isFinite(best.duration) ? Math.round(best.duration * 10) / 10 : null,
        rect: {
            x: Math.max(0, Math.round(vr.x)),
            y: Math.max(0, Math.round(vr.y)),
            width: Math.round(vr.width),
            height: Math.round(vr.height),
        }
    };
}
"""


def capture_video_frame(page: Page, rect: dict[str, int], save_path: Path) -> Image.Image | None:
    try:
        vp = page.viewport_size or {"width": 1280, "height": 900}
        x = max(0, min(rect["x"], vp["width"] - 20))
        y = max(0, min(rect["y"], vp["height"] - 20))
        w = max(20, min(rect["width"], vp["width"] - x))
        h = max(20, min(rect["height"], vp["height"] - y))
        png_bytes = page.screenshot(clip={"x": x, "y": y, "width": w, "height": h})
        im = Image.open(io.BytesIO(png_bytes)).convert("RGB")
        target_w = 360
        target_h = max(1, int(round(im.height * (target_w / im.width))))
        im = im.resize((target_w, target_h), Image.Resampling.LANCZOS)
        im.save(save_path, format="JPEG", quality=84)
        return im
    except Exception:
        return None


def build_contact_sheets(study_dir: Path, sheets_dir: Path, records: list[dict[str, Any]], per_sheet: int = 10) -> list[Path]:
    sheets_dir.mkdir(parents=True, exist_ok=True)
    sheet_paths: list[Path] = []
    if not records:
        return sheet_paths

    try:
        font = ImageFont.truetype("arial.ttf", 15)
        font_sm = ImageFont.truetype("arial.ttf", 12)
    except Exception:
        font = ImageFont.load_default()
        font_sm = ImageFont.load_default()

    fw, fh, gap, header_h = 150, 266, 4, 38
    cell_w = fw * 3 + gap * 2 + 12
    cell_h = fh + header_h + 12
    cols, rows, margin = 2, 5, 14

    for sheet_idx in range(0, len(records), per_sheet):
        chunk = records[sheet_idx : sheet_idx + per_sheet]
        canvas_w = margin * 2 + cols * cell_w + (cols - 1) * 14
        canvas_h = margin * 2 + rows * cell_h + (rows - 1) * 10
        sheet = Image.new("RGB", (canvas_w, canvas_h), (18, 20, 26))
        draw = ImageDraw.Draw(sheet)

        for local_i, rec in enumerate(chunk):
            r, c = local_i // cols, local_i % cols
            bx = margin + c * (cell_w + 14)
            by = margin + r * (cell_h + 10)
            draw.rounded_rectangle([bx, by, bx + cell_w, by + cell_h], radius=8, fill=(28, 32, 42))

            idx_num = rec.get("index", sheet_idx + local_i + 1)
            creator = rec.get("creator") or "unknown"
            likes = rec.get("likes_raw") or "-"
            comms = rec.get("comments_raw") or "-"
            dur = f"{rec['duration']}s" if rec.get("duration") else "?"
            cap_snip = (rec.get("caption") or "").replace("\n", " ")[:46]

            title = f"#{idx_num:03d} @{creator} | {dur} | L:{likes} C:{comms}"
            draw.text((bx + 8, by + 5), title[:62], fill=(240, 245, 255), font=font)
            draw.text((bx + 8, by + 22), cap_snip, fill=(170, 185, 205), font=font_sm)

            for fi, frel in enumerate((rec.get("frames") or [])[:3]):
                fp = study_dir / frel
                fx = bx + 6 + fi * (fw + gap)
                fy = by + header_h + 4
                if fp.exists():
                    try:
                        thumb = Image.open(fp).convert("RGB").resize((fw, fh), Image.Resampling.LANCZOS)
                        sheet.paste(thumb, (fx, fy))
                    except Exception:
                        draw.rectangle([fx, fy, fx + fw, fy + fh], fill=(45, 50, 62))
                else:
                    draw.rectangle([fx, fy, fx + fw, fy + fh], fill=(45, 50, 62))

        sheet_num = (sheet_idx // per_sheet) + 1
        out_path = sheets_dir / f"sheet_{sheet_num:02d}.jpg"
        sheet.save(out_path, format="JPEG", quality=86)
        sheet_paths.append(out_path)

    return sheet_paths


def write_summary_stats(stats_path: Path, records: list[dict[str, Any]]) -> None:
    durations = [r["duration"] for r in records if isinstance(r.get("duration"), (int, float)) and r["duration"] > 0]
    deltas = [
        d
        for r in records
        for d in (r.get("delta_1_2"), r.get("delta_2_3"))
        if isinstance(d, (int, float))
    ]
    hashtags: dict[str, int] = {}
    creators: dict[str, int] = {}
    for r in records:
        c = r.get("creator")
        if c:
            creators[c] = creators.get(c, 0) + 1
        for h in r.get("hashtags") or []:
            hl = h.lower()
            hashtags[hl] = hashtags.get(hl, 0) + 1

    stats = {
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "total_reels": len(records),
        "duration_stats": {
            "count": len(durations),
            "avg_sec": round(sum(durations) / len(durations), 1) if durations else None,
            "median_sec": round(sorted(durations)[len(durations) // 2], 1) if durations else None,
            "under_15s": sum(1 for d in durations if d <= 15),
            "15_to_30s": sum(1 for d in durations if 15 < d <= 30),
            "30_to_60s": sum(1 for d in durations if 30 < d <= 60),
            "over_60s": sum(1 for d in durations if d > 60),
        },
        "engagement_stats": {
            "avg_visual_delta": round(sum(deltas) / len(deltas), 2) if deltas else None,
        },
        "top_hashtags": sorted(hashtags.items(), key=lambda x: x[1], reverse=True)[:30],
        "repeat_creators": sorted([(k, v) for k, v in creators.items() if v > 1], key=lambda x: x[1], reverse=True)[:20],
    }
    stats_path.write_text(json.dumps(stats, indent=2, ensure_ascii=False), encoding="utf-8")


def advance_to_next_reel(page: Page, prev_key: str) -> bool:
    for attempt in range(4):
        try:
            if attempt == 0:
                page.keyboard.press("ArrowDown")
            elif attempt == 1:
                page.mouse.wheel(0, 820)
            elif attempt == 2:
                page.keyboard.press("PageDown")
            else:
                page.mouse.wheel(0, 1200)
        except Exception:
            pass

        time.sleep(random.uniform(1.1, 1.8))
        info = page.evaluate(EXTRACT_ACTIVE_REEL_JS)
        if not info:
            continue
        new_key = info.get("shortcode") or f"{info.get('creator')}|{(info.get('caption') or '')[:40]}"
        if new_key and new_key != prev_key:
            return True
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description="Capture & stitch Instagram Reels FYP contact sheets for visual study.")
    parser.add_argument("--target", type=int, default=100, help="Number of unique Reels to study (default 100)")
    parser.add_argument("--out", default="./reels_study", help="Output directory for frames, sheets, JSONL & stats")
    parser.add_argument("--profile", default=None, help="Optional Chrome user-data-dir (defaults to <out>/.chrome_profile)")
    parser.add_argument("--url", default="https://www.instagram.com/reels/", help="Starting Instagram Reels URL")
    parser.add_argument("--reset", action="store_true", help="Clear previous reels_data.jsonl before starting")
    args = parser.parse_args()

    study_dir = Path(args.out).resolve()
    profile_dir = Path(args.profile).resolve() if args.profile else (study_dir / ".chrome_profile")
    frames_dir = study_dir / "frames"
    sheets_dir = study_dir / "sheets"
    jsonl_path = study_dir / "reels_data.jsonl"
    stats_path = study_dir / "summary_stats.json"

    for d in (profile_dir, study_dir, frames_dir, sheets_dir):
        d.mkdir(parents=True, exist_ok=True)

    if args.reset and jsonl_path.exists():
        jsonl_path.unlink()

    records = load_existing_records(jsonl_path)
    seen_keys = {r.get("key") or r.get("shortcode") for r in records if r.get("key") or r.get("shortcode")}

    if len(records) >= args.target:
        print(f"[DONE] Already have {len(records)} reels (target={args.target}). Rebuilding sheets & stats...", flush=True)
        build_contact_sheets(study_dir, sheets_dir, records)
        write_summary_stats(stats_path, records)
        return 0

    print(f"[START] Launching Chrome with profile {profile_dir} (already have {len(records)}/{args.target} reels)...", flush=True)

    with sync_playwright() as p:
        try:
            ctx = p.chromium.launch_persistent_context(
                user_data_dir=str(profile_dir),
                channel="chrome",
                headless=False,
                viewport={"width": 1280, "height": 900},
                args=["--mute-audio", "--no-first-run", "--no-default-browser-check"],
            )
        except Exception:
            ctx = p.chromium.launch_persistent_context(
                user_data_dir=str(profile_dir),
                headless=False,
                viewport={"width": 1280, "height": 900},
                args=["--mute-audio", "--no-first-run", "--no-default-browser-check"],
            )

        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        try:
            page.goto(args.url, wait_until="domcontentloaded", timeout=30000)
        except Exception as e:
            print(f"[WARN] Initial navigation warning: {e}", flush=True)

        time.sleep(2.5)
        page = wait_until_reels_ready(ctx, page, args.url)

        try:
            page.mouse.click(1180, 450)
        except Exception:
            pass

        stuck_count = 0
        while len(records) < args.target:
            page = find_best_instagram_page(ctx, page)
            blocked, reason = is_login_or_challenge(page)
            if blocked:
                print(f"[PAUSED] {reason}. Waiting for user in Chrome...", flush=True)
                page = wait_until_reels_ready(ctx, page, args.url)
                continue

            info = page.evaluate(EXTRACT_ACTIVE_REEL_JS)
            if not info:
                time.sleep(1.5)
                stuck_count += 1
                if stuck_count >= 6:
                    print("[WARN] No active video found; reloading Reels URL...", flush=True)
                    page.goto(args.url, wait_until="domcontentloaded", timeout=25000)
                    time.sleep(3.0)
                    stuck_count = 0
                continue

            key = info.get("shortcode") or f"{info.get('creator')}|{(info.get('caption') or '')[:40]}"
            if not key or key in seen_keys:
                stuck_count += 1
                moved = advance_to_next_reel(page, key or "")
                if not moved and stuck_count >= 5:
                    print("[WARN] Feed seemed stuck on duplicate; refreshing Reels URL...", flush=True)
                    page.goto(args.url, wait_until="domcontentloaded", timeout=25000)
                    time.sleep(3.0)
                    stuck_count = 0
                continue

            stuck_count = 0
            idx = len(records) + 1
            safe_id = re.sub(r"[^A-Za-z0-9_-]", "", info.get("shortcode") or f"reel_{idx:03d}")[:24]
            prefix = f"{idx:03d}_{safe_id}"

            time.sleep(0.6)
            f1_rel = f"frames/{prefix}_01_hook.jpg"
            im1 = capture_video_frame(page, info["rect"], study_dir / f1_rel)

            time.sleep(random.uniform(2.1, 2.6))
            info_mid = page.evaluate(EXTRACT_ACTIVE_REEL_JS) or info
            f2_rel = f"frames/{prefix}_02_mid.jpg"
            im2 = capture_video_frame(page, info_mid["rect"], study_dir / f2_rel)

            time.sleep(random.uniform(2.3, 2.9))
            info_end = page.evaluate(EXTRACT_ACTIVE_REEL_JS) or info_mid
            f3_rel = f"frames/{prefix}_03_payoff.jpg"
            im3 = capture_video_frame(page, info_end["rect"], study_dir / f3_rel)

            caption = max(
                [info.get("caption") or "", info_mid.get("caption") or "", info_end.get("caption") or ""],
                key=len,
            ).strip()
            creator = info_end.get("creator") or info_mid.get("creator") or info.get("creator")
            audio = info_end.get("audio") or info_mid.get("audio") or info.get("audio")
            duration = info_end.get("duration") or info_mid.get("duration") or info.get("duration")
            metrics = info_end.get("metricsRail") or info_mid.get("metricsRail") or info.get("metricsRail") or []

            likes_raw = metrics[0] if len(metrics) >= 1 else None
            comments_raw = metrics[1] if len(metrics) >= 2 else None
            hashtags = re.findall(r"#[A-Za-z0-9_]+", caption)

            rec = {
                "index": idx,
                "key": key,
                "shortcode": info.get("shortcode") or info_end.get("shortcode"),
                "permalink": info_end.get("permalink") or info.get("permalink"),
                "creator": creator,
                "caption": caption,
                "hashtags": hashtags,
                "audio": audio,
                "duration": duration,
                "likes_raw": likes_raw,
                "likes": parse_compact_number(likes_raw),
                "comments_raw": comments_raw,
                "comments": parse_compact_number(comments_raw),
                "delta_1_2": compute_frame_delta(im1, im2),
                "delta_2_3": compute_frame_delta(im2, im3),
                "frames": [f1_rel, f2_rel, f3_rel],
                "captured_at": datetime.now(timezone.utc).isoformat(),
            }

            append_record(jsonl_path, rec)
            records.append(rec)
            seen_keys.add(key)

            cap_preview = caption.replace("\n", " ")[:58]
            print(
                f"[{idx:03d}/{args.target}] @{creator or '?'} | {duration or '?'}s | "
                f"d={rec['delta_1_2']}/{rec['delta_2_3']} | {cap_preview}",
                flush=True,
            )

            if idx % 10 == 0 or idx == args.target:
                sheets = build_contact_sheets(study_dir, sheets_dir, records)
                write_summary_stats(stats_path, records)
                print(f"[CHECKPOINT] Saved {len(records)} reels & {len(sheets)} contact sheet(s).", flush=True)

            if len(records) < args.target:
                advance_to_next_reel(page, key)

        ctx.close()

    print(f"[COMPLETE] Studied {len(records)} Instagram Reels! Output: {study_dir}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
