"""
Cross-platform master encoder: applies gentle high-ISO denoise + subtle luma clarity
and encodes to high-bitrate faststart MP4 using auto-detected hardware acceleration.
Precedence: explicit CLI flags > config.json encoding defaults > built-in defaults.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import time
from pathlib import Path

from encoder import build_video_encode_args, select_encoder
from resolve_env import load_config, repo_root, resolve_binary


def is_valid_video(ffprobe: str, path: Path) -> bool:
    if not path.is_file() or path.stat().st_size <= 0:
        return False
    if not ffprobe:
        return True
    try:
        out = subprocess.check_output(
            [ffprobe, "-v", "error", "-select_streams", "v:0", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
            text=True,
            encoding="utf-8",
        ).strip()
        return float(out.splitlines()[0]) > 0.1
    except Exception:
        return False


def load_filter(preset_name: str, lighting: str, presets_file: str) -> str:
    pfile = Path(presets_file) if presets_file else (repo_root() / "profiles" / "editing_presets.json")
    if pfile.is_file():
        presets = json.loads(pfile.read_text(encoding="utf-8-sig")).get("presets", {})
        preset = presets.get(preset_name) or {}
        key = "denoise_night" if lighting == "night" else "denoise_day"
        if preset.get(key):
            return str(preset[key])
    if lighting == "night":
        return "hqdn3d=luma_spatial=2.5:chroma_spatial=3.5:luma_tmp=3.0:chroma_tmp=4.0,unsharp=5:5:0.30:5:5:0.0"
    return "hqdn3d=luma_spatial=1.6:chroma_spatial=2.2:luma_tmp=2.2:chroma_tmp=2.8,unsharp=5:5:0.30:5:5:0.0"


def main() -> None:
    p = argparse.ArgumentParser(description="Apply denoise/clarity and encode high-bitrate master MP4")
    p.add_argument("--input", required=True, help="Input graded intermediate file (.mov / .mp4)")
    p.add_argument("--output", required=True, help="Target output .mp4 path")
    p.add_argument("--config", default="", help="Optional path to config.json")
    p.add_argument("--lighting", choices=["day", "night", "none"], default="day", help="Denoise/clarity filter profile")
    p.add_argument("--preset", default="vertical-shorts", help="Preset name from editing_presets.json")
    p.add_argument("--presets-file", default="", help="Optional path to editing_presets.json")
    p.add_argument("--encoder", default=None, help="Preferred encoder (overrides config.json)")
    p.add_argument("--cq", type=int, default=None, help="Quality target (overrides config.json)")
    p.add_argument("--maxrate", default=None, help="Max bitrate e.g. 120M (overrides config.json)")
    p.add_argument("--bufsize", default=None, help="VBV buffer size e.g. 240M (overrides config.json)")
    p.add_argument("--gop", type=int, default=None, help="GOP length (overrides config.json)")
    p.add_argument("--bframes", type=int, default=None, help="B-frames count (overrides config.json)")
    p.add_argument("--color-range", choices=["tv", "pc"], default=None, help="Color range (overrides config.json)")
    p.add_argument("--ffmpeg", default="", help="Optional ffmpeg binary path")
    p.add_argument("--dry-run", action="store_true", help="Print FFmpeg command without executing")
    p.add_argument("--skip-existing", action="store_true", help="Skip if valid output already exists")
    args = p.parse_args()

    src = Path(args.input)
    dst = Path(args.output)
    cfg = load_config(args.config or None)
    enc_cfg = cfg.get("encoding") or {}

    preferred_encoder = args.encoder if args.encoder is not None else str(enc_cfg.get("preferred_encoder", "auto"))
    cq = args.cq if args.cq is not None else int(enc_cfg.get("cq", 18))
    maxrate = args.maxrate if args.maxrate is not None else str(enc_cfg.get("maxrate", "120M"))
    bufsize = args.bufsize if args.bufsize is not None else str(enc_cfg.get("bufsize", "240M"))
    gop = args.gop if args.gop is not None else int(enc_cfg.get("gop", 120))
    bframes = args.bframes if args.bframes is not None else int(enc_cfg.get("bframes", 2))
    color_range = args.color_range if args.color_range is not None else str(enc_cfg.get("color_range", "tv"))

    ffmpeg = resolve_binary("ffmpeg", args.ffmpeg, cfg)
    ffprobe = resolve_binary("ffprobe", config=cfg)

    if args.skip_existing and is_valid_video(ffprobe, dst):
        print(f"SKIP existing valid output: {dst}")
        return

    enc = select_encoder(ffmpeg, preferred_encoder, probe=True) if ffmpeg else (
        preferred_encoder if preferred_encoder != "auto" else "libx264"
    )
    v_args = build_video_encode_args(
        enc,
        cq=cq,
        maxrate=maxrate,
        bufsize=bufsize,
        gop=gop,
        bframes=bframes,
        color_range=color_range,
    )

    tmp = dst.with_name(dst.stem + ".tmp.mp4")
    cmd = [ffmpeg or "ffmpeg", "-v", "error", "-y", "-i", str(src)]
    if args.lighting != "none":
        vf = load_filter(args.preset, args.lighting, args.presets_file)
        cmd += ["-vf", vf]
    cmd += v_args + ["-c:a", "copy", "-movflags", "+faststart", str(tmp)]

    if args.dry_run:
        print("DRY-RUN CMD:", " ".join(cmd))
        return

    if not ffmpeg:
        raise SystemExit("ffmpeg not found in PATH or config.json")
    if not src.is_file():
        raise SystemExit(f"Input file not found: {src}")

    dst.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.monotonic()
    subprocess.run(cmd, check=True)
    if not is_valid_video(ffprobe, tmp):
        raise SystemExit(f"Encoded output failed validation: {tmp}")
    tmp.replace(dst)
    mb = dst.stat().st_size / 1_048_576
    print(f"MASTERED: {dst.name} ({mb:.1f} MB, encoder={enc}, {time.monotonic() - t0:.1f}s)")


if __name__ == "__main__":
    main()
