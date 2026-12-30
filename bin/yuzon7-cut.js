#!/usr/bin/env node
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const pkgRoot = path.resolve(__dirname, "..");
const scriptsDir = path.join(pkgRoot, "skills", "resolve-video-workflow", "scripts");
const skillSrc = path.join(pkgRoot, "skills", "resolve-video-workflow");

const PYTHON_COMMANDS = {
  doctor: "doctor.py",
  scan: "scan_media.py",
  stabilize: "eis_stabilize.py",
  master: "master_encode.py",
  verify: "verify_outputs.py",
  env: "resolve_env.py",
  encoder: "encoder.py",
};

function getPythonBinary() {
  for (const cand of process.platform === "win32" ? ["python", "py", "python3"] : ["python3", "python"]) {
    const res = spawnSync(cand, ["--version"], { stdio: "ignore" });
    if (res.status === 0) return cand;
  }
  console.error("Error: Python 3 not found in PATH.");
  process.exit(1);
}

function copyDir(src, dst) {
  fs.mkdirSync(dst, { recursive: true });
  for (const entry of fs.readdirSync(src, { withFileTypes: true })) {
    if (entry.name === "__pycache__" || entry.name.endsWith(".pyc")) continue;
    const from = path.join(src, entry.name);
    const to = path.join(dst, entry.name);
    if (entry.isDirectory()) copyDir(from, to);
    else fs.copyFileSync(from, to);
  }
}

function printHelp() {
  console.log(`yuzon7-cut — Cross-platform DaVinci Resolve + FFmpeg AI Workflow CLI

Usage:
  npx yuzon7-cut <command> [args...]

Commands:
  doctor [args...]              Check Python, FFmpeg/FFprobe, encoders, and Resolve API
  scan [args...]                Read-only media scan (color profile, rotation, VFR)
  stabilize [args...]           Optional pure-2D EIS stabilizer (10-bit DNxHR HQX / ProRes 422 HQ)
  master [args...]              Apply denoise/clarity and encode high-bitrate master MP4
  verify [args...]              Verify mastered MP4 outputs (specs, A/V sync, leftover files)
  env [args...]                 Inspect detected Resolve Scripting API & binary paths
  encoder [args...]             List available hardware H.264 encoders
  init [dir]                    Initialize a workspace with AGENTS.md, config.example.json & profiles/
  install-skill [target]        Install skill into AI assistant (claude | antigravity | all)
  --version, -v                 Show version
  --help, -h                    Show this help message

Examples:
  npx yuzon7-cut doctor
  npx yuzon7-cut scan --source ./footage --markdown ./checklist.md
  npx yuzon7-cut install-skill all
`);
}

function handleInit(targetArg) {
  const targetDir = path.resolve(targetArg || process.cwd());
  fs.mkdirSync(targetDir, { recursive: true });
  for (const file of ["AGENTS.md", "config.example.json"]) {
    const dst = path.join(targetDir, file);
    if (!fs.existsSync(dst)) {
      fs.copyFileSync(path.join(pkgRoot, file), dst);
      console.log(`Created: ${dst}`);
    } else {
      console.log(`Skipped (exists): ${dst}`);
    }
  }
  const profDst = path.join(targetDir, "profiles");
  copyDir(path.join(pkgRoot, "profiles"), profDst);
  console.log(`Synced:  ${profDst}`);
}

function handleInstallSkill(target = "all") {
  const home = os.homedir();
  const targets = {
    claude: path.join(home, ".claude", "skills", "resolve-video-workflow"),
    antigravity: path.join(home, ".gemini", "config", "skills", "resolve-video-workflow"),
  };
  const selected =
    target === "all" ? Object.entries(targets) : targets[target] ? [[target, targets[target]]] : null;

  if (!selected) {
    console.error(`Unknown target "${target}". Use: claude | antigravity | all`);
    process.exit(1);
  }
  for (const [name, dst] of selected) {
    copyDir(skillSrc, dst);
    console.log(`Installed skill for ${name}: ${dst}`);
  }
}

const [, , cmd, ...rest] = process.argv;

if (!cmd || cmd === "--help" || cmd === "-h") {
  printHelp();
  process.exit(0);
}
if (cmd === "--version" || cmd === "-v") {
  const pkg = JSON.parse(fs.readFileSync(path.join(pkgRoot, "package.json"), "utf8"));
  console.log(pkg.version);
  process.exit(0);
}
if (cmd === "init") {
  handleInit(rest[0]);
  process.exit(0);
}
if (cmd === "install-skill") {
  handleInstallSkill(rest[0] || "all");
  process.exit(0);
}
if (PYTHON_COMMANDS[cmd]) {
  const py = getPythonBinary();
  const scriptPath = path.join(scriptsDir, PYTHON_COMMANDS[cmd]);
  const res = spawnSync(py, [scriptPath, ...rest], { stdio: "inherit" });
  process.exit(res.status ?? 1);
}

console.error(`Unknown command: ${cmd}\n`);
printHelp();
process.exit(1);
