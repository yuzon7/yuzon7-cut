"""
Cross-platform DaVinci Resolve Scripting API & tool path resolver.
Supports Windows, macOS, and Linux with environment variable and config.json overrides.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any


def repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def load_config(config_path: str | Path | None = None) -> dict[str, Any]:
    candidates = []
    if config_path:
        candidates.append(Path(config_path))
    candidates.append(Path.cwd() / "config.json")
    candidates.append(repo_root() / "config.json")
    for cand in candidates:
        if cand.is_file():
            try:
                return json.loads(cand.read_text(encoding="utf-8-sig"))
            except Exception:
                return {}
    return {}


def default_resolve_paths(platform: str | None = None) -> tuple[Path, Path]:
    plat = platform or sys.platform
    if plat.startswith("win"):
        api = Path(r"C:\ProgramData\Blackmagic Design\DaVinci Resolve\Support\Developer\Scripting")
        lib = Path(r"C:\Program Files\Blackmagic Design\DaVinci Resolve\fusionscript.dll")
        return api, lib
    if plat == "darwin":
        api = Path("/Library/Application Support/Blackmagic Design/DaVinci Resolve/Developer/Scripting")
        lib = Path("/Applications/DaVinci Resolve/DaVinci Resolve.app/Contents/Libraries/Fusion/fusionscript.so")
        return api, lib
    # Linux default
    api = Path("/opt/resolve/Developer/Scripting")
    lib = Path("/opt/resolve/libs/Fusion/fusionscript.so")
    return api, lib


def get_resolve_paths(config: dict[str, Any] | None = None) -> dict[str, str]:
    cfg = config if config is not None else load_config()
    resolve_cfg = cfg.get("resolve") or {}
    def_api, def_lib = default_resolve_paths()

    api = (
        os.environ.get("RESOLVE_SCRIPT_API")
        or resolve_cfg.get("script_api_override")
        or str(def_api)
    )
    lib = (
        os.environ.get("RESOLVE_SCRIPT_LIB")
        or resolve_cfg.get("script_lib_override")
        or str(def_lib)
    )
    modules = str(Path(api) / "Modules")
    return {"api": api, "lib": lib, "modules": modules}


def configure_resolve_env(config: dict[str, Any] | None = None) -> dict[str, str]:
    paths = get_resolve_paths(config)
    os.environ["RESOLVE_SCRIPT_API"] = paths["api"]
    os.environ["RESOLVE_SCRIPT_LIB"] = paths["lib"]
    if paths["modules"] not in sys.path:
        sys.path.insert(0, paths["modules"])
    return paths


def connect_resolve(config: dict[str, Any] | None = None):
    configure_resolve_env(config)
    import DaVinciResolveScript as dvr  # type: ignore
    return dvr.scriptapp("Resolve")


def resolve_binary(name: str, explicit: str = "", config: dict[str, Any] | None = None) -> str:
    if explicit:
        return explicit
    cfg = config if config is not None else load_config()
    key = f"{name}_path"
    cand = cfg.get(key, "")
    if cand and Path(cand).is_file():
        return cand
    found = shutil.which(name)
    if found:
        return found
    return ""


def main() -> None:
    p = argparse.ArgumentParser(description="Inspect cross-platform DaVinci Resolve Scripting API paths")
    p.add_argument("--config", default="", help="Optional path to config.json")
    p.add_argument("--dry-run", action="store_true", help="Print detected paths without importing Resolve")
    p.add_argument("--skip-existing", action="store_true", help="No-op flag for CLI consistency")
    args = p.parse_args()

    cfg = load_config(args.config or None)
    paths = get_resolve_paths(cfg)
    info = {
        "platform": sys.platform,
        "api": paths["api"],
        "api_exists": Path(paths["api"]).exists(),
        "lib": paths["lib"],
        "lib_exists": Path(paths["lib"]).exists(),
        "modules": paths["modules"],
        "modules_exists": Path(paths["modules"]).exists(),
        "ffmpeg": resolve_binary("ffmpeg", config=cfg),
        "ffprobe": resolve_binary("ffprobe", config=cfg),
    }
    print(json.dumps(info, indent=2))
    if not args.dry_run and info["modules_exists"]:
        try:
            r = connect_resolve(cfg)
            print("Resolve live connection:", "CONNECTED" if r else "NOT_RUNNING_OR_FREE_LIMIT")
        except Exception as exc:
            print(f"Resolve live connection failed: {exc}")


if __name__ == "__main__":
    main()
