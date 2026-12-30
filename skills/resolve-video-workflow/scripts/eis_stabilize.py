"""
Cross-platform Pure-2D Electronic Image Stabilization (EIS) for portrait/stage footage.
- Pass 1: FFmpeg decodes a lightweight grayscale stream for forward-backward Lucas-Kanade
  optical flow with central-subject masking + median-inlier translation cluster (zero roll twitch).
- Smooths 2D camera path with a Gaussian kernel and soft tanh limiter.
- Pass 2: Native FFmpeg sendcmd (LF-only, deduplicated) + crop + bicubic scale.
- Highest-quality-first intermediate formats: dnxhr_hqx (10-bit), prores_422_hq (10-bit), or auto H.264.
Optional dependency: opencv-python-headless, numpy.
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
import time
from pathlib import Path

from encoder import build_video_encode_args, select_encoder
from resolve_env import load_config, resolve_binary

PRESETS = {
    "mild": {"sigma": 24.0, "zoom": 1.06, "max_shift_ratio": 0.035},
    "smooth": {"sigma": 32.0, "zoom": 1.08, "max_shift_ratio": 0.042},
    "strong": {"sigma": 45.0, "zoom": 1.10, "max_shift_ratio": 0.052},
}


def parse_rate(rate_str: str) -> float:
    if not rate_str or rate_str == "0/0":
        return 0.0
    if "/" in rate_str:
        n, d = rate_str.split("/", 1)
        df = float(d)
        return float(n) / df if df != 0 else 0.0
    return float(rate_str)


def probe_video(ffprobe: str, path: Path) -> tuple[int, int, float]:
    cmd = [
        ffprobe, "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=width,height,r_frame_rate:stream_tags=rotate:stream_side_data=rotation",
        "-of", "json", str(path),
    ]
    data = json.loads(subprocess.check_output(cmd, text=True, encoding="utf-8"))
    stream = (data.get("streams") or [{}])[0]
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
    fps = parse_rate(stream.get("r_frame_rate", "0/0")) or 30.0
    return w, h, fps


def is_valid_output(ffprobe: str, path: Path) -> bool:
    if not path.is_file() or path.stat().st_size <= 0:
        return False
    if not ffprobe:
        return True
    try:
        out = subprocess.check_output(
            [ffprobe, "-v", "error", "-select_streams", "v:0", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
            text=True, encoding="utf-8",
        ).strip()
        return float(out.splitlines()[0]) > 0.1
    except Exception:
        return False


def build_audio_args(mode: str) -> list[str]:
    if mode == "clean":
        return ["-af", "highpass=f=100,lowpass=f=11500,afftdn=nr=14:nf=-40:tn=1", "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2"]
    if mode == "gentle":
        return ["-af", "highpass=f=85,lowpass=f=12000,afftdn=nr=8:nf=-45:tn=1", "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2"]
    if mode == "copy":
        return ["-c:a", "copy"]
    return ["-an"]


def build_intermediate_video_args(fmt: str, ffmpeg: str) -> list[str]:
    if fmt == "dnxhr_hqx":
        return ["-c:v", "dnxhd", "-profile:v", "dnxhr_hqx", "-pix_fmt", "yuv422p10le"]
    if fmt == "prores_422_hq":
        return ["-c:v", "prores_ks", "-profile:v", "3", "-pix_fmt", "yuv422p10le"]
    enc = select_encoder(ffmpeg, "auto")
    return build_video_encode_args(enc, cq=15, maxrate="150M", bufsize="300M")


def gaussian_smooth(arr, sigma: float):
    import numpy as np
    radius = max(1, int(math.ceil(3.0 * sigma)))
    x = np.arange(-radius, radius + 1, dtype=np.float64)
    kernel = np.exp(-0.5 * (x / sigma) ** 2)
    kernel /= kernel.sum()
    padded = np.pad(arr, (radius, radius), mode="reflect")
    return np.convolve(padded, kernel, mode="valid")


def estimate_transforms(ffmpeg: str, video_path: Path, work_w: int, work_h: int) -> list[tuple[float, float]]:
    import cv2
    import numpy as np

    frame_bytes = work_w * work_h
    cmd = [
        ffmpeg, "-v", "error", "-threads", "0",
        "-i", str(video_path),
        "-vf", f"scale={work_w}:{work_h}:flags=fast_bilinear,format=gray",
        "-f", "rawvideo", "-pix_fmt", "gray", "-",
    ]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    assert proc.stdout is not None

    def read_gray():
        buf = proc.stdout.read(frame_bytes)
        if not buf or len(buf) < frame_bytes:
            return None
        return np.frombuffer(buf, dtype=np.uint8).reshape((work_h, work_w))

    prev_gray = read_gray()
    if prev_gray is None:
        proc.wait()
        raise RuntimeError(f"Failed to decode frames from {video_path}")

    bg_mask = np.full((work_h, work_w), 255, dtype=np.uint8)
    bg_mask[int(work_h * 0.14):int(work_h * 0.92), int(work_w * 0.20):int(work_w * 0.80)] = 0
    lk = dict(winSize=(21, 21), maxLevel=3, criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 20, 0.01))

    transforms: list[tuple[float, float]] = [(0.0, 0.0)]
    while True:
        curr_gray = read_gray()
        if curr_gray is None:
            break
        pts = cv2.goodFeaturesToTrack(prev_gray, maxCorners=220, qualityLevel=0.01, minDistance=12, blockSize=5, mask=bg_mask)
        if pts is None or len(pts) < 25:
            pts = cv2.goodFeaturesToTrack(prev_gray, maxCorners=240, qualityLevel=0.01, minDistance=12, blockSize=5)
        dx, dy = 0.0, 0.0
        if pts is not None and len(pts) >= 8:
            nxt, st1, _ = cv2.calcOpticalFlowPyrLK(prev_gray, curr_gray, pts, None, **lk)
            bck, st2, _ = cv2.calcOpticalFlowPyrLK(curr_gray, prev_gray, nxt, None, **lk)
            fb = np.linalg.norm(pts - bck, axis=2).ravel()
            good = (st1.ravel() == 1) & (st2.ravel() == 1) & (fb < 0.9)
            p0, p1 = pts[good].reshape(-1, 2), nxt[good].reshape(-1, 2)
            if len(p0) >= 6:
                flows = p1 - p0
                med = np.median(flows, axis=0)
                inliers = flows[np.linalg.norm(flows - med, axis=1) < 1.2]
                if len(inliers) >= 5:
                    dx, dy = float(np.mean(inliers[:, 0])), float(np.mean(inliers[:, 1]))
                else:
                    dx, dy = float(med[0]), float(med[1])
        transforms.append((dx, dy))
        prev_gray = curr_gray

    proc.stdout.close()
    proc.wait()
    return transforms


def main() -> None:
    p = argparse.ArgumentParser(description="Cross-platform pure-2D EIS video stabilizer (10-bit intermediate default)")
    p.add_argument("--input", required=True, help="Input video file")
    p.add_argument("--output", required=True, help="Output video file (.mov recommended for DNxHR/ProRes)")
    p.add_argument("--strength", choices=["mild", "smooth", "strong"], default="smooth")
    p.add_argument("--format", dest="fmt", choices=["dnxhr_hqx", "prores_422_hq", "auto_h264"], default="dnxhr_hqx")
    p.add_argument("--audio-mode", choices=["clean", "gentle", "copy", "mute"], default="gentle")
    p.add_argument("--start", type=float, default=-1.0)
    p.add_argument("--duration", type=float, default=-1.0)
    p.add_argument("--ffmpeg", default="")
    p.add_argument("--ffprobe", default="")
    p.add_argument("--dry-run", action="store_true", help="Print plan without decoding/encoding")
    p.add_argument("--skip-existing", action="store_true", help="Skip if valid output already exists")
    args = p.parse_args()

    cfg = load_config()
    ffmpeg = resolve_binary("ffmpeg", args.ffmpeg, cfg)
    ffprobe = resolve_binary("ffprobe", args.ffprobe, cfg)
    src, dst = Path(args.input), Path(args.output)

    if args.skip_existing and is_valid_output(ffprobe, dst):
        print(f"SKIP existing valid output: {dst}")
        return

    if args.dry_run:
        print(json.dumps({
            "input": str(src),
            "output": str(dst),
            "strength": args.strength,
            "format": args.fmt,
            "audio_mode": args.audio_mode,
            "video_args": build_intermediate_video_args(args.fmt, ffmpeg),
        }, indent=2))
        return

    import numpy as np

    if not ffmpeg or not ffprobe:
        raise SystemExit("ffmpeg and ffprobe are required")
    if not src.is_file():
        raise SystemExit(f"Input not found: {src}")

    t0 = time.monotonic()
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp_trim = dst.with_name(dst.stem + ".trim_tmp.mov")
    tmp_cmd = dst.with_name(dst.stem + ".eis.cmd")

    seek: list[str] = []
    if args.start >= 0:
        seek += ["-ss", f"{args.start:.4f}"]
    if args.duration > 0:
        seek += ["-t", f"{args.duration:.4f}"]

    try:
        # Use .mov container to support ProRes / DNxHR / PCM stream-copy cleanly,
        # and keep audio in the same trimmed file to prevent keyframe seek A/V drift.
        trim_cmd = [ffmpeg, "-v", "error", "-y"] + seek + ["-i", str(src)]
        if args.audio_mode != "mute":
            trim_cmd += ["-c", "copy", str(tmp_trim)]
        else:
            trim_cmd += ["-c:v", "copy", "-an", str(tmp_trim)]
        subprocess.run(trim_cmd, check=True)
        src_w, src_h, fps = probe_video(ffprobe, tmp_trim)
        scale_f = 360.0 / min(src_w, src_h)
        work_w = max(64, (int(round(src_w * scale_f)) // 2) * 2)
        work_h = max(64, (int(round(src_h * scale_f)) // 2) * 2)

        preset = PRESETS[args.strength]
        arr = np.array(estimate_transforms(ffmpeg, tmp_trim, work_w, work_h), dtype=np.float64)
        arr[:, 0] *= src_w / float(work_w)
        arr[:, 1] *= src_h / float(work_h)

        traj = np.cumsum(arr, axis=0)
        smooth_traj = np.column_stack([gaussian_smooth(traj[:, 0], preset["sigma"]), gaussian_smooth(traj[:, 1], preset["sigma"])])
        diff = smooth_traj - traj

        crop_w = max(16, (int(round(src_w / preset["zoom"])) // 2) * 2)
        crop_h = max(16, (int(round(src_h / preset["zoom"])) // 2) * 2)
        mx, my = (src_w - crop_w) * 0.5, (src_h - crop_h) * 0.5
        lx, ly = min(src_w * preset["max_shift_ratio"], mx), min(src_h * preset["max_shift_ratio"], my)
        cx = lx * np.tanh(diff[:, 0] / lx) if lx > 0 else np.zeros(len(diff))
        cy = ly * np.tanh(diff[:, 1] / ly) if ly > 0 else np.zeros(len(diff))

        lines, last_xy = [], None
        for idx in range(len(arr)):
            ox = max(0, min(src_w - crop_w, int(round(mx - cx[idx]))))
            oy = max(0, min(src_h - crop_h, int(round(my - cy[idx]))))
            if (ox, oy) == last_xy:
                continue
            last_xy = (ox, oy)
            lines.append(f"{idx / fps:.6f} crop x {ox}, crop y {oy};")
        tmp_cmd.write_text("\n".join(lines) + "\n", encoding="ascii", newline="\n")

        esc = str(tmp_cmd).replace("\\", "/").replace(":", "\\:")
        vf = f"sendcmd=f='{esc}',crop=w={crop_w}:h={crop_h}:x={int(round(mx))}:y={int(round(my))},scale={src_w}:{src_h}:flags=bicubic"
        cmd = [ffmpeg, "-v", "error", "-y", "-threads", "0", "-i", str(tmp_trim), "-map", "0:v:0"]
        if args.audio_mode != "mute":
            cmd += ["-map", "0:a:0?"]
        cmd += ["-vf", vf] + build_intermediate_video_args(args.fmt, ffmpeg) + build_audio_args(args.audio_mode)
        if args.audio_mode != "mute":
            cmd += ["-shortest"]
        cmd += [str(dst)]
        subprocess.run(cmd, check=True)
        print(f"OK {dst.name} | {args.strength} | {args.fmt} | frames={len(arr)} | {time.monotonic() - t0:.1f}s")
    finally:
        tmp_trim.unlink(missing_ok=True)
        tmp_cmd.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
