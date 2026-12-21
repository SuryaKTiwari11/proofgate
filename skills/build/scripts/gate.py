#!/usr/bin/env python3
"""Proofgate completion gate. Standard library only. Run from the project root."""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR") or ".").resolve()
BASE = ROOT / ".claude" / "proofgate"
NEEDED = {"quick": ["verify"], "standard": ["verify", "judge"],
          "deep": ["verify", "review", "judge"]}


def die(msg, code=1):
    print(msg, file=sys.stderr)
    sys.exit(code)


def run_dir():
    try:
        return BASE / "runs" / (BASE / "ACTIVE").read_text().strip()
    except OSError:
        return None


def load():
    d = run_dir()
    if not d or not (d / "state.json").exists():
        die("No active run. Use init first.")
    return d, json.loads((d / "state.json").read_text())


def save(d, s):
    write_atomic(d / "state.json", json.dumps(s, indent=2))


def write_atomic(path, content):
    stream = tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8",
                                         delete=False)
    temporary = Path(stream.name)
    try:
        with stream:
            stream.write(content)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def digest(path):
    p = ROOT / path
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None


def evidence(d):
    f = d / "evidence.jsonl"
    return [json.loads(x) for x in f.read_text().splitlines()] if f.exists() else []


def patch_fingerprint():
    """Hash the staged and unstaged diffs and the contents of unignored new files."""
    pathspec = [".", ":(exclude).claude/proofgate"]

    def git(*args):
        result = subprocess.run(["git", *args, "--", *pathspec], cwd=ROOT,
                                capture_output=True)
        if result.returncode:
            message = result.stderr.decode(errors="replace").strip()
            raise ValueError(f"Cannot read the Git patch: {message}")
        return result.stdout

    fingerprint = hashlib.sha256()
    head = subprocess.run(["git", "rev-parse", "--verify", "--quiet", "HEAD"], cwd=ROOT,
                          capture_output=True)
    if head.returncode not in (0, 1):
        raise ValueError(head.stderr.decode(errors="replace").strip())
    fingerprint.update(hashlib.sha256(head.stdout).digest())
    diff_flags = ("--no-ext-diff", "--no-textconv", "--binary", "--ignore-submodules=none")
    for options in (("--cached",), ()):
        fingerprint.update(hashlib.sha256(git("diff", *diff_flags, *options)).digest())
    for name in sorted(git("ls-files", "--others", "--exclude-standard", "-z").split(b"\0")):
        if not name:
            continue
        path = ROOT / os.fsdecode(name)
        fingerprint.update(hashlib.sha256(name).digest())
        if path.is_symlink():
            fingerprint.update(b"L" + hashlib.sha256(os.fsencode(os.readlink(path))).digest())
        elif path.is_file():
            with path.open("rb") as stream:
                content = hashlib.sha256()
                for block in iter(lambda: stream.read(1024 * 1024), b""):
                    content.update(block)
            fingerprint.update(b"F" + content.digest())
        else:
            raise ValueError(f"Cannot fingerprint {path}. Keep the working tree stable during checks.")
    return fingerprint.hexdigest()


def problems(d, s):
    out = []
    if not s["commands"]:
        out.append("contract not frozen")
    for path, h in s["files"].items():
        if digest(path) != h:
            out.append(f"frozen file changed or missing: {path}")
    latest = {entry["cmd"]: entry for entry in evidence(d)
              if entry["round"] == s["repairs"]
              and entry.get("verification", 0) == s.get("verification", 0)}
    patch = patch_fingerprint() if s["commands"] else None
    for cmd in s["commands"]:
        if cmd not in latest:
            out.append(f"not run this round: {cmd}")
        elif latest[cmd]["exit"] is None:
            out.append(f"check interrupted: {cmd}")
        elif latest[cmd].get("patch") != patch:
            out.append(f"working tree changed or evidence has no patch snapshot: {cmd}")
        elif latest[cmd]["exit"] != 0:
            out.append(f"failing (exit {latest[cmd]['exit']}): {cmd}")
    for name in NEEDED[s["mode"]]:
        if s["verdicts"].get(name) != "PASS" or s.get("verdict_patches", {}).get(name) != patch:
            out.append(f"{name} verdict needs PASS for the current patch")
    return out


def run_check(command):
    result = subprocess.run(command, shell=True, cwd=ROOT, capture_output=True,
                            text=True, errors="replace")
    tail = (result.stdout + result.stderr)[-4000:]
    print(f"{command}\n{tail}\n[exit {result.returncode}]", flush=True)
    return {"cmd": command, "exit": result.returncode, "tail": tail}


