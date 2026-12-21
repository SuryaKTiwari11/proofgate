# Proofgate build prompt (condensed)

Paste into Claude Code to rebuild or extend this system.

Act as a senior software engineer and Claude Code expert. Build a reusable, installable multi-agent engineering workflow called Proofgate. First check the installed Claude Code version and current official docs for skills, subagents, plugins, hooks, worktrees and memory. Do not assume undocumented features. Create working files, not examples.

**Flow:** understand, inspect the repo, plan, freeze acceptance criteria and tests, implement, integrate, verify, review, judge, repair, learn, report.

**Agents:** the main session orchestrates. Separate subagents: planner, test designer (works before implementation), workers (at most 3 at once, no overlapping files), verifier (independent, never edits production code), reviewer (high-risk changes), judge (does it solve the user's problem?), learner.

**Modes:** quick (worker, verifier), standard (adds planning, test design, judge, learner), deep (adds code and security review). Choose by risk, allow override.

**Rules:**
- No completion without real command output and exit codes.
- Workers cannot change the criteria or tests that judge them.
- At most 3 repair rounds, then report BLOCKED with evidence.
- Keep run state on disk so work can resume.
- Save only short, evidence-backed project lessons. No secrets. Global changes need approval.
- Never push, deploy, run destructive commands or add dependencies without approval. Preserve uncommitted work.
- Say clearly which checks are enforced by code and which are only instructions.

**Rubric:** correctness 30, completeness 20, regression safety and tests 20, maintainability 15, security 10, performance 5. A score never overrides a failed mandatory criterion.

**Validate:** in a disposable repo, show a feature, a deliberate failure, detection, repair, a saved lesson being reused, a missing tool handled, and the repair limit stopping the run. Report what was not tested.
