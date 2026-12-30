"""
Cross-platform hardware video encoder auto-detector and FFmpeg argument builder.
Priority order: h264_nvenc -> h264_videotoolbox -> h264_amf -> h264_qsv -> libx264.
"""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path
from typing import Any

from resolve_env import load_config, resolve_binary

ENCODER_PRIORITY = [
    "h264_nvenc",
    "h264_videotoolbox",
    "h264_amf",
    "h264_qsv",
    "libx264",
]


def detect_available_encoders(ffmpeg_path: str) -> list[str]:
    if not ffmpeg_path:
        return []
    res = subprocess.run(
        [ffmpeg_path, "-hide_banner", "-encoders"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    text = res.stdout + "\n" + res.stderr
    available: list[str] = []
    for enc in ENCODER_PRIORITY:
        if f" {enc} " in text or f" {enc}\n" in text:
            available.append(enc)
    return available


def select_encoder(ffmpeg_path: str, preferred: str = "auto") -> str:
    avail = detect_available_encoders(ffmpeg_path)
    if preferred and preferred != "auto":
        if preferred in avail:
            return preferred
    for enc in ENCODER_PRIORITY:
        if enc in avail:
            return enc
    return "libx264"


def build_video_encode_args(
    encoder: str,
    cq: int = 18,
    maxrate: str = "120M",
    bufsize: str = "240M",
    gop: int = 120,
    bframes: int = 2,
    color_range: str = "tv",
) -> list[str]:
    common_color = [
        "-profile:v", "high",
        "-pix_fmt", "yuv420p",
        "-colorspace", "bt709",
        "-color_primaries", "bt709",
        "-color_trc", "bt709",
        "-color_range", color_range,
    ]
    if encoder == "h264_nvenc":
        return [
            "-c:v", "h264_nvenc",
            "-preset", "p7",
            "-tune", "hq",
            "-multipass", "fullres",
            "-spatial-aq", "1",
            "-temporal-aq", "1",
            "-aq-strength", "8",
            "-rc-lookahead", "32",
            "-rc", "vbr",
            "-cq", str(cq),
            "-b:v", "0",
            "-maxrate", maxrate,
            "-bufsize", bufsize,
            "-g", str(gop),
            "-bf", str(bframes),
        ] + common_color

    if encoder == "h264_videotoolbox":
        return [
            "-c:v", "h264_videotoolbox",
            "-q:v", "70",
            "-maxrate", maxrate,
            "-bufsize", bufsize,
            "-g", str(gop),
        ] + common_color

    if encoder == "h264_amf":
        return [
            "-c:v", "h264_amf",
            "-quality", "quality",
            "-rc", "vbr_peak",
            "-qp_i", str(cq),
            "-qp_p", str(cq),
            "-maxrate", maxrate,
            "-bufsize", bufsize,
            "-g", str(gop),
        ] + common_color

    if encoder == "h264_qsv":
        return [
            "-c:v", "h264_qsv",
            "-preset", "veryslow",
            "-global_quality", str(cq),
            "-maxrate", maxrate,
            "-bufsize", bufsize,
            "-g", str(gop),
        ] + common_color

    # CPU fallback: libx264
    return [
        "-c:v", "libx264",
        "-preset", "slow",
        "-crf", str(cq),
        "-maxrate", maxrate,
        "-bufsize", bufsize,
        "-g", str(gop),
        "-bf", str(bframes),
    ] + common_color


def main() -> None:
    p = argparse.ArgumentParser(description="Detect available hardware H.264 encoders")
    p.add_argument("--ffmpeg", default="", help="Optional ffmpeg binary path")
    p.add_argument("--preferred", default="auto", help="Preferred encoder or 'auto'")
    p.add_argument("--dry-run", action="store_true", help="Print selected encoder and sample args")
    p.add_argument("--skip-existing", action="store_true", help="No-op flag for CLI consistency")
    args = p.parse_args()

    cfg = load_config()
    ffmpeg = resolve_binary("ffmpeg", args.ffmpeg, cfg)
    avail = detect_available_encoders(ffmpeg) if ffmpeg else []
    selected = select_encoder(ffmpeg, args.preferred) if ffmpeg else "libx264"
    sample_args = build_video_encode_args(selected)
    print(json.dumps({
        "ffmpeg": ffmpeg or "NOT_FOUND",
        "available_encoders": avail,
        "selected": selected,
        "sample_args": sample_args,
    }, indent=2))


if __name__ == "__main__":
    main()
