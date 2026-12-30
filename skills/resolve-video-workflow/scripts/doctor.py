"""
Environment health check for Resolve AI Workflow.
Checks Python version, FFmpeg/FFprobe availability, hardware encoders, and DaVinci Resolve API status.
"""

from __future__ import annotations

import argparse
import json
import platform
import subprocess
import sys
from pathlib import Path

from encoder import detect_available_encoders, detect_compiled_encoders, select_encoder
from resolve_env import connect_resolve, get_resolve_paths, load_config, resolve_binary


def detect_resolve_mcp() -> dict[str, list[str]]:
    """
    Safely checks standard AI assistant MCP config files for any DaVinci Resolve MCP entry.
    Only inspects server names — never prints secrets, env vars, or command arguments.
    """
    home = Path.home()
    candidates = [
        Path.cwd() / ".mcp.json",
        home / ".claude.json",
        home / ".claude" / "settings.json",
        home / ".gemini" / "antigravity" / "mcp_config.json",
        home / ".gemini" / "config" / "mcp_config.json",
    ]
    found: dict[str, list[str]] = {}
    for cfg_file in candidates:
        if not cfg_file.is_file():
            continue
        try:
            data = json.loads(cfg_file.read_text(encoding="utf-8-sig"))
        except Exception:
            continue
        servers = data.get("mcpServers") or {}
        if not isinstance(servers, dict):
            continue
        matches = [
            name for name in servers.keys()
            if "resolve" in name.lower() or "davinci" in name.lower()
        ]
        if matches:
            found[str(cfg_file.name)] = matches
    return found


def get_first_line(cmd: list[str]) -> str:
    try:
        out = subprocess.check_output(cmd, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
        return (out.splitlines() or [""])[0].strip()
    except Exception as exc:
        return f"ERROR: {exc}"


def main() -> None:
    p = argparse.ArgumentParser(description="Check Python, FFmpeg, encoders, and DaVinci Resolve status")
    p.add_argument("--config", default="", help="Optional path to config.json")
    p.add_argument("--dry-run", action="store_true", help="Skip live Resolve connection check")
    p.add_argument("--skip-existing", action="store_true", help="No-op flag for CLI consistency")
    args = p.parse_args()

    cfg = load_config(args.config or None)
    ffmpeg = resolve_binary("ffmpeg", config=cfg)
    ffprobe = resolve_binary("ffprobe", config=cfg)
    rpaths = get_resolve_paths(cfg)

    print("=== Resolve AI Workflow Doctor ===")
    print(f"OS / Python : {platform.system()} {platform.release()} | Python {sys.version.split()[0]}")
    print(f"FFmpeg      : {ffmpeg or 'NOT FOUND'}")
    if ffmpeg:
        print(f"  Version   : {get_first_line([ffmpeg, '-version'])}")
    print(f"FFprobe     : {ffprobe or 'NOT FOUND'}")

    if ffmpeg:
        compiled = detect_compiled_encoders(ffmpeg)
        verified = detect_available_encoders(ffmpeg, probe=True)
        pref = (cfg.get("encoding") or {}).get("preferred_encoder", "auto")
        best = pref if (pref and pref != "auto" and pref in verified) else (verified[0] if verified else "libx264")
        print(f"Encoders    : compiled=[{', '.join(compiled) if compiled else 'NONE'}]")
        print(f"  Verified  : [{', '.join(verified) if verified else 'NONE'}] (selected: {best})")
    else:
        print("Encoders    : skipped (ffmpeg not found)")

    print(f"Resolve API : {rpaths['api']} (exists={Path(rpaths['api']).exists()})")
    print(f"Resolve Lib : {rpaths['lib']} (exists={Path(rpaths['lib']).exists()})")

    if args.dry_run:
        print("Resolve Live: SKIPPED (--dry-run)")
    elif Path(rpaths["modules"]).exists():
        try:
            r = connect_resolve(cfg)
            if r:
                pm = r.GetProjectManager()
                proj = pm.GetCurrentProject() if pm else None
                pname = proj.GetName() if proj else "(none open)"
                print(f"Resolve Live: CONNECTED (current project: {pname})")
            else:
                print("Resolve Live: NOT CONNECTED (Resolve not running, or Free edition scripting restricted)")
        except Exception as exc:
            print(f"Resolve Live: ERROR ({exc})")
    else:
        print("Resolve Live: Scripting modules directory not found")

    mcp_hits = detect_resolve_mcp()
    if mcp_hits:
        summary = "; ".join(f"{k}: {', '.join(v)}" for k, v in mcp_hits.items())
        print(f"Resolve MCP : DETECTED ({summary})")
    else:
        print("Resolve MCP : NOT CONFIGURED (will fall back to Resolve Python Scripting API / standalone FFmpeg CLI)")

    print("\nNote: DaVinci Resolve Free limits external scripting and 10-bit 4:2:2 H.264/HEVC decode.")
    print("      Use DaVinci Resolve Studio for full automation, or transcode 10-bit Log to DNxHR HQX / ProRes 422 HQ.")


if __name__ == "__main__":
    main()