def append_evidence(d, state, entries, patch=None):
    with (d / "evidence.jsonl").open("a", encoding="utf-8") as stream:
        for entry in entries:
            stream.write(json.dumps({**entry, "round": state["repairs"], "patch": patch,
                                     "verification": state.get("verification", 0)}) + "\n")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="action", required=True)
    p = sub.add_parser("init")
    p.add_argument("--mode", choices=NEEDED, default="standard")
    p.add_argument("--session", default="")
    p = sub.add_parser("resume")
    p.add_argument("--session", default="")
    p = sub.add_parser("freeze")
    p.add_argument("--cmd", action="append", required=True)
    p.add_argument("--file", action="append", required=True)
    p = sub.add_parser("run")
    p.add_argument("command", nargs="*", help="omit to run every frozen command")
    p = sub.add_parser("verdict")
    p.add_argument("name", choices=["verify", "review", "judge", "final"])
    p.add_argument("value", choices=["PASS", "FAIL", "BLOCKED"])
    for n in ("repair", "complete", "status", "hook"):
        sub.add_parser(n)
    a = ap.parse_args()

    if a.action == "hook":
        return hook()
    if a.action == "init":
        repository = subprocess.run(["git", "rev-parse", "--show-prefix"], cwd=ROOT,
                                    capture_output=True)
        if repository.returncode or repository.stdout.strip():
            die("Run init from the root of a Git working tree.")
        active = run_dir()
        if active and (active / "state.json").is_file():
            _, state = load()
            if state["status"] == "RUNNING":
                die(f"An unfinished run already exists at {active}. Use status or resume.")
        rid = time.strftime("%Y%m%d-%H%M%S") + f"-{os.getpid()}"
        d = BASE / "runs" / rid
        d.mkdir(parents=True)
        ignore = BASE / ".gitignore"
        if not ignore.exists():
            ignore.write_text("*\n")
        save(d, {"mode": a.mode, "session": a.session, "status": "RUNNING",
                 "repairs": 0, "commands": [], "files": {}, "verdicts": {}})
        write_atomic(BASE / "ACTIVE", rid)
        print(d)
        return

    d, s = load()
    if a.action == "status":
        print(json.dumps({"run": str(d), **s, "problems": problems(d, s)}, indent=2))
        return
    if s["status"] != "RUNNING":
        die(f"Run is {s['status']}. Use status to inspect it or init to start a new run.")

    if a.action == "resume":
        s["session"] = a.session
        s["verification"] = s.get("verification", 0) + 1
        s["verdicts"] = {}
        s["verdict_patches"] = {}
        save(d, s)
        print(d)
        return
    elif a.action == "freeze":
        if s["commands"]:
            die("Contract already frozen.")
        if any(not command.strip() for command in a.cmd):
            die("Frozen commands must not be empty.")
        missing = [f for f in a.file if digest(f) is None]
        if missing:
            die(f"Missing files: {missing}")
        s["commands"] = a.cmd
        s["files"] = {f: digest(f) for f in a.file}
    elif a.action == "run":
        commands = [" ".join(a.command)] if a.command else s["commands"]
        if not commands:
            die("No frozen commands. Use freeze first.")
        before = patch_fingerprint()
        append_evidence(d, s, ({"cmd": command, "exit": None} for command in commands))
        results = [run_check(command) for command in commands]
        stable = before == patch_fingerprint()
        append_evidence(d, s, results, before if stable else None)
        if not stable:
            die("Working tree changed during verification. Review the changes and rerun checks.")
        return next((entry["exit"] for entry in results if entry["exit"]), 0)
    elif a.action == "verdict":
        if a.name == "final":
            if a.value != "BLOCKED":
                die("Only BLOCKED may be set as final; use complete to pass.")
            s["status"] = "BLOCKED"
        else:
            if a.value == "PASS":
                s.setdefault("verdict_patches", {})[a.name] = patch_fingerprint()
            s["verdicts"][a.name] = a.value
    elif a.action == "repair":
        try:
            limit = int(os.environ.get("PROOFGATE_MAX_REPAIRS", "3"))
            if limit < 0:
                raise ValueError
        except ValueError:
            die("PROOFGATE_MAX_REPAIRS must be a non-negative integer.")
        if s["repairs"] >= limit:
            die(f"Repair limit ({limit}) reached. Report BLOCKED.")
        s["repairs"] += 1
        s["verdicts"] = {}
        s["verdict_patches"] = {}
    elif a.action == "complete":
        found = problems(d, s)
        if found:
            die("NOT COMPLETE:\n- " + "\n- ".join(found))
        s["status"] = "PASS"
    save(d, s)
    print(json.dumps({k: s[k] for k in ("mode", "status", "repairs", "verdicts")}))


def hook():
    """Stop hook: block once if this session's run is still unfinished."""
    try:
        data = json.load(sys.stdin)
        d = run_dir()
        if not isinstance(data, dict) or not d or data.get("stop_hook_active"):
            return
        s = json.loads((d / "state.json").read_text())
        if not s["session"] or s["status"] != "RUNNING" or s["session"] != data.get("session_id"):
            return
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return
    print(json.dumps({"decision": "block", "reason":
        "Proofgate run is unfinished. Use gate.py status to inspect it. "
          "Continue, or record 'verdict final BLOCKED' and explain. "
          "If you are waiting for the user or a background agent, say so and stop."}))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError) as error:
        die(str(error))
