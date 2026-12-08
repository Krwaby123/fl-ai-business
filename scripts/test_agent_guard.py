#!/usr/bin/env python3
"""Unit tests for scripts/agent_guard.py."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import agent_guard as guard


class AgentGuardTest(unittest.TestCase):
    def test_sql_ignores_drop_inside_comments_and_strings(self) -> None:
        sql = """
        -- 严禁含 DROP TABLE；存量库用增量脚本
        /* drop table foo; truncate table bar; */
        create table if not exists DEMO_TABLE (
            ID bigint not null,
            NAME varchar(64) comment 'drop table literal',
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


if __name__ == "__main__":
    unittest.main()
