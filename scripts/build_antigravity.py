#!/usr/bin/env python3
"""Build the native Antigravity package from Proofgate's canonical skill and agents."""

import argparse
import json
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "build"
AGY_SKILL = Path("skills/proofgate-build")
TOOLS = {
    "Read": "read_file",
    "Write": "write_file",
    "Edit": "edit_file",
    "Bash": "run_command",
}


def frontmatter(path):
    # Proofgate's source headers use a flat set of one-line fields.
    _, header, body = path.read_text(encoding="utf-8").split("---\n", 2)
    fields = dict(line.split(": ", 1) for line in header.splitlines())
    return fields, body


def package_files():
    claude = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
    manifest = {
        "$schema": "https://antigravity.google/schemas/v1/plugin.json",
        "name": claude["name"],
        "displayName": "Proofgate",
        "version": claude["version"],
        "description": "Plan, implement and independently verify software changes.",
        "license": claude["license"],
    }
    yield Path("plugin.json"), json.dumps(manifest, indent=2) + "\n"

    fields, body = frontmatter(SKILL / "SKILL.md")
    # The invocation text is already in the Antigravity prompt.
    body = body.replace("Task arguments: $ARGUMENTS\n\n", "")
    body = "\n".join(line for line in body.split("\n")
                     if not line.startswith("Claude Code paths:"))
    yield AGY_SKILL / "SKILL.md", (
        f"---\nname: {AGY_SKILL.name}\ndescription: {fields['description']}\n---\n{body}"
    )
    for path in sorted(SKILL.glob("references/*.md")) + sorted(SKILL.glob("scripts/*.py")):
        yield AGY_SKILL / path.relative_to(SKILL), path.read_text(encoding="utf-8")

    for path in sorted((ROOT / "agents").glob("*.md")):
        fields, body = frontmatter(path)
        role = "proofgate-" + fields["name"]
        claude_tools = fields["tools"].split(", ")
        # Use documented Antigravity tools. Agents can request file lists in their brief.
        tools = [TOOLS[name] for name in claude_tools if name not in {"Glob", "Grep"}]
        tools.append("send_message")
        header = [
            "---",
            f"name: {role}",
            f"description: {fields['description']}",
            "subagent: true",
            "mainAgent: false",
            "model: inherit",
            "tools:",
            *(f"  - {tool}" for tool in tools),
            "---",
        ]
        yield Path("agents") / f"{role}.md", (
            "\n".join(header) + "\n" + body
            + "\nSend your result to the parent agent when your assignment is complete.\n"
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "dist/proofgate-antigravity",
                        help="package directory (default: dist/proofgate-antigravity)")
    args = parser.parse_args()
    output = args.output.resolve()
    files = {path: content.encode("utf-8") for path, content in package_files()}
    if output.exists():
        existing_paths = {path.relative_to(output) for path in output.rglob("*")
                          if path.is_file()}
        if existing_paths == files.keys() and all(
            (output / path).read_bytes() == content for path, content in files.items()
        ):
            print(output)
            return
        parser.error(f"{output} already exists with different contents. Choose another --output.")

    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".proofgate-", dir=output.parent) as temp:
        package = Path(temp) / "package"
        for relative, content in files.items():
            path = package / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        package.rename(output)
    print(output)


if __name__ == "__main__":
    main()
