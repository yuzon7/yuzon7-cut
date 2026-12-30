"""
Cross-platform read-only media scanner using camera_profiles.json.
- Never modifies source media directories
- Detects orientation with rotation metadata (side_data + stream tags)
- Detects VFR risk (avg_frame_rate vs r_frame_rate)
- Classifies camera color profiles (Rec.709, Canon Log 3, Sony S-Log3, Apple Log, etc.)
"""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path
from typing import Any

from resolve_env import load_config, repo_root, resolve_binary


def parse_rate(rate_str: str) -> float:
    if not rate_str or rate_str == "0/0":
        return 0.0
    if "/" in rate_str:
        n, d = rate_str.split("/", 1)
        df = float(d)
        return float(n) / df if df != 0 else 0.0
    return float(rate_str)


def bit_depth_from_pix_fmt(pix_fmt: str) -> int:
    if "12" in pix_fmt:
        return 12
    if "10" in pix_fmt:
        return 10
    return 8


def match_profile(profiles: list[dict[str, Any]], codec: str, bit_depth: int, c_trc: str, c_prim: str) -> dict[str, Any]:
    for prof in profiles:
        m = prof.get("match") or {}
        codecs = m.get("codecs") or []
        if codecs and codec not in codecs:
            continue
        min_bits = int(m.get("min_bit_depth") or 8)
        if bit_depth < min_bits:
            continue
        trc_any = m.get("color_transfer_any")
        if trc_any is not None and c_trc not in trc_any:
            continue
        prim_any = m.get("color_primaries_any")
        if prim_any is not None and c_prim not in prim_any:
            continue
        return prof
    return {"id": "unknown", "label": "Unknown", "is_log": False}


def probe_clip(ffprobe: str, path: Path, profiles: list[dict[str, Any]]) -> dict[str, Any]:
    cmd = [
        ffprobe, "-v", "error",
        "-select_streams", "v:0",
        "-show_entries",
        "stream=codec_name,pix_fmt,width,height,r_frame_rate,avg_frame_rate,color_space,color_transfer,color_primaries,color_range:stream_tags=rotate:stream_side_data=rotation",
        "-show_entries", "format=duration,bit_rate",
        "-of", "json",
        str(path),
    ]
    raw = subprocess.check_output(cmd, text=True, encoding="utf-8")
    data = json.loads(raw)
    stream = (data.get("streams") or [{}])[0]
    fmt = data.get("format") or {}

    w = int(stream.get("width") or 0)
    h = int(stream.get("height") or 0)
    rot = 0
    tags = stream.get("tags") or {}
    if "rotate" in tags:
        try:
            rot = abs(int(float(tags["rotate"]))) % 360
        except ValueError:
            pass
    for sd in stream.get("side_data_list") or []:
        if "rotation" in sd:
            try:
                rot = abs(int(float(sd["rotation"]))) % 360
            except ValueError:
                pass
    if rot in (90, 270):
        w, h = h, w

    codec = stream.get("codec_name", "")
    pix_fmt = stream.get("pix_fmt", "")
    bit_depth = bit_depth_from_pix_fmt(pix_fmt)
    c_space = stream.get("color_space", "unknown")
    c_trc = stream.get("color_transfer", "unknown")
    c_prim = stream.get("color_primaries", "unknown")
    c_range = stream.get("color_range", "unknown")
    r_fps = parse_rate(stream.get("r_frame_rate", "0/0"))
    avg_fps = parse_rate(stream.get("avg_frame_rate", "0/0"))
    duration = float(fmt.get("duration") or 0.0)
    mbps = round(float(fmt.get("bit_rate") or 0.0) / 1_000_000, 1)

    prof = match_profile(profiles, codec, bit_depth, c_trc, c_prim)
    flags: list[str] = []

    if r_fps > 0 and avg_fps > 0:
        if abs(r_fps - avg_fps) / r_fps > 0.005:
            flags.append(f"VFR_RISK(r={r_fps:.2f},avg={avg_fps:.2f})")
    elif avg_fps == 0:
        flags.append("AVG_FPS_UNKNOWN")

    if not prof.get("is_log") and (pix_fmt == "yuvj420p" or c_range == "pc"):
        flags.append("FULL_RANGE_YUVJ")
    if prof.get("is_log") and bit_depth < 10:
        flags.append("LOG_LOW_BIT_DEPTH")

    orientation = "vertical" if h > w else "horizontal"
    return {
        "file": path.name,
        "width": w,
        "height": h,
        "rotation": rot,
        "orientation": orientation,
        "r_fps": round(r_fps, 2),
        "avg_fps": round(avg_fps, 2),
        "duration_s": round(duration, 1),
        "bitrate_mbps": mbps,
        "codec": codec,
        "pix_fmt": pix_fmt,
        "bit_depth": bit_depth,
        "color_tags": f"{c_space}/{c_trc}/{c_prim}",
        "profile_id": prof.get("id", "unknown"),
        "profile_label": prof.get("label", "Unknown"),
        "is_log": bool(prof.get("is_log", False)),
        "flags": flags,
    }


