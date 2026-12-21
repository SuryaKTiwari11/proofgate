import json, os, subprocess, sys, tempfile, unittest
from pathlib import Path

GATE = Path(__file__).resolve().parents[1] / "skills/build/scripts/gate.py"


class GateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        subprocess.run(["git", "init", "-q", str(self.root)], check=True, capture_output=True)
        (self.root / "c.md").write_text("criteria")

    def gate(self, *args, stdin=""):
        env = {**os.environ, "CLAUDE_PROJECT_DIR": str(self.root)}
        return subprocess.run([sys.executable, str(GATE), *args], env=env,
                              input=stdin, capture_output=True, text=True)

    def start(self, check="exit 0"):
        self.gate("init", "--mode", "quick", "--session", "s1")
        self.gate("freeze", "--cmd", check, "--file", "c.md")

    def hook(self, session="s1", active=False):
        return self.gate("hook", stdin=json.dumps(
            {"session_id": session, "stop_hook_active": active})).stdout

    def test_needs_evidence_and_verdict(self):
        self.start()
        self.assertNotEqual(self.gate("complete").returncode, 0)
        self.gate("run", "--", "exit 0")
        self.gate("verdict", "verify", "PASS")
        self.assertEqual(self.gate("complete").returncode, 0)

    def test_failing_command_blocks(self):
        self.start("exit 3")
        self.assertEqual(self.gate("run", "--", "exit 3").returncode, 3)
        self.gate("verdict", "verify", "PASS")
        self.assertIn("failing", self.gate("complete").stderr)

    def test_unavailable_tool_blocks(self):
        self.start("no-such-tool-xyz")
        self.gate("run", "--", "no-such-tool-xyz")
        self.assertNotEqual(self.gate("complete").returncode, 0)

    def test_tampered_contract_blocks(self):
        self.start()
        (self.root / "c.md").write_text("weaker")
        self.assertIn("frozen file", self.gate("complete").stderr)

    def test_repair_limit_and_stale_evidence(self):
        self.start()
        self.gate("run", "--", "exit 0")
        for _ in range(3):
            self.assertEqual(self.gate("repair").returncode, 0)
        self.assertNotEqual(self.gate("repair").returncode, 0)
        self.assertIn("not run this round", self.gate("complete").stderr)

    def test_hook_scope(self):
        self.assertEqual(self.hook(), "")
        self.start()
        self.assertIn("block", self.hook())
        self.assertEqual(self.hook(session="other"), "")
        self.assertEqual(self.hook(active=True), "")
        self.gate("verdict", "final", "BLOCKED")
        self.assertEqual(self.hook(), "")

    def test_resume_preserves_contract_and_rebinds_hook(self):
        self.start()
        before = json.loads(self.gate("status").stdout)
        self.assertNotEqual(self.gate("init", "--mode", "deep").returncode, 0)
        self.assertEqual(self.gate("resume", "--session", "s2").returncode, 0)
        after = json.loads(self.gate("status").stdout)
        self.assertEqual(after["session"], "s2")
        for key in ("run", "mode", "status", "commands", "files", "repairs"):
            self.assertEqual(after[key], before[key])
        self.assertEqual(self.hook(), "")
        self.assertIn("block", self.hook(session="s2"))
        self.gate("verdict", "final", "BLOCKED")
        self.assertNotEqual(self.gate("resume").returncode, 0)
        self.assertEqual(self.gate("init").returncode, 0)

    def test_run_all_records_later_commands_after_failure(self):
        self.gate("init", "--mode", "quick")
        self.gate("freeze", "--cmd", "exit 3", "--cmd", "exit 0", "--file", "c.md")
        self.assertEqual(self.gate("run").returncode, 3)
        status = json.loads(self.gate("status").stdout)
        log = Path(status["run"]) / "evidence.jsonl"
        entries = [json.loads(line) for line in log.read_text().splitlines()]
        self.assertEqual([(entry["cmd"], entry["exit"]) for entry in entries
                          if entry["exit"] is not None],
                         [("exit 3", 3), ("exit 0", 0)])

    def test_complete_rejects_source_edits_after_verification(self):
        source = self.root / "source.py"
        source.write_text("value = 1\n")
        self.start()
        self.assertEqual(self.gate("run").returncode, 0)
        self.assertEqual(self.gate("verdict", "verify", "PASS").returncode, 0)
        source.write_text("value = 2\n")
        self.assertIn("working tree changed", self.gate("complete").stderr)
        self.assertEqual(self.gate("run").returncode, 0)
        self.assertIn("verify verdict", self.gate("complete").stderr)
        self.assertEqual(self.gate("verdict", "verify", "PASS").returncode, 0)
        self.assertEqual(self.gate("complete").returncode, 0)

    def test_resume_requires_current_evidence_without_using_a_repair(self):
        self.start()
        self.gate("run")
        self.gate("verdict", "verify", "PASS")
        self.gate("resume", "--session", "s2")
        self.assertNotEqual(self.gate("complete").returncode, 0)
        self.assertEqual(json.loads(self.gate("status").stdout)["repairs"], 0)
        self.gate("run")
        self.gate("verdict", "verify", "PASS")
        self.assertEqual(self.gate("complete").returncode, 0)

    def test_check_cannot_change_the_patch_and_still_pass(self):
        source = self.root / "source.py"
        source.write_text("value = 1\n")
        self.start("git add source.py")
        self.assertIn("changed during verification", self.gate("run").stderr)
        self.gate("verdict", "verify", "PASS")
        self.assertNotEqual(self.gate("complete").returncode, 0)
        self.assertEqual(self.gate("run").returncode, 0)
        self.gate("verdict", "verify", "PASS")
        self.assertEqual(self.gate("complete").returncode, 0)

    def test_new_commit_invalidates_checks_even_with_a_clean_diff(self):
        def commit(message):
            subprocess.run(["git", "-c", "user.name=Proofgate Test",
                            "-c", "user.email=proofgate@example.invalid",
                            "commit", "--quiet", "--allow-empty", "-m", message],
                           cwd=self.root, check=True, capture_output=True)

        commit("Before")
        self.start()
        self.gate("run")
        self.gate("verdict", "verify", "PASS")
        commit("After")
        self.assertIn("working tree changed", self.gate("complete").stderr)


if __name__ == "__main__":
    unittest.main()
