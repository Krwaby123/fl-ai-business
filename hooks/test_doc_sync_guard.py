#!/usr/bin/env python3
"""Unit tests for hooks/doc_sync_guard.py."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import doc_sync_guard as hook


def _init_temp_git_repo(repo_root: Path) -> None:
    subprocess.run(
        ["git", "init", "-q"],
        cwd=str(repo_root),
        check=True,
        capture_output=True,
        text=True,
    )


def _create_docs_root(docs_root: Path, doc_mtime: float) -> tuple[Path, Path]:
    ledger = docs_root / "common" / "需求台账.md"
    ledger.parent.mkdir(parents=True, exist_ok=True)
    ledger.write_text("# 需求台账\n", encoding="utf-8")
    os.utime(ledger, (doc_mtime, doc_mtime))

    doc01 = docs_root / "需求记录" / "2026-12-demo" / "01-需求与设计.md"
    doc01.parent.mkdir(parents=True, exist_ok=True)
    doc01.write_text("# 示例需求\n", encoding="utf-8")
    os.utime(doc01, (doc_mtime, doc_mtime))
    return ledger, doc01


class DocSyncGuardTest(unittest.TestCase):
    def test_untracked_nested_directory_triggers_continue_in_real_git_repo(self) -> None:
        self.assertIsNotNone(shutil.which("git"), "git CLI is required for this test")
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            repo_root = base / "repo"
            docs_root = base / "docs"
            repo_root.mkdir()
            _init_temp_git_repo(repo_root)

            now = time.time()
            _create_docs_root(docs_root, doc_mtime=now - 600)

            src_file = repo_root / "src" / "main" / "java" / "com" / "example" / "newpkg" / "NewFeatureService.java"
            src_file.parent.mkdir(parents=True, exist_ok=True)
            src_file.write_text("public class NewFeatureService {}\n", encoding="utf-8")
            os.utime(src_file, (now, now))

            result = hook.evaluate(
                {"terminationReason": "NO_TOOL_CALL"},
                repo_root,
                now_ts=now,
                docs_root=docs_root,
            )
            self.assertEqual("continue", result["decision"])
            self.assertIn("NewFeatureService.java", result["reason"])
            self.assertIn("需求台账.md", result["reason"])

    def test_synced_docs_within_grace_window_returns_allow_in_real_git_repo(self) -> None:
        self.assertIsNotNone(shutil.which("git"), "git CLI is required for this test")
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            repo_root = base / "repo"
            docs_root = base / "docs"
            repo_root.mkdir()
            _init_temp_git_repo(repo_root)

            now = time.time()
            _create_docs_root(docs_root, doc_mtime=now)

            src_file = repo_root / "src" / "main" / "java" / "com" / "example" / "newpkg" / "NewFeatureService.java"
            src_file.parent.mkdir(parents=True, exist_ok=True)
            src_file.write_text("public class NewFeatureService {}\n", encoding="utf-8")
            os.utime(src_file, (now, now))

            result = hook.evaluate(
                {"terminationReason": "NO_TOOL_CALL"},
                repo_root,
                now_ts=now,
                docs_root=docs_root,
            )
            self.assertEqual({"decision": "allow"}, result)

    def test_git_status_uses_readonly_and_untracked_all_flags(self) -> None:
        fake_proc = subprocess.CompletedProcess(args=[], returncode=0, stdout="", stderr="")
        with mock.patch("doc_sync_guard.subprocess.run", return_value=fake_proc) as mock_run:
            hook.get_dirty_business_files(Path("."), time.time(), ("src/main/",), 1800)

        mock_run.assert_called_once()
        cmd = mock_run.call_args[0][0]
        self.assertEqual("git", cmd[0])
        self.assertIn("--no-optional-locks", cmd)
        self.assertIn("--untracked-files=all", cmd)
        self.assertIn("--porcelain", cmd)
        pairs = list(zip(cmd, cmd[1:]))
        self.assertIn(("-c", "core.quotepath=false"), pairs)
        self.assertIn(("-c", "diff.autoRefreshIndex=false"), pairs)
        self.assertIn(("-c", "core.fsmonitor=false"), pairs)

    def test_allow_paths_for_continuation_non_normal_stop_and_missing_docs_root(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo_root = Path(tmp)
            with mock.patch.object(hook, "load_config", side_effect=AssertionError("must short-circuit")):
                self.assertEqual(
                    {"decision": "allow"},
                    hook.evaluate({"continuationActive": True, "terminationReason": "NO_TOOL_CALL"}, repo_root),
                )
                self.assertEqual(
                    {"decision": "allow"},
                    hook.evaluate({"terminationReason": "USER_CANCELED"}, repo_root),
                )
            clean_env = {k: v for k, v in os.environ.items() if k != "AI_WORKFLOW_DOCS_ROOT"}
            with mock.patch.object(hook.os, "environ", clean_env):
                self.assertEqual(
                    {"decision": "allow"},
                    hook.evaluate({"terminationReason": "NO_TOOL_CALL"}, repo_root),
                )


if __name__ == "__main__":
    unittest.main()