def derive_project_label(source: Path) -> str:
    """Combines month + day folders (e.g. .../11/26 -> 11-26) instead of leaving just '26'."""
    name = source.name
    parent = source.parent.name if source.parent else ""
    if name.isdigit() and len(name) <= 2 and parent.isdigit() and len(parent) <= 2:
        return f"{parent.zfill(2)}-{name.zfill(2)}"
    return name


def write_markdown(records: list[dict[str, Any]], source: Path, out_md: Path) -> None:
    label = derive_project_label(source)
    n_log = sum(1 for r in records if r["is_log"])
    n_std = len(records) - n_log
    n_vfr = sum(1 for r in records if any(f.startswith("VFR_RISK") for f in r["flags"]))
    lines = [
        f"# Media Scan Report — `{label}`",
        "",
        f"- Total clips: **{len(records)}** (Standard: **{n_std}**, Log: **{n_log}**, VFR risk: **{n_vfr}**)",
        "",
        "| File | Orientation | Resolution | FPS (r/avg) | Duration | Codec / PixFmt | Bitrate | Profile | Flags | Status |",
        "| :--- | :---: | :---: | :---: | :---: | :--- | :---: | :--- | :--- | :---: |",
    ]
    for r in records:
        flag_s = ", ".join(r["flags"]) if r["flags"] else "-"
        lines.append(
            f"| `{r['file']}` | {r['orientation']} | {r['width']}x{r['height']} | "
            f"{r['r_fps']}/{r['avg_fps']} | {r['duration_s']}s | "
            f"{r['codec']} / `{r['pix_fmt']}` | {r['bitrate_mbps']} Mbps | "
            f"**{r['profile_label']}** | {flag_s} | pending |"
        )
    lines += [
        "",
        "## Visual Analysis & Rough-Cut Suggestions",
        "",
        "<!-- AI assistant: append thumbnail review (subjects, obstructions, rough-cut plan) here instead of creating a separate file. -->",
    ]
    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    p = argparse.ArgumentParser(description="Read-only media scanner with camera profile, rotation, and VFR checks")
    p.add_argument("--source", required=True, help="Source media directory (strictly read-only)")
    p.add_argument("--profiles", default="", help="Path to camera_profiles.json")
    p.add_argument("--extensions", default=".mp4", help="Comma-separated extensions to scan (default: .mp4)")
    p.add_argument("--ffprobe", default="", help="Optional ffprobe binary path")
    p.add_argument("--output", default="", help="Optional JSON manifest output path")
    p.add_argument("--markdown", default="", help="Optional Markdown table output path")
    p.add_argument("--dry-run", action="store_true", help="List matching files without running ffprobe")
    p.add_argument("--skip-existing", action="store_true", help="Skip writing outputs that already exist")
    args = p.parse_args()

    src = Path(args.source)
    if not src.exists():
        raise SystemExit(f"Source directory not found: {src}")

    exts = {e.strip().lower() for e in args.extensions.split(",") if e.strip()}
    clips = sorted(f for f in src.iterdir() if f.is_file() and f.suffix.lower() in exts)

    if args.dry_run:
        print(f"DRY-RUN: would scan {len(clips)} files in {src} (extensions={sorted(exts)})")
        for c in clips[:10]:
            print(f"  - {c.name}")
        if len(clips) > 10:
            print(f"  ... (+{len(clips) - 10} more)")
        return

    cfg = load_config()
    ffprobe = resolve_binary("ffprobe", args.ffprobe, cfg)
    if not ffprobe:
        raise SystemExit("ffprobe not found in PATH or config.json")

    prof_path = Path(args.profiles) if args.profiles else (repo_root() / "profiles" / "camera_profiles.json")
    profiles = json.loads(prof_path.read_text(encoding="utf-8")).get("profiles", []) if prof_path.is_file() else []

    records = [probe_clip(ffprobe, f, profiles) for f in clips]

    if args.output:
        out_json = Path(args.output)
        if args.skip_existing and out_json.exists():
            print(f"SKIP existing JSON: {out_json}")
        else:
            out_json.parent.mkdir(parents=True, exist_ok=True)
            out_json.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"JSON: {out_json}")

    if args.markdown:
        out_md = Path(args.markdown)
        if args.skip_existing and out_md.exists():
            print(f"SKIP existing Markdown: {out_md}")
        else:
            write_markdown(records, src, out_md)
            print(f"MD:   {out_md}")

    n_log = sum(1 for r in records if r["is_log"])
    n_vfr = sum(1 for r in records if any(f.startswith("VFR_RISK") for f in r["flags"]))
    print(f"SUMMARY: total={len(records)}, log={n_log}, standard={len(records) - n_log}, vfr_risk={n_vfr}")


if __name__ == "__main__":
    main()
