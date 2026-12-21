# Proofgate — Multi-Agent Coding Workflow for Claude Code and Antigravity CLI

Proofgate is a coding agent skill and plugin for **Claude Code** and **Google Antigravity CLI**. Describe a feature or bug fix in one prompt. Proofgate sets testable acceptance criteria, delegates implementation to coding subagents, and independently verifies the resulting Git patch before reporting it complete.

[Install and run](#quick-start) · [See the workflow](#how-proofgate-works) · [Inspect test evidence and resume a run](#evidence-and-resuming)

## Quick start

You need Git, Python 3.10 or later, and Claude Code or Antigravity CLI with subagents enabled. Make sure `python --version` reports Python 3.10 or later. For the Antigravity build command and manual checks, `python3` or `py -3` also works.

### Claude Code

Run these commands inside Claude Code.

```text
/plugin marketplace add SuryaKTiwari11/proofgate
/plugin install proofgate@proofgate
/reload-plugins
```

To try a local checkout from your target repository, start Claude Code with `claude --plugin-dir "/path/to/proofgate"`. For example, use `claude --plugin-dir "D:/proofgate"` on Windows. Start a task with the Proofgate command.

```text
/proofgate:build --quick Fix the off-by-one error on the last page
```

Remove the marketplace install with `/plugin uninstall proofgate@proofgate`. For a local checkout, omit `--plugin-dir` on the next launch. See the [Claude Code plugin reference](https://code.claude.com/docs/en/plugins/manifest-reference).

### Antigravity CLI

Clone or open the Proofgate checkout and run these commands from its root. The build creates a native Antigravity plugin from the same skill, gate and role prompts used by Claude Code.

```sh
python scripts/build_antigravity.py
agy plugin validate ./dist/proofgate-antigravity
agy plugin install ./dist/proofgate-antigravity
```

Start `agy` in your target repository and try the Proofgate command.

```text
/proofgate-build --quick Fix the off-by-one error on the last page
```

Use `agy plugin list --json` to confirm the installed skill. In a running session, use `/skills reload` or start a new one. Remove the plugin with `agy plugin uninstall proofgate`. When rebuilding after source changes, use a fresh directory with `--output`. The build preserves existing directories with different content. See the [Antigravity plugin guide](https://antigravity.google/docs/build-plugins/) and [CLI skill guide](https://antigravity.google/docs/skills/).

For a workspace-only copy, run `python scripts/build_antigravity.py --output "/path/to/project/.agents/plugins/proofgate"` from the Proofgate checkout, then start `agy` in that project. [Antigravity customization discovery](https://antigravity.google/docs/customization-discovery/).

## How Proofgate works

![Proofgate workflow showing an orchestrator delegating implementation to three workers, followed by independent verification, evaluation, a repair loop, and project memory](./flow.png)

1. **Define acceptance criteria.** Proofgate freezes the criteria, relevant test files, and required check commands before implementation starts.
2. **Delegate and verify.** Workers implement the change. A separate verifier runs the frozen checks against the integrated patch, with additional evaluation depending on the mode.
3. **Complete or repair.** The completion gate checks the evidence and verdicts for the current patch. Actionable failures go through a limited repair loop. Reusable lessons can carry into the next run.

<details>
<summary>Detailed completion and repair flow</summary>

```mermaid
flowchart TD
    accTitle: Proofgate engineering workflow
    accDescr: Workers implement against frozen criteria. A verifier and the required reviewers evaluate the result. Failure returns work for a bounded repair. Completion can produce lessons for future runs.
    Task["Your engineering request"] --> Plan["Orchestrator selects mode and plans"]
    Plan --> Contract["Freeze criteria, test files and check commands"]
    Contract --> Workers["Workers implement scoped tasks<br/>Independent tasks can run in parallel"]
    Workers --> Verify["Independent verifier checks the integrated patch"]
    Verify --> Evaluate["Required verdicts<br/>Judge in standard and deep · Reviewer in deep"]
    Evaluate --> Gate{"Completion gate"}
    Gate -->|Evidence and verdicts pass| Done["PASS · Final report"]
    Verify -.->|Actionable failure| Repair["Start next repair round"]
    Evaluate -.->|Actionable failure| Repair
    Repair -->|Attempts remain| Workers
    Repair -->|Limit reached| Blocked["BLOCKED · Explain what remains"]
    Gate -->|Required evidence unavailable| Blocked
    Done -.->|Reusable lesson| Memory["Project lessons"]
    Memory -.->|Future runs| Plan
```

</details>

<details>
<summary>What the gate represents</summary>

<p><img src="./image.png" width="240" alt="A child standing behind a safety gate across a doorway"></p>

The gate represents the decision to accept a verified patch or send it back for repair.

</details>

### Execution modes

| Mode | When to use it | How it runs |
| --- | --- | --- |
| `--quick` | Small, localized change | One worker and one independent verifier |
| `--standard` | Typical feature or bug fix | Planner, test designer, workers, verifier and judge. Learner when there is a reusable lesson. |
| `--deep` | High-risk or wide-ranging work | Standard workflow plus a separate code review |

Leave out the mode flag to let Proofgate choose. Add `--workers 2` to cap concurrent implementation workers at two. Standard and deep default to three. Workers share one working tree and run in parallel only on independent tasks with disjoint files.

## Evidence and resuming

- **Run files** live in `.claude/proofgate/runs/<id>/` on either host. Look there for the requirement, plan, acceptance criteria, `state.json`, `evidence.jsonl`, and final report. Each check entry records the command, round, exit code, and up to 4,000 characters from its output.
- **Resume** with `/proofgate:build --resume` or `/proofgate-build --resume` from the same repository. Resume keeps the contract and completed work, then requires fresh checks and verdicts. One run can be active per repository. Use `python "/path/to/proofgate/skills/build/scripts/gate.py" status` from that repository to see which checks or verdicts are missing.
- **Repair limits** default to three additional rounds. Set `PROOFGATE_MAX_REPAIRS` in the host environment to a non-negative integer. Each new round requires fresh checks and verdicts.
- **Project lessons** go in `.claude/memory/engineering-lessons.md` when the run yields a reusable finding. Future runs read applicable lessons while planning.

The Python gate checks frozen files and requires successful commands and PASS verdicts for the current Git patch. The patch fingerprint covers HEAD, staged and unstaged diffs, and unignored new files. Include ignored inputs that matter to acceptance as frozen files. Submodule internals and external service state need their own checks. Agent identity, file ownership and contract quality depend on the workflow and host permissions. Claude Code also has a session-scoped Stop reminder. Antigravity uses the explicit completion command in the skill.

## Validate a checkout

```sh
python -m unittest discover -s tests
claude plugin validate .
git diff --check
```

For a live smoke test, open a disposable repository with a runnable test suite. Ask for a small regression fix in standard mode, confirm that implementation and verification run in separate agents, and check the final report against `evidence.jsonl`. Live multi-agent execution on both hosts remains to be verified.
