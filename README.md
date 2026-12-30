# Resolve AI Workflow

A cross-platform, AI-assistant-agnostic video editing workflow for **DaVinci Resolve** and **FFmpeg**.
Designed to work seamlessly with **Claude Code**, **Antigravity**, **Cursor**, **Codex**, and any agent that reads `AGENTS.md` or standard `SKILL.md` folders.

## Architecture

```text
resolve-ai-workflow-oss/
├── AGENTS.md                                # Universal AI assistant entry point
├── README.md                                # Documentation & setup guide
├── LICENSE                                  # MIT License
├── config.example.json                      # Local machine config template (copy to config.json)
├── profiles/
│   ├── camera_profiles.json                 # Extensible camera color profiles (Rec.709, Log3, S-Log3, Apple Log)
│   └── editing_presets.json                 # Output presets (vertical-shorts, horizontal-vlog, etc.)
├── examples/
│   └── vertical-event-preset/               # Optional anonymized preset for vertical multi-performer events
│       ├── README.md
│       └── members.example.json
└── skills/
    └── resolve-video-workflow/
        ├── SKILL.md                         # Core 5-phase Draft-First workflow specification
        └── scripts/                         # Cross-platform Python 3 CLI tools (Windows / macOS / Linux)
            ├── resolve_env.py               # Auto-detects DaVinci Resolve Scripting API paths
            ├── encoder.py                   # Auto-detects hardware encoders (NVENC / VideoToolbox / AMF / QSV / libx264)
            ├── doctor.py                    # Environment & Resolve health check
            ├── scan_media.py                # Read-only media scanner (color profile, rotation, VFR detection)
            ├── eis_stabilize.py             # Optional pure-2D EIS stabilizer (10-bit DNxHR HQX / ProRes 422 HQ)
            ├── master_encode.py             # Denoise, clarity & high-bitrate master encoding
            └── verify_outputs.py            # Automated QA verifier (video/audio specs, A/V sync, leftover files)
```

### Design Principles
- **Draft-First**: Build fast, lightweight 1080p review rough cuts before investing time in 4K stabilization or mastering.
- **Strictly Read-Only Sources**: Camera source folders are never modified, moved, or deleted.
- **MCP + CLI Separation**: DaVinci Resolve MCP (or Python Scripting API fallback) handles timeline/grading operations; cross-platform Python scripts handle scanning, encoding, and QA verification.
- **Hardware-Agnostic**: Automatically picks `h264_nvenc`, `h264_videotoolbox`, `h264_amf`, `h264_qsv`, or `libx264` fallback.

---

## DaVinci Resolve Free vs. Studio

| Capability | Resolve Free | Resolve Studio |
| :--- | :---: | :---: |
| External Python Scripting API | Limited / Disabled in some builds | Full support |
| 10-bit H.264 / H.265 (4:2:2) Hardware Decode | Not supported (transcode to DNxHR/ProRes first) | Full GPU support |
| 4K 60fps+ Timeline & Export | Up to 3840x2160 60fps | Unlimited (4K/8K/120fps) |
| GPU Temporal / Spatial Noise Reduction | Not available (use `master_encode.py` FFmpeg filter) | Native GPU NR available |
| Color Space Transform (CST) OFX | Available | Available |

---

## Quick Start (`npx yuzon7-cut`)

> Run directly with **`npx yuzon7-cut`** (once published to npm) or **`npx github:yuzon7/yuzon7-cut`** (for the private GitHub repo).

1. **Zero-arg bootstrap wizard** (auto-initializes workspace, installs skills for Claude Code & Antigravity, checks Python/FFmpeg/Resolve API/MCP status):
   ```bash
   npx github:yuzon7/yuzon7-cut
   ```
   Or bootstrap and immediately scan a read-only source folder:
   ```bash
   npx github:yuzon7/yuzon7-cut --source /path/to/camera-footage
   ```
2. **Individual commands**:
   ```bash
   npx github:yuzon7/yuzon7-cut doctor
   npx github:yuzon7/yuzon7-cut scan --source /path/to/camera-footage --markdown project_checklist.md
   npx github:yuzon7/yuzon7-cut stabilize --input clip.mp4 --output clip_eis.mov --skip-existing
   npx github:yuzon7/yuzon7-cut master --input clip.mov --output final.mp4 --lighting day --skip-existing
   npx github:yuzon7/yuzon7-cut verify --target ./Exports/Masters --report verify_report.md
   ```

---

## Installing the Skill in Your AI Assistant

### Claude Code
Copy or symlink `skills/resolve-video-workflow` into `~/.claude/skills/resolve-video-workflow` (or project `.claude/skills/`).

### Antigravity
Copy or symlink `skills/resolve-video-workflow` into `~/.gemini/config/skills/resolve-video-workflow`.

### Cursor / Codex / Other Agents
Open this repository as your workspace (agents automatically read `AGENTS.md`) or reference `skills/resolve-video-workflow/SKILL.md` in your system/project rules.

## License

MIT — see [LICENSE](./LICENSE).
