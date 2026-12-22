"""Preview, add or remove a single project's managed personal AI instruction."""
from __future__ import annotations

import argparse
import codecs
import hashlib
import os
from pathlib import Path
import re
import stat
import sys
import tempfile

BUSINESS = Path(__file__).resolve().parents[1]
MARK = "<!-- fl-ai-business:"
ENTRY = re.compile(r"(.+) <!-- fl-ai-business:v1 ([0-9a-f]{24}) ([0-9a-f]{32}) -->")
UNIVERSAL = re.compile(r"<!--\s*fl-ai-universal:(start|end)\b")


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def location(path: Path) -> str:
    return os.path.normcase(str(path)).replace(os.sep, "/")


def instruction(repo: Path, docs: Path, universal: Path) -> str:
    if BUSINESS.name == "fl-ai-business" and universal == BUSINESS.parent / "fl-ai-universal":
        tools = f"两个工具仓都在 {BUSINESS.parent.as_posix()} 下"
    else:
        tools = f"业务工具仓在 {BUSINESS.as_posix()}，通用工具仓在 {universal.as_posix()}"
    return (f"处理 {repo.name} 项目（代码仓 {repo.as_posix()}，含其 Git 工作树）的任何任务前，"
            f"包括只查库、跑脚本和准备发版，先通读 {(docs / 'AGENTS.md').as_posix()}，"
            f"首次回复说明已读 {repo.name} 项目规则，读不到就停下告诉我，{tools}。")


def read_rules(path: Path) -> bytes | None:
    """Do not follow links or replace a shared inode."""
    if not path.is_absolute() or ".." in path.parts:
        raise ValueError(f"需要绝对的个人配置目录：{path}")
    for part in (*reversed(path.parents), path):
        try:
            info = part.lstat()
        except FileNotFoundError:
            if part == path:
                return None
            raise
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError(f"保留链接或重解析点：{part}")
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or not info.st_mode & stat.S_IWUSR:
        raise ValueError(f"保留非常规、硬链接或只读文件：{path}")
    return path.read_bytes()


def edit(raw: bytes, repo: Path, sentence: str | None) -> tuple[bytes, str]:
    """Only round-trip a complete line whose project and exact wording still match."""
    bom = codecs.BOM_UTF8 if raw.startswith(codecs.BOM_UTF8) else b""
    text = raw[len(bom):].decode("utf-8")
    if "\x00" in text or re.search(r"\r(?!\n)", text):
        raise ValueError("不支持的文件编码或换行")
    project = location(repo)
    key = digest(project)[:24]
    lines = text.splitlines(keepends=True)
    found = None
    inside = False
    for i, line in enumerate(lines):
        body = line.rstrip("\r\n")
        for boundary in UNIVERSAL.findall(body):
            if inside == (boundary == "start"):
                raise ValueError("通用仓托管块边界异常")
            inside = boundary == "start"
        match = ENTRY.fullmatch(body)
        if not match:
            if MARK in body or (project in os.path.normcase(body).replace(os.sep, "/") and "AGENTS.md" in body):
                raise ValueError("存在未标记、手写或标记损坏的入口，请人工核对")
            continue
        content, owner, checksum = match.groups()
        if owner != key:
            if f"（代码仓 {project}，" in os.path.normcase(content).replace(os.sep, "/"):
                raise ValueError("入口的项目标记与路径不符")
            continue
        if digest(owner + content)[:32] != checksum:
            raise ValueError("入口正文或标记已改动")
        if inside or UNIVERSAL.search(body) or found is not None:
            raise ValueError("入口重复或位于通用仓托管块内")
        if sentence and content != sentence:
            raise ValueError("已有入口与新内容不一致")
        found = i
    if inside:
        raise ValueError("通用仓托管块未闭合")
    if found is not None:
        if sentence:
            return raw, "ALREADY"
        removed = lines.pop(found)
        return bom + "".join(lines).encode("utf-8"), removed.rstrip("\r\n")
    if not sentence:
        return raw, "NO-MANAGED-ENTRY"
    if len(sentence.splitlines()) != 1 or "<!--" in sentence or "-->" in sentence:
        raise ValueError("入口必须为单行，路径不能含注释标记")
    entry = f"{sentence} {MARK}v1 {key} {digest(key + sentence)[:32]} -->"
    nl = "\r\n" if "\r\n" in text else "\n"
    # Own the complete separator even if the original file has no trailing newline.
    addition = (entry + nl).encode("utf-8")
    if text and not text.endswith("\n"):
        return bom + addition + raw[len(bom):], entry
    return raw + addition, entry


