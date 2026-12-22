#!/usr/bin/env python3
"""Unit tests for scripts/agent_guard.py."""
from __future__ import annotations

import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import agent_guard as guard


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", *args],
        cwd=str(repo),
        check=True,
        capture_output=True,
        text=True,
    )


class AgentGuardTest(unittest.TestCase):
    def test_sql_ignores_drop_inside_comments_and_strings(self) -> None:
        sql = """
        -- 严禁含 DROP TABLE；存量库用增量脚本
        # drop table mysql_hash_comment;
        /* drop table foo; truncate table bar; */
        create table if not exists DEMO_TABLE (
            ID bigint not null,
            NAME varchar(64) comment 'it\\'s drop table literal',
            primary key (ID)
        );
        """
        findings = guard.check_sql_content("db/demo.sql", sql, strict=True)
        self.assertEqual([], findings)

    def test_sql_rejects_drop_truncate_bare_create_and_missing_pk(self) -> None:
        sql = """
        drop table if exists BAD_TABLE;
        create table BAD_TABLE (ID bigint);
        truncate table BAD_TABLE;
        """
        findings = guard.check_sql_content("db/bad.sql", sql, strict=True)
        msgs = [f.message for f in findings]
        self.assertEqual(4, len(findings))
        self.assertTrue(any("DROP TABLE" in m for m in msgs))
        self.assertTrue(any("CREATE TABLE IF NOT EXISTS" in m for m in msgs))
        self.assertTrue(any("TRUNCATE" in m for m in msgs))
        self.assertTrue(any("PRIMARY KEY" in m for m in msgs))

    def test_multiline_sql_preserves_lines_and_legacy_severity(self) -> None:
        sql = (
            "SELECT 'drop table ghost';\nDROP /* note */\n TABLE old;\n"
            "TRUNCATE\n TABLE t;\nCREATE\n TABLE t (id int primary key);\n"
            "CREATE TABLE\n IF /* note */ NOT EXISTS b(id int primary key);\n"
            "SELECT TRUNCATE (cost, 2) FROM t;"
        )
        legacy = {"db/old.sql"}
        for strict, expected in ((False, "WARN"), (True, "ERROR")):
            findings = guard.check_sql_content("db/old.sql", sql, strict, legacy, legacy)
            self.assertEqual(
                [(2, expected), (4, "ERROR"), (6, expected)],
                sorted((f.line, f.severity) for f in findings),
            )

    def test_quoted_identifiers_and_literals_do_not_hide_next_statement(self) -> None:
        sql = (
            'SELECT `drop table`, "a"";truncate t" FROM sample;\n'
            'TRUNCATE "orders";\n'
            'UPDATE `order;items` SET `where`=1;\n'
            'DELETE FROM orders WHERE id=2;'
        )
        findings = guard.check_sql_content("db/quoted.sql", sql, strict=True)
        self.assertEqual([("sql-ddl", 2), ("sql-dml", 3)], [(f.rule, f.line) for f in findings])

    def test_unfiltered_dml_warns_only_for_outer_statement(self) -> None:
        sql = (
            "\ufeffUPDATE t SET s = 'a; WHERE id=1';\n"
            "DELETE FROM t /* WHERE id=1 */;\n"
            "UPDATE t SET s = (SELECT s FROM b WHERE id=1);\n"
            "DELETE t FROM t JOIN b ON b.id=t.id;\n"
            "UPDATE t SET `where`=1;\n"
            "UPDATE t SET s=(SELECT s FROM b WHERE id=1)\n WHERE id=2;\n"
            "DELETE FROM t WHERE id=1; SELECT * FROM t FOR UPDATE;\n"
            "INSERT INTO t VALUES(1) ON DUPLICATE KEY UPDATE x=1;"
        )
        found = guard.check_sql_content("db/edit.sql", sql, strict=True)
        self.assertEqual([1, 2, 3, 4, 5], [f.line for f in found])
        self.assertTrue(all(f.rule == "sql-dml" and f.severity == "WARN" for f in found))

    def test_release_sql_outside_repo_and_project_below_build_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "build" / "project"
            root.mkdir(parents=True)
            release = Path(tmp) / "上线脚本.SQL"
            release.write_text("DROP\nTABLE bad;", encoding="utf-8")
            findings = guard.run_checks(root, "diff", explicit_files=[str(release)])
            self.assertEqual([("sql-ddl", "ERROR")], [(f.rule, f.severity) for f in findings])
            shutil.copy(release, root / "change.SQL")
            (root / "target").mkdir()
            shutil.copy(release, root / "target" / "generated.sql")
            self.assertEqual(["change.SQL"], [f.file for f in guard.run_checks(root, "repo")])

    def test_comment_hygiene_rejects_banned_patterns(self) -> None:
        lines = [
            (1, "// 冗余字段，便于排查"),
            (2, "// 需求二新增逻辑"),
            (3, "// 关联工单编号（DEMO_ORDER.ORDER_ID）"),
            (4, "// 计算当月有效告警天数"),
            (5, 'String url = "https://example.com/a";'),
        ]
        findings = guard.check_comment_lines("src/main/java/Demo.java", lines)
        self.assertEqual(3, len(findings))
        self.assertEqual([1, 2, 3], [f.line for f in findings])

    def test_protected_local_files_matcher(self) -> None:
        self.assertTrue(guard.is_protected_local_file("pom.xml"))
        self.assertTrue(guard.is_protected_local_file("src/main/java/com/example/Application.java"))
        self.assertTrue(guard.is_protected_local_file("src/main/resources/bootstrap.yml"))
        self.assertTrue(guard.is_protected_local_file("src/main/resources/application-dev.properties"))
        self.assertTrue(guard.is_protected_local_file("src/main/resources/logback-spring.xml"))
        self.assertFalse(guard.is_protected_local_file("src/main/java/com/example/DemoService.java"))

    def test_mojibake_detection(self) -> None:
        bad_bytes = b"\xff\xfeinvalid"
        self.assertEqual("ERROR", guard.check_mojibake_bytes("src/New.java", bad_bytes, False)[0].severity)
        fffd_bytes = "// broken \ufffd comment\n".encode("utf-8")
        self.assertEqual("ERROR", guard.check_mojibake_bytes("src/New.java", fffd_bytes, False)[0].severity)
        good_bytes = "// 正常中文注释\n".encode("utf-8")
        self.assertEqual([], guard.check_mojibake_bytes("src/New.java", good_bytes, False))

    def test_hygiene_flags_flaky_wallclock_assert_and_reflection(self) -> None:
        lines = [
            (10, "long t0 = System.nanoTime();"),
            (11, 'ReflectionTestUtils.setField(ctrl, "action", action);'),
            (12, "long elapsedMs = (System.nanoTime() - t0) / 1_000_000L;"),
            (13, "assertTrue(elapsedMs < 2000);"),
        ]
        findings = guard.check_test_hygiene("src/test/java/com/example/DemoTest.java", lines)
        self.assertEqual({"ERROR", "WARN"}, {f.severity for f in findings})

    def test_numeric_precision_flags_bigdecimal_double_ctor(self) -> None:
        lines = [
            (1, "BigDecimal bad = new BigDecimal(0.1);"),
            (2, 'BigDecimal ok = new BigDecimal("0.1");'),
        ]
        findings = guard.check_numeric_precision("src/main/java/Demo.java", lines)
        self.assertEqual(1, len(findings))
        self.assertEqual(1, findings[0].line)

    def test_new_business_class_requires_matching_unit_test(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src/test/java/com/example/action").mkdir(parents=True)
            (root / "src/test/java/com/example/action/GoodActionTest.java").write_text("class GoodActionTest {}", encoding="utf-8")
            findings = guard.check_new_business_classes_have_tests(
                root,
                [
                    "src/main/java/com/example/action/GoodAction.java",
                    "src/main/java/com/example/action/UntestedAction.java",
                ],
            )
            self.assertEqual(1, len(findings))
            self.assertIn("UntestedAction", findings[0].message)

    def test_doc_links_catches_missing_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "AGENTS.md").write_text("See `CLAUDE.md` and `README.md`.\n", encoding="utf-8")
            (root / "README.md").write_text("# Demo\n", encoding="utf-8")
            findings = guard.check_doc_links(root, [root / "AGENTS.md"])
            self.assertEqual(1, len(findings))
            self.assertIn("CLAUDE.md", findings[0].message)

    def test_contract_card_valid_allows_tables_and_enums(self) -> None:
        doc = """# 示例需求 —— 需求与设计

## 零、需求概览与硬边界

### 0.1 30秒人话契约卡（开工前必拍板）

- **目标、问题与不做边界（用自己的话复述，≤5 行）**：
  - 解决监控池漏报与误拦停问题，假设上游每日准时回填，本期不改历史归档逻辑。
- **核心表与状态枚举**：
  - `CSBN_TAG_MONITOR_POOL`：`STATUS` = `5` 正常 / `0` 异常 / `6` 已拦停
- **对象一生流转**：`正常 -> 扫描异常 -> 终检拦停 -> 手动补派`
- **绝不许破的 3 条业务底线**：
  1. 静态标签 `100` 永久豁免。

### 0.2 已拍板硬边界
- 取消延期功能；不改 `DemoMapper.xml` 与 `OrderServiceImpl` 存量查询。
"""
        self.assertEqual([], guard.check_contract_card("需求记录/demo/01-需求与设计.md", doc, strict=True))

    def test_contract_card_empty_01_rejected_even_when_02_non_empty(self) -> None:
        doc = """# 示例需求 —— 需求与设计

## 零、需求概览与硬边界

### 0.1 30秒人话契约卡

### 0.2 已拍板硬边界
- 取消延期功能。
"""
        findings = guard.check_contract_card("需求记录/demo/01-需求与设计.md", doc, strict=True)
        self.assertEqual(1, len(findings))
        self.assertEqual("ERROR", findings[0].severity)
        self.assertIn("empty", findings[0].message.lower())

    def test_contract_card_rejects_missing_bloat_and_code_leaks(self) -> None:
        missing = "# 需求\n\n## 一、整体流程\n无契约卡。\n"
        f_missing = guard.check_contract_card("需求记录/a/01-需求与设计.md", missing, strict=True)
        self.assertEqual(1, len(f_missing))
        self.assertEqual("ERROR", f_missing[0].severity)

        f_legacy = guard.check_contract_card(
            "需求记录/a/01-需求与设计.md",
            missing,
            strict=False,
            legacy_allowlist={"需求记录/a/01-需求与设计.md"},
        )
        self.assertEqual("WARN", f_legacy[0].severity)

        bloated_lines = "\n".join(f"- 条目 {i}" for i in range(1, 38))
        bloated_and_leaky = (
            "# 需求\n\n### 0.1 30秒人话契约卡\n"
            "- 用 `UserAuthServiceImpl` 和 `DemoMapper.xml` 处理\n"
            f"{bloated_lines}\n"
            "### 0.2 其他\n"
        )
        f_bad = guard.check_contract_card("需求记录/b/01-需求与设计.md", bloated_and_leaky, strict=True, max_lines=35)
        msgs = [f.message for f in f_bad]
        self.assertTrue(any("max 35" in m for m in msgs))
        self.assertTrue(any("UserAuthServiceImpl" in m for m in msgs))

    def test_stray_temp_files_flags_junk_without_false_positives(self) -> None:
        untracked = [
            "tmp.py",
            "scripts/temp_check.sql",
            "debug_run.bat",
            "scratch-note.txt",
            "src/main/java/Demo.java.bak",
            "foo.orig",
            ".ai-scratch/helper.py",
            "nested/.ai-scratch/notes.md",
            "tmp/check.py",
            "scratch_run/out.txt",
            # Legitimate files that must NOT trigger
            "templates/AGENTS.md",
            "templates/requirement/01-需求与设计.md",
            "src/main/java/com/example/TemplateEngine.java",
            "src/main/java/com/example/TemporalHelper.java",
            "src/main/java/com/example/DebugController.java",
        ]
        findings = guard.check_stray_temp_files(untracked)
        flagged = [f.file for f in findings]
        self.assertEqual(
            [
                "tmp.py",
                "scripts/temp_check.sql",
                "debug_run.bat",
                "scratch-note.txt",
                "src/main/java/Demo.java.bak",
                "foo.orig",
                ".ai-scratch/helper.py",
                "nested/.ai-scratch/notes.md",
                "tmp/check.py",
                "scratch_run/out.txt",
            ],
            flagged,
        )
        self.assertTrue(all(f.rule == "stray-temp-files" and f.severity == "ERROR" for f in findings))

    def test_python_comment_hygiene_ignores_double_slash_in_strings(self) -> None:
        lines = [
            (1, 'sample = "// 冗余字段，便于排查"'),
            (2, "# 冗余字段，便于排查"),
            (3, "ratio = total // 2"),
        ]
        findings = guard.check_comment_lines("scripts/demo.py", lines)
        self.assertEqual(1, len(findings))
        self.assertEqual(2, findings[0].line)

    def test_explicit_files_reports_error_on_missing_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            findings = guard.run_checks(root, mode="all", explicit_files=["not/exist/01-需求与设计.md"])
            self.assertEqual(1, len(findings))
            self.assertEqual("input-path", findings[0].rule)
            self.assertEqual("ERROR", findings[0].severity)

    def test_invalid_json_config_reports_config_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg = root / ".agents" / "agent_guard.json"
            cfg.parent.mkdir(parents=True)
            cfg.write_text("{broken json", encoding="utf-8")
            findings = guard.run_checks(root, mode="repo")
            self.assertTrue(any(f.rule == "config" and f.severity == "ERROR" for f in findings))

    def test_config_replaces_repo_settings_and_omission_preserves_them(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "code"
            local = root / ".agents/agent_guard.json"
            local.parent.mkdir(parents=True)
            (root / "old.sql").write_text("DROP TABLE old;", encoding="utf-8")
            external = Path(tmp) / "团队 配置.json"
            self.assertEqual(["ERROR"], [f.severity for f in guard.run_checks(root, "repo")])
            local.write_text('{"legacy_sql_drop_allowlist": ["old.sql"]}', encoding="utf-8")
            self.assertEqual(["WARN"], [f.severity for f in guard.run_checks(root, "repo")])
            external.write_text("{}", encoding="utf-8")
            findings = guard.run_checks(root, "repo", config_path=external)
            self.assertEqual([("sql-ddl", "ERROR")], [(f.rule, f.severity) for f in findings])
            local.write_text("{broken", encoding="utf-8")
            external.write_text('{"legacy_sql_drop_allowlist": ["old.sql"]}', encoding="utf-8")
            findings = guard.run_checks(root, "repo", config_path=external)
            self.assertEqual([("sql-ddl", "WARN")], [(f.rule, f.severity) for f in findings])

    def test_config_applies_to_explicit_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "code"
            root.mkdir()
            doc = Path(tmp) / "01-需求与设计.md"
            doc.write_text("## 30秒人话契约卡\n目标\n范围\n", encoding="utf-8")
            cfg = Path(tmp) / "agent_guard.json"
            cfg.write_text('{"contract_card_max_lines": 1}', encoding="utf-8")
            self.assertEqual([], guard.run_checks(root, "diff", [str(doc)]))
            findings = guard.run_checks(root, "diff", [str(doc)], config_path=cfg)
            self.assertEqual([("contract-card", "ERROR")], [(f.rule, f.severity) for f in findings])

    def test_cli_invalid_explicit_config_never_falls_back_even_with_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "code"
            local = root / ".agents/agent_guard.json"
            local.parent.mkdir(parents=True)
            local.write_text("{}", encoding="utf-8")
            (root / "ok.sql").write_text("SELECT 1;", encoding="utf-8")
            cfg = Path(tmp) / "agent_guard.json"
            for content in (None, "{broken", "[]", "null"):
                if content is not None:
                    cfg.write_text(content, encoding="utf-8")
                for args in (["--mode", "repo"], ["--files", "ok.sql"]):
                    with self.subTest(content=content, args=args), mock.patch("sys.stdout", io.StringIO()) as out:
                        rc = guard.main(["--repo", str(root), "--config", str(cfg), "--json", *args])
                        self.assertEqual(1, rc)
                        findings = json.loads(out.getvalue())["findings"]
                        self.assertEqual(
                            [("config", "ERROR", cfg.as_posix())],
                            [(f["rule"], f["severity"], f["file"]) for f in findings],
                        )

    def test_diff_mode_errors_on_non_git_directory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            findings = guard.run_checks(Path(tmp), mode="diff")
            self.assertTrue(any(f.rule == "git-status" and f.severity == "ERROR" for f in findings))

    def test_diff_mode_checks_unborn_head_staged_files_and_new_class_tests(self) -> None:
        self.assertIsNotNone(shutil.which("git"), "git CLI is required for this test")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _git(root, "init", "-q")
            java_file = root / "src/main/java/com/example/service/impl/OrderServiceImpl.java"
            java_file.parent.mkdir(parents=True)
            java_file.write_text(
                "public class OrderServiceImpl { BigDecimal x = new BigDecimal(0.1); }\n",
                encoding="utf-8",
            )
            _git(root, "add", "src/main/java/com/example/service/impl/OrderServiceImpl.java")

            findings = guard.run_checks(root, mode="diff")
            rules = {f.rule for f in findings}
            self.assertIn("numeric-precision", rules)
            self.assertIn("new-class-has-test", rules)

    def test_diff_mode_checks_staged_new_class_and_changed_doc_links_after_commit(self) -> None:
        self.assertIsNotNone(shutil.which("git"), "git CLI is required for this test")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _git(root, "init", "-q")
            _git(root, "config", "user.name", "Test")
            _git(root, "config", "user.email", "test@example.com")
            (root / "AGENTS.md").write_text("# AGENTS\n", encoding="utf-8")
            _git(root, "add", "AGENTS.md")
            _git(root, "commit", "-q", "-m", "init")

            (root / "AGENTS.md").write_text("See `scripts/missing.py`.\n", encoding="utf-8")
            action = root / "src/main/java/com/example/action/SyncAction.java"
            action.parent.mkdir(parents=True)
            action.write_text("public class SyncAction {}\n", encoding="utf-8")
            _git(root, "add", "src/main/java/com/example/action/SyncAction.java")

            findings = guard.run_checks(root, mode="diff")
            rules = {f.rule for f in findings}
            self.assertIn("new-class-has-test", rules)
            self.assertIn("doc-links", rules)

    def test_git_readonly_and_no_ext_diff_flags(self) -> None:
        fake_proc = subprocess.CompletedProcess(args=[], returncode=0, stdout="", stderr="")
        with mock.patch("agent_guard.subprocess.run", return_value=fake_proc) as mock_run:
            guard.run_checks(Path("."), mode="diff")

        cmds = [call.args[0] for call in mock_run.call_args_list]
        self.assertGreaterEqual(len(cmds), 5)
        diff_cmds = [cmd for cmd in cmds if "diff" in cmd]
        self.assertEqual(3, len(diff_cmds))
        for cmd in cmds:
            self.assertEqual("git", cmd[0])
            self.assertIn("--no-optional-locks", cmd)
            pairs = list(zip(cmd, cmd[1:]))
            self.assertIn(("-c", "core.quotepath=false"), pairs)
            self.assertIn(("-c", "diff.autoRefreshIndex=false"), pairs)
            self.assertIn(("-c", "core.fsmonitor=false"), pairs)
        for cmd in diff_cmds:
            self.assertIn("--no-ext-diff", cmd)
            self.assertIn("--no-textconv", cmd)

    def test_doc_links_deployed_business_repo_without_root_hooks_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "scripts").mkdir()
            (root / "scripts" / "agent_guard.py").write_text("# guard\n", encoding="utf-8")
            (root / ".agents" / "hooks").mkdir(parents=True)
            (root / ".agents" / "hooks" / "doc_sync_guard.py").write_text("# hook\n", encoding="utf-8")

            agents = root / "AGENTS.md"
            agents.write_text("规则已下沉到 `scripts/agent_guard.py` 与可选文档同步钩子。\n", encoding="utf-8")
            self.assertEqual([], guard.check_doc_links(root, [agents]))

            agents.write_text("规则已下沉到 `scripts/agent_guard.py` 与 `hooks/doc_sync_guard.py`。\n", encoding="utf-8")
            findings = guard.check_doc_links(root, [agents])
            self.assertEqual(1, len(findings))
            self.assertIn("hooks/doc_sync_guard.py", findings[0].message)


