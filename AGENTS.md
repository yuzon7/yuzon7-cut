# AGENTS.md — Universal AI Assistant Entry Point

This repository provides a cross-platform, Draft-First video editing workflow for **DaVinci Resolve** and **FFmpeg**.

## Startup Checklist
1. Read `skills/resolve-video-workflow/SKILL.md` for the full 5-phase workflow.
2. Load `config.json` if present (otherwise fall back to `config.example.json` defaults and system `PATH`).
3. Load camera color rules from `profiles/camera_profiles.json` and target output specs from `profiles/editing_presets.json`.
4. Run `python skills/resolve-video-workflow/scripts/doctor.py` when setting up a new machine or troubleshooting encoder/Resolve issues.

## Core Safety Rules
- **Source media directories are strictly read-only**: never modify, rename, move, or delete original camera files.
- **Never delete existing user files automatically**: always ask for explicit confirmation before cleaning up rough cuts or intermediate files.
- **Draft-First**: always produce lightweight rough cuts and wait for user review before running 4K stabilization or mastering.
- **Keep project state separate**: store dynamic per-project checklists in dedicated `<project>_checklist.md` files rather than editing static rule documents.
- **Mandatory MCP status report in Phase 0**: Always run `doctor.py` at the start of a project and explicitly report DaVinci Resolve MCP status (`DETECTED` / `NOT CONFIGURED`), live Resolve connection (with current project name), and verified encoders in your first Phase 0 summary—never skip silently.
- **Two-node Log color restoration**: never hardcode single-node CDL values across different lighting conditions. Use Node 1 (exposure/white balance CDL) + Node 2 (CST or official camera LUT), visually verified for natural, consistent skin tones.
