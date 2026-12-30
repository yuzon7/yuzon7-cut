---
name: resolve-video-workflow
description: >-
  Cross-platform, Draft-First DaVinci Resolve + FFmpeg video editing workflow:
  read-only media scanning (color profile, rotation, VFR checks), mandatory
  Resolve MCP status reporting, real Resolve timeline rough cuts with proxy
  linking and FPS verification, optional 10-bit 2D stabilization, two-node Log
  color restoration (CDL + CST/LUT), hardware-accelerated master encoding, and
  automated ffprobe QA verification.
---

# DaVinci Resolve Cross-Platform Video Editing Workflow

A modular, AI-assistant-agnostic 5-phase workflow. Tool paths use relative references and auto-detection via `scripts/resolve_env.py` and `scripts/encoder.py`.

## Responsibility Split: MCP vs. Local CLI Scripts

| Layer | Responsibility | Fallback |
| :--- | :--- | :--- |
| **DaVinci Resolve MCP** (if installed) | Project/timeline creation, clip assembly, framing, node grading, proxy linking, export trigger | Use Resolve Python Scripting API directly via `scripts/resolve_env.py` |
| **Local Python CLI Scripts** (`scripts/`) | Diagnostics (`doctor.py`), read-only media scan (`scan_media.py`), optional 2D EIS (`eis_stabilize.py`), master denoise/encode (`master_encode.py`), QA verification (`verify_outputs.py`) | Standalone — works even without MCP |

---

## Core Rules

1. **Read-Only Sources**: Never modify, move, or delete files inside camera source directories.
2. **Draft-First**: Always build lightweight 1080p review rough cuts before heavy 4K stabilization or mastering.
3. **No Silent Deletions**: Never delete rough cuts or intermediates without explicit user confirmation. After final QA passes, proactively ask whether to remove that project's draft folder.
4. **Dynamic Folder Categories**: Organize exports under `Exports/Drafts/<date>/` and `Exports/Masters/<date>/<category>/`; decide `<category>` dynamically after footage analysis.
5. **Single Consolidated Checklist**: Store machine JSON inside `.yuzon7-cut/` and keep the technical table, visual review, and rough-cut plan inside one `<label>_checklist.md`.

---

## Phase 0: Environment Check & Read-Only Media Scan

1. **Always run diagnostics first** (even on an existing machine):
   ```bash
   python scripts/doctor.py
   ```
2. Scan source media (read-only; checks `rotation`, `avg_frame_rate` vs `r_frame_rate` for VFR risk, and camera profiles from `../../profiles/camera_profiles.json`):
   ```bash
   python scripts/scan_media.py \
     --source /path/to/source \
     --profiles ../../profiles/camera_profiles.json \
     --output .yuzon7-cut/<label>_scan.json \
     --markdown <label>_checklist.md
   ```
3. **Mandatory Phase 0 Report** (always include before waiting for confirmation):
   - **DaVinci Resolve MCP Status**: `DETECTED` (with server name) or `NOT CONFIGURED`.
   - **Resolve Live Connection**: `CONNECTED` (plus current open project name) or `NOT CONNECTED`.
   - **Hardware Encoders**: both `compiled` and live-verified (`verified`) encoders from `doctor.py`.
   - **Scan & Visual Summary**: clip counts, color profiles, VFR/rotation flags, and thumbnail check for obstructions/back-views/orientation. Append analysis into the **same `<label>_checklist.md`**.
4. **Stop and wait for user confirmation** before creating timelines or rough cuts.

---

## Phase 1: Lightweight Rough Cuts (Draft-First)

1. Load target dimensions and fps from `../../profiles/editing_presets.json` (`vertical-shorts`, `horizontal-vlog`, etc.).
2. **Build rough cuts directly on DaVinci Resolve timelines**:
   - Do **not** assemble standalone rough-cut drafts solely with FFmpeg; real Resolve timelines keep cuts editable for the user and save tokens on revisions.
3. **Verify timeline FPS before appending clips**:
   - Set `useCustomSettings: "1"`, resolution, and target frame rate on every new timeline.
   - Read back `timeline.GetSetting("timelineFrameRate")` and confirm it matches the source/preset (e.g. `59.94`) rather than silently defaulting to `24` before appending any clip.
