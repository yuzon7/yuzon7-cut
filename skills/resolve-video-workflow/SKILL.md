---
name: resolve-video-workflow
description: >-
  Cross-platform, Draft-First DaVinci Resolve + FFmpeg video editing workflow:
  read-only media scanning (color profile, rotation, VFR checks), lightweight
  draft review, optional 2D stabilization stage, two-node Log color restoration
  (CDL + CST/LUT), hardware-accelerated master encoding (NVENC / VideoToolbox /
  AMF / QSV / libx264), and automated ffprobe QA verification.
---

# DaVinci Resolve Cross-Platform Video Editing Workflow

A modular, AI-assistant-agnostic 5-phase workflow. All tool paths use relative references and auto-detection via `scripts/resolve_env.py` and `scripts/encoder.py`.

## Responsibility Split: MCP vs. Local CLI Scripts

| Layer | Responsibility | Fallback |
| :--- | :--- | :--- |
| **DaVinci Resolve MCP** (if installed) | Project/timeline creation, clip assembly, framing (`Zoom`/`Pan`/`Tilt`), node grading, export trigger | Use Resolve Python Scripting API directly via `scripts/resolve_env.py` |
| **Local Python CLI Scripts** (`scripts/`) | Environment check (`doctor.py`), read-only media scan (`scan_media.py`), master denoise/encode (`master_encode.py`), QA verification (`verify_outputs.py`) | Standalone — works even without MCP |

---

## Core Rules

1. **Read-Only Sources**: Never modify, move, or delete files inside camera source directories.
2. **Draft-First**: Always export lightweight review rough cuts before running heavy 4K stabilization or mastering.
3. **No Silent Deletions**: Never delete rough cuts or intermediate files without explicit user confirmation. After final QA passes, proactively ask whether to remove that project's draft folder to free disk space.
4. **Dynamic Folder Categories**: Organize exports under `Exports/Drafts/<date>/` and `Exports/Masters/<date>/<category>/`, deciding `<category>` dynamically based on footage analysis.

---

## Phase 0: Environment Check & Read-Only Media Scan

1. **Always run diagnostics first** (even on an existing machine):
   ```bash
   python scripts/doctor.py
   ```
2. Scan source media (read-only, auto-checks `rotation`, `avg_frame_rate` vs `r_frame_rate` for VFR risk, and camera color profiles from `../../profiles/camera_profiles.json`):
   ```bash
   python scripts/scan_media.py \
     --source /path/to/source \
     --profiles ../../profiles/camera_profiles.json \
     --output .yuzon7-cut/<label>_scan.json \
     --markdown <label>_checklist.md
   ```
   - **Single checklist rule**: Keep machine JSON inside `.yuzon7-cut/` and append visual thumbnail analysis & rough-cut suggestions into the **same `<label>_checklist.md`** file instead of creating extra separate Markdown files.
3. **Mandatory Phase 0 Report (Always include before waiting for confirmation)**:
   - **DaVinci Resolve MCP Status**: explicitly report `DETECTED` (with server name) or `NOT CONFIGURED`.
   - **Resolve Live Connection**: explicitly report `CONNECTED` (plus current open project name) or `NOT CONNECTED`.
   - **Verified Hardware Encoders**: list both compiled and live-verified encoders from `doctor.py`.
   - **Scan & Visual Summary**: clip counts, color profiles, VFR/rotation flags, and thumbnail check for obstructions/back-views/orientation (if thumbnails can be generated).
4. **Stop and wait for user confirmation** before creating timelines or rough cuts.

---

## Phase 1: Lightweight Rough Cuts (Draft-First)

