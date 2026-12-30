"""
Cross-platform Phase 4 QA verifier for mastered MP4 outputs.
Checks resolution, FPS, video codec, pixel format, bt709 color metadata, bitrate,
audio (AAC 48kHz stereo), A/V duration sync diff (< 0.05s), and leftover temp/.mov files.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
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


def verify_one(
    ffprobe: str,
    path: Path,
    exp_w: int,
    exp_h: int,
    exp_fps: float,
    min_mbps: float,
    max_av_diff: float,
) -> dict[str, Any]:
    cmd = [
        ffprobe, "-v", "error",
        "-show_entries",
        "stream=codec_type,codec_name,width,height,r_frame_rate,pix_fmt,color_space,color_primaries,color_transfer,color_range,sample_rate,channels,duration",
        "-show_entries", "format=duration,bit_rate",
        "-of", "json",
        str(path),
    ]
    data = json.loads(subprocess.check_output(cmd, text=True, encoding="utf-8"))
    streams = data.get("streams") or []
    fmt = data.get("format") or {}

    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    issues: list[str] = []

    if not v:
        return {"file": path, "ok": False, "size_mb": round(path.stat().st_size / 1_048_576, 1), "issues": ["NO_VIDEO"]}

    w = int(v.get("width") or 0)
    h = int(v.get("height") or 0)
    vcodec = v.get("codec_name", "")
    pix_fmt = v.get("pix_fmt", "")
    fps = parse_rate(v.get("r_frame_rate", "0/0"))
    c_space = v.get("color_space", "unknown")
    c_prim = v.get("color_primaries", "unknown")
    c_trc = v.get("color_transfer", "unknown")
    c_range = v.get("color_range", "unknown")
    v_dur = float(v.get("duration") or fmt.get("duration") or 0.0)
    mbps = round(float(fmt.get("bit_rate") or 0.0) / 1_000_000, 1)

    if exp_w > 0 and exp_h > 0 and (w != exp_w or h != exp_h):
        issues.append(f"RES({w}x{h}!={exp_w}x{exp_h})")
    if exp_fps > 0 and abs(fps - exp_fps) > 0.1:
        issues.append(f"FPS({fps:.2f}!={exp_fps})")
    if vcodec != "h264":
        issues.append(f"VCODEC({vcodec})")
    if pix_fmt != "yuv420p":
        issues.append(f"PIXFMT({pix_fmt})")
    if c_space != "bt709" or c_prim != "bt709" or c_trc != "bt709":
        issues.append(f"COLOR({c_space}/{c_trc}/{c_prim})")
    if c_range != "tv":
        issues.append(f"COLOR_RANGE({c_range})")
    if min_mbps > 0 and mbps < min_mbps:
        issues.append(f"BITRATE({mbps}Mbps<{min_mbps})")

    av_diff = 0.0
    a_desc = "none"
    if not a:
        issues.append("NO_AUDIO")
    else:
        acodec = a.get("codec_name", "")
        sr = int(a.get("sample_rate") or 0)
        ch = int(a.get("channels") or 0)
        a_dur = float(a.get("duration") or fmt.get("duration") or 0.0)
        a_desc = f"{acodec}/{sr}Hz/{ch}ch"
        if acodec != "aac":
            issues.append(f"ACODEC({acodec})")
        if sr != 48000:
            issues.append(f"ASR({sr})")
        if ch != 2:
            issues.append(f"ACH({ch})")
        av_diff = abs(v_dur - a_dur)
        if av_diff >= max_av_diff:
            issues.append(f"AV_DIFF({av_diff:.3f}s>={max_av_diff}s)")

    return {
        "file": path,
        "ok": len(issues) == 0,
        "size_mb": round(path.stat().st_size / 1_048_576, 1),
        "res": f"{w}x{h}",
        "fps": round(fps, 2),
        "vcodec": vcodec,
        "pix_fmt": pix_fmt,
        "color": f"{c_space}/{c_trc}/{c_prim}/{c_range}",
        "mbps": mbps,
        "audio": a_desc,
        "av_diff": round(av_diff, 4),
        "issues": issues,
    }


def main() -> None:
    p = argparse.ArgumentParser(description="Verify mastered MP4 outputs with ffprobe")
    p.add_argument("--target", required=True, help="Target directory containing mastered .mp4 files")
    p.add_argument("--preset", default="vertical-shorts", help="Preset name in editing_presets.json")
    p.add_argument("--presets-file", default="", help="Optional path to editing_presets.json")
    p.add_argument("--width", type=int, default=0, help="Override expected width")
    p.add_argument("--height", type=int, default=0, help="Override expected height")
    p.add_argument("--fps", type=float, default=0.0, help="Override expected FPS")
    p.add_argument("--min-mbps", type=float, default=-1.0, help="Override minimum bitrate in Mbps")
    p.add_argument("--max-av-diff", type=float, default=-1.0, help="Override max A/V sync diff in seconds")
    p.add_argument("--ffprobe", default="", help="Optional ffprobe binary path")
    p.add_argument("--report", default="", help="Optional Markdown report path")
    p.add_argument("--dry-run", action="store_true", help="List files that would be verified without running ffprobe")
    p.add_argument("--skip-existing", action="store_true", help="Skip writing report if it already exists")
    args = p.parse_args()

    root = Path(args.target)
    if not root.exists():
        raise SystemExit(f"Target directory not found: {root}")

    pfile = Path(args.presets_file) if args.presets_file else (repo_root() / "profiles" / "editing_presets.json")
    preset: dict[str, Any] = {}
    if pfile.is_file():
        preset = (json.loads(pfile.read_text(encoding="utf-8")).get("presets") or {}).get(args.preset) or {}

    res = preset.get("master_resolution") or [2160, 3840]
    exp_w = args.width if args.width > 0 else int(res[0])
    exp_h = args.height if args.height > 0 else int(res[1])
    exp_fps = args.fps if args.fps > 0 else float(preset.get("fps") or 59.94)
    min_mbps = args.min_mbps if args.min_mbps >= 0 else float(preset.get("min_master_mbps") or 80.0)
    max_av_diff = args.max_av_diff if args.max_av_diff >= 0 else float(preset.get("max_av_sync_diff_s") or 0.05)

    leftovers = sorted(
        f for f in root.rglob("*")
        if f.is_file() and (
            f.suffix.lower() == ".mov"
            or f.name.lower().endswith(".tmp.mp4")
            or ".enh_tmp." in f.name.lower()
            or ".trim_tmp." in f.name.lower()
        )
    )
    mp4s = sorted(f for f in root.rglob("*.mp4") if f.is_file() and f not in leftovers)

    if args.dry_run:
        print(
            f"DRY-RUN: would verify {len(mp4s)} MP4s in {root} "
            f"(expected {exp_w}x{exp_h} @ {exp_fps}fps, min {min_mbps}Mbps, av_diff<{max_av_diff}s, leftovers={len(leftovers)})"
        )
        return

    cfg = load_config()
    ffprobe = resolve_binary("ffprobe", args.ffprobe, cfg)
    if not ffprobe:
        raise SystemExit("ffprobe not found in PATH or config.json")

    results = [verify_one(ffprobe, f, exp_w, exp_h, exp_fps, min_mbps, max_av_diff) for f in mp4s]
    ok_n = sum(1 for r in results if r["ok"])
    fail_n = len(results) - ok_n

    lines = [
        f"# Output Verification Report — `{root.name}`",
        "",
        f"- Checked: **{len(results)}** (PASS: **{ok_n}**, FAIL: **{fail_n}**)",
        f"- Leftover `.mov` / temp files: **{len(leftovers)}**",
        "",
        "| File | Size | Resolution / FPS | Video / Color | Bitrate | Audio | A/V Diff | Result |",
        "| :--- | :---: | :---: | :--- | :---: | :---: | :---: | :--- |",
    ]
    for r in results:
        rel = r["file"].relative_to(root)
        status = "PASS" if r["ok"] else "FAIL: " + "; ".join(r["issues"])
        lines.append(
            f"| `{rel}` | {r['size_mb']} MB | {r.get('res','-')} / {r.get('fps','-')} | "
            f"{r.get('vcodec','-')} / `{r.get('pix_fmt','-')}` / `{r.get('color','-')}` | "
            f"{r.get('mbps','-')} Mbps | {r.get('audio','-')} | {r.get('av_diff','-')}s | {status} |"
        )

    if args.report:
        out = Path(args.report)
        if args.skip_existing and out.exists():
            print(f"SKIP existing report: {out}")
        else:
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text("\n".join(lines) + "\n", encoding="utf-8")
            print(f"REPORT: {out}")

    print(f"SUMMARY: total={len(results)}, pass={ok_n}, fail={fail_n}, leftovers={len(leftovers)}")
    if fail_n > 0 or len(leftovers) > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
