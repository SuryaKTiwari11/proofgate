import json, os, subprocess, sys, tempfile, unittest
from pathlib import Path

GATE = Path(__file__).resolve().parents[1] / "skills/build/scripts/gate.py"


class GateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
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


if __name__ == "__main__":
    unittest.main()
