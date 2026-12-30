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

function runPython(scriptName, extraArgs = []) {
  const py = getPythonBinary();
  const scriptPath = path.join(scriptsDir, scriptName);
  const res = spawnSync(py, [scriptPath, ...extraArgs], { stdio: "inherit" });
  return res.status ?? 1;
}

function printHelp() {
  console.log(`yuzon7-cut — Cross-platform DaVinci Resolve + FFmpeg AI Workflow CLI

Usage:
  npx yuzon7-cut                     Run zero-arg bootstrap wizard (init + install-skill + doctor + MCP check)
  npx yuzon7-cut <dir>               Bootstrap (non-destructive) and immediately run Phase 0 read-only scan
  npx yuzon7-cut --source <dir>      Same as above with explicit flag
  npx yuzon7-cut <command> [args...]

Commands:
  up                            Check latest version on npm, refresh cached CLI & update installed skills
  bootstrap [--source <dir>]    Init workspace, install skills, check MCP & Resolve status, optional Phase 0 scan
  doctor [args...]              Check Python, FFmpeg/FFprobe, encoders, Resolve API & MCP status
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
`);
}

function handleInit(targetArg, createConfig = false) {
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
  if (createConfig) {
    const cfgDst = path.join(targetDir, "config.json");
    if (!fs.existsSync(cfgDst)) {
      fs.copyFileSync(path.join(pkgRoot, "config.example.json"), cfgDst);
      console.log(`Created: ${cfgDst}`);
    }
  }
  const profDst = path.join(targetDir, "profiles");
  copyDir(path.join(pkgRoot, "profiles"), profDst);
  console.log(`Synced:  ${profDst}`);
}

function handleInstallSkill(target = "all", overwrite = true) {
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
    if (!overwrite && fs.existsSync(dst)) {
      console.log(`Skipped existing skill for ${name}: ${dst} (use "npx yuzon7-cut up" to update)`);
      continue;
    }
    copyDir(skillSrc, dst);
    console.log(`Installed skill for ${name}: ${dst}`);
  }
}

function parseFlagValue(args, flagName) {
  const idx = args.indexOf(flagName);
  if (idx !== -1 && idx + 1 < args.length) return args[idx + 1];
  return "";
}

function handleBootstrap(args) {
  const sourceDir = parseFlagValue(args, "--source");
  const dryRun = args.includes("--dry-run");
  const skipInstall = args.includes("--skip-skill");
  const skipInit = args.includes("--skip-init");

  console.log("=== yuzon7-cut Bootstrap Wizard ===");
  if (dryRun) {
    console.log("[DRY-RUN] Would initialize workspace, install skills, and run doctor (+ MCP detection).");
    if (sourceDir) console.log(`[DRY-RUN] Would run Phase 0 scan on: ${sourceDir}`);
    process.exit(runPython("doctor.py", ["--dry-run"]));
  }

  if (!skipInit) {
    console.log("\n[1/3] Initializing workspace...");
    handleInit(process.cwd(), true);
  }
  if (!skipInstall) {
    console.log("\n[2/3] Ensuring skill is installed for Claude Code & Antigravity...");
    handleInstallSkill("all", false);
  }
  console.log("\n[3/3] Checking environment & DaVinci Resolve MCP status...");
  const doctorExit = runPython("doctor.py");

  if (sourceDir) {
    const resolvedSrc = path.resolve(sourceDir);
    const leaf = path.basename(resolvedSrc);
    const parent = path.basename(path.dirname(resolvedSrc));
    const label = /^\d{1,2}$/.test(leaf) && /^\d{1,2}$/.test(parent)
      ? `${parent.padStart(2, "0")}${leaf.padStart(2, "0")}`
      : leaf;
    const jsonOut = path.join(".yuzon7-cut", `${label}_scan.json`);
    const mdOut = `${label}_checklist.md`;
    console.log(`\n[Phase 0] Running read-only media scan on: ${sourceDir}`);
    const scanExit = runPython("scan_media.py", [
      "--source", sourceDir,
      "--output", jsonOut,
      "--markdown", mdOut,
    ]);
    process.exit(scanExit);
  }

  console.log("\nReady! Next step:");
  console.log("  Open this folder in Claude Code or Antigravity and say:");
  console.log("  \"Use resolve-video-workflow to scan <path-to-your-footage>\"");
  console.log("  Or run directly:");
  console.log("  npx yuzon7-cut scan --source <path-to-your-footage> --markdown project_checklist.md");
  process.exit(doctorExit);
}

async function handleUpdate() {
  const pkg = JSON.parse(fs.readFileSync(path.join(pkgRoot, "package.json"), "utf8"));
  const current = pkg.version;
  let latest = current;
  try {
    const res = await fetch("https://registry.npmjs.org/yuzon7-cut/latest");
    if (res.ok) {
      const data = await res.json();
      if (data && data.version) latest = data.version;
    }
  } catch (_) {}

  console.log(`Current version: v${current} | Latest on npm: v${latest}`);
  if (latest !== current) {
    console.log(`Updating to yuzon7-cut@${latest} and refreshing AI skills...`);
    const npxCmd = process.platform === "win32" ? "npx.cmd" : "npx";
    const res = spawnSync(npxCmd, ["--yes", "yuzon7-cut@latest", "install-skill", "all"], {
      stdio: "inherit",
      shell: process.platform === "win32",
    });
    if (res.error) {
      console.error(`Update failed: ${res.error.message}`);
      process.exit(1);
    }
    process.exit(res.status ?? 1);
  }
  console.log("Already on the latest version. Refreshing installed AI skills...");
  handleInstallSkill("all");
}

const [, , cmd, ...rest] = process.argv;

if (cmd === "up" || cmd === "update") {
  await handleUpdate();
  process.exit(0);
}

if (!cmd || cmd === "bootstrap" || cmd === "--source") {
  const allArgs = cmd ? [cmd, ...rest] : [];
  handleBootstrap(allArgs);
}
if (cmd && fs.existsSync(cmd) && fs.statSync(cmd).isDirectory()) {
  handleBootstrap(["--source", cmd, ...rest]);
}
if (cmd === "--help" || cmd === "-h") {
  printHelp();
  process.exit(0);
}
if (cmd === "--version" || cmd === "-v") {
  const pkg = JSON.parse(fs.readFileSync(path.join(pkgRoot, "package.json"), "utf8"));
  console.log(pkg.version);
  process.exit(0);
}
if (cmd === "init") {
  handleInit(rest[0], false);
  process.exit(0);
}
if (cmd === "install-skill") {
  handleInstallSkill(rest[0] || "all");
  process.exit(0);
}
if (PYTHON_COMMANDS[cmd]) {
  process.exit(runPython(PYTHON_COMMANDS[cmd], rest));
}

console.error(`Unknown command: ${cmd}\n`);
printHelp();
process.exit(1);
