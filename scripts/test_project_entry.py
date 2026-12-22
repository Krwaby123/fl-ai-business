"""Exercise the CLI exclusively against disposable personal rule files."""
import codecs
import io
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import project_entry as entry


class ProjectEntryTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.repo = self.home / "代码" / "shop"
        self.docs = self.home / "业务 文档"
        self.universal = self.home / "tools" / "fl-ai-universal"
        self.codex = self.home / "custom-codex" / "AGENTS.md"
        self.override = self.codex.with_name("AGENTS.override.md")
        self.claude = self.home / "custom-claude" / "CLAUDE.md"
        self.gemini = self.home / ".gemini" / "GEMINI.md"
        for folder in (self.repo, self.docs, self.universal / "scripts",
                       self.codex.parent, self.claude.parent, self.gemini.parent):
            folder.mkdir(parents=True)
        (self.universal / "scripts/safe_diff.py").touch()
        (self.docs / "AGENTS.md").write_bytes(b"project rules")
        for patch in (mock.patch.object(Path, "home", return_value=self.home),
                      mock.patch.dict(os.environ, {"CODEX_HOME": str(self.codex.parent),
                                                   "CLAUDE_CONFIG_DIR": str(self.claude.parent)})):
            patch.start()
            self.addCleanup(patch.stop)

    def cli(self, action, clients="codex", repo=None, token=None, rc=0):
        args = [action, "--client", *clients.split(), "--repo", str(repo or self.repo)]
        if action == "add":
            args += ["--docs-root", str(self.docs), "--universal", str(self.universal)]
        if token:
            args += ["--apply", token]
        out = io.StringIO()
        with mock.patch("sys.stdout", out), mock.patch("sys.stderr", out):
            self.assertEqual(rc, entry.main(args), out.getvalue())
        return out.getvalue()

    def preview(self, action, **kwargs):
        result = self.cli(action, **kwargs)
        self.assertIn("[PREVIEW] --apply ", result)
        return result.split()[-1]

    def apply(self, action, **kwargs):
        token = self.preview(action, **kwargs)
        result = self.cli(action, token=token, **kwargs)
        self.assertIn("[VERIFIED]", result)

    def test_preview_idempotence_and_byte_exact_round_trip(self):
        block = b"<!-- fl-ai-universal:start | user -->\r\nrules\r\n<!-- fl-ai-universal:end -->"
        for original in (b"", codecs.BOM_UTF8, b"user text", block, codecs.BOM_UTF8 + block + b"\r\nmore\n"):
            with self.subTest(original=original):
                self.codex.write_bytes(original)
                result = self.cli("add")
                self.assertIn("任何任务前", result)
                self.assertEqual(original, self.codex.read_bytes())
                self.apply("add")
                installed = self.codex.read_bytes()
                self.assertIn("[ALREADY]", self.cli("add"))
                self.assertIn("[REMOVE]", self.cli("remove"))
                self.assertEqual(installed, self.codex.read_bytes())
                self.apply("remove")
                self.assertEqual(original, self.codex.read_bytes())
                self.assertIn("[NO-MANAGED-ENTRY]", self.cli("remove"))
        self.assertEqual([], list(self.repo.iterdir()))
        self.assertEqual(b"project rules", (self.docs / "AGENTS.md").read_bytes())

    def test_same_name_projects_and_later_user_text_survive(self):
        other = self.home / "second" / "shop"
        other.mkdir(parents=True)
        self.apply("add", repo=other)
        expected = self.codex.read_bytes() + b"user addition"
        self.apply("add")
        self.codex.write_bytes(self.codex.read_bytes() + b"user addition")
        self.apply("remove")
        self.assertEqual(expected, self.codex.read_bytes())

    def test_unrelated_edited_entry_survives_removal(self):
        other = self.home / "shop-extra"
        other.mkdir()
        self.apply("add", repo=other)
        self.codex.write_bytes(self.codex.read_bytes().replace(b"shop-extra", b"custom"))
        saved = self.codex.read_bytes()
        self.apply("add")
        self.apply("remove")
        self.assertEqual(saved, self.codex.read_bytes())

    def test_preview_invalidated_by_codex_override_and_missing_docs_not_needed_to_remove(self):
        token = self.preview("add")
        self.override.write_bytes(b"new settings")
        self.cli("add", token=token, rc=1)
        self.assertFalse(self.codex.exists())
        self.apply("add")
        (self.docs / "AGENTS.md").unlink()
        self.apply("remove")
        self.assertEqual(b"new settings", self.override.read_bytes())

    def test_multiple_clients_override_and_original_file_after_switch(self):
        self.override.write_bytes(b" \n")
        self.apply("add", clients="codex claude gemini")
        self.assertEqual(b" \n", self.override.read_bytes())
        self.override.write_bytes(b"now active\n")
        self.assertIn("[STOP]", self.cli("add", rc=1))
        self.apply("remove", clients="codex claude")
        self.assertEqual(b"", self.codex.read_bytes())
        self.assertEqual(b"", self.claude.read_bytes())
        self.assertIn(entry.MARK, self.gemini.read_text(encoding="utf-8"))
        self.apply("add")
        self.assertIn(entry.MARK, self.override.read_text(encoding="utf-8"))
        self.apply("remove")
        self.assertEqual(b"now active\n", self.override.read_bytes())

    def test_modified_duplicate_legacy_and_embedded_entries_are_preserved(self):
        self.apply("add", clients="codex claude")
        line = self.codex.read_bytes()
        legacy = line.split(entry.MARK.encode())[0]
        for data in (line.replace(b"shop", b"edited"), line + line, legacy, line[:-6],
                     b"<!-- fl-ai-universal:start -->\n" + line + b"<!-- fl-ai-universal:end -->\n",
                     b"\xff" + line):
            with self.subTest(data=data):
                self.codex.write_bytes(data)
                self.assertIn("[STOP]", self.cli("remove", clients="codex claude", rc=1))
                self.assertEqual(data, self.codex.read_bytes())
                self.assertEqual(line, self.claude.read_bytes())

    def test_stale_preview_cannot_overwrite_an_edit_or_switch_clients(self):
        self.apply("add", clients="codex claude")
        token = self.preview("remove")
        self.cli("remove", clients="claude", token=token, rc=1)
        edited = self.codex.read_bytes() + b"my own rule\n"
        self.codex.write_bytes(edited)
        self.cli("remove", token=token, rc=1)
        self.assertEqual(edited, self.codex.read_bytes())
        self.apply("remove")
        self.assertEqual(b"my own rule\n", self.codex.read_bytes())

    def test_changed_file_before_replace_and_write_failure_keep_original(self):
        self.codex.write_bytes(b"user")
        with self.assertRaises(ValueError):
            entry.write_rules(self.codex, b"stale", b"")
        with mock.patch.object(os, "replace", side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                entry.write_rules(self.codex, b"user", b"")
        self.assertEqual(b"user", self.codex.read_bytes())
        self.assertEqual([self.codex], list(self.codex.parent.iterdir()))

    def test_shared_file_and_project_local_client_home_refused(self):
        os.link(self.docs / "AGENTS.md", self.codex)
        self.cli("add", rc=1)
        self.cli("remove", rc=1)
        with mock.patch.dict(os.environ, {"CODEX_HOME": str(self.repo)}):
            self.cli("add", rc=1)
        self.assertEqual([], list(self.repo.iterdir()))
        self.assertEqual(b"project rules", self.codex.read_bytes())


if __name__ == "__main__":
    unittest.main()
