#!/usr/bin/env python3
"""Agent Stop hook: enforce project doc synchronization after business code edits.

Universal / zero-hardcoded-mapping design:
- Configures docs root via env `AI_WORKFLOW_DOCS_ROOT` or `.agents/doc_sync_guard.json`
  (falls back safely to allow if unconfigured).
- Ignores local-only files (RL-B10: Application.java, pom.xml, bootstrap/application configs, logback.xml).
- Only checks when dirty business source files were modified recently (default within 30 min).
- Dynamically scans `<docs_root>/需求记录/*/(01-需求与设计.md, 02-开发清单.md)` to match
  changed source filenames/stems to their owning requirement directory without hardcoded mappings.
- Falls back to requiring at least one requirement's 01/04 + `common/需求台账.md` to be updated
  for brand-new files or newly created requirements.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

if sys.platform.startswith("win"):
    for _name in ("stdin", "stdout", "stderr"):
        _s = getattr(sys, _name, None)
        if _s is not None and hasattr(_s, "reconfigure"):
            try:
                _s.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass

# Default settings (can be overridden by `.agents/doc_sync_guard.json` or env vars).
DEFAULT_SOURCE_PREFIXES = ("src/main/", "src/")
DEFAULT_DDL_EXTENSIONS = (".sql",)
DEFAULT_RECENT_EDIT_WINDOW_SECONDS = 30 * 60
DEFAULT_DOC_SYNC_GRACE_SECONDS = 90

# Local-only / non-deliverable files (RL-B10) ignored by doc sync gate.
DEFAULT_IGNORED_PATH_PATTERN_STRS = (
    r"(^|/)Application\.java$",
    r"(^|/)pom\.xml$",
    r"(^|/)bootstrap\.(yml|yaml|properties)$",
    r"(^|/)application[^/]*\.(yml|yaml|properties)$",
    r"(^|/)logback[^/]*\.xml$",
)
IGNORED_PATH_PATTERNS = [re.compile(p, re.IGNORECASE) for p in DEFAULT_IGNORED_PATH_PATTERN_STRS]


def load_config(repo_root: Path) -> dict[str, Any]:
    """Load optional `.agents/doc_sync_guard.json` and merge env overrides."""
    cfg: dict[str, Any] = {
        "docs_root": "",
        "source_prefixes": list(DEFAULT_SOURCE_PREFIXES),
        "ddl_extensions": list(DEFAULT_DDL_EXTENSIONS),
        "ignored_path_patterns": list(DEFAULT_IGNORED_PATH_PATTERN_STRS),
        "extra_ignored_patterns": [],
        "recent_edit_window_seconds": DEFAULT_RECENT_EDIT_WINDOW_SECONDS,
        "doc_sync_grace_seconds": DEFAULT_DOC_SYNC_GRACE_SECONDS,
    }
    cfg_file = repo_root / ".agents" / "doc_sync_guard.json"
    if cfg_file.is_file():
        try:
            loaded = json.loads(cfg_file.read_text(encoding="utf-8"))
        except Exception as exc:
            print(f"[doc_sync_guard] Warning: failed to parse {cfg_file}: {exc}", file=sys.stderr)
        else:
            if isinstance(loaded, dict):
                cfg.update(loaded)
            else:
                print(
                    f"[doc_sync_guard] Warning: {cfg_file} root must be a JSON object; ignoring file.",
                    file=sys.stderr,
                )

    env_docs_root = os.environ.get("AI_WORKFLOW_DOCS_ROOT", "").strip()
    if env_docs_root:
        cfg["docs_root"] = env_docs_root
    return cfg


def compile_ignored_patterns(cfg: dict[str, Any]) -> list[re.Pattern[str]]:
    raw_base = cfg.get("ignored_path_patterns")
    base_list = raw_base if isinstance(raw_base, list) else list(DEFAULT_IGNORED_PATH_PATTERN_STRS)
    raw_extra = cfg.get("extra_ignored_patterns")
    extra_list = raw_extra if isinstance(raw_extra, list) else []
    compiled: list[re.Pattern[str]] = []
    for pat in [*base_list, *extra_list]:
        if not isinstance(pat, str) or not pat:
            continue
        try:
            compiled.append(re.compile(pat, re.IGNORECASE))
        except re.error as exc:
            print(f"[doc_sync_guard] Warning: invalid ignored regex '{pat}': {exc}", file=sys.stderr)
    return compiled


def is_ignored_file(rel_path: str, ignored_patterns: list[re.Pattern[str]] | None = None) -> bool:
    norm = rel_path.replace("\\", "/")
    patterns = IGNORED_PATH_PATTERNS if ignored_patterns is None else ignored_patterns
    return any(p.search(norm) for p in patterns)


def is_business_source(
    rel_path: str,
    source_prefixes: tuple[str, ...] | list[str],
    ignored_patterns: list[re.Pattern[str]] | None = None,
    ddl_extensions: tuple[str, ...] | list[str] = DEFAULT_DDL_EXTENSIONS,
) -> bool:
    norm = rel_path.replace("\\", "/")
    if norm.startswith("src/test/") or ".ai-scratch" in Path(norm).parts:
        return False
    if is_ignored_file(norm, ignored_patterns):
        return False
    if any(norm.startswith(prefix) for prefix in source_prefixes):
        return True
    lower_norm = norm.lower()
    return any(isinstance(ext, str) and ext and lower_norm.endswith(ext.lower()) for ext in ddl_extensions)


def extract_search_tokens(rel_path: str) -> list[str]:
    """Return filename & stem tokens used to match owning requirement docs."""
    p = Path(rel_path.replace("\\", "/"))
    tokens = []
    if p.name:
        tokens.append(p.name)
    if p.stem and len(p.stem) >= 4 and p.stem not in tokens:
        tokens.append(p.stem)
    return tokens


def discover_requirements(docs_root: Path) -> list[Path]:
    req_base = docs_root / "需求记录"
    if not req_base.is_dir():
        return []
    return sorted([d for d in req_base.iterdir() if d.is_dir()], key=lambda d: d.name)


def load_req_index(req_dirs: list[Path]) -> dict[str, str]:
    """Read 01 & 02 text of each requirement directory for dynamic filename matching."""
    index: dict[str, str] = {}
    for req_dir in req_dirs:
        parts = []
        for fname in ("01-需求与设计.md", "02-开发清单.md"):
            fp = req_dir / fname
            if fp.is_file():
                try:
                    parts.append(fp.read_text(encoding="utf-8", errors="ignore"))
                except OSError:
                    pass
        index[req_dir.name] = "\n".join(parts)
    return index


def match_requirement_dynamic(rel_path: str, req_index: dict[str, str]) -> str | None:
    tokens = extract_search_tokens(rel_path)
    if not tokens:
        return None
    hits: list[str] = []
    for req_name, content in req_index.items():
        if not content:
            continue
        if any(tok in content for tok in tokens):
            hits.append(req_name)
    # Only bind to a specific requirement when uniquely matched; otherwise let fallback handle it.
    return hits[0] if len(hits) == 1 else None


def find_repo_root(cwd_hint: str | None) -> Path:
    script_path = Path(__file__).resolve()
    candidates = []
    if cwd_hint:
        candidates.append(Path(cwd_hint))
    candidates.append(script_path.parent)
    for cand in candidates:
        cur = cand.resolve()
        while True:
            if (cur / ".git").exists():
                return cur
            if cur == cur.parent:
                break
            cur = cur.parent
    return script_path.parents[2] if len(script_path.parents) > 2 else script_path.parent


def get_dirty_business_files(
    repo_root: Path,
    now_ts: float,
    source_prefixes: list[str] | tuple[str, ...],
    recent_window_seconds: int,
    ignored_patterns: list[re.Pattern[str]] | None = None,
    ddl_extensions: list[str] | tuple[str, ...] = DEFAULT_DDL_EXTENSIONS,
) -> list[tuple[str, float]]:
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
                "status",
                "--porcelain",
                "--untracked-files=all",
            ],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
        )
    except Exception:
        return []
    if proc.returncode != 0:
        return []

    results: list[tuple[str, float]] = []
    for raw_line in proc.stdout.splitlines():
        if len(raw_line) < 4:
            continue
        path_part = raw_line[3:].strip()
        if " -> " in path_part:
            path_part = path_part.split(" -> ", 1)[1].strip()
        path_part = path_part.strip('"')
        if not is_business_source(path_part, source_prefixes, ignored_patterns, ddl_extensions):
            continue
        full_path = repo_root / path_part
        if not full_path.is_file():
            continue
        try:
            mtime = full_path.stat().st_mtime
        except OSError:
            continue
        if now_ts - mtime <= recent_window_seconds:
            results.append((path_part, mtime))
    return results


def file_mtime(path: Path) -> float:
    try:
        return path.stat().st_mtime if path.is_file() else 0.0
    except OSError:
        return 0.0


def evaluate(
    payload: dict[str, Any],
    repo_root: Path,
    now_ts: float | None = None,
    dirty_override: list[tuple[str, float]] | None = None,
    docs_root: Path | None = None,
) -> dict[str, Any]:
    if payload.get("continuationActive"):
        return {"decision": "allow"}
    reason = str(payload.get("terminationReason") or "NO_TOOL_CALL")
    if reason != "NO_TOOL_CALL":
        return {"decision": "allow"}

    cfg = load_config(repo_root)
    resolved_docs_root = docs_root
    if resolved_docs_root is None:
        raw_root = str(cfg.get("docs_root") or "").strip()
        if not raw_root:
            return {"decision": "allow"}
        resolved_docs_root = Path(raw_root)
    if not resolved_docs_root.is_dir():
        return {"decision": "allow"}

    source_prefixes = cfg.get("source_prefixes") or list(DEFAULT_SOURCE_PREFIXES)
    raw_ddl_exts = cfg.get("ddl_extensions")
    ddl_extensions = raw_ddl_exts if isinstance(raw_ddl_exts, list) else list(DEFAULT_DDL_EXTENSIONS)
    ignored_patterns = compile_ignored_patterns(cfg)
    recent_window = int(cfg.get("recent_edit_window_seconds", DEFAULT_RECENT_EDIT_WINDOW_SECONDS))
    grace_seconds = int(cfg.get("doc_sync_grace_seconds", DEFAULT_DOC_SYNC_GRACE_SECONDS))

    now = time.time() if now_ts is None else now_ts
    dirty = (
        get_dirty_business_files(
            repo_root,
            now,
            source_prefixes,
            recent_window,
            ignored_patterns=ignored_patterns,
            ddl_extensions=ddl_extensions,
        )
        if dirty_override is None
        else dirty_override
    )
    if not dirty:
        return {"decision": "allow"}

    latest_code_mtime = max(mt for _, mt in dirty)
    threshold = latest_code_mtime - grace_seconds

    req_dirs = discover_requirements(resolved_docs_root)
    req_index = load_req_index(req_dirs)

    matched_reqs: dict[str, list[str]] = {}
    unmapped_files: list[str] = []
    for rel_path, _ in dirty:
        req = match_requirement_dynamic(rel_path, req_index)
        if req:
            matched_reqs.setdefault(req, []).append(rel_path)
        else:
            unmapped_files.append(rel_path)

    missing_items: list[str] = []
    ledger = resolved_docs_root / "common" / "需求台账.md"
    if file_mtime(ledger) < threshold:
        missing_items.append(f"公共台账：{ledger}（更新状态/下一步）")

    for req_name in sorted(matched_reqs.keys()):
        req_dir = resolved_docs_root / "需求记录" / req_name
        doc01 = req_dir / "01-需求与设计.md"
        doc04 = req_dir / "04-变更记录.md"
        if max(file_mtime(doc01), file_mtime(doc04)) < threshold:
            missing_items.append(
                f"需求 [{req_name}]：{doc01}（原地更新现行设计）或 {doc04}（追加变更简记）"
            )

    if unmapped_files and not matched_reqs:
        any_req_updated = any(
            max(file_mtime(d / "01-需求与设计.md"), file_mtime(d / "04-变更记录.md")) >= threshold
            for d in req_dirs
        )
        if not any_req_updated:
            existing_names = "、".join(d.name for d in req_dirs) or "（尚未建目录，请先按流程新建需求目录）"
            missing_items.append(
                f"对应需求目录下的 01-需求与设计.md / 04-变更记录.md"
                f"（未自动匹配到已有需求，改动源码：{', '.join(unmapped_files[:3])}；当前需求目录：{existing_names}）"
            )

    if not missing_items:
        return {"decision": "allow"}

    changed_preview = ", ".join(p for p, _ in dirty[:4])
    if len(dirty) > 4:
        changed_preview += f" 等共 {len(dirty)} 个文件"

    msg = (
        f"【文档同步门禁】检测到本轮修改了业务源码（{changed_preview}），"
        f"但以下项目文档尚未同步更新：\n"
        + "\n".join(f"- {item}" for item in missing_items)
        + "\n请立即按 AGENTS.md 文档同步规则补齐更新后再结束回复；"
        "若本次仅为代码自查/零口径变动无需改设计文档，请在回复中说明原因后结束。"
    )
    return {"decision": "continue", "reason": msg}


def load_stdin() -> dict[str, Any]:
    try:
        raw = sys.stdin.read()
        if not raw.strip():
            return {}
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def main() -> int:
    payload = load_stdin()
    repo_root = find_repo_root(payload.get("cwd"))
    result = evaluate(payload, repo_root)
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