class BusinessTemplateBudgetTest(unittest.TestCase):
    """Enforce UTF-8 byte budget, key red lines, and deployed doc-links on templates/AGENTS.md."""

    TEMPLATE_BUDGET_BYTES = 2048

    @staticmethod
    def _deploy_common(source: Path, common: Path) -> None:
        common.mkdir(parents=True)
        for item in (source / "common").glob("*.md"):
            shutil.copyfile(item, common / item.name.replace(".template.md", ".md"))

    def test_docs_after_template_rename_and_release_copy(self) -> None:
        source = Path(__file__).resolve().parents[1]
        if not (source / "templates/AGENTS.md").is_file():
            self.skipTest("business templates not distributed to this project")
        with tempfile.TemporaryDirectory() as tmp:
            docs = Path(tmp) / "docs"
            common = docs / "common"
            self._deploy_common(source, common)
            release = docs / "发布批次" / "上线前发布批次规范.md"
            release.parent.mkdir()
            shutil.copyfile(source / "release" / release.name, release)
            for name in ("需求台账", "决策记录", "开发环境信息", "代码自检与上线前核查清单"):
                self.assertTrue((common / (name + ".md")).is_file(), name)
            for doc in (common / "需求开发通用流程.md", release):
                body = doc.read_text(encoding="utf-8")
                # Ignore example links inside the sample release package.
                prose = re.sub(r"```.*?```", "", body, flags=re.DOTALL)
                for target in re.findall(r"\]\(([^)]+)\)", prose):
                    self.assertTrue((doc.parent / target).exists(), f"{doc.name}: {target}")
                self.assertNotIn(".template.md", prose)

    def test_business_agents_template_budget_keywords_and_deployed_links(self) -> None:
        repo_root = Path(__file__).resolve().parents[1]
        tpl_path = repo_root / "templates" / "AGENTS.md"
        if not tpl_path.is_file():
            self.skipTest("templates/AGENTS.md not present in deployed business repo")

        text = tpl_path.read_text(encoding="utf-8").replace("\r\n", "\n")
        size = len(text.encode("utf-8"))
        self.assertLessEqual(size, self.TEMPLATE_BUDGET_BYTES, f"templates/AGENTS.md grew to {size} bytes")

        for required in (
            "只读",
            "DDL",
            "git commit",
            "ai-scratch",
            ".ai-scratch/",
            "git status --short",
            "30秒人话契约卡",
            "过旧文档梳理（永久不读）",
            "safe_diff.py",
            "multi-agent.md",
            "scripts/agent_guard.py",
            "需求开发通用流程.md",
            "关闭待确认项前通读",
            "其余按需",
        ):
            self.assertIn(required, text, f"templates/AGENTS.md missing required guardrail '{required}'")

        with tempfile.TemporaryDirectory() as tmp:
            code = Path(tmp) / "code"
            code.mkdir()
            _git(code, "init", "-q")
            docs = Path(tmp) / "docs"
            self._deploy_common(repo_root, docs / "common")
            rules = docs / "AGENTS.md"
            rules.write_text(text, encoding="utf-8")
            self.assertEqual([], guard.check_doc_links(docs, [rules]))
            self.assertIn('"<fl-ai-business>/scripts/agent_guard.py" --repo .', text)
            cfg = docs / "common/agent_guard.json"
            cfg.write_text('{"stray_temp_patterns": ["^sample[.]txt$"]}', encoding="utf-8")
            (code / "sample.txt").write_text("demo", encoding="utf-8")
            cmd = [sys.executable, "-B", "-X", "utf8", guard.__file__, "--repo", str(code), "--mode", "diff"]
            for args, expected in (([], 0), (["--config", str(cfg)], 1)):
                result = subprocess.run(cmd + args, cwd=docs, capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(expected, result.returncode, result.stdout + result.stderr)
                if args:
                    self.assertIn("[ERROR] stray-temp-files sample.txt", result.stdout)
            self.assertEqual({".git", "sample.txt"}, {item.name for item in code.iterdir()})


if __name__ == "__main__":
    unittest.main()