4. **Steady multi-cam / compilation pacing & cut rules**:
   - **Cut with a reason**: A clean one-take shot is valid. Switch cameras only to dodge obstruction, mark a phrase change, show a costume/venue change, or get a clearly better angle.
   - **Cut selection priority**: (1) unobstructed face & hands -> (2) motion sync -> (3) matching subject size/position (or clearly distinct framing, avoid "slightly off") -> (4) matching color (skin tones & whites must not jump).
   - **Phrase rhythm**: Default to cutting on the start of every **4-bar phrase** (~6–8s); speed up to 2 bars only in the final chorus. Never cut through hair flips, turns, kicks, or ending poses; hold opening and ending poses for at least **4s**.
   - **Hard cuts & static framing**: Avoid gratuitous zoom-in/zoom-out pulses. Use **fixed** per-clip zoom/offset when aligning subjects.
   - **Dual-cut option**: Keep full versions under **3 minutes** (Reels/Shorts friendly); optionally deliver a **25–40s highlight cut** (starting on the chorus with 3–6 cuts) for discovery reach.
   - **Quick edit check**: No flashing when watched muted, limbs match across cuts (±3 frames), consistent skin/whites, subject never blocked >0.5s, no 3 identical-length short cuts in a row.
5. **Proxy Media rules** (when 1080p proxies are needed for smooth 4K editing):
   - Store proxies inside the workspace under `Proxies/<label>/` — **never** in OS temp folders.
   - Prefer Resolve native Proxy Media; if generating with FFmpeg, preserve source **timecode** (`-map_metadata 0` / `-timecode`) and exact frame count.
   - Link proxies back to imported 4K originals inside Resolve (`LinkProxyMedia`) so playback uses proxies while mastering uses original 4K media.
6. Export lightweight 1080p review drafts to `Exports/Drafts/<date>/`.
   - **Conditional Compatibility Guard**: When `config.json` sets `resolve.use_quick_export_workaround: true` (recommended for Resolve 21.2.1 where scripting `AddRenderJob()` may crash), use `project.RenderWithQuickExport(...)` and poll `GetRenderWithQuickExportStatus()` until `JobStatus == "Render Complete"`.
7. Wait for user review and approval before Phase 2/3.

---

## Phase 2 (Optional): Stabilization Stage

- Optional via `scripts/eis_stabilize.py` (requires `opencv-python-headless` and `numpy`). Skip cleanly if disabled or not needed.
- **Highest-Quality-First Intermediates**: For 10-bit Log footage, avoid prematurely encoding intermediates to 8-bit lossy H.264; default to **`dnxhr_hqx`** (10-bit 4:2:2) or **`prores_422_hq`** (10-bit 4:2:2).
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

1. **Two-Node Log Restoration (Never Hardcode Single-Node CDL Across Lighting)**:
   - **Node 1 (CDL)**: Exposure and white balance only, tuned per lighting group for natural, consistent skin tones with no color cast.
   - **Node 2 (Transform)**: Resolve **CST (Color Space Transform)** or the camera vendor's official Log-to-Rec.709 LUT.
   - **Rec.709 Full-Range Note**: Convert 8-bit `yuvj420p` (Full Range) carefully to `yuv420p` (`-color_range tv`).
2. **Master Encoding** (`scripts/master_encode.py` reads `config.json` defaults and auto-selects verified hardware encoders):
   ```bash
   python scripts/master_encode.py \
     --input Export.mov \
     --output Exports/Masters/<date>/<category>/Final_4K.mp4 \
     --lighting day \
     --skip-existing
   ```
   - Gentle temporal denoise & subtle luma-only clarity (`unsharp` strength `0.25–0.35`) prevent ghosting and halos. On Resolve Studio, native GPU Noise Reduction is also available.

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
   Checks resolution, fps, codec, `yuv420p`, `bt709` + **`tv` color range**, bitrate, audio (`aac 48000 Hz 2ch`), **A/V sync diff (< 0.05s)**, and leftover `.mov` / temporary files.
2. Update `<label>_checklist.md` with verified final sizes and status.
3. Proactively ask the user whether to delete `Exports/Drafts/<date>/` to reclaim disk space.
