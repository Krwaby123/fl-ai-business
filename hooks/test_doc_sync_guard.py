#!/usr/bin/env python3
"""Unit tests for hooks/doc_sync_guard.py."""
from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stderr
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
            self.assertIn("事实未变可直接结束", result["reason"])
            self.assertNotIn("请立即", result["reason"])

    def test_two_requirements_use_separate_edit_times_and_only_suggest_matches(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            docs = root / "docs"
            now = time.time()
            _, first = _create_docs_root(docs, doc_mtime=now)
            first.write_text("OrderSync.java", encoding="utf-8")
            os.utime(first, (now - 500, now - 500))
            second = first.parent.parent / "other" / first.name
            second.parent.mkdir()
            second.write_text("NewFeature.java", encoding="utf-8")
            os.utime(second, (now - 600, now - 600))
            dirty = [("src/OrderSync.java", now - 550), ("src/NewFeature.java", now)]
            result = hook.evaluate({}, root, docs_root=docs, dirty_override=dirty)
            self.assertEqual("continue", result["decision"])
            self.assertNotIn(first.parent.name, result["reason"])
            self.assertIn("候选需求 [other]", result["reason"])
            self.assertIn("先核实归属", result["reason"])
            os.utime(second, (now, now))
            self.assertEqual({"decision": "allow"}, hook.evaluate({}, root, docs_root=docs, dirty_override=dirty))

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

    def test_root_sql_ddl_triggers_continue_and_excludes_test_and_scratch_sql(self) -> None:
        self.assertIsNotNone(shutil.which("git"), "git CLI is required for this test")
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            repo_root = base / "repo"
            docs_root = base / "docs"
            repo_root.mkdir()
            _init_temp_git_repo(repo_root)

            now = time.time()
            _create_docs_root(docs_root, doc_mtime=now - 600)

            test_sql = repo_root / "src" / "test" / "resources" / "fixture.sql"
            test_sql.parent.mkdir(parents=True, exist_ok=True)
            test_sql.write_text("select 1;\n", encoding="utf-8")
            os.utime(test_sql, (now, now))

            scratch_sql = repo_root / ".ai-scratch" / "probe.sql"
            scratch_sql.parent.mkdir(parents=True, exist_ok=True)
            scratch_sql.write_text("select 1;\n", encoding="utf-8")
            os.utime(scratch_sql, (now, now))

            self.assertEqual(
                {"decision": "allow"},
                hook.evaluate({"terminationReason": "NO_TOOL_CALL"}, repo_root, now_ts=now, docs_root=docs_root),
            )

            ddl_file = repo_root / "sql" / "01_create_order.sql"
            ddl_file.parent.mkdir(parents=True, exist_ok=True)
            ddl_file.write_text("create table if not exists T_ORDER (id bigint primary key);\n", encoding="utf-8")
            os.utime(ddl_file, (now, now))

            result = hook.evaluate({"terminationReason": "NO_TOOL_CALL"}, repo_root, now_ts=now, docs_root=docs_root)
            self.assertEqual("continue", result["decision"])
            self.assertIn("sql/01_create_order.sql", result["reason"])

    def test_extra_ignored_patterns_and_invalid_json_config_fail_open_with_warning(self) -> None:
        self.assertIsNotNone(shutil.which("git"), "git CLI is required for this test")
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            repo_root = base / "repo"
            docs_root = base / "docs"
            repo_root.mkdir()
            _init_temp_git_repo(repo_root)

            now = time.time()
            _create_docs_root(docs_root, doc_mtime=now - 600)

            cfg_file = repo_root / ".agents" / "doc_sync_guard.json"
            cfg_file.parent.mkdir(parents=True, exist_ok=True)
            cfg_file.write_text(
                json.dumps(
                    {
                        "docs_root": str(docs_root),
                        "extra_ignored_patterns": [r"(^|/)settings_local\.py$"],
                    }
                ),
                encoding="utf-8",
            )
            local_cfg = repo_root / "src" / "settings_local.py"
            local_cfg.parent.mkdir(parents=True, exist_ok=True)
            local_cfg.write_text("DEBUG = True\n", encoding="utf-8")
            os.utime(local_cfg, (now, now))

            clean_env = {k: v for k, v in os.environ.items() if k != "AI_WORKFLOW_DOCS_ROOT"}
            with mock.patch.object(hook.os, "environ", clean_env):
                self.assertEqual(
                    {"decision": "allow"},
                    hook.evaluate({"terminationReason": "NO_TOOL_CALL"}, repo_root, now_ts=now),
                )

                cfg_file.write_text("{invalid json", encoding="utf-8")
                err_buf = io.StringIO()
                with redirect_stderr(err_buf):
                    res = hook.evaluate({"terminationReason": "NO_TOOL_CALL"}, repo_root, now_ts=now)
                self.assertEqual({"decision": "allow"}, res)
                self.assertIn("Warning:", err_buf.getvalue())
                clean_env["AI_WORKFLOW_DOCS_ROOT"] = str(docs_root)
                with redirect_stderr(err_buf):
                    res = hook.evaluate({}, repo_root, now_ts=now)
                self.assertEqual("continue", res["decision"])


if __name__ == "__main__":
    unittest.main()
