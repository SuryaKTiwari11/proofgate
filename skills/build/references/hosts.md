# Host setup

Use a Python 3 launcher on PATH. Use a quoted absolute path to the bundled gate script in every command and give that same command to the verifier. Run checks from the target repository root, including when the skill itself lives in a separate plugin directory.

| | Claude Code | Antigravity CLI |
|---|---|---|
| Skill directory | Use the expanded path in the loaded skill. | Resolve `scripts/gate.py` relative to the loaded `SKILL.md`. For a default profile install, the skill directory is `~/.gemini/config/plugins/proofgate/skills/proofgate-build/`. |
| Gate session option | Add `--session "${CLAUDE_SESSION_ID}"` to `init` and `resume` using the session ID expanded by Claude Code. | Omit `--session`. |
| Delegation | Use the Agent tool with `proofgate:<role>` and the current workspace. If it starts agents in the background, wait for their results before advancing. | Use `invoke_subagent` with `proofgate-<role>` and the inherited workspace. Wait for the result message before advancing. |

Give each agent the repository root, the absolute run path, its assignment and relevant file or reference paths. A subagent starts without the parent conversation history. Keep launches with the orchestrator. In Antigravity, a background subagent sends its result to the parent on completion.
