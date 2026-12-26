import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ENTRYPOINT = Path(__file__).resolve().parents[1] / "entrypoint.sh"


class SourceModeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.workspace = self.root / "workspace"
        self.workspace.mkdir()
        (self.workspace / ".git").mkdir()
        (self.workspace / "source").mkdir()
        (self.workspace / "source" / "file.txt").write_text("workspace version")
        self.bin = self.root / "bin"
        self.bin.mkdir()
        fake_git = self.bin / "git"
        fake_git.write_text(
            "#!/bin/sh\n"
            "printf '%s\\n' \"$*\" >> \"$GIT_CALLS\"\n"
            "if [ \"$1\" = clone ]; then\n"
            "  for last do :; done\n"
            "  mkdir -p \"$last\"\n"
            "  if [ \"$last\" = repo ]; then\n"
            "    mkdir -p \"$last/source\"\n"
            "    printf 'cloned version' > \"$last/source/file.txt\"\n"
            "  fi\n"
            "fi\n"
        )
        fake_git.chmod(0o755)
        self.calls = self.root / "git-calls"
        self.env = {
            **os.environ,
            "PATH": f"{self.bin}:{os.environ['PATH']}",
            "TMPDIR": str(self.root),
            "GIT_CALLS": str(self.calls),
            "GITHUB_WORKSPACE": str(self.workspace),
            "GITHUB_REPOSITORY": "owner/source",
            "GITHUB_SHA": "abc123",
            "API_TOKEN_GITHUB": "test-token",
        }

    def run_action(self, mode):
        return subprocess.run(
            [
                "bash", str(ENTRYPOINT), "source/", "owner", "destination",
                "main", "target/", "", "test@example.com", "Update ORIGIN_COMMIT",
                mode,
            ],
            cwd=self.workspace,
            env=self.env,
            text=True,
            capture_output=True,
        )

    def test_checked_out_source_preserves_workspace_and_skips_source_clone(self):
        result = self.run_action("true")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.workspace / ".git").is_dir())
        calls = self.calls.read_text().splitlines()
        self.assertEqual(sum(call.startswith("clone ") for call in calls), 1)
        self.assertIn("owner/destination.git", "\n".join(calls))
        copied = list(self.root.glob("tmp*/target/source/file.txt"))
        self.assertEqual(len(copied), 1)
        self.assertEqual(copied[0].read_text(), "workspace version")

    def test_default_source_mode_still_clones_source(self):
        result = self.run_action("false")
        self.assertEqual(result.returncode, 0, result.stderr)
        calls = self.calls.read_text().splitlines()
        self.assertEqual(sum(call.startswith("clone ") for call in calls), 2)
        copied = list(self.root.glob("tmp*/target/source/file.txt"))
        self.assertEqual(len(copied), 1)
        self.assertEqual(copied[0].read_text(), "cloned version")

    def test_invalid_source_mode_fails(self):
        result = self.run_action("invalid")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Invalid use-checked-out-source", result.stderr)


if __name__ == "__main__":
    unittest.main()
