---
name: build
description: Implement a requested feature or fix with separate workers and independent verification against frozen acceptance criteria. Use when the user invokes Proofgate or asks for this evidence-gated workflow.
argument-hint: "[--quick|--standard|--deep] [--workers N] <task> | --resume"
---

# Proofgate

Task arguments: $ARGUMENTS

Claude Code paths: skill directory `${CLAUDE_SKILL_DIR}`, session ID `${CLAUDE_SESSION_ID}`.

Run from the target Git repository root. Accept a task with one optional mode and worker cap, or `--resume` by itself. For a missing task, conflicting flags or an invalid worker cap, show the invocation syntax before creating a run. Read [host setup](references/hosts.md) for gate and subagent commands. GATE below means the chosen Python launcher and the quoted absolute path to [gate.py](scripts/gate.py).

| Mode | Use for | Roles |
|---|---|---|
| `--quick` | Small, low-risk changes | Worker, verifier |
| `--standard` | Typical features and fixes | Planner, test designer, worker(s), verifier, judge, learner when useful |
| `--deep` | High-risk or broad changes | Standard roles plus reviewer |

Choose by scope and risk unless the user sets a mode. `--workers N` is a positive concurrency cap. Default to three in standard and deep. Quick uses one worker. Respect the host's limits. If it cannot launch a required agent, report the missing capability and mark the run BLOCKED if one has started.

## Prepare the run

1. Inspect repository instructions and `git status --short`. Preserve existing user changes. Read applicable lessons from `.claude/memory/engineering-lessons.md`. Launch required subagents within the user's scope. Keep the orchestrator responsible for coordination, integration and gate state.
2. For a new task, run `GATE init --mode <mode>` with the session option from the host setup if applicable. The output is the run directory (RUN). Write `RUN/requirement.md` with the request, assumptions and initial Git state. Record relevant baseline checks and failures in `RUN/baseline.md` before adding tests or implementation.
3. For `--resume`, run `GATE status` and read the saved requirement, plan, contract, findings and current diff. Resolve outstanding worker activity before continuing. In a RUNNING run, use `GATE resume` with the host's session option. Keep completed work and any frozen contract. Continue unfinished work, then rerun required verification and reviews. Resume clears the verdicts and requires fresh check evidence without spending a repair. For a terminal run, show the recorded result and reconstruct the report from evidence if needed. If a new task encounters an existing RUNNING run, report its path and leave its scope intact.
4. Plan and define acceptance criteria before implementation. In standard and deep, the planner writes `RUN/plan.md` and the test designer writes `RUN/acceptance-criteria.md`, identifies checks and prepares any needed contract tests. In quick mode, write the short plan and criteria yourself and reuse a focused regression check where it covers the change.
5. Freeze the criteria and relevant contract test files. Quote each command and path for the launcher shell. The stored commands must run in `cmd.exe` on native Windows or `/bin/sh` on Unix. Choose repeatable checks that leave the patch stable and use ignored locations for generated output.

   `GATE freeze --file "<RUN>/acceptance-criteria.md" --file "<test path>" --cmd "<required test command>"`

   Repeat `--cmd` and `--file` as needed. Pre-existing failures belong in the baseline. Use a narrower check when it still covers the requirement and disclose the gap. If required evidence is unavailable, report BLOCKED. If a frozen contract needs revision, explain the reason and get agreement before closing it as BLOCKED and starting a fresh run.

## Implement and verify

1. Assign each worker its objective, prerequisites and allowed files. Parallelize only independent tasks with disjoint file sets. Workers share the working tree. Wait for every worker and inspect staged, unstaged and new files before sending the integrated patch for verification. Keep the patch stable until completion.
2. Give the verifier the run path, gate command and scope of the patch. It runs `GATE run` for the frozen commands and inspects the actual changes. Save the verifier's findings in RUN and record `GATE verdict verify <PASS|FAIL|BLOCKED>`. Advance to review only after PASS.
3. In deep mode, get a read-only review and record `GATE verdict review <result>`. Once all preceding verdicts are PASS, in standard and deep give the judge the [evaluation rubric](references/evaluation-rubric.md) and record `GATE verdict judge <result>`. Save review and judge findings in RUN. If the patch changes while an agent is reviewing it, rerun checks and applicable reviews before recording PASS.
4. For an actionable FAIL, run `GATE repair` before editing. A repair starts a new round and clears the verdicts. Give a worker the failed criteria and evidence, then repeat verification and applicable reviews. The default limit is three repairs. For missing or stale evidence with an intact contract, repeat the checks and verdicts from step 2. For an unavailable prerequisite or exhausted repair limit, record `GATE verdict final BLOCKED` and explain the specific blocker.
5. Run `GATE complete` after all required PASS verdicts. If the gate refuses completion, use its reported reasons to resolve missing evidence, handle a changed contract or report BLOCKED. After exit 0, write `RUN/final-report.md` with changed files, agents, checks and exits, and unresolved gaps. In standard and deep, use the learner when the run produced a reusable lesson. Give it the [memory policy](references/memory-policy.md), then record any saved lessons in the report.

Use gate commands for state transitions. Keep mutating gate calls sequential and let only the orchestrator record verdicts. Keep credentials and sensitive data out of commands, check output, and run notes. Repository permissions and user approvals still govern dependencies, pushes, deployments and destructive actions.
