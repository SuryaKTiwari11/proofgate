#!/usr/bin/env python3
"""Proofgate completion gate. Standard library only. Run from the project root."""
import argparse, hashlib, json, os, subprocess, sys, time
from pathlib import Path

ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR") or ".").resolve()
BASE = ROOT / ".claude" / "proofgate"
MAX_REPAIRS = int(os.environ.get("PROOFGATE_MAX_REPAIRS", "3"))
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
    (d / "state.json").write_text(json.dumps(s, indent=2))


def digest(path):
    p = ROOT / path
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None


def evidence(d):
    f = d / "evidence.jsonl"
    return [json.loads(x) for x in f.read_text().splitlines()] if f.exists() else []


def problems(d, s):
    out = []
    if not s["commands"]:
        out.append("contract not frozen")
    for path, h in s["files"].items():
        if digest(path) != h:
            out.append(f"frozen file changed or missing: {path}")
    latest = {e["cmd"]: e for e in evidence(d) if e["round"] == s["repairs"]}
    for cmd in s["commands"]:
        if cmd not in latest:
            out.append(f"not run this round: {cmd}")
        elif latest[cmd]["exit"] != 0:
            out.append(f"failing (exit {latest[cmd]['exit']}): {cmd}")
    for name in NEEDED[s["mode"]]:
        if s["verdicts"].get(name) != "PASS":
            out.append(f"{name} verdict is not PASS")
    return out


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="action", required=True)
    p = sub.add_parser("init")
    p.add_argument("--mode", choices=NEEDED, default="standard")
    p.add_argument("--session", default="")
    p = sub.add_parser("freeze")
    p.add_argument("--cmd", action="append", required=True)
    p.add_argument("--file", action="append", required=True)
    p = sub.add_parser("run")
    p.add_argument("command", nargs="+")
    p = sub.add_parser("verdict")
    p.add_argument("name", choices=["verify", "review", "judge", "final"])
    p.add_argument("value", choices=["PASS", "FAIL", "BLOCKED"])
    for n in ("repair", "complete", "status", "hook"):
        sub.add_parser(n)
    a = ap.parse_args()

    if a.action == "hook":
        return hook()
    if a.action == "init":
        rid = time.strftime("%Y%m%d-%H%M%S") + f"-{os.getpid()}"
        d = BASE / "runs" / rid
        d.mkdir(parents=True)
        (BASE / ".gitignore").write_text("*\n")
        (BASE / "ACTIVE").write_text(rid)
        save(d, {"mode": a.mode, "session": a.session, "status": "RUNNING",
                 "repairs": 0, "commands": [], "files": {}, "verdicts": {}})
        print(d)
        return

    d, s = load()
    if a.action == "freeze":
        if s["commands"]:
            die("Contract already frozen.")
        missing = [f for f in a.file if digest(f) is None]
        if missing:
            die(f"Missing files: {missing}")
        s["commands"] = a.cmd
        s["files"] = {f: digest(f) for f in a.file}
    elif a.action == "run":
        cmd = " ".join(a.command)
        r = subprocess.run(cmd, shell=True, cwd=ROOT, capture_output=True,
                           text=True, errors="replace")
        tail = (r.stdout + r.stderr)[-4000:]
        with open(d / "evidence.jsonl", "a") as f:
            f.write(json.dumps({"cmd": cmd, "exit": r.returncode,
                                "round": s["repairs"], "tail": tail}) + "\n")
        print(tail + f"\n[exit {r.returncode}]")
        sys.exit(r.returncode)
    elif a.action == "verdict":
        if a.name == "final":
            if a.value != "BLOCKED":
                die("Only BLOCKED may be set as final; use complete to pass.")
            s["status"] = "BLOCKED"
        else:
            s["verdicts"][a.name] = a.value
    elif a.action == "repair":
        if s["repairs"] >= MAX_REPAIRS:
            die(f"Repair limit ({MAX_REPAIRS}) reached. Report BLOCKED.")
        s["repairs"] += 1
        s["verdicts"] = {}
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
        s = json.loads((d / "state.json").read_text())
    except Exception:
        return  # no run, or unreadable: never trap the session
    if data.get("stop_hook_active") or s["status"] != "RUNNING":
        return
    if s["session"] != data.get("session_id"):
        return
    print(json.dumps({"decision": "block", "reason":
        "Proofgate run is unfinished: " + "; ".join(problems(d, s) or ["run complete"])
        + ". Continue, or record 'verdict final BLOCKED' and explain. "
          "If you are waiting for the user or a background agent, say so and stop."}))


if __name__ == "__main__":
    main()
