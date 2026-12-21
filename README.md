# Proofgate

Done means proven. A Claude Code plugin that takes one requirement and runs it through separate agents: plan, freeze tests, implement, verify, judge, learn.

## Install

    /plugin marketplace add YOUR_GITHUB_USERNAME/proofgate
    /plugin install proofgate@proofgate

Restart Claude Code (or run `/reload-plugins`). Needs Git and Python 3.
To remove it: `/plugin uninstall proofgate@proofgate`.

## Use

    /proofgate:build Implement a Redis-backed rate limiter for the auth API
    /proofgate:build --quick Fix the off-by-one in pagination
    /proofgate:build --deep --workers 2 Add refresh token rotation

## What is enforced, and what is not

Checked by `gate.py`: frozen criteria and tests are unchanged, every required command ran in the current round and exited 0, required verdicts are PASS, and repairs stop at 3 (`PROOFGATE_MAX_REPAIRS`).

Prompt-level only: which agents get launched, who records a verdict, worker file ownership, and read-only behavior of agents that have Bash. The orchestrator could bypass the gate, so review the diff yourself. The Stop hook nudges once per stop and never traps a session.

## Design choices

- Parallel workers share one tree and only run together on separate files. Git worktrees and Agent Teams are not used.
- One active run per project. Run state lives in `.claude/proofgate/` (git-ignored).
- Lessons live in `.claude/memory/engineering-lessons.md`.

## Status

Tested: gate script unit tests and plugin validation. Not yet tested: a live multi-agent run.

    python3 -m unittest discover -s tests

## Try it end to end

In a throwaway repo, ask for a small feature with `--standard` and check that separate agents appear, `evidence.jsonl` is written and a lesson is saved. Then break a test on purpose and confirm the repair loop stops at the limit.
