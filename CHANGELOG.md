# Changelog

All notable changes to **yuzon7-cut** (`resolve-ai-workflow-oss`) are documented in this file.

## [1.0.8] — 2026-12-30

### Improved
- **Distilled multi-cam & fancam pacing rules**: Added 6 concise universal rules in Phase 1 covering cut-with-a-reason, cut selection priority (obstruction -> sync -> framing -> color), 4-bar phrase rhythm, hard cuts with static framing, optional dual-length delivery (25–40s highlight + <3m full), and a 5-point visual mute-review checklist.

## [1.0.7] — 2026-12-30

### Improved
- **Real Resolve timelines only**: Phase 1 now prohibits cutting standalone rough drafts solely with FFmpeg so users can tweak edits directly in Resolve.
- **Mandatory timeline FPS read-back check**: Added explicit requirement to read back `timeline.GetSetting("timelineFrameRate")` after `useCustomSettings: "1"` to catch Resolve's `24 fps` default before appending clips.
- **Steady multi-cam pacing defaults**: Avoid gratuitous zoom pulses, target ~4–10s per shot, and group similar venue/lighting to prevent jarring flashes.
- **Tightened `SKILL.md` structure**: Reorganized Phases 0–4 cleanly with consistent numbering and zero redundant instructions.

## [1.0.6] — 2026-12-30

### Improved
- **DaVinci Resolve Proxy Media rules**: Added Phase 1 guidelines to store proxies under `Proxies/<label>/` (never OS temp dirs), preserve source timecode & exact frame count when using FFmpeg, and link proxies back to 4K originals in Resolve via `LinkProxyMedia`.

## [1.0.5] — 2026-12-30

### Fixed
- **Windows Node v26 `up` spawn failure**: Added `shell: process.platform === "win32"` when invoking `npx.cmd`, logged `res.error.message`, and changed fallback exit code from `res.status ?? 0` to `res.status ?? 1` so update failures are never silently masked as success.
- **Unified month-day label format**: `scan_media.py` report title now uses `1126` (matching CLI `<label>_checklist.md` and `<label>_scan.json` filenames).

## [1.0.4] — 2026-12-30

### Improved
- **Single human-readable checklist**: `npx yuzon7-cut <folder>` now writes machine JSON to `.yuzon7-cut/<label>_scan.json` and consolidates the technical table + visual analysis section into one `<label>_checklist.md` file (no more scattered `project_scan.json` / `project_checklist.md` / separate analysis files).
- **Smarter folder labels**: `scan_media.py` and `yuzon7-cut.js` now combine month+day directory names (e.g. `.../11/26` → `11-26` / `1126`) instead of displaying only `26`.

## [1.0.3] — 2026-12-30

### Improved
- **Mandatory MCP status report in Phase 0**: Updated `SKILL.md` and `AGENTS.md` to always run `doctor.py` and explicitly report **DaVinci Resolve MCP status**, **live Resolve connection / current project**, **verified GPU encoders**, and **thumbnail visual check** before asking the user to proceed to drafts.

## [1.0.2] — 2026-12-30

### Added & Fixed
- **Direct positional directory support**: `npx yuzon7-cut <folder>` now automatically runs bootstrap + Phase 0 read-only scan instead of failing with `Unknown command`.
- **Non-destructive skill installation during bootstrap**: Existing installed skills are no longer overwritten during normal `bootstrap` / `<folder>` runs (use `npx yuzon7-cut up` or `install-skill` to explicitly update).
- **`up` subcommand**: Added `npx yuzon7-cut up` to check npm for the latest release and refresh installed AI skills.

## [1.0.1] — 2026-12-30

### Fixed & Improved
- **`encoder.py` / `doctor.py` — Live 1-frame hardware encoder probe**: Added a fast synthetic 1-frame encode probe with timeout so systems lacking GPU drivers do not falsely select `h264_nvenc` / `h264_qsv` / `h264_amf`, gracefully falling back to `libx264`. Output now distinguishes **compiled** vs **verified** encoders.
- **`eis_stabilize.py` — Container & A/V sync hardening**: Changed trimmed intermediate container from `.mp4` to `.mov` to safely stream-copy ProRes / DNxHR / PCM tracks, preserved audio inside the same trimmed `.mov` during Pass 2 to eliminate keyframe-seek A/V drift, and relaxed `is_valid_output()` size threshold to `> 0` bytes paired with `ffprobe` duration check (`> 0.1s`).
- **`master_encode.py` — `config.json` integration**: Wired `encoding` defaults (`preferred_encoder`, `cq`, `maxrate`, `bufsize`, `gop`, `bframes`, `color_range`) with precedence `CLI flags > config.json > built-in defaults`, and relaxed `is_valid_video()` size check for short clips.
- **`profiles/camera_profiles.json` — HLG separation**: Removed `arib-std-b67` from `sony_slog3` to prevent misclassifying 10-bit HLG footage, and added a dedicated `hlg` profile.
- **`verify_outputs.py` — `color_range` validation**: Added `color_range` probing and flags non-`tv` outputs as `COLOR_RANGE(...)`.
- **Repository hygiene**: Added `.npmignore`, ignored `.firebase/` cache in `.gitignore`, and untracked `.firebase/`.

## [1.0.0] — 2026-12-30

### Added
- Cross-platform, Draft-First DaVinci Resolve + FFmpeg AI workflow (`AGENTS.md`, `SKILL.md`, `profiles/`, `examples/`).
- Zero-dependency `npx yuzon7-cut` CLI with zero-arg bootstrap wizard and DaVinci Resolve MCP auto-detection.
- Python 3 scripts: `resolve_env.py`, `encoder.py`, `doctor.py`, `scan_media.py`, `eis_stabilize.py`, `master_encode.py`, `verify_outputs.py`.
- Official Firebase Hosting website (`site/`).
