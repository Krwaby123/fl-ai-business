#!/usr/bin/env python3
"""Generic, zero-dependency executable guardrails replacing prose rules in AGENTS.md.

Philosophy:
  Anything mechanically checkable belongs in code/lint/tests, not prose instructions.
  Keep AGENTS.md strictly to irreducible human-judgment and external-environment red lines.

Checks enforced:
  1. sql-ddl / sql-dml    Check DDL and warn on UPDATE / DELETE without a top-level WHERE.
  2. comment-hygiene      No self-explanatory meta-phrases, internal requirement labels, or (TABLE.COL) clutter.
  3. protected-files      Block staging local-only startup/build/config files (pom.xml, Application.java, ...).
  4. encoding-mojibake    Reject invalid UTF-8 or newly introduced U+FFFD replacement chars.
  5. test-hygiene         Reject flaky wall-clock timing asserts; warn on reflection field injection in new tests.
  6. numeric-precision    Reject `new BigDecimal(double literal)` precision pitfalls.
  7. doc-links            Reject broken repo-relative backticked paths inside root AGENTS.md / README.md.
  8. new-class-has-test   Require matching *Test.java for newly added business logic classes (configurable).
  9. contract-card        Require concise, code-free '30秒人话契约卡' in 01-需求与设计.md (<=35 non-empty lines).
 10. stray-temp-files     Reject untracked temporary/scratch/backup files left behind in the repo (tmp*/debug*/*.bak).

Optional --config FILE replaces the repo-local `.agents/agent_guard.json`.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from bisect import bisect_right
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable

if sys.platform.startswith("win"):
    for _stream_name in ("stdin", "stdout", "stderr"):
        _stream = getattr(sys, _stream_name, None)
        if _stream is not None and hasattr(_stream, "reconfigure"):
            try:
                _stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


@dataclass
class Finding:
    rule: str
    severity: str  # ERROR | WARN
    file: str
    line: int
    message: str


DEFAULT_PROTECTED_PATTERNS = [
    r"(^|/)Application\.java$",
    r"(^|/)pom\.xml$",
    r"(^|/)bootstrap\.(yml|yaml|properties)$",
    r"(^|/)application[^/]*\.(yml|yaml|properties)$",
    r"(^|/)logback[^/]*\.xml$",
]

DEFAULT_TEST_REQUIRED_PREFIXES = [
    "src/main/java/",
]

DEFAULT_TEST_REQUIRED_SUBDIRS = ("/action/", "/support/", "/service/impl/")

DEFAULT_STRAY_TEMP_PATTERNS = [
    r"^(?:tmp|temp)(?:[._-].*|\.[^.]+)?$",
    r"^debug[._-].*$",
    r"^scratch[._-].*$",
    r"^\.ai-scratch$",
    r"\.(?:bak|orig|rej|tmp)$",
]

DEFAULT_STRAY_TEMP_DIR_PATTERNS = [
    r"^\.ai-scratch$",
    r"^(?:tmp|temp|scratch)(?:[._-].*)?$",
]

BANNED_COMMENT_META_RE = re.compile(r"(?:冗余|便于排查|与现有风格一致|与项目风格一致)")
BANNED_COMMENT_TASK_NUM_RE = re.compile(r"需求[一二三四五六七八九十\d]+")
BANNED_COMMENT_TABLE_COL_RE = re.compile(r"[（(]\s*[A-Za-z][A-Za-z0-9_]*\.[A-Za-z][A-Za-z0-9_]*\s*[）)]")

DROP_TABLE_RE = re.compile(r"\bdrop\s+table\b", re.IGNORECASE)
TRUNCATE_RE = re.compile(r"\btruncate\s+(?=[\w`\"])", re.IGNORECASE)
BARE_CREATE_TABLE_RE = re.compile(r"\bcreate\s+table\b(?!\s+if\s+not\s+exists\b)", re.IGNORECASE)
CREATE_TABLE_ANY_RE = re.compile(r"\bcreate\s+table\b", re.IGNORECASE)
PRIMARY_KEY_RE = re.compile(r"\bprimary\s+key\b", re.IGNORECASE)

WALLCLOCK_TIME_RE = re.compile(r"\bSystem\.(?:nanoTime|currentTimeMillis)\s*\(")
ASSERT_TIMING_RE = re.compile(r"\bassert(?:True|False)\s*\([^;\n]*(?:elapsed|duration|millis|ms|time)", re.IGNORECASE)
REFLECTION_INJECT_RE = re.compile(r"\bReflectionTestUtils\.setField\s*\(")
NEW_BIGDECIMAL_DOUBLE_RE = re.compile(r"\bnew\s+BigDecimal\s*\(\s*-?\d+\.\d+\s*\)")

CONTRACT_CARD_HEADING_RE = re.compile(r"^(#{2,3})\s+.*契约卡")
CONTRACT_CARD_CODE_LEAK_RE = re.compile(
    r"\b(?:TransactionTemplate|ReflectionTestUtils|[A-Za-z][A-Za-z0-9_]*(?:Controller|ServiceImpl|Mapper|Action))\b"
    r"|\b[A-Za-z][A-Za-z0-9_]*\.(?:java|xml)\b"
)


def load_config_with_errors(repo_root: Path, config_path: Path | None = None) -> tuple[dict, list[Finding]]:
    cfg = {
        "protected_patterns": list(DEFAULT_PROTECTED_PATTERNS),
        "legacy_sql_drop_allowlist": [],
        "legacy_sql_bare_create_allowlist": [],
        "legacy_mojibake_allowlist": [],
        "legacy_contract_card_allowlist": [],
        "contract_card_max_lines": 35,
        "check_stray_temp_files": True,
        "stray_temp_patterns": list(DEFAULT_STRAY_TEMP_PATTERNS),
        "stray_temp_dir_patterns": list(DEFAULT_STRAY_TEMP_DIR_PATTERNS),
        "doc_link_files": ["AGENTS.md", "README.md"],
        "require_test_for_new_business_classes": True,
        "test_required_subdirs": list(DEFAULT_TEST_REQUIRED_SUBDIRS),
        "skip_dirs": [".git", "target", "node_modules", "dist", "build", ".idea", ".venv"],
    }
    config_findings: list[Finding] = []
    explicit = config_path is not None
    cfg_path = config_path if explicit else repo_root / ".agents" / "agent_guard.json"
    if explicit or cfg_path.is_file():
        cfg_name = cfg_path.as_posix() if explicit else ".agents/agent_guard.json"
        try:
            user_cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        except Exception as exc:
            message = "Cannot read JSON config" if explicit and isinstance(exc, OSError) else "Failed to parse JSON config"
            config_findings.append(Finding("config", "ERROR", cfg_name, 1, f"{message}: {exc}"))
        else:
            if isinstance(user_cfg, dict):
                cfg.update(user_cfg)
            else:
                config_findings.append(
                    Finding("config", "ERROR", cfg_name, 1, "Config root must be a JSON object.")
                )
    return cfg, config_findings


def load_config(repo_root: Path) -> dict:
    cfg, _ = load_config_with_errors(repo_root)
    return cfg


def norm_rel(path: Path, repo_root: Path) -> str:
    try:
        return str(path.resolve().relative_to(repo_root.resolve())).replace("\\", "/")
    except ValueError:
        return str(path).replace("\\", "/")


def is_protected_local_file(rel_path: str, patterns: Iterable[str] = DEFAULT_PROTECTED_PATTERNS) -> bool:
    norm = rel_path.replace("\\", "/")
    return any(re.search(pat, norm, re.IGNORECASE) for pat in patterns)


def strip_sql_comments_and_strings(sql: str) -> str:
    """Mask comments and quoted text, keeping line breaks and identifier delimiters."""
    out: list[str] = []
    i = 0
    n = len(sql)
    quote = ""
    while i < n:
        ch = sql[i]
        nxt = sql[i + 1] if i + 1 < n else ""
        if quote:
            if quote != "`" and ch == "\\" and nxt in (quote, "\\"):
                out.append("  ")
                i += 2
                continue
            if ch == quote and nxt == quote:
                out.append("  ")
                i += 2
                continue
            if ch == quote:
                quote = ""
            out.append("\n" if ch == "\n" else " ")
            i += 1
            continue
        if ch in ("'", '"', "`"):
            quote = ch
            # A quoted name can follow TRUNCATE even without the TABLE keyword.
            out.append(" " if ch == "'" else ch)
            i += 1
            continue
        if (ch == "-" and nxt == "-") or (ch == "#" and (i == 0 or sql[i - 1] in " \t\r\n;")):
            while i < n and sql[i] != "\n":
                out.append(" ")
                i += 1
            continue
        if ch == "/" and nxt == "*":
            out.append("  ")
            i += 2
            while i < n:
                if sql[i] == "*" and (i + 1 < n and sql[i + 1] == "/"):
                    out.append("  ")
                    i += 2
                    break
                out.append("\n" if sql[i] == "\n" else " ")
                i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def unfiltered_dml(cleaned: str) -> Iterable[tuple[int, str]]:
    """Report simple statements only. A nested WHERE cannot limit the outer write."""
    for statement in re.finditer(r"[^;]+", cleaned):
        sql = statement.group()
        verb = re.match(r"[\s\ufeff]*(update|delete)\b", sql, re.IGNORECASE)
        if not verb:
            continue
        depth = 0
        for token in re.finditer(r"[()]|\bwhere\b", sql, re.IGNORECASE):
            value = token.group()
            if value == "(":
                depth += 1
            elif value == ")":
                depth -= 1
            elif depth == 0 and value.lower() == "where":
                break
        else:
            yield statement.start() + verb.start(1), verb.group(1).upper()


def check_sql_content(
    rel_path: str,
    text: str,
    strict: bool = False,
    legacy_drop_allowlist: set[str] | None = None,
    legacy_bare_create_allowlist: set[str] | None = None,
) -> list[Finding]:
    drop_allow = legacy_drop_allowlist or set()
    bare_allow = legacy_bare_create_allowlist or set()
    findings: list[Finding] = []
    cleaned = strip_sql_comments_and_strings(text)
    newlines = [m.start() for m in re.finditer("\n", cleaned)]

    def line_at(offset: int) -> int:
        return 1 + bisect_right(newlines, offset)

    for pattern, legacy, message in (
        (DROP_TABLE_RE, rel_path in drop_allow, "Formal SQL must not contain DROP TABLE / DROP TABLE IF EXISTS."),
        (TRUNCATE_RE, False, "Formal SQL must not contain unconditional TRUNCATE."),
        (BARE_CREATE_TABLE_RE, rel_path in bare_allow, "Use CREATE TABLE IF NOT EXISTS."),
    ):
        severity = "WARN" if legacy and not strict else "ERROR"
        for match in pattern.finditer(cleaned):
            findings.append(Finding("sql-ddl", severity, rel_path, line_at(match.start()), message))

    first_create = CREATE_TABLE_ANY_RE.search(cleaned)
    if strict and first_create and not PRIMARY_KEY_RE.search(cleaned):
        findings.append(
            Finding("sql-ddl", "ERROR", rel_path, line_at(first_create.start()),
                    "New CREATE TABLE script must declare an explicit PRIMARY KEY.")
        )
    for offset, verb in unfiltered_dml(cleaned):
        findings.append(
            Finding("sql-dml", "WARN", rel_path, line_at(offset),
                    f"{verb} without a top-level WHERE. Verify affected rows before release.")
        )
    return findings


def extract_comment_segments(rel_path: str, line: str) -> str:
    s = line.lstrip()
    if rel_path.lower().endswith(".sql"):
        if "--" in line:
            return line.split("--", 1)[1]
        if s.startswith("#"):
            return s[1:]
        return ""
    if rel_path.endswith(".py"):
        return s if s.startswith("#") else ""
    if s.startswith(("//", "/*", "*")):
        return s
    if "//" in line:
        before, after = line.split("//", 1)
        if not before.endswith(("http:", "https:", "file:")):
            return after
    return ""


def check_comment_lines(rel_path: str, numbered_lines: Iterable[tuple[int, str]]) -> list[Finding]:
    findings: list[Finding] = []
    for line_no, text in numbered_lines:
        comment = extract_comment_segments(rel_path, text)
        if not comment:
            continue
        m_meta = BANNED_COMMENT_META_RE.search(comment)
        if m_meta:
            findings.append(
                Finding(
                    "comment-hygiene",
                    "ERROR",
                    rel_path,
                    line_no,
                    f"Avoid self-explanatory meta-comment phrase '{m_meta.group(0)}'; describe what the code does.",
                )
            )
        m_task = BANNED_COMMENT_TASK_NUM_RE.search(comment)
        if m_task:
            findings.append(
                Finding(
                    "comment-hygiene",
                    "ERROR",
                    rel_path,
                    line_no,
                    f"Avoid internal requirement label '{m_task.group(0)}' in code comments.",
                )
            )
        m_col = BANNED_COMMENT_TABLE_COL_RE.search(comment)
        if m_col:
            findings.append(
                Finding(
                    "comment-hygiene",
                    "ERROR",
                    rel_path,
                    line_no,
                    f"Avoid parenthetical table.column annotation '{m_col.group(0)}' in code comments.",
                )
            )
    return findings


def check_mojibake_bytes(
    rel_path: str,
    raw: bytes,
    allow_legacy: bool = True,
    legacy_allowlist: set[str] | None = None,
) -> list[Finding]:
    allow = legacy_allowlist or set()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        sev = "WARN" if (allow_legacy and rel_path in allow) else "ERROR"
        return [Finding("encoding-mojibake", sev, rel_path, 1, f"Non-UTF-8 byte sequence: {exc}")]
    for idx, line in enumerate(text.splitlines(), start=1):
        if "\ufffd" in line:
            sev = "WARN" if (allow_legacy and rel_path in allow) else "ERROR"
            return [Finding("encoding-mojibake", sev, rel_path, idx, "Contains UTF-8 replacement character U+FFFD.")]
    return []


def check_test_hygiene(rel_path: str, numbered_lines: Iterable[tuple[int, str]]) -> list[Finding]:
    if not rel_path.endswith("Test.java"):
        return []
    lines = list(numbered_lines)
    findings: list[Finding] = []
    uses_wallclock = any(WALLCLOCK_TIME_RE.search(txt) for _, txt in lines)
    for line_no, text in lines:
        if uses_wallclock and ASSERT_TIMING_RE.search(text):
            findings.append(
                Finding(
                    "test-hygiene",
                    "ERROR",
                    rel_path,
                    line_no,
                    "Avoid flaky wall-clock timing assertions in unit tests; use deterministic checks or @Timeout.",
                )
            )
        if REFLECTION_INJECT_RE.search(text):
            findings.append(
                Finding(
                    "test-hygiene",
                    "WARN",
                    rel_path,
                    line_no,
                    "Avoid ReflectionTestUtils.setField in new tests; prefer constructor injection or package-private setters.",
                )
            )
    return findings


def check_numeric_precision(rel_path: str, numbered_lines: Iterable[tuple[int, str]]) -> list[Finding]:
    if not rel_path.endswith(".java"):
        return []
    findings: list[Finding] = []
    for line_no, text in numbered_lines:
        if NEW_BIGDECIMAL_DOUBLE_RE.search(text):
            findings.append(
                Finding(
                    "numeric-precision",
                    "ERROR",
                    rel_path,
                    line_no,
                    "Avoid new BigDecimal(double literal); pass a String literal or BigDecimal.valueOf instead.",
                )
            )
    return findings


def check_new_business_classes_have_tests(
    repo_root: Path,
    new_files: Iterable[str],
    required_subdirs: Iterable[str] = DEFAULT_TEST_REQUIRED_SUBDIRS,
) -> list[Finding]:
    findings: list[Finding] = []
    test_root = repo_root / "src" / "test" / "java"
    existing_test_names = {p.stem for p in test_root.rglob("*Test.java")} if test_root.is_dir() else set()
    subdirs = tuple(required_subdirs)
    for rel in new_files:
        if not rel.endswith(".java") or not rel.startswith("src/main/java/"):
            continue
        if not any(sd in rel for sd in subdirs):
            continue
        stem = Path(rel).stem
        if stem.endswith(("Catalog", "Constant", "Constants", "Properties", "Config")):
            continue
        if f"{stem}Test" not in existing_test_names:
            findings.append(
                Finding(
                    "new-class-has-test",
                    "ERROR",
                    rel,
                    1,
                    f"New business class '{stem}' has no corresponding '{stem}Test.java' under src/test/java/.",
                )
            )
    return findings


def check_doc_links(repo_root: Path, doc_paths: Iterable[Path]) -> list[Finding]:
    """Verify repo-relative file paths cited in backticks inside root docs actually exist."""
    findings: list[Finding] = []
    path_token_re = re.compile(r"`([^`\r\n]+)`")
    known_roots = (
        "scripts/",
        "hooks/",
        "common/",
        "templates/",
        "release/",
        "src/",
        "document/",
        ".agents/",
        ".claude/",
        ".cursor/",
    )
    known_exact = {"AGENTS.md", "CLAUDE.md", "README.md", "CHANGELOG.md", ".gitignore"}

    for doc in doc_paths:
        if not doc.is_file():
            continue
        rel = norm_rel(doc, repo_root)
        lines = doc.read_text(encoding="utf-8", errors="replace").splitlines()
        in_fence = False
        for idx, line in enumerate(lines, start=1):
            if line.strip().startswith("```"):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            for m in path_token_re.finditer(line):
                tok = m.group(1).strip()
                if any(ch in tok for ch in ("*", "<", ">", "{", "}", "$", " ", "://", "\\")):
                    continue
                clean_tok = tok.split("#", 1)[0].split(":", 1)[0].rstrip("/")
                if not clean_tok:
                    continue
                if clean_tok in known_exact or clean_tok.startswith(known_roots):
                    if not (repo_root / clean_tok).exists():
                        findings.append(
                            Finding("doc-links", "ERROR", rel, idx, f"Referenced repo path '{clean_tok}' does not exist.")
                        )
    return findings


def check_contract_card(
    rel_path: str,
    text: str,
    strict: bool = True,
    max_lines: int = 35,
    legacy_allowlist: set[str] | None = None,
) -> list[Finding]:
    """Ensure 01-需求与设计.md includes a compact, code-free human contract card."""
    if not rel_path.endswith("01-需求与设计.md"):
        return []
    allow = legacy_allowlist or set()
    lines = text.splitlines()
    start_idx: int | None = None
    heading_level = 0
    for idx, line in enumerate(lines):
        m = CONTRACT_CARD_HEADING_RE.match(line.strip())
        if m:
            start_idx = idx
            heading_level = len(m.group(1))
            break

    if start_idx is None:
        sev = "ERROR" if (strict or rel_path not in allow) else "WARN"
        return [
            Finding(
                "contract-card",
                sev,
                rel_path,
                1,
                "Missing '30秒人话契约卡' section in 01-需求与设计.md (add concise table/enum/flow/boundaries card before coding).",
            )
        ]

    section_lines: list[tuple[int, str]] = []
    for idx in range(start_idx + 1, len(lines)):
        stripped = lines[idx].strip()
        if stripped == "---":
            break
        m_next = re.match(r"^(#{1,6})\s+", stripped)
        if m_next and len(m_next.group(1)) <= heading_level:
            break
        if stripped:
            section_lines.append((idx + 1, lines[idx]))

    findings: list[Finding] = []
    if not section_lines:
        findings.append(
            Finding("contract-card", "ERROR", rel_path, start_idx + 1, "Contract card section is empty.")
        )
        return findings

    if len(section_lines) > max_lines:
        findings.append(
            Finding(
                "contract-card",
                "ERROR",
                rel_path,
                start_idx + 1,
                f"Contract card has {len(section_lines)} non-empty lines (max {max_lines}); keep it to 1 screen for fast human sign-off.",
            )
        )

    for ln_no, ln_text in section_lines:
        m_leak = CONTRACT_CARD_CODE_LEAK_RE.search(ln_text)
        if m_leak:
            findings.append(
                Finding(
                    "contract-card",
                    "ERROR",
                    rel_path,
                    ln_no,
                    f"Contract card should stay code-free for humans; remove implementation symbol '{m_leak.group(0)}'.",
                )
            )
    return findings


def check_stray_temp_files(
    untracked_files: Iterable[str],
    patterns: Iterable[str] = DEFAULT_STRAY_TEMP_PATTERNS,
    dir_patterns: Iterable[str] = DEFAULT_STRAY_TEMP_DIR_PATTERNS,
) -> list[Finding]:
    """Catch temporary/scratch/backup files accidentally left behind in the working tree."""
    findings: list[Finding] = []
    pat_list = list(patterns)
    dir_pat_list = list(dir_patterns)
    for rel in untracked_files:
        norm = rel.replace("\\", "/")
        parts = Path(norm).parts
        name = parts[-1] if parts else norm
        parent_parts = parts[:-1]
        matched_dir = any(
            any(re.search(pat, part, re.IGNORECASE) for pat in dir_pat_list)
            for part in parent_parts
        )
        matched_name = any(re.search(pat, name, re.IGNORECASE) for pat in pat_list)
        if matched_dir or matched_name:
            findings.append(
                Finding(
                    "stray-temp-files",
                    "ERROR",
                    norm,
                    1,
                    f"Untracked temporary/backup file '{norm}' left in repo; place scratch files in OS temp 'ai-scratch/<project>/' (or clean '.ai-scratch/') and remove before delivery.",
                )
            )
    return findings


def run_git_checked(repo_root: Path, args: list[str]) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(
            [
                "git",
                "--no-optional-locks",
                "-c",
                "core.quotepath=false",
                "-c",
                "diff.autoRefreshIndex=false",
                "-c",
                "core.fsmonitor=false",
                *args,
            ],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
        )
        return proc.returncode, proc.stdout, (proc.stderr or "").strip()
    except (OSError, subprocess.TimeoutExpired) as exc:
        return -1, "", str(exc)


def run_git(repo_root: Path, args: list[str]) -> str:
    rc, out, _ = run_git_checked(repo_root, args)
    return out if rc == 0 else ""


def parse_unified_diff_added_lines(diff_text: str) -> dict[str, list[tuple[int, str]]]:
    added: dict[str, list[tuple[int, str]]] = {}
    cur_file: str | None = None
    cur_line = 0
    for raw in diff_text.splitlines():
        if raw.startswith("+++ b/"):
            cur_file = raw[6:].strip()
            added.setdefault(cur_file, [])
        elif raw.startswith("@@ "):
            m = re.search(r"\+(\d+)", raw)
            cur_line = int(m.group(1)) if m else 0
        elif cur_file is not None:
            if raw.startswith("+") and not raw.startswith("+++"):
                added[cur_file].append((cur_line, raw[1:]))
                cur_line += 1
            elif not raw.startswith("-"):
                cur_line += 1
    return added


def _dedup_findings(findings: list[Finding]) -> list[Finding]:
    seen: set[tuple[str, str, str, int, str]] = set()
    deduped: list[Finding] = []
    for f in findings:
        key = (f.rule, f.severity, f.file, f.line, f.message)
        if key not in seen:
            seen.add(key)
            deduped.append(f)
    return deduped


def _merge_added_lines(
    target: dict[str, list[tuple[int, str]]],
    extra: dict[str, list[tuple[int, str]]],
) -> None:
    for rel, lines in extra.items():
        existing = target.setdefault(rel, [])
        existing_set = set(existing)
        for item in lines:
            if item not in existing_set:
                existing.append(item)
                existing_set.add(item)


def run_checks(
    repo_root: Path, mode: str, explicit_files: list[str] | None = None, config_path: Path | None = None
) -> list[Finding]:
    cfg, config_findings = load_config_with_errors(repo_root, config_path)
    if config_path is not None and config_findings:
        return config_findings
    skip_dirs = set(cfg["skip_dirs"])
    drop_allow = set(cfg["legacy_sql_drop_allowlist"])
    bare_allow = set(cfg["legacy_sql_bare_create_allowlist"])
    moji_allow = set(cfg["legacy_mojibake_allowlist"])
    card_allow = set(cfg["legacy_contract_card_allowlist"])
    card_max_lines = int(cfg.get("contract_card_max_lines", 35))
    prot_patterns = cfg["protected_patterns"]
    findings: list[Finding] = list(config_findings)

    if explicit_files:
        for fstr in explicit_files:
            fp = (repo_root / fstr).resolve() if not Path(fstr).is_absolute() else Path(fstr)
            if not fp.is_file():
                findings.append(
                    Finding(
                        "input-path",
                        "ERROR",
                        fstr.replace("\\", "/"),
                        1,
                        f"Explicitly specified path does not exist or is not a regular file: '{fstr}'.",
                    )
                )
                continue
            rel = norm_rel(fp, repo_root)
            raw = fp.read_bytes()
            findings.extend(check_mojibake_bytes(rel, raw, allow_legacy=False))
            text = raw.decode("utf-8", errors="replace")
            if rel.lower().endswith(".sql"):
                findings.extend(check_sql_content(rel, text, strict=True))
            if rel.endswith("01-需求与设计.md"):
                findings.extend(check_contract_card(rel, text, strict=True, max_lines=card_max_lines))
            if rel.lower().endswith((".java", ".sql", ".py", ".ts", ".js")):
                numbered = list(enumerate(text.splitlines(), start=1))
                findings.extend(check_comment_lines(rel, numbered))
                findings.extend(check_test_hygiene(rel, numbered))
                findings.extend(check_numeric_precision(rel, numbered))
        return _dedup_findings(findings)

    rc_wt, out_wt, err_wt = run_git_checked(repo_root, ["rev-parse", "--is-inside-work-tree"])
    in_git_worktree = rc_wt == 0 and out_wt.strip().lower() != "false"
    staged: list[str] = []

    if in_git_worktree:
        rc_st, out_st, err_st = run_git_checked(
            repo_root, ["diff", "--no-ext-diff", "--no-textconv", "--cached", "--name-only"]
        )
        if rc_st != 0:
            findings.append(
                Finding("git-status", "ERROR", ".", 1, f"git diff --cached failed: {err_st or f'exit {rc_st}'}")
            )
        else:
            staged = [ln.strip() for ln in out_st.splitlines() if ln.strip()]
            for rel in staged:
                if is_protected_local_file(rel, prot_patterns):
                    findings.append(
                        Finding("protected-files", "ERROR", rel, 1, "Local-only config/startup/build file must not be staged.")
                    )
    elif mode in ("all", "diff"):
        detail = err_wt or out_wt.strip() or f"exit {rc_wt}"
        findings.append(
            Finding("git-status", "ERROR", ".", 1, f"Git inspection failed (invalid/corrupt repo or git unavailable): {detail}")
        )

    if mode in ("all", "repo"):
        for sql in sorted(repo_root.rglob("*.[sS][qQ][lL]")):
            if not sql.is_file() or any(part in skip_dirs for part in sql.relative_to(repo_root).parts):
                continue
            rel = norm_rel(sql, repo_root)
            findings.extend(
                check_sql_content(
                    rel,
                    sql.read_text(encoding="utf-8", errors="replace"),
                    strict=False,
                    legacy_drop_allowlist=drop_allow,
                    legacy_bare_create_allowlist=bare_allow,
                )
            )

        src_dir = repo_root / "src" / "main" / "java"
        if src_dir.is_dir():
            for java_f in sorted(src_dir.rglob("*.java")):
                rel = norm_rel(java_f, repo_root)
                findings.extend(check_mojibake_bytes(rel, java_f.read_bytes(), allow_legacy=True, legacy_allowlist=moji_allow))

        doc_paths = [repo_root / d for d in cfg["doc_link_files"]]
        findings.extend(check_doc_links(repo_root, doc_paths))

        for design_doc in sorted(repo_root.rglob("01-需求与设计.md")):
            if any(part in skip_dirs for part in design_doc.relative_to(repo_root).parts):
                continue
            rel = norm_rel(design_doc, repo_root)
            findings.extend(
                check_contract_card(
                    rel,
                    design_doc.read_text(encoding="utf-8", errors="replace"),
                    strict=False,
                    max_lines=card_max_lines,
                    legacy_allowlist=card_allow,
                )
            )

    if mode in ("all", "diff") and in_git_worktree:
        added_by_file: dict[str, list[tuple[int, str]]] = {}
        rc_head, _, _ = run_git_checked(repo_root, ["rev-parse", "--verify", "HEAD"])
        if rc_head == 0:
            rc_d, diff_text, err_d = run_git_checked(repo_root, ["diff", "--no-ext-diff", "--no-textconv", "-U0", "HEAD"])
            if rc_d != 0:
                findings.append(
                    Finding("git-status", "ERROR", ".", 1, f"git diff HEAD failed: {err_d or f'exit {rc_d}'}")
                )
            else:
                added_by_file = parse_unified_diff_added_lines(diff_text)
        else:
            rc_dc, diff_cached, err_dc = run_git_checked(
                repo_root, ["diff", "--no-ext-diff", "--no-textconv", "-U0", "--cached"]
            )
            rc_dw, diff_wt, err_dw = run_git_checked(repo_root, ["diff", "--no-ext-diff", "--no-textconv", "-U0"])
            if rc_dc != 0:
                findings.append(
                    Finding("git-status", "ERROR", ".", 1, f"git diff --cached failed: {err_dc or f'exit {rc_dc}'}")
                )
            else:
                _merge_added_lines(added_by_file, parse_unified_diff_added_lines(diff_cached))
            if rc_dw != 0:
                findings.append(
                    Finding("git-status", "ERROR", ".", 1, f"git diff failed: {err_dw or f'exit {rc_dw}'}")
                )
            else:
                _merge_added_lines(added_by_file, parse_unified_diff_added_lines(diff_wt))

        rc_sa, out_sa, err_sa = run_git_checked(
            repo_root, ["diff", "--no-ext-diff", "--no-textconv", "--cached", "--diff-filter=A", "--name-only"]
        )
        if rc_sa != 0:
            findings.append(
                Finding("git-status", "ERROR", ".", 1, f"git diff --cached --diff-filter=A failed: {err_sa or f'exit {rc_sa}'}")
            )
            staged_added: list[str] = []
        else:
            staged_added = [ln.strip() for ln in out_sa.splitlines() if ln.strip()]

        rc_u, out_u, err_u = run_git_checked(repo_root, ["ls-files", "--others", "--exclude-standard"])
        if rc_u != 0:
            findings.append(
                Finding("git-status", "ERROR", ".", 1, f"git ls-files failed: {err_u or f'exit {rc_u}'}")
            )
            untracked: list[str] = []
        else:
            untracked = [ln.strip() for ln in out_u.splitlines() if ln.strip()]

        untracked_set = set(untracked)
        for urel in untracked:
            ufp = repo_root / urel
            if ufp.is_file() and (urel.lower().endswith((".java", ".sql", ".py", ".ts", ".js")) or urel.endswith("01-需求与设计.md")):
                raw = ufp.read_bytes()
                findings.extend(check_mojibake_bytes(urel, raw, allow_legacy=False))
                added_by_file[urel] = list(enumerate(raw.decode("utf-8", errors="replace").splitlines(), start=1))

        new_candidates = list(dict.fromkeys([*untracked, *staged_added]))
        if cfg.get("require_test_for_new_business_classes"):
            findings.extend(check_new_business_classes_have_tests(repo_root, new_candidates, cfg["test_required_subdirs"]))
        if cfg.get("check_stray_temp_files", True):
            findings.extend(
                check_stray_temp_files(
                    untracked,
                    cfg.get("stray_temp_patterns", DEFAULT_STRAY_TEMP_PATTERNS),
                    cfg.get("stray_temp_dir_patterns", DEFAULT_STRAY_TEMP_DIR_PATTERNS),
                )
            )

        if mode == "diff":
            changed_names = set(added_by_file.keys()) | untracked_set | set(staged)
            changed_docs = [repo_root / d for d in cfg["doc_link_files"] if d in changed_names]
            if changed_docs:
                findings.extend(check_doc_links(repo_root, changed_docs))

        for rel, added_lines in added_by_file.items():
            if rel.lower().endswith(".sql"):
                fp = repo_root / rel
                if fp.is_file():
                    findings.extend(check_sql_content(rel, fp.read_text(encoding="utf-8", errors="replace"), strict=True))
            if rel.endswith("01-需求与设计.md"):
                fp = repo_root / rel
                if fp.is_file():
                    findings.extend(
                        check_contract_card(
                            rel,
                            fp.read_text(encoding="utf-8", errors="replace"),
                            strict=True,
                            max_lines=card_max_lines,
                        )
                    )
            if rel.lower().endswith((".java", ".sql", ".py", ".ts", ".js")):
                findings.extend(check_comment_lines(rel, added_lines))
                findings.extend(check_test_hygiene(rel, added_lines))
                findings.extend(check_numeric_precision(rel, added_lines))
                if rel not in untracked_set:
                    fp = repo_root / rel
                    if fp.is_file():
                        try:
                            fp.read_bytes().decode("utf-8")
                        except UnicodeDecodeError as exc:
                            findings.append(
                                Finding("encoding-mojibake", "ERROR", rel, 1, f"Non-UTF-8 byte sequence: {exc}")
                            )
                for ln_no, txt in added_lines:
                    if "\ufffd" in txt:
                        findings.append(
                            Finding("encoding-mojibake", "ERROR", rel, ln_no, "Added line contains U+FFFD replacement char.")
                        )

    return _dedup_findings(findings)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run executable repo guardrails (Rules-as-Code).")
    parser.add_argument("--repo", default=".", help="Repository root path")
    parser.add_argument("--config", type=Path, help="Use this JSON file instead of .agents/agent_guard.json")
    parser.add_argument("--mode", choices=("all", "repo", "diff"), default="all")
    parser.add_argument("--files", nargs="+", help="Check specific files strictly")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output")
    args = parser.parse_args(argv)

    repo_root = Path(args.repo).resolve()
    findings = run_checks(repo_root, args.mode, args.files, args.config)
    errors = [f for f in findings if f.severity == "ERROR"]
    warns = [f for f in findings if f.severity == "WARN"]

    if args.as_json:
        print(
            json.dumps(
                {
                    "ok": len(errors) == 0,
                    "errorCount": len(errors),
                    "warnCount": len(warns),
                    "findings": [asdict(f) for f in findings],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        for f in findings:
            print(f"[{f.severity}] {f.rule} {f.file}:{f.line} - {f.message}")
        print(f"Summary: {len(errors)} error(s), {len(warns)} warning(s)")

    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
