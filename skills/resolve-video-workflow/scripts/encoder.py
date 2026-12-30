"""
Cross-platform hardware video encoder detector (with 1-frame live probe) and FFmpeg arg builder.
Priority order: h264_nvenc -> h264_videotoolbox -> h264_amf -> h264_qsv -> libx264.
"""

from __future__ import annotations

import argparse
import json
import subprocess

from resolve_env import load_config, resolve_binary

ENCODER_PRIORITY = [
    "h264_nvenc",
    "h264_videotoolbox",
    "h264_amf",
    "h264_qsv",
    "libx264",
]


def detect_compiled_encoders(ffmpeg_path: str) -> list[str]:
    """Lists H.264 encoders compiled into this FFmpeg binary."""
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
    return [enc for enc in ENCODER_PRIORITY if f" {enc} " in text or f" {enc}\n" in text]


def probe_encoder(ffmpeg_path: str, encoder: str, timeout: int = 8) -> bool:
    """Runs a tiny 1-frame synthetic encode to verify driver/hardware actually works."""
    if not ffmpeg_path:
        return False
    cmd = [
        ffmpeg_path,
        "-hide_banner",
        "-v", "error",
        "-f", "lavfi",
        "-i", "color=c=black:s=256x256:d=0.1",
        "-frames:v", "1",
        "-c:v", encoder,
        "-pix_fmt", "yuv420p",
        "-f", "null",
        "-",
    ]
    try:
        res = subprocess.run(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=timeout,
        )
        return res.returncode == 0
    except (subprocess.TimeoutExpired, OSError):
        return False


def detect_available_encoders(ffmpeg_path: str, probe: bool = True, timeout: int = 8) -> list[str]:
    """
    Returns encoders confirmed usable on this machine.
    When probe=True, runs a 1-frame live encode test to avoid picking broken GPU drivers.
    """
    compiled = detect_compiled_encoders(ffmpeg_path)
    if not probe or not compiled:
        return compiled
    verified: list[str] = []
    for enc in compiled:
        if enc == "libx264":
            verified.append(enc)
        elif probe_encoder(ffmpeg_path, enc, timeout=timeout):
            verified.append(enc)
    if not verified:
        verified.append("libx264")
    return verified


def select_encoder(ffmpeg_path: str, preferred: str = "auto", probe: bool = True) -> str:
    avail = detect_available_encoders(ffmpeg_path, probe=probe)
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
    p = argparse.ArgumentParser(description="Detect compiled & live-verified hardware H.264 encoders")
    p.add_argument("--ffmpeg", default="", help="Optional ffmpeg binary path")
    p.add_argument("--preferred", default="auto", help="Preferred encoder or 'auto'")
    p.add_argument("--no-probe", action="store_true", help="Skip 1-frame live GPU encode probe")
    p.add_argument("--dry-run", action="store_true", help="Print selected encoder and sample args")
    p.add_argument("--skip-existing", action="store_true", help="No-op flag for CLI consistency")
    args = p.parse_args()

    cfg = load_config()
    ffmpeg = resolve_binary("ffmpeg", args.ffmpeg, cfg)
    compiled = detect_compiled_encoders(ffmpeg) if ffmpeg else []
    verified = detect_available_encoders(ffmpeg, probe=not args.no_probe) if ffmpeg else []
    selected = select_encoder(ffmpeg, args.preferred, probe=not args.no_probe) if ffmpeg else "libx264"
    print(json.dumps({
        "ffmpeg": ffmpeg or "NOT_FOUND",
        "compiled_encoders": compiled,
        "verified_encoders": verified,
        "selected": selected,
        "sample_args": build_video_encode_args(selected),
    }, indent=2))


if __name__ == "__main__":
    main()
