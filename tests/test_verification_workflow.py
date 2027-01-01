"""Offline checks for the local verifier and release gates."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from scripts import verify


class SyncTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.source = Path(temp.name) / "upstream"
        self.clone = Path(temp.name) / "clone"
        self.source.mkdir()
        self.git("init", "-q", "-b", "main")
        self.first = self.commit(self.source, "first")
        self.git("clone", "-q", str(self.source), str(self.clone))
        self.sha = self.commit(self.source, "second")
        self.enterContext(patch.object(verify, "ROOT", self.clone))
        git = verify.git
        self.enterContext(patch.object(verify, "git", side_effect=lambda *args:
            "git@github.com:owner/project.git" if args == ("remote", "get-url", "origin") else git(*args)))

    def git(self, *args, cwd=None):
        return subprocess.check_output(["git", *args], cwd=cwd or self.source, text=True).strip()

    def commit(self, repo, text):
        (repo / "source").write_text(text, encoding="utf-8")
        self.git("add", "source", cwd=repo)
        self.git("-c", "user.name=fixture", "-c", "user.email=test@example.org",
                 "-c", "commit.gpgSign=false", "commit", "-qm", text, cwd=repo)
        return self.git("rev-parse", "HEAD", cwd=repo)

    def test_only_fast_forward_exact_remote_sha(self):
        with self.assertRaises(ValueError):
            verify.sync("main", self.first)
        self.assertEqual(verify.git("rev-parse", "HEAD"), self.first)
        verify.sync("main", self.sha)
        verify.sync("main", self.sha)
        self.assertEqual(verify.git("rev-parse", "HEAD"), self.sha)

    def test_dirty_and_diverged_are_preserved(self):
        (self.clone / "untracked").touch()
        with self.assertRaises(ValueError):
            verify.sync("main", self.sha)
        (self.clone / "untracked").unlink()
        local = self.commit(self.clone, "local")
        with self.assertRaises(ValueError):
            verify.sync("main", self.sha)
        self.assertEqual(verify.git("rev-parse", "HEAD"), local)

    def test_report_blocks_mixed_commits(self):
        paths = [self.clone / name for name in ("mac.json", "win.json")]
        for path, sha in zip(paths, (self.first, self.sha)):
            path.write_text(json.dumps(dict(sha=sha)), encoding="utf-8")
        with self.assertRaises(ValueError):
            verify.summarize(paths)


class ReportTests(unittest.TestCase):
    def test_failure_and_skips_are_visible(self):
        for fault, result in (("cargo", "failed"), ("skip", "incomplete"), ("", "passed")):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / "tests").mkdir()
                (root / "tests/test_example.py").touch()

                def simulate(command, **kwargs):
                    if "maturin" in command:
                        wheels = Path(command[-1])
                        wheels.mkdir()
                        (wheels / "example.whl").touch()
                    if fault == "skip" and "pytest" in command:
                        kwargs["stdout"].write(b"1 passed, 1 skipped in 0.1s\n")
                    return subprocess.CompletedProcess(command, int(fault == command[0]))

                sha = "a" * 40
                with patch.object(verify, "ROOT", root), patch.object(verify, "sync"), \
                     patch("platform.platform", return_value="test"), \
                     patch.object(verify, "git", return_value=sha), patch.object(verify, "check_tree"), \
                     patch.object(verify, "check_remote"), patch("tempfile.mkdtemp", return_value=tmp), \
                     patch("subprocess.run", side_effect=simulate), patch("builtins.print"):
                    self.assertEqual(verify.verify("main", sha), int(bool(fault)))
                    path = root / "report.json"
                    report = json.loads(path.read_text(encoding="utf-8"))
                    self.assertEqual(report["result"], result)
                    self.assertEqual(verify.summarize([path]), int(bool(fault)))
                    if fault == "cargo":
                        self.assertEqual(report["steps"][-1]["exit_code"], 1)
                    else:
                        self.assertEqual(report["steps"][-1]["command"][-1], "--selftest-plot")


@unittest.skipUnless(os.name == "posix" and shutil.which("shasum"), "bash release runner")
class ReleaseTests(unittest.TestCase):
    def simulate(self, fault):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            # No GitHub credentials or network. Unknown gh operations fail closed.
            (folder / "gh").write_text(r"""#!/bin/bash
set -eu
echo "$@" >> "$TMPDIR/requests"
case "$1 $2" in
  'api '*actions/runs/123)
    printf '.github/workflows/build-windows.yml\tworkflow_dispatch\tmain\t%s\tcompleted\tsuccess\t1\n' "$GITHUB_SHA";;
  'api '*ci.yml/runs*)
    printf '%s\tcompleted\t%s\n' "$GITHUB_SHA" "${CI_RESULT:-success}";;
  'api '*ref/heads/main) echo "$GITHUB_SHA";;
  'api '*ref/tags/*) printf 'commit\t%s\n' "${TAG_SHA:-$GITHUB_SHA}";;
  'run download')
    mkdir -p "$7"
    case "$5" in
      *linux*) printf linux > "$7/Apsis-linux-x86_64.tar.gz";;
      *windows) printf win > "$7/Apsis-portable.zip";;
      *arm64) printf mac > "$7/Apsis-macos-arm64.dmg";;
      *) exit 3;;
    esac;;
  'release create') cp "${10}" "${11}" "${12}" "$TMPDIR/";;
  'release download')
    mkdir -p "$5"
    cp "$TMPDIR"/*.tar.gz "$TMPDIR"/*.zip "$TMPDIR"/*.dmg "$5/"
    if [[ "$FAULT" == attachment ]]; then echo changed >> "$5/Apsis-portable.zip"; fi;;
  'release edit') ;;
  *) exit 2;;
esac
""", encoding="utf-8")
            (folder / "gh").chmod(0o755)
            env = dict(os.environ, TMPDIR=tmp, PATH=tmp + os.pathsep + os.environ["PATH"],
                       GITHUB_REF="refs/heads/main", GITHUB_REPOSITORY="fixture/test",
                       GITHUB_SERVER_URL="https://github.com", RUN_ID="123", TAG="v1.2.3",
                       GITHUB_SHA=verify.git("rev-parse", "HEAD"), FAULT=fault,
                       LINUX_SHA256=hashlib.sha256(b"linux").hexdigest(),
                       WINDOWS_SHA256=hashlib.sha256(b"win").hexdigest(),
                       MACOS_SHA256=hashlib.sha256(b"mac").hexdigest())
            if fault == "ci":
                env["CI_RESULT"] = "failure"
            if fault == "tag":
                env["TAG_SHA"] = "0" * 40
            if fault == "linux":
                env["LINUX_SHA256"] = "0" * 64
            if fault == "package":
                env["MACOS_SHA256"] = "0" * 64
            proc = subprocess.run(["bash", "scripts/publish_verified.sh"], env=env,
                                  cwd=verify.ROOT, text=True, capture_output=True)
            calls = (folder / "requests").read_text()
            return proc, calls

    def test_publish_only_verified_bytes(self):
        for fault in ("ci", "tag", "linux", "package", "attachment", ""):
            with self.subTest(fault=fault):
                proc, calls = self.simulate(fault)
                if fault:
                    self.assertNotEqual(proc.returncode, 0)
                    self.assertNotIn("release edit", calls)
                    if fault != "attachment":
                        self.assertNotIn("release create", calls)
                else:
                    self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                    self.assertIn("release edit v1.2.3 --verify-tag --draft=false", calls)