1. Load target dimensions and fps from `../../profiles/editing_presets.json` (e.g. `vertical-shorts` or `horizontal-vlog`).
2. **Proxy Media Rules (when proxies are needed for smooth 4K editing)**:
   - Store proxies inside the workspace under `Proxies/<label>/` — **never** in OS temp folders.
   - Prefer DaVinci Resolve native Proxy Media; if generating 1080p proxies with FFmpeg, preserve source **timecode** (`-map_metadata 0` / `-timecode`) and exact frame count.
   - Always link proxies back to the imported 4K originals inside Resolve (`LinkProxyMedia`) so rough cuts live on real Resolve timelines (preview via proxy, master from original 4K).
3. Create draft timelines in Resolve (`useCustomSettings: "1"` before appending clips).
3. Export lightweight review drafts to `Exports/Drafts/<date>/`.
   - **Conditional Compatibility Guard**: If `config.json` sets `resolve.use_quick_export_workaround: true` (recommended for Resolve 21.2.1 where scripting `AddRenderJob()` can crash), use `project.RenderWithQuickExport(...)` and poll `GetRenderWithQuickExportStatus()` until `JobStatus == "Render Complete"`. Otherwise, standard Deliver queue (`AddRenderJob` / `StartRendering`) may be used.
4. Wait for user review and approval.

---

## Phase 2 (Optional): Stabilization Stage

- Stabilization is **optional** and included via `scripts/eis_stabilize.py` (requires `opencv-python-headless` and `numpy`). If not installed or disabled (`config.json` -> `stabilization.enabled: false`), skip cleanly to Phase 3.
- **Highest-Quality-First Intermediate Standard**: When stabilizing 10-bit Log footage, avoid prematurely encoding intermediates to 8-bit lossy H.264 (which causes double compression and banding); default to **`dnxhr_hqx`** (10-bit 4:2:2) or **`prores_422_hq`** (10-bit 4:2:2).
- Example:
  ```bash
  python scripts/eis_stabilize.py \
    --input /path/to/clip.mp4 \
    --output Processed/clip_eis.mov \
    --strength smooth \
    --format dnxhr_hqx \
    --skip-existing
  ```

---

## Phase 3: Color Grading & Master Encoding

1. **Two-Node Log Restoration (Never Hardcode Single-Node CDL Across Lighting Conditions)**:
   - **Node 1 (CDL)**: Exposure and white balance adjustments only, tuned per lighting group (daylight / sunset / stage) for natural, consistent skin tones with no color cast.
   - **Node 2 (Color Transform)**: Apply Resolve **CST (Color Space Transform)** or the camera vendor's official Log-to-Rec.709 LUT.
   - **Rec.709 Full-Range Note**: Many cameras record 8-bit Rec.709 as `yuvj420p` (Full Range). Ensure TV-range (`-color_range tv`) conversion when mastering to `yuv420p`.
2. **Master Encoding** (`scripts/master_encode.py` auto-detects `h264_nvenc`, `h264_videotoolbox`, `h264_amf`, `h264_qsv`, or `libx264` fallback):
   ```bash
   python scripts/master_encode.py \
     --input Export.mov \
     --output Exports/Masters/<date>/<category>/Final_4K.mp4 \
     --lighting day \
     --skip-existing
   ```
   - Gentle temporal denoise & subtle luma-only clarity (`unsharp` strength `0.25–0.35`) prevent ghosting and halos. If using DaVinci Resolve Studio, native GPU Noise Reduction is also a strong option.

---

## Phase 4: Automated QA Verification & Handoff

1. Run automated verification:
   ```bash
   python scripts/verify_outputs.py \
     --target Exports/Masters/<date> \
     --preset vertical-shorts \
     --presets-file ../../profiles/editing_presets.json \
     --report verify_report.md
   ```
   Checks resolution, fps, codec, pixel format, `bt709` metadata, bitrate, audio (`aac 48000 Hz 2ch`), **A/V duration sync diff (< 0.05s)**, and leftover `.mov` / temporary files.
2. Update `project_checklist.md` with final verified sizes.
3. Proactively ask the user whether to delete `Exports/Drafts/<date>/` to reclaim disk space.