def write_rules(path: Path, before: bytes | None, after: bytes) -> None:
    stream = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    tmp = Path(stream.name)
    try:
        with stream:
            stream.write(after)
            stream.flush()
            os.fsync(stream.fileno())
        if read_rules(path) != before:
            raise ValueError(f"个人规则已变化，请重新预览：{path}")
        if before is None:
            os.link(tmp, path)  # Exclusive creation. Never replace a newly appeared file.
        else:
            tmp.chmod(stat.S_IMODE(path.stat().st_mode))
            os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
    if read_rules(path) != after:
        raise ValueError(f"写后核对失败，请检查：{path}")


def execute(args: argparse.Namespace) -> None:
    repo = args.repo.resolve()
    roots = [repo, BUSINESS]
    sentence = None
    if args.action == "add":
        docs = args.docs_root.resolve()
        universal = args.universal.resolve()
        if not repo.is_dir() or not (docs / "AGENTS.md").is_file() or not (universal / "scripts/safe_diff.py").is_file():
            raise ValueError("请核对代码仓、文档库规则和通用仓位置")
        if any(root == repo or repo in root.parents for root in (docs, BUSINESS, universal)):
            raise ValueError("文档库和工具仓必须在业务代码仓外")
        roots.extend((docs, universal))
        sentence = instruction(repo, docs, universal)

    home = Path.home()
    codex = Path(os.environ.get("CODEX_HOME") or home / ".codex")
    claude = Path(os.environ.get("CLAUDE_CONFIG_DIR") or home / ".claude")
    clients = {
        "codex": [codex / "AGENTS.override.md", codex / "AGENTS.md"],
        "claude": [claude / "CLAUDE.md"],
        "gemini": [home / ".gemini/GEMINI.md"],
    }
    changes = []
    plan = hashlib.sha256(repr((args.action, location(repo))).encode())
    for client in sorted(set(args.client)):
        entries = []
        for path in clients[client]:
            if any(root in path.resolve().parents for root in roots):
                raise ValueError(f"个人规则不能位于项目或工具目录内：{path}")
            before = read_rules(path)
            plan.update(repr((str(path), before is None, hashlib.sha256(before or b"").hexdigest())).encode())
            entries.append((path, before))
        active_index = 0
        if client == "codex" and not (entries[0][1] or b"").decode("utf-8-sig").strip():
            active_index = 1
        for index, (path, before) in enumerate(entries):
            active = index == active_index
            try:
                after, detail = edit(before or b"", repo, sentence if active else None)
            except ValueError as exc:
                raise ValueError(f"{path}：{exc}") from exc
            if sentence and not active:
                if after != (before or b""):
                    raise ValueError(f"非生效文件已有入口，请先核对：{path}")
                continue
            if after == (before or b""):
                print(f"[{detail}] {path}")
                continue
            print(f"[{args.action.upper()}] {path}\n{detail}")
            plan.update(hashlib.sha256(after).digest())
            changes.append((path, before, after))

    if args.apply is not None and args.apply != plan.hexdigest():
        raise ValueError("预览已变化，请重新核对")
    if args.apply is None:
        if changes:
            print(f"[PREVIEW] --apply {plan.hexdigest()}")
        return
    for path, before, after in changes:
        write_rules(path, before, after)
        print(f"[VERIFIED] {path}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("action", choices=("add", "remove"))
    parser.add_argument("--repo", type=Path, required=True, help="Main checkout identifying the project")
    parser.add_argument("--client", nargs="+", choices=("codex", "claude", "gemini"), required=True)
    parser.add_argument("--docs-root", type=Path, help="External document root for add")
    parser.add_argument("--universal", type=Path, default=BUSINESS.parent / "fl-ai-universal")
    parser.add_argument("--apply", metavar="PREVIEW_DIGEST", help="Apply exactly the previewed changes")
    args = parser.parse_args(argv)
    if args.action == "add" and not args.docs_root:
        parser.error("add requires --docs-root")
    try:
        execute(args)
    except (OSError, ValueError) as exc:
        print(f"[STOP] {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
